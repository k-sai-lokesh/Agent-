"""Training, forecasting and the saved models, against a real database."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.security.rate_limit import training_limiter
from tests.test_datasets import signed_in, upload

# Sixty days where sales are exactly visits doubled, plus a little per region.
SHOP = b"date,region,visits,sales\n" + b"".join(
    f"2025-{1 + i // 28:02d}-{1 + i % 28:02d},{'North' if i % 2 else 'South'},{10 + i % 17},"
    f"{2 * (10 + i % 17) + (5 if i % 2 else 0) + i % 3}\n".encode()
    for i in range(60)
)


@pytest.fixture
def shop(database: Engine) -> tuple[TestClient, str]:
    client = signed_in("asha@example.com")
    return client, upload(client, SHOP).json()["id"]


def train(client: TestClient, dataset_id: str, **params):
    return client.post(
        "/api/predictions/train", json={"dataset_id": dataset_id, "params": params}
    )


def test_suggests_targets(shop) -> None:
    client, dataset_id = shop
    body = client.get("/api/predictions/targets", params={"dataset_id": dataset_id}).json()
    assert body[0]["column"] == "sales" and body[0]["suggested"]
    assert body[0]["task"] == "regression"


def test_a_trained_model_is_saved_with_every_candidate_score(shop, database: Engine) -> None:
    client, dataset_id = shop
    response = train(client, dataset_id, target="sales")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["kind"] == "predict" and body["rows_used"] == 60
    selected = [e for e in body["evaluations"] if e["is_selected"]]
    assert [e["algorithm"] for e in selected] == [body["algorithm"]]
    assert {"mae", "rmse", "r2"} <= set(selected[0]["metrics"])
    assert len(body["evaluations"]) >= 7

    again = client.get(f"/api/predictions/models/{body['id']}/evaluation").json()
    assert again == body
    listed = client.get("/api/predictions/models", params={"dataset_id": dataset_id}).json()
    assert listed["total"] == 1 and listed["items"][0]["target"] == "sales"

    # Deleting the dataset removes its models and their scores.
    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 204
    with database.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM ml_models")) == 0
        assert connection.scalar(text("SELECT count(*) FROM model_evaluations")) == 0


def test_a_forecast_is_saved(shop) -> None:
    client, dataset_id = shop
    body = client.post(
        "/api/predictions/forecast",
        json={"dataset_id": dataset_id,
              "params": {"date": "date", "measure": "sales", "period": "week", "horizon": 2}},
    ).json()
    assert body["kind"] == "forecast" and body["result"]["level"] == "predictive"
    assert len(body["result"]["table"]["rows"]) == 2
    assert any(e["is_selected"] for e in body["evaluations"])


def test_refuses_what_the_data_cannot_support(shop) -> None:
    client, dataset_id = shop
    assert train(client, dataset_id, target="nothing").status_code == 422
    assert train(client, dataset_id, target="sales", algorithm="magic").status_code == 422
    response = client.post(
        "/api/predictions/forecast",
        json={"dataset_id": dataset_id,
              "params": {"date": "date", "measure": "sales", "period": "quarter"}},
    )
    assert response.status_code == 422 and "at least 8" in response.json()["detail"]
    assert client.get("/api/predictions/models").json()["total"] == 0


def test_other_users_see_and_train_nothing(shop) -> None:
    client, dataset_id = shop
    model_id = train(client, dataset_id, target="sales", algorithm="tree").json()["id"]

    other = signed_in("ben@example.com")
    assert train(other, dataset_id, target="sales").status_code == 404
    assert other.get("/api/predictions/targets",
                     params={"dataset_id": dataset_id}).status_code == 404
    assert other.get(f"/api/predictions/models/{model_id}/evaluation").status_code == 404
    assert other.get("/api/predictions/models").json()["total"] == 0


def test_requires_sign_in(client: TestClient, shop) -> None:
    assert client.get("/api/predictions/models").status_code == 401
    assert train(client, shop[1], target="sales").status_code == 401


def test_training_is_rate_limited(shop, monkeypatch) -> None:
    client, dataset_id = shop
    monkeypatch.setattr(training_limiter, "limit", 1)
    assert train(client, dataset_id, target="sales", algorithm="tree").status_code == 201
    assert train(client, dataset_id, target="sales", algorithm="tree").status_code == 429
