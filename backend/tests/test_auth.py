from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.rate_limit import limiter
from tests.conftest import register


def test_register_sets_cookie_and_returns_user(client: TestClient) -> None:
    body = register(client, email="Singer@Example.com")
    assert body["user"]["email"] == "singer@example.com"  # normalised
    assert body["user"]["profile"]["display_name"] == "Test Musician"
    assert body["user"]["plan"] == "free"
    assert body["token_type"] == "bearer"
    assert get_settings().session_cookie_name in client.cookies
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "singer@example.com"


def test_password_is_hashed_not_stored(client: TestClient) -> None:
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models import User

    register(client, email="hash@example.com", password="Pa55word-xyz")
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "hash@example.com"))
        assert user is not None
        assert "Pa55word-xyz" not in user.password_hash
        assert user.password_hash.startswith("$argon2id$")


def test_duplicate_email_rejected(client: TestClient) -> None:
    register(client, email="dup@example.com")
    res = client.post(
        "/api/auth/register",
        json={"email": "DUP@example.com", "password": "Another1pass", "display_name": "X"},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "conflict"


def test_weak_password_rejected_with_structured_error(client: TestClient) -> None:
    res = client.post(
        "/api/auth/register",
        json={"email": "weak@example.com", "password": "short", "display_name": "W"},
    )
    assert res.status_code == 422
    err = res.json()["error"]
    assert err["code"] == "validation_error"
    assert any(d["field"] == "password" for d in err["details"])


def test_login_and_wrong_password(client: TestClient) -> None:
    register(client, email="login@example.com", password="Corr3ct-horse")
    client.cookies.clear()
    bad = client.post("/api/auth/login", json={"email": "login@example.com", "password": "nope"})
    assert bad.status_code == 401
    assert bad.json()["error"]["message"] == "Incorrect email or password"
    unknown = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "x"})
    assert unknown.status_code == 401
    good = client.post(
        "/api/auth/login", json={"email": "LOGIN@example.com", "password": "Corr3ct-horse"}
    )
    assert good.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_bearer_token_works(client: TestClient) -> None:
    token = register(client)["access_token"]
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200


def test_logout_revokes_token_server_side(client: TestClient) -> None:
    token = register(client)["access_token"]
    assert client.post("/api/auth/logout").status_code == 204
    # Cookie cleared and the token itself no longer works.
    assert client.get("/api/auth/me").status_code == 401
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_tampered_token_rejected(client: TestClient) -> None:
    token = register(client)["access_token"]
    client.cookies.clear()
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token[:-2]}xx"})
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "unauthorized"


def test_protected_routes_require_auth(client: TestClient) -> None:
    for method, path in [
        ("get", "/api/projects"),
        ("post", "/api/projects"),
        ("get", "/api/dashboard"),
        ("get", "/api/library"),
        ("get", "/api/users/me/preferences"),
    ]:
        res = getattr(client, method)(path)
        assert res.status_code == 401, path


def test_auth_rate_limit(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_auth_per_minute", 3)
    limiter.reset()
    codes = [
        client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"}).status_code
        for _ in range(4)
    ]
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429
    last = client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"})
    assert last.json()["error"]["code"] == "rate_limited"
    assert "retry-after" in last.headers


def test_health(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": "ok"}
    assert res.headers["x-content-type-options"] == "nosniff"


def test_stale_cookie_is_cleared_on_401(client: TestClient) -> None:
    register(client)
    cookie_name = get_settings().session_cookie_name
    client.cookies.clear()
    client.cookies.set(cookie_name, "garbage-token")
    res = client.get("/api/auth/me")
    assert res.status_code == 401
    set_cookie = res.headers.get("set-cookie", "")
    assert cookie_name in set_cookie and "Max-Age=0" in set_cookie
