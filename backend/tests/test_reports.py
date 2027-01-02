"""Reports: making, reading, downloading and deleting them, against a real database."""

import csv
import io
import json
import subprocess
import sys
import uuid
import zipfile

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import Engine, text

from app.core.config import get_settings
from app.reports import export
from app.schemas.reports import ReportContent
from tests.test_agents import MONTHS, SALES, ask
from tests.test_compat import BACKEND
from tests.test_datasets import signed_in, upload

FORMATS = ("pdf", "xlsx", "csv", "json")

# Names that try to be markup, a file path or a spreadsheet formula, plus characters the
# PDF font does and does not have.
HOSTILE = (
    "product,revenue\n"
    '"=HYPERLINK(""http://evil"",""x"")",100\n'
    '"<img src=""/etc/passwd""/>",200\n'
    "₹ चाय <b>unclosed,300\n"
    "@SUM(1),400\n"
).encode()


def make(client, dataset_id: str, **extra):
    return client.post("/api/reports/generate", json={"dataset_id": dataset_id} | extra)


def download(client, report_id: str, format: str):
    return client.get(f"/api/reports/{report_id}/download", params={"format": format})


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)


def cells(data: bytes):
    book = load_workbook(io.BytesIO(data))
    return [cell for sheet in book for row in sheet.iter_rows() for cell in row]


def xml_of(data: bytes, folder: str) -> bytes:
    with zipfile.ZipFile(io.BytesIO(data)) as files:
        return b"".join(files.read(n) for n in files.namelist() if n.startswith(folder))


@pytest.fixture
def report(database: Engine):
    client = signed_in("asha@example.com")
    dataset_id = upload(client, MONTHS).json()["id"]
    made = make(client, dataset_id)
    assert made.status_code == 201, made.text
    return client, dataset_id, made.json()


def test_a_report_on_a_dataset_covers_every_kind_of_analysis(report) -> None:
    client, dataset_id, made = report
    body = client.get(f"/api/reports/{made['id']}").json()
    content = body["content"]
    assert body["dataset_id"] == dataset_id and content["rows"] == 49
    assert {b["agent"] for b in content["blocks"]} == {
        "descriptive", "diagnostic", "predictive", "prescriptive",
    }
    assert {k["label"] for k in content["kpis"]} >= {"Rows", "Data quality", "Next forecast"}
    assert any(b["figure"] and b["figure"]["style"] == "line" for b in content["blocks"])
    assert any("do not prove a cause" in line for line in content["limitations"])
    assert len(content["summary"]) <= 12
    # The run is in the history with both new agents' steps, and points back at the report.
    run = client.get(f"/api/agents/executions/{made['request_id']}").json()
    assert [s["agent"] for s in run["steps"]][-2:] == ["visualization", "report"]
    assert run["report_id"] == made["id"]


def test_every_format_opens_and_holds_the_same_figures(report) -> None:
    client, _, made = report
    content = client.get(f"/api/reports/{made['id']}").json()["content"]
    forecast = next(b for b in content["blocks"] if b["agent"] == "predictive")
    next_value = forecast["table"]["rows"][0][1]
    files = {f: download(client, made["id"], f) for f in FORMATS}
    assert {f: r.status_code for f, r in files.items()} == dict.fromkeys(FORMATS, 200)
    for format, response in files.items():
        name = response.headers["content-disposition"]
        assert name.startswith('attachment; filename="agentiq-sales-') and f'.{format}"' in name
        assert response.headers["x-content-type-options"] == "nosniff"

    printed = pdf_text(files["pdf"].content)
    assert content["title"] in printed and "Recommendations" in printed
    assert f"{next_value:,.0f}" in printed

    book = load_workbook(io.BytesIO(files["xlsx"].content))
    assert book.sheetnames[0] == "Summary" and len(book.sheetnames) == len(content["blocks"]) + 1
    assert next_value in [c.value for c in cells(files["xlsx"].content)]
    drawn = xml_of(files["xlsx"].content, "xl/charts/")
    assert b"<lineChart>" in drawn and b"<barChart>" in drawn
    assert b'<smooth val="1"' not in drawn  # straight lines between the real values

    rows = list(csv.reader(io.StringIO(files["csv"].content.decode("utf-8-sig"))))
    assert rows[0] == [content["title"]] and any(str(next_value) in row for row in rows)
    assert json.loads(files["json"].content) == content


