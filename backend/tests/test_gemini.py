"""The Gemini client, the checks on what it returns, and the fallbacks."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.agents.planner import Column
from app.llm import gemini, planning, summary
from app.llm.gemini import GeminiError
from tests.fake_gemini import KEY, FakeGoogle, task
from tests.test_agents import SALES
from tests.test_datasets import signed_in, upload

COLUMNS = [Column("date", "date", 6), Column("region", "categorical", 2),
           Column("revenue", "numeric", 4)]


def test_the_key_travels_in_a_header_and_never_in_the_address() -> None:
    google = FakeGoogle({"a": 1})
    assert google.client.generate_json("s", "p", {"type": "object"}) == {"a": 1}
    request = google.requests[0]
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url) and KEY not in request.content.decode()
    assert request.url.path == "/v1beta/models/test-model:generateContent"


def test_retries_a_passing_fault_once() -> None:
    google = FakeGoogle(503, {"a": 1})
    assert google.client.generate_json("s", "p", {}) == {"a": 1}
    with pytest.raises(GeminiError, match="error 503"):
        FakeGoogle(503, 503).client.generate_json("s", "p", {})


def test_tries_the_older_field_names_when_the_new_ones_are_refused() -> None:
    google = FakeGoogle(400, {"a": 1})
    assert google.client.generate_json("s", "p", {"type": "object"}) == {"a": 1}
    first, second = (json.loads(r.content)["generationConfig"] for r in google.requests)
    assert "responseFormat" in first
    assert second == {"responseMimeType": "application/json",
                      "responseJsonSchema": {"type": "object"}}


@pytest.mark.parametrize(("status", "message"), [
    (403, "key was not accepted"), (404, "model was not found"), (429, "request limit"),
])
def test_errors_are_explained_without_repeating_the_reply(status, message, caplog) -> None:
    with pytest.raises(GeminiError, match=message) as error:
        FakeGoogle(status).client.generate_json("s", "p", {})
    assert KEY not in str(error.value) and KEY not in caplog.text


def test_an_unreachable_server_is_an_ordinary_error() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    client = gemini.Gemini(KEY, "m", "e", transport=httpx.MockTransport(refuse), pause=0)
    with pytest.raises(GeminiError, match="could not be reached"):
        client.generate_json("s", "p", {})


def test_embeds_in_batches_of_a_hundred() -> None:
    google = FakeGoogle()
    assert len(google.client.embed(["refund"] * 230, "RETRIEVAL_DOCUMENT")) == 230
    assert len(google.requests) == 3


def test_a_plan_is_kept_only_where_it_fits_the_tools_and_the_data() -> None:
    google = FakeGoogle({"search_documents": False, "tasks": [
        task("group_by", group_by="region", measure="revenue", limit=5),
        task("group_by", group_by="region", measure="profit"),  # no such column
        task("group_by", group_by="region", measure="date"),  # wrong type
        task("distribution", column="region", colour="red"),  # unknown parameter
        task("drop_table", name="users"),  # no such tool
        {"tool": "summary", "params_json": "[1]"},  # not an object
    ]})
    plan = planning.plan(google.client, "rank regions", COLUMNS, 7)
    assert [(t.agent, t.tool) for t in plan.tasks] == [("descriptive", "group_by")]
    assert plan.tasks[0].params == {"group_by": "region", "measure": "revenue", "limit": 5}
    assert plan.tasks[0].reason.startswith("Chosen by Gemini: group_by = region")
    assert "5 suggestion(s)" in plan.notes[0]


def test_a_plan_with_nothing_usable_is_an_error_and_an_empty_one_is_not() -> None:
    bad = FakeGoogle({"tasks": [task("nonsense")], "search_documents": False})
    with pytest.raises(GeminiError, match="did not fit"):
        planning.plan(bad.client, "q", COLUMNS, 7)
    empty = FakeGoogle({"tasks": [], "search_documents": False})
    assert planning.plan(empty.client, "q", COLUMNS, 7) is None


RESULTS = ["North had the highest total revenue: 1,250.", "It is 62.5% of all revenue.",
           "Period: 2025-Q3."]


@pytest.mark.parametrize("text", [
    "North leads with 1,250, which is 62.5% of revenue.",
    "North leads with 1250 in 2025-Q3 [1].",
    "Over the next 3 months, see the figure of 1,250.",  # 3 comes from the question
])
def test_a_summary_may_repeat_figures_from_the_results(text) -> None:
    assert summary.is_supported(text, "next 3 months?", RESULTS, passages=1)


@pytest.mark.parametrize("text", [
    "North leads with 1,300.",  # wrong figure
    "North is about 63% of revenue.",  # rounded
    "North leads with 1,250 million.",  # a scale the results do not have
    "North grew by 1,250%.",  # a count turned into a percentage
    "Revenue rose 40%.",  # asserted in the question, not shown by the results
    "North is sixty percent of revenue.",
    "See [2].",  # there is no second passage
])
def test_a_summary_with_any_other_figure_is_rejected(text) -> None:
    assert not summary.is_supported(text, "Did revenue rise 40%?", RESULTS, passages=1)


def use(monkeypatch: pytest.MonkeyPatch, google: FakeGoogle) -> None:
    monkeypatch.setattr(gemini, "configured", lambda: google.client)


@pytest.fixture
def sales(database: Engine) -> tuple[TestClient, str]:
    client = signed_in("asha@example.com")
    return client, upload(client, SALES).json()["id"]


def ask(client: TestClient, dataset_id: str, question: str, use_gemini: bool = True) -> dict:
    response = client.post("/api/agents/execute", json={
        "dataset_id": dataset_id, "question": question, "use_gemini": use_gemini,
    })
    assert response.status_code == 201, response.text
    return response.json()


RANK = {"search_documents": False,
        "tasks": [task("group_by", group_by="region", measure="revenue")]}


def test_gemini_chooses_and_the_tools_compute(sales, monkeypatch) -> None:
    google = FakeGoogle(RANK, {"summary": "North is first with 300."})
    use(monkeypatch, google)
    client, dataset_id = sales
    body = ask(client, dataset_id, "Which area sells best?")
    assert body["mode"] == "gemini" and body["status"] == "completed"
    assert body["results"][0]["result"]["table"]["rows"][0][:2] == ["North", 300]
    assert body["narrative"] == "North is first with 300."
    assert body["answer"] and body["answer"] != [body["narrative"]]
    # The column names go to Google with the question; the rows do not.
    planned = google.requests[0].content.decode()
    assert "region" in planned and "North" not in planned and "2025-01" not in planned
    # The saved run reads back the same.
    assert client.get(f"/api/agents/executions/{body['id']}").json()["narrative"]


def test_a_summary_with_an_invented_figure_is_thrown_away(sales, monkeypatch) -> None:
    use(monkeypatch, FakeGoogle(RANK, {"summary": "North is first with 999."}))
    body = ask(*sales, "Which area sells best?")
    assert body["narrative"] is None and body["answer"]
    assert "was not used" in body["warnings"][-1]
    assert body["steps"][-1]["status"] == "failed"


def test_falls_back_to_the_rules_and_says_so(sales, monkeypatch) -> None:
    google = FakeGoogle(429)
    use(monkeypatch, google)
    body = ask(*sales, "Rank region by revenue")
    assert body["mode"] == "rules" and body["status"] == "completed"
    assert body["warnings"] == [
        "Gemini could not be used (the request limit of your API key has been reached for now), "
        "so the built-in rules read this question."
    ]
    assert len(google.requests) == 1  # no summary is attempted after a failure


def test_nothing_is_sent_unless_the_question_asks_for_it(sales, monkeypatch) -> None:
    google = FakeGoogle()
    use(monkeypatch, google)
    body = ask(*sales, "Rank region by revenue", use_gemini=False)
    assert body["mode"] == "rules" and body["narrative"] is None
    assert google.requests == []


def test_says_when_gemini_was_asked_for_but_is_not_set_up(sales) -> None:
    body = ask(*sales, "Rank region by revenue")
    assert body["mode"] == "rules"
    assert body["warnings"] == [
        "Gemini is not set up on this server, so the built-in rules were used."
    ]


def test_the_status_endpoint_never_reveals_the_key(sales, monkeypatch) -> None:
    client, _ = sales
    assert client.get("/api/agents/llm").json() == {"available": False, "model": None}
    use(monkeypatch, FakeGoogle())
    response = client.get("/api/agents/llm")
    assert response.json() == {"available": True, "model": "test-model"}
    assert KEY not in response.text
