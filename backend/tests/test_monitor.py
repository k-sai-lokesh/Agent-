"""Live progress, agent statistics and the dashboard, against a real database."""

import json

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.services import executions
from tests.test_agents import SALES, ask
from tests.test_datasets import signed_in, upload


def live(client: TestClient, dataset_id: str, question: str, **extra) -> list[tuple[str, dict]]:
    response = client.post(
        "/api/agents/execute/stream",
        json={"dataset_id": dataset_id, "question": question} | extra,
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = []
    for block in response.text.split("\n\n"):
        if not block or block.startswith(":"):
            continue
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def test_a_live_run_reports_each_agent_and_ends_with_the_saved_run(database: Engine) -> None:
    client = signed_in("asha@example.com")
    dataset_id = upload(client, SALES).json()["id"]
    events = live(client, dataset_id, "Rank region by revenue")

    names = [name for name, _ in events]
    assert names[0] == "working" and names[-1] == "done"
    run = events[-1][1]
    assert run["status"] == "completed"
    # The steps seen live are exactly the ones that were saved.
    assert [data for name, data in events if name == "step"] == run["steps"]
    # Only agents that had work are announced; the prescriptive one had none.
    announced = [data["agent"] for name, data in events if name == "working"]
    assert announced == [
        "data_engineer", "data_quality", "supervisor", "descriptive", "supervisor",
    ]
    assert client.get(f"/api/agents/executions/{run['id']}").json() == run


def test_a_live_run_of_another_users_dataset_is_refused(database: Engine) -> None:
    owner = signed_in("asha@example.com")
    dataset_id = upload(owner, SALES).json()["id"]
    other = signed_in("ravi@example.com")
    response = other.post(
        "/api/agents/execute/stream", json={"dataset_id": dataset_id, "question": "trend"}
    )
    assert response.status_code == 404
    assert other.get("/api/agents/executions").json()["total"] == 0


def test_a_live_run_never_sends_internal_error_text(database: Engine, monkeypatch) -> None:
    client = signed_in("asha@example.com")
    dataset_id = upload(client, SALES).json()["id"]

    def broken(*_args, **_kwargs):
        raise RuntimeError("password=secret")

    monkeypatch.setattr(executions.graph, "run", broken)
    assert live(client, dataset_id, "Rank region by revenue") == [
        ("error", {"detail": "Internal server error"})
    ]
    assert client.get("/api/agents/executions").json()["total"] == 0


def test_agent_status_counts_only_your_own_steps(database: Engine) -> None:
    client = signed_in("asha@example.com")
    dataset_id = upload(client, SALES).json()["id"]
    ask(client, dataset_id, "Rank region by revenue")
    ask(client, dataset_id, "What does the policy document say?")

    status = {a["name"]: a for a in client.get("/api/agents/status").json()}
    assert len(status) == 10
    assert status["data_engineer"]["completed"] == 2
    assert status["descriptive"]["completed"] == 1
    assert status["descriptive"]["average_ms"] >= 0
    assert status["descriptive"]["recent"][0]["question"] == "Rank region by revenue"
    # Nothing to search: recorded as skipped and never counted as having run.
    assert status["research"]["skipped"] == 1
    assert status["research"]["average_ms"] is None
    # The supervisor did four pieces of work; only the latest three are listed.
    assert status["supervisor"]["completed"] == 4
    assert len(status["supervisor"]["recent"]) == 3
    assert status["visualization"]["recent"] == []
    assert status["visualization"]["last_run_at"] is None

    other = signed_in("ravi@example.com")
    assert all(
        a["completed"] + a["failed"] + a["skipped"] == 0 and a["recent"] == []
        for a in other.get("/api/agents/status").json()
    )


def test_the_dashboard_counts_your_own_records(database: Engine) -> None:
    client = signed_in("asha@example.com")
    dataset = upload(client, SALES).json()
    ask(client, dataset["id"], "Rank region by revenue")
    ask(client, dataset["id"], "hello there")

    body = client.get("/api/dashboard", params={"utc_offset": 330}).json()
    assert body["totals"] == {
        "datasets": 1, "rows": 7, "questions": 2, "models": 0, "documents": 0,
        "reports": 0,
    }
    assert body["quality"]["checked"] == 1
    assert body["quality"]["average"] == body["quality"]["lowest"][0]["score"]
    assert body["outcomes"] == {"completed": 1, "unclear": 1}
    assert [a["kind"] for a in body["activity"]] == ["question", "question", "upload"]
    assert len(body["usage"]) == 14
    assert body["usage"][-1]["questions"] == 2
    assert sum(day["questions"] for day in body["usage"]) == 2

    empty = signed_in("ravi@example.com").get("/api/dashboard").json()
    assert set(empty["totals"].values()) == {0}
    assert empty["quality"] == {"average": None, "checked": 0, "lowest": []}
    assert empty["activity"] == []


def test_the_dashboard_needs_a_session(client: TestClient) -> None:
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/agents/status").status_code == 401
    assert client.get("/api/dashboard", params={"utc_offset": 9999}).status_code == 401