def test_asking_for_a_report_in_a_question_makes_one(database: Engine) -> None:
    client = signed_in("asha@example.com")
    dataset_id = upload(client, SALES).json()["id"]
    body = ask(client, dataset_id, "Rank region by revenue and export it as a PDF").json()
    assert body["status"] == "completed" and body["report_id"]
    content = client.get(f"/api/reports/{body['report_id']}").json()["content"]
    # The report is about what was asked, not the whole dataset.
    assert [b["agent"] for b in content["blocks"]] == ["descriptive"]
    assert content["question"] == "Rank region by revenue and export it as a PDF"

    plain = ask(client, dataset_id, "Rank region by revenue").json()
    assert plain["report_id"] is None
    assert "report" not in [s["agent"] for s in plain["steps"]]


def test_an_answer_can_be_turned_into_a_report_without_running_it_again(database: Engine) -> None:
    client = signed_in("asha@example.com")
    dataset_id = upload(client, SALES).json()["id"]
    run = ask(client, dataset_id, "Rank region by revenue").json()
    made = client.post(
        "/api/reports/generate", json={"run_id": run["id"], "title": "  Regions  "}
    )
    assert made.status_code == 201, made.text
    assert made.json()["title"] == "Regions" and made.json()["request_id"] == run["id"]
    after = client.get(f"/api/agents/executions/{run['id']}").json()
    assert after["report_id"] == made.json()["id"]
    assert [s["agent"] for s in after["steps"]] == [
        *(s["agent"] for s in run["steps"]), "visualization", "report",
    ]
    assert client.get("/api/agents/executions").json()["total"] == 1

    nothing = ask(client, dataset_id, "hello there").json()
    refused = client.post("/api/reports/generate", json={"run_id": nothing["id"]})
    assert refused.status_code == 409 and "no results" in refused.json()["detail"]


def test_the_request_must_name_exactly_one_source(report) -> None:
    client, dataset_id, made = report
    for body in ({}, {"dataset_id": dataset_id, "run_id": made["request_id"]}):
        assert client.post("/api/reports/generate", json=body).status_code == 422


def test_reports_are_private(report) -> None:
    owner, dataset_id, made = report
    other = signed_in("ravi@example.com")
    assert other.get("/api/reports").json()["total"] == 0
    assert other.get(f"/api/reports/{made['id']}").status_code == 404
    for format in FORMATS:
        assert download(other, made["id"], format).status_code == 404
    assert other.delete(f"/api/reports/{made['id']}").status_code == 404
    assert make(other, dataset_id).status_code == 404
    assert other.post(
        "/api/reports/generate", json={"run_id": made["request_id"]}
    ).status_code == 404
    assert owner.get(f"/api/reports/{made['id']}").status_code == 200


def test_reports_need_a_session(client) -> None:
    unknown = uuid.uuid4()
    assert client.get("/api/reports").status_code == 401
    assert client.get(f"/api/reports/{unknown}/download").status_code == 401
    assert client.post("/api/reports/generate", json={"dataset_id": str(unknown)}).status_code == 401


def test_the_list_can_be_searched_and_deleted_from(report) -> None:
    client, dataset_id, made = report
    make(client, dataset_id, title="Quarterly 100% review")
    listed = client.get("/api/reports").json()
    assert listed["total"] == 2 and "content" not in listed["items"][0]
    found = client.get("/api/reports", params={"search": "100%"}).json()["items"]
    assert [r["title"] for r in found] == ["Quarterly 100% review"]
    assert client.get("/api/reports", params={"search": "%%"}).json()["total"] == 0
    assert client.get("/api/reports", params={"dataset_id": str(uuid.uuid4())}).json()["total"] == 0

    assert client.delete(f"/api/reports/{made['id']}").status_code == 204
    assert client.get(f"/api/reports/{made['id']}").status_code == 404
    run = client.get(f"/api/agents/executions/{made['request_id']}").json()
    assert run["report_id"] is None  # the answer no longer offers a report that is gone
    assert client.get("/api/reports").json()["total"] == 1


