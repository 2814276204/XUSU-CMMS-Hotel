from sqlalchemy import func, select

from app.config import settings
from app.ldap_auth import LDAPUnavailable
from app.models import User
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, create_user, login


def test_local_login_and_current_user(client, admin_headers):
    assert admin_headers["Authorization"].startswith("Bearer ")
    response = client.get("/api/auth/me", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["email"] == ADMIN_EMAIL
    assert response.json()["role"] == "admin"


def test_login_rejects_wrong_password(client):
    response = client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_admin_can_create_users_and_update_roles(client, admin_headers):
    user = create_user(
        client,
        admin_headers,
        email="Tech@Example.com",
        password="TechnicianPassword-123!",
        display_name="技术员",
        role="technician",
    )
    assert user["email"] == "tech@example.com"
    assert user["role"] == "technician"

    duplicate = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "email": "tech@example.com",
            "password": "AnotherPassword-123!",
            "display_name": "重复用户",
            "role": "requester",
        },
    )
    assert duplicate.status_code == 409

    tech_headers = login(client, "tech@example.com", "TechnicianPassword-123!")
    assert client.get("/api/users", headers=tech_headers).status_code == 403
    assert (
        client.patch(
            f"/api/users/{user['id']}/role",
            headers=tech_headers,
            json={"role": "admin"},
        ).status_code
        == 403
    )

    role_update = client.patch(
        f"/api/users/{user['id']}/role",
        headers=admin_headers,
        json={"role": "requester"},
    )
    assert role_update.status_code == 200
    assert role_update.json()["role"] == "requester"

    admin = client.get("/api/auth/me", headers=admin_headers).json()
    self_demotion = client.patch(
        f"/api/users/{admin['id']}/role",
        headers=admin_headers,
        json={"role": "requester"},
    )
    assert self_demotion.status_code == 409


def test_ldap_login_provisions_requester_once(client, session_factory, monkeypatch):
    monkeypatch.setattr(settings, "ldap_enabled", True)
    calls = []

    def fake_authenticate_ldap(email: str, password: str):
        calls.append((email, password))
        if email == "ldap@example.com" and password == "ldap-password":
            return {"email": email, "display_name": "LDAP 用户"}
        return None

    monkeypatch.setattr("app.auth.authenticate_ldap", fake_authenticate_ldap)

    first = client.post(
        "/api/auth/login",
        json={"email": "LDAP@example.com", "password": "ldap-password"},
    )
    assert first.status_code == 200, first.text
    assert first.json()["user"]["role"] == "requester"
    assert first.json()["user"]["display_name"] == "LDAP 用户"

    second = client.post(
        "/api/auth/login",
        json={"email": "ldap@example.com", "password": "ldap-password"},
    )
    assert second.status_code == 200
    assert second.json()["user"]["id"] == first.json()["user"]["id"]

    with session_factory() as session:
        count = session.scalar(select(func.count()).select_from(User).where(User.email == "ldap@example.com"))
    assert count == 1
    assert calls == [
        ("ldap@example.com", "ldap-password"),
        ("ldap@example.com", "ldap-password"),
    ]


def test_ldap_invalid_password_does_not_create_user(client, session_factory, monkeypatch):
    monkeypatch.setattr(settings, "ldap_enabled", True)
    monkeypatch.setattr("app.auth.authenticate_ldap", lambda email, password: None)

    response = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401
    with session_factory() as session:
        count = session.scalar(select(func.count()).select_from(User).where(User.email == "nobody@example.com"))
    assert count == 0


def test_ldap_failure_returns_service_unavailable_and_local_admin_still_logs_in(
    client,
    monkeypatch,
):
    monkeypatch.setattr(settings, "ldap_enabled", True)

    def failing_ldap(email: str, password: str):
        raise LDAPUnavailable("LDAP down")

    monkeypatch.setattr("app.auth.authenticate_ldap", failing_ldap)
    response = client.post(
        "/api/auth/login",
        json={"email": "someone@example.com", "password": "password"},
    )
    assert response.status_code == 503

    local_admin = client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert local_admin.status_code == 200


def test_ldap_does_not_override_existing_local_account(client, monkeypatch):
    monkeypatch.setattr(settings, "ldap_enabled", True)

    def fake_authenticate_ldap(email: str, password: str):
        return {"email": email, "display_name": "LDAP 冒充"}

    monkeypatch.setattr("app.auth.authenticate_ldap", fake_authenticate_ldap)
    response = client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": "wrong-password"},
    )
    assert response.status_code == 401
    admin = client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert admin.status_code == 200
