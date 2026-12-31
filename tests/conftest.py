import os

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import hash_password
from app.db import Base, get_db
from app.main import app
from app.models import User

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "AdminPassword-123!"


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with factory.begin() as session:
        session.add(
            User(
                email=ADMIN_EMAIL,
                display_name="系统管理员",
                password_hash=hash_password(ADMIN_PASSWORD),
                auth_provider="local",
                role="admin",
                is_active=True,
            )
        )
    yield factory
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(session_factory):
    def override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def login(
    client: TestClient,
    email: str,
    password: str,
    *,
    complete_password_change: bool = True,
) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    token = data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    if complete_password_change and data.get("must_change_password"):
        changed = client.post(
            "/api/auth/change-password",
            headers=headers,
            json={"current_password": password, "new_password": f"{password}-Changed1"},
        )
        assert changed.status_code == 200, changed.text
        headers = {"Authorization": f"Bearer {changed.json()['access_token']}"}
    return headers


@pytest.fixture
def admin_headers(client):
    return login(client, ADMIN_EMAIL, ADMIN_PASSWORD)


def create_user(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    email: str,
    password: str,
    display_name: str,
    role: str,
) -> dict:
    response = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "email": email,
            "password": password,
            "display_name": display_name,
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()