def test_deleting_the_dataset_removes_its_reports(report, database: Engine) -> None:
    client, dataset_id, _ = report
    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 204
    assert client.get("/api/reports").json()["total"] == 0
    with database.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM reports")) == 0


def test_the_number_of_reports_is_limited(report, monkeypatch: pytest.MonkeyPatch) -> None:
    client, dataset_id, made = report
    monkeypatch.setattr(get_settings(), "max_reports_per_user", 1)
    refused = make(client, dataset_id)
    assert refused.status_code == 409 and "limit" in refused.json()["detail"]
    # Asking in a question still answers it, and says why there is no report.
    body = ask(client, dataset_id, "Show the revenue trend as a PDF").json()
    assert body["status"] == "completed" and body["report_id"] is None
    assert any("limit" in warning for warning in body["warnings"])


def test_text_from_the_data_stays_text_in_every_file(database: Engine) -> None:
    client = signed_in("asha@example.com")
    dataset_id = upload(client, HOSTILE).json()["id"]
    made = make(client, dataset_id)
    assert made.status_code == 201, made.text
    files = {f: download(client, made.json()["id"], f) for f in FORMATS}
    assert {r.status_code for r in files.values()} == {200}

    printed = pdf_text(files["pdf"].content)
    assert '<img src="/etc/passwd"/>' in printed and "₹" in printed
    assert "Some characters are shown as ?" in printed  # the font has no Devanagari

    everything = cells(files["xlsx"].content)
    assert not [c for c in everything if c.data_type == "f"]
    assert any(str(c.value).startswith("=HYPERLINK") for c in everything)
    assert any("चाय" in str(c.value) for c in everything)

    rows = list(csv.reader(io.StringIO(files["csv"].content.decode("utf-8-sig"))))
    starts = {cell[:1] for row in rows for cell in row if cell}
    assert not starts & {"=", "@", "+"}
    assert any(cell.startswith("'=HYPERLINK") for row in rows for cell in row)


def test_a_blocked_library_is_reported_not_a_crash(report, monkeypatch) -> None:
    client, _, made = report

    def blocked(*args, **kwargs):
        raise export.Unavailable("PDF files cannot be made on this computer. Try another format.")

    monkeypatch.setattr(export, "render", blocked)
    response = download(client, made["id"], "pdf")
    assert response.status_code == 503 and "another format" in response.json()["detail"]


# A fresh process, with Windows refusing to load Pillow's compiled files.
PDF_WITHOUT_PILLOW = """
import sys
from datetime import datetime

class Block:
    def find_spec(self, name, path=None, target=None):
        if name.startswith(("PIL.", "charset_normalizer")) or name == "PIL":
            raise ImportError("DLL load failed: blocked by an Application Control policy")

sys.meta_path.insert(0, Block())
from app.reports import export
from app.schemas.reports import ReportContent

content = ReportContent.model_validate_json(sys.stdin.read())
body, kind = export.render(content, "pdf", datetime(2027, 1, 2))
print(kind, body[:5].decode(), len(body) > 5000)
"""


def test_the_pdf_is_made_when_pillow_is_blocked(report) -> None:
    client, _, made = report
    content = client.get(f"/api/reports/{made['id']}").json()["content"]
    ReportContent.model_validate(content)
    result = subprocess.run(
        [sys.executable, "-c", PDF_WITHOUT_PILLOW], input=json.dumps(content),
        cwd=BACKEND, capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "application/pdf %PDF- True" in result.stdout
