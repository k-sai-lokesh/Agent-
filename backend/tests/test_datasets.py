"""Upload, ownership and deletion against a real database."""

import io
import uuid
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.services import dataset_loader

CSV = b"region,units,price\nNorth,3,10.5\nSouth,,12\nNorth,3,10.5\n"


def signed_in(email: str = "asha@example.com") -> TestClient:
    client = TestClient(app)
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "correct-horse-battery", "full_name": "Asha"},
    )
    assert response.status_code == 201
    return client


def upload(client: TestClient, content: bytes = CSV, name: str = "sales.csv", **form: str):
    return client.post(
        "/api/datasets/upload", files={"file": (name, content, "text/csv")}, data=form
    )


def stored_files() -> list[str]:
    root = get_settings().storage_root
    return [p.name for p in root.rglob("*") if p.is_file()]


def test_upload_reports_real_metadata(database: Engine) -> None:
    client = signed_in()
    response = upload(client)
    assert response.status_code == 201
    body = response.json()
    assert (body["name"], body["row_count"], body["column_count"]) == ("sales.csv", 3, 3)
    assert body["sheets"][0]["duplicate_row_count"] == 1

    base = f"/api/datasets/{body['id']}"
    schema = client.get(f"{base}/schema").json()
    assert schema["numeric_columns"] == ["units", "price"]
    assert schema["categorical_columns"] == ["region"]
    units = schema["columns"][1]
    assert (units["missing_count"], units["unique_count"], units["dtype"]) == (1, 1, "Int64")

    preview = client.get(f"{base}/preview", params={"limit": 2}).json()
    assert preview["rows"] == [["North", 3, 10.5], ["South", None, 12.0]]
    assert preview["total_rows"] == 3


def test_requires_sign_in(client: TestClient) -> None:
    assert upload(client).status_code == 401
    assert client.get("/api/datasets").status_code == 401
    assert stored_files() == []


def test_users_cannot_reach_each_others_datasets(database: Engine) -> None:
    owner, other = signed_in(), signed_in("ravi@example.com")
    dataset_id = upload(owner).json()["id"]
    for path in ("", "/schema", "/preview"):
        assert other.get(f"/api/datasets/{dataset_id}{path}").status_code == 404
    assert other.delete(f"/api/datasets/{dataset_id}").status_code == 404
    assert other.get("/api/datasets").json()["total"] == 0
    assert owner.get(f"/api/datasets/{dataset_id}").status_code == 200

    with Session(database) as db:
        other_id = uuid.UUID(other.get("/api/auth/me").json()["id"])
        with pytest.raises(dataset_loader.DatasetNotFound):
            dataset_loader.load(db, uuid.UUID(dataset_id), other_id)


def test_delete_removes_records_and_the_file(database: Engine) -> None:
    client = signed_in()
    dataset_id = upload(client).json()["id"]
    assert stored_files() == [f"{dataset_id}.csv"]
    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 204
    assert stored_files() == []
    with database.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM dataset_columns")) == 0


def test_the_users_file_name_is_never_used_as_a_path(database: Engine) -> None:
    client = signed_in()
    body = upload(client, name="../../etc/passwd.csv").json()
    assert body["name"] == "passwd.csv"
    assert stored_files() == [f"{body['id']}.csv"]


@pytest.mark.parametrize(
    ("name", "content", "status"),
    [
        ("run.exe", CSV, 415),
        ("fake.xlsx", CSV, 415),
        ("bad.csv", b"a,b\n1,2,3\n", 422),
        ("empty.csv", b"", 422),
    ],
)
def test_rejected_uploads_leave_nothing_behind(
    database: Engine, name: str, content: bytes, status: int
) -> None:
    client = signed_in()
    response = upload(client, content, name)
    assert response.status_code == status
    assert isinstance(response.json()["detail"], str)
    assert stored_files() == []
    assert client.get("/api/datasets").json()["total"] == 0


def test_damaged_workbook_is_a_clear_error(database: Engine) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("not-a-workbook.txt", "hello")
    response = upload(signed_in(), buffer.getvalue(), "broken.xlsx")
    assert response.status_code == 422


