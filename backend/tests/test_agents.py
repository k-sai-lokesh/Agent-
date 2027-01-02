"""The agent graph and its API, against a real database."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

from app.analytics import registry
from app.services import dataset_loader, quality
from app.workflows import graph
from tests.test_datasets import signed_in, upload

# Three months: revenue 100, 200, 300, so it rises every time.
SALES = b"date,region,revenue\n" + b"".join(
    f"2025-{month:02d}-{day:02d},{region},{month * 50}\n".encode()
    for month in (1, 2, 3)
    for day, region in ((5, "North"), (20, "South"))
) + b"2025-03-31,North,0\n"


def ask(client: TestClient, dataset_id: str, question: str):
    return client.post(
        "/api/agents/execute", json={"dataset_id": dataset_id, "question": question}
    )


@pytest.fixture
def sales(database: Engine) -> tuple[TestClient, str]:
    client = signed_in("asha@example.com")
    return client, upload(client, SALES).json()["id"]


def agents_of(body: dict) -> list[str]:
    return [step["agent"] for step in body["steps"]]


def test_the_supervisor_runs_only_the_agents_the_question_needs(sales) -> None:
    client, dataset_id = sales
    body = ask(client, dataset_id, "Rank region by revenue").json()
    assert body["status"] == "completed"
    assert body["mode"] == "rules"
    assert agents_of(body) == [
        "data_engineer", "data_quality", "supervisor", "descriptive", "supervisor",
    ]
    assert body["results"][0]["result"]["table"]["rows"][0][:2] == ["North", 300]
    assert all(s["status"] == "completed" and s["duration_ms"] >= 0 for s in body["steps"])


def test_two_analysts_both_contribute(sales) -> None:
    client, dataset_id = sales
    body = ask(client, dataset_id, "Why did revenue decrease in the last month?").json()
    assert agents_of(body)[3:] == ["descriptive", "diagnostic", "supervisor"]
    assert [r["result"]["tool"] for r in body["results"]] == ["compare_periods", "trend"]
    # January to March only rose, and the answer says so instead of explaining a fall.
    assert body["answer"][0] == "You asked about a fall, but there was none between these periods."
    assert "rose 50.0%" in body["answer"][1]


def test_an_unclear_question_runs_no_analysis(sales) -> None:
    client, dataset_id = sales
    body = ask(client, dataset_id, "hello there").json()
    assert body["status"] == "unclear"
    assert agents_of(body) == ["data_engineer", "data_quality", "supervisor", "supervisor"]
    assert body["results"] == []
    assert body["suggestions"]


def test_an_agent_that_is_not_built_is_reported_as_skipped(sales) -> None:
    client, dataset_id = sales
    body = ask(client, dataset_id, "Export this as a PDF").json()
    assert body["status"] == "not_available"
    step = next(s for s in body["steps"] if s["agent"] == "report")
    assert step["status"] == "skipped"
    assert body["answer"] == ["PDF and Excel reports are not built yet (Phase 11)."]


# Two years of monthly revenue rising by 10 a month.
MONTHS = b"date,region,revenue\n" + b"".join(
    f"{2024 + i // 12}-{i % 12 + 1:02d}-{day},{region},{100 + i * 10}\n".encode()
    for i in range(24)
    for day, region in (("01", "North"), ("28", "South" ))
) + b"2025-12-31,North,0\n"


def test_the_predictive_and_prescriptive_agents_run_after_the_others(database: Engine) -> None:
    client = signed_in("asha@example.com")
    dataset_id = upload(client, MONTHS).json()["id"]
    body = ask(
        client, dataset_id, "Give me an overview, forecast revenue and recommend improvements"
    ).json()
    assert body["status"] == "completed", body["steps"]
    order = agents_of(body)[3:-1]
    assert order[-2:] == ["predictive", "prescriptive"]
    assert [r["result"]["tool"] for r in body["results"]][-2:] == ["forecast", "recommend"]
    forecast = body["results"][-2]["result"]
    assert forecast["level"] == "predictive" and forecast["chart"]["series"][1]["name"] == "Forecast"
    assert any("forecast at" in line for line in body["answer"])
    assert client.get(f"/api/agents/executions/{body['id']}").json() == body


@pytest.mark.parametrize(
    ("question", "agent"),
    [
        ("Forecast revenue for the next 3 months", "predictive"),
        ("What should we do to improve revenue?", "prescriptive"),
    ],
)
def test_one_forward_looking_agent_can_run_alone(database: Engine, question, agent) -> None:
    client = signed_in("asha@example.com")
    dataset_id = upload(client, MONTHS).json()["id"]
    body = ask(client, dataset_id, question).json()
    assert body["status"] == "completed", body["steps"]
    assert agents_of(body) == ["data_engineer", "data_quality", "supervisor", agent, "supervisor"]


def test_one_broken_tool_does_not_lose_the_others(sales, monkeypatch) -> None:
    client, dataset_id = sales

    def boom(*_):
        raise RuntimeError("secret internal detail")

    tool = registry.TOOLS["trend"]
    monkeypatch.setitem(registry.TOOLS, "trend", type(tool)(**{**vars(tool), "run": boom}))
    response = ask(client, dataset_id, "Why did revenue change?")
    body = response.json()
    assert body["status"] == "partial"
    assert [r["result"]["tool"] for r in body["results"]] == ["compare_periods"]
    failed = next(s for s in body["steps"] if s["status"] == "failed")
    assert failed["error"] == "Something went wrong inside this analysis."
    assert "secret" not in response.text


def test_answers_even_if_the_quality_check_fails(sales, monkeypatch) -> None:
    client, dataset_id = sales

    def boom(*_):
        raise RuntimeError("no report")

    monkeypatch.setattr(quality, "stored", boom)
    body = ask(client, dataset_id, "Rank region by revenue").json()
    assert body["status"] == "completed"
    assert [s["status"] for s in body["steps"] if s["agent"] == "data_quality"] == ["failed"]


def test_loading_is_retried_after_a_dropped_connection(sales, monkeypatch) -> None:
    client, dataset_id = sales
    real, calls = dataset_loader.load, []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise OperationalError("select", {}, Exception("connection lost"))
        return real(*args, **kwargs)

    monkeypatch.setattr(dataset_loader, "load", flaky)
    body = ask(client, dataset_id, "Rank region by revenue").json()
    assert body["status"] == "completed"
    assert body["steps"][0]["attempts"] == 2


def test_the_graph_state_is_plain_data(sales, monkeypatch) -> None:
    client, dataset_id = sales
    real, states = graph.run, []

    def spy(*args):
        states.append(real(*args))
        return states[-1]

    monkeypatch.setattr(graph, "run", spy)
    ask(client, dataset_id, "Give me an overview")
    assert json.loads(json.dumps(states[0])) == states[0]


def test_a_run_is_saved_and_can_be_read_again(sales, database: Engine) -> None:
    client, dataset_id = sales
    body = ask(client, dataset_id, "Rank region by revenue").json()
    assert client.get(f"/api/agents/executions/{body['id']}").json() == body

    history = client.get("/api/agents/executions", params={"dataset_id": dataset_id}).json()
    assert history["total"] == 1
    assert history["items"][0]["question"] == "Rank region by revenue"
    with database.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM agent_executions")) == 5

    # Deleting the dataset removes what was asked about it.
    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 204
    assert client.get(f"/api/agents/executions/{body['id']}").status_code == 404


def test_other_users_see_and_run_nothing(sales) -> None:
    client, dataset_id = sales
    run_id = ask(client, dataset_id, "Rank region by revenue").json()["id"]

    other = signed_in("ben@example.com")
    assert ask(other, dataset_id, "Rank region by revenue").status_code == 404
    assert other.get(f"/api/agents/executions/{run_id}").status_code == 404
    assert other.get("/api/agents/executions").json()["total"] == 0
    assert other.get("/api/agents/executions", params={"dataset_id": dataset_id}).json()[
        "items"
    ] == []


def test_requires_sign_in_and_a_real_question(client: TestClient, sales) -> None:
    assert client.get("/api/agents").status_code == 401
    assert client.get("/api/agents/executions").status_code == 401
    assert ask(client, sales[1], "Rank region by revenue").status_code == 401

    signed, dataset_id = sales
    assert ask(signed, dataset_id, "  a ").status_code == 422
    assert ask(signed, dataset_id, "x" * 501).status_code == 422
    body = ask(signed, dataset_id, "Rank region\x00by\nrevenue").json()
    assert body["question"] == "Rank region by revenue"


def test_lists_all_ten_agents_and_which_exist(sales) -> None:
    body = sales[0].get("/api/agents").json()
    assert len(body) == 10
    assert [a["name"] for a in body if a["available"]] == [
        "supervisor", "data_engineer", "data_quality", "descriptive", "diagnostic",
        "predictive", "prescriptive", "research",
    ]


def test_compares_months_when_the_data_covers_only_one_quarter(sales) -> None:
    client, dataset_id = sales
    body = ask(client, dataset_id, "Why did revenue change?").json()
    assert body["status"] == "completed"
    assert body["plan"]["tasks"][0]["params"]["period"] == "month"
    assert "The data covers one quarter, so I compared months." in body["plan"]["assumptions"]


def test_the_answer_says_which_part_was_not_answered(sales) -> None:
    client, dataset_id = sales
    body = ask(client, dataset_id, "Rank region by revenue and export it as a PDF").json()
    assert body["status"] == "partial"
    assert body["answer"][-1] == "PDF and Excel reports are not built yet (Phase 11)."
