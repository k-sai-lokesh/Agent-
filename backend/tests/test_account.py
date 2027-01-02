"""Changing your own account, and deleting it."""

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.core.config import get_settings
from app.main import app
from tests.test_agents import SALES, ask
from tests.test_datasets import signed_in, upload

OLD = "correct-horse-battery"
NEW = "a-completely-new-password"


def login(password: str) -> tuple[TestClient, int]:
    client = TestClient(app)
    response = client.post(
        "/api/auth/login", json={"email": "asha@example.com", "password": password}
    )
    return client, response.status_code


def test_changing_your_name(database: Engine) -> None:
    client = signed_in("asha@example.com")
    response = client.patch("/api/auth/me", json={"full_name": "  Asha Rao "})
    assert response.json()["full_name"] == "Asha Rao"
    assert client.get("/api/auth/me").json()["full_name"] == "Asha Rao"
    assert client.patch("/api/auth/me", json={"full_name": "   "}).status_code == 422


def test_a_new_password_signs_out_other_devices(database: Engine) -> None:
    here = signed_in("asha@example.com")
    elsewhere, _ = login(OLD)

    wrong = here.post(
        "/api/auth/password", json={"current_password": "not-it-at-all", "new_password": NEW}
    )
    assert wrong.status_code == 403
    assert elsewhere.get("/api/auth/me").status_code == 200

    changed = here.post(
        "/api/auth/password", json={"current_password": OLD, "new_password": NEW}
    )
    assert changed.status_code == 204
    assert here.get("/api/auth/me").status_code == 200
    assert elsewhere.get("/api/auth/me").status_code == 401
    assert login(OLD)[1] == 401
    assert login(NEW)[1] == 200


def test_password_guesses_are_limited(database: Engine) -> None:
    client = signed_in("asha@example.com")
    codes = [
        client.post("/api/auth/delete-account", json={"password": "guess"}).status_code
        for _ in range(6)
    ]
    assert codes == [403] * 5 + [429]
    assert client.get("/api/auth/me").status_code == 200


def test_deleting_an_account_removes_everything_it_owned(database: Engine) -> None:
    client = signed_in("asha@example.com")
    dataset_id = upload(client, SALES).json()["id"]
    ask(client, dataset_id, "Rank region by revenue")
    other = signed_in("ravi@example.com")
    upload(other, SALES)
    files = lambda: [p for p in get_settings().storage_root.rglob("*") if p.is_file()]
    assert len(files()) == 2

    assert client.post("/api/auth/delete-account", json={"password": OLD}).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert login(OLD)[1] == 401
    assert len(files()) == 1
    with database.connect() as connection:
        for table in ("users", "datasets", "analysis_requests"):
            count = connection.scalar(text(f"SELECT count(*) FROM {table}"))
            assert count == (0 if table == "analysis_requests" else 1), table
    assert other.get("/api/datasets").json()["total"] == 1
