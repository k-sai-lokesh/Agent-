from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text, update
from sqlalchemy.orm import Session

from app.main import app
from app.models import AuditLog, User, UserSession
from app.security.dependencies import SESSION_COOKIE
from app.security.rate_limit import RateLimiter

PASSWORD = "correct-horse-battery"


def register(client: TestClient, email: str = "asha@example.com") -> dict:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": "Asha"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_register_signs_in_and_stores_only_hashes(client: TestClient, database: Engine) -> None:
    body = register(client, "Asha@Example.com")
    assert body["email"] == "asha@example.com"
    assert "password" not in str(body)
    cookie_header = client.post(
        "/api/auth/login", json={"email": body["email"], "password": PASSWORD}
    ).headers["set-cookie"]
    assert "HttpOnly" in cookie_header and "SameSite=lax" in cookie_header

    with Session(database) as db:
        user = db.scalars(select(User)).one()
        assert user.password_hash.startswith("$argon2id$")
        token = client.cookies[SESSION_COOKIE]
        assert token not in [s.token_hash for s in db.scalars(select(UserSession))]
    assert client.get("/api/auth/me").json()["email"] == "asha@example.com"


def test_duplicate_email_is_rejected(client: TestClient) -> None:
    register(client)
    response = client.post(
        "/api/auth/register",
        json={"email": "ASHA@example.com", "password": PASSWORD, "full_name": "Other"},
    )
    assert response.status_code == 409


def test_validation_errors_never_echo_the_password(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register",
        json={"email": "a@example.com", "password": "short-pw", "full_name": "A"},
    )
    assert response.status_code == 422
    assert "short-pw" not in response.text


def test_wrong_password_and_unknown_email_look_the_same(client: TestClient) -> None:
    register(client)
    client.cookies.clear()
    wrong = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "no"})
    unknown = client.post("/api/auth/login", json={"email": "no@example.com", "password": "no"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert client.get("/api/auth/me").status_code == 401


def test_logout_revokes_the_token_on_the_server(client: TestClient, database: Engine) -> None:
    register(client)
    stolen = client.cookies[SESSION_COOKIE]
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set(SESSION_COOKIE, stolen)
    assert client.get("/api/auth/me").status_code == 401
    with Session(database) as db:
        assert list(db.scalars(select(AuditLog.action).order_by(AuditLog.id))) == [
            "register",
            "logout",
        ]


def test_expired_sessions_are_refused(client: TestClient, database: Engine) -> None:
    register(client)
    with Session(database) as db:
        past = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.execute(update(UserSession).values(expires_at=past))
        db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_users_cannot_see_or_revoke_each_others_sessions(client: TestClient) -> None:
    other = TestClient(app)
    register(client, "a@example.com")
    register(other, "b@example.com")
    [a_session] = client.get("/api/auth/sessions").json()
    [b_session] = other.get("/api/auth/sessions").json()
    assert a_session["id"] != b_session["id"]

    assert other.delete(f"/api/auth/sessions/{a_session['id']}").status_code == 404
    assert client.get("/api/auth/me").json()["email"] == "a@example.com"
    assert other.get("/api/auth/me").json()["email"] == "b@example.com"
    assert client.delete(f"/api/auth/sessions/{a_session['id']}").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_protected_routes_need_a_session(client: TestClient) -> None:
    for method, path in [("get", "/api/auth/me"), ("get", "/api/auth/sessions"),
                         ("post", "/api/auth/logout")]:
        assert client.request(method, path).status_code == 401
    client.cookies.set(SESSION_COOKIE, "forged")
    assert client.get("/api/auth/me").status_code == 401


def test_repeated_login_failures_are_rate_limited(client: TestClient) -> None:
    attempt = {"email": "asha@example.com", "password": "guess"}
    codes = [client.post("/api/auth/login", json=attempt).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_successful_logins_do_not_count_as_failures(client: TestClient) -> None:
    register(client)
    good = {"email": "asha@example.com", "password": PASSWORD}
    assert [client.post("/api/auth/login", json=good).status_code for _ in range(8)] == [200] * 8


def test_writes_from_another_site_are_refused(client: TestClient) -> None:
    register(client)
    evil = client.post("/api/auth/logout", headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    ours = client.post("/api/auth/logout", headers={"Origin": "http://localhost:5173"})
    assert ours.status_code == 204


def test_rate_limiter_memory_is_bounded() -> None:
    limiter = RateLimiter(limit=1, window_seconds=60, max_keys=3)
    for number in range(10):
        assert limiter.allow(str(number))
    assert len(limiter._hits) <= 3


def test_migration_created_the_tables(database: Engine) -> None:
    with database.connect() as connection:
        names = set(connection.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ))
    assert {"users", "user_sessions", "audit_logs", "alembic_version"} <= names