def test_size_limit(database: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    client = signed_in()
    monkeypatch.setattr(get_settings(), "max_upload_size", 20)
    assert upload(client).status_code == 413  # caught while saving
    assert upload(client, b"a\n" + b"1\n" * 100_000).status_code == 413  # by Content-Length
    assert stored_files() == []


def test_size_limit_without_a_content_length(
    database: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = signed_in()
    monkeypatch.setattr(get_settings(), "max_upload_size", 20)

    def chunks():
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'
        for _ in range(200):
            yield b"1\n" * 1000
        yield b"\r\n--x--\r\n"

    response = client.post(
        "/api/datasets/upload",
        content=chunks(),
        headers={"Content-Type": "multipart/form-data; boundary=x"},
    )
    assert response.status_code == 413


def test_dataset_quota(database: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    client = signed_in()
    monkeypatch.setattr(get_settings(), "max_datasets_per_user", 1)
    assert upload(client).status_code == 201
    assert upload(client).status_code == 409


def test_search_filter_and_pages(database: Engine) -> None:
    client = signed_in()
    for name in ("sales.csv", "churn.csv", "100%_done.tsv"):
        assert upload(client, name=name).status_code == 201
    listing = client.get("/api/datasets", params={"page_size": 2}).json()
    assert (listing["total"], len(listing["items"])) == (3, 2)
    assert client.get("/api/datasets", params={"search": "CHURN"}).json()["total"] == 1
    assert client.get("/api/datasets", params={"search": "%"}).json()["total"] == 1
    assert client.get("/api/datasets", params={"file_type": "tsv"}).json()["total"] == 1


def test_missing_stored_file_is_reported(database: Engine) -> None:
    client = signed_in()
    dataset_id = upload(client).json()["id"]
    next(get_settings().storage_root.rglob("*.csv")).unlink()
    response = client.get(f"/api/datasets/{dataset_id}/preview")
    assert response.status_code == 409
    assert "missing" in response.json()["detail"]


def test_loader_hands_out_copies(database: Engine) -> None:
    client = signed_in()
    dataset_id = uuid.UUID(upload(client).json()["id"])
    user_id = uuid.UUID(client.get("/api/auth/me").json()["id"])
    with Session(database) as db:
        first = dataset_loader.load(db, dataset_id, user_id).frame
        first.loc[0, "region"] = "changed"
        first["extra"] = 1
        second = dataset_loader.load(db, dataset_id, user_id).frame
    assert second.loc[0, "region"] == "North"
    assert list(second.columns) == ["region", "units", "price"]


def test_upload_checks_quality(database: Engine) -> None:
    client = signed_in()
    body = upload(client).json()
    report = client.get(f"/api/datasets/{body['id']}/quality").json()
    # 1 missing of 9 cells, 1 repeated row of 3.
    assert report["score"] == body["quality_score"] == 59.2
    assert client.get("/api/datasets").json()["items"][0]["quality_score"] == 59.2


def test_quality_can_be_checked_again_and_is_private(database: Engine) -> None:
    owner, other = signed_in(), signed_in("ravi@example.com")
    dataset_id = upload(owner).json()["id"]
    base = f"/api/datasets/{dataset_id}"
    # A dataset uploaded before quality checks existed has no report.
    with database.begin() as connection:
        connection.execute(text("DELETE FROM dataset_quality_reports"))
    assert owner.get(f"{base}/quality").status_code == 404
    assert owner.get(base).json()["quality_score"] is None

    assert owner.post(f"{base}/profile").status_code == 200
    assert owner.post(f"{base}/profile").status_code == 200  # replaces, not duplicates
    assert owner.get(f"{base}/quality").json()["score"] == 59.2
    assert other.get(f"{base}/quality").status_code == 404
    assert other.post(f"{base}/profile").status_code == 404

    assert owner.delete(base).status_code == 204
    with database.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM dataset_quality_reports")) == 0


def test_run_an_analysis_on_your_own_dataset_only(database: Engine) -> None:
    owner, other = signed_in(), signed_in("ravi@example.com")
    dataset_id = upload(owner).json()["id"]
    body = {
        "dataset_id": dataset_id,
        "tool": "group_by",
        "params": {"group_by": "region", "measure": "units"},
    }
    result = owner.post("/api/analytics/run", json=body)
    assert result.status_code == 200
    assert result.json()["table"]["rows"][0][:2] == ["North", 6]
    assert other.post("/api/analytics/run", json=body).status_code == 404
    assert len(owner.get("/api/analytics/tools").json()) == 12

    bad = body | {"params": {"group_by": "missing"}, "tool": "distribution"}
    assert owner.post("/api/analytics/run", json=bad).status_code == 422
    assert TestClient(app).post("/api/analytics/run", json=body).status_code == 401
    assert TestClient(app).get("/api/analytics/tools").status_code == 401
