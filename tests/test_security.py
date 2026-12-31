from app.config import settings
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, create_user, login

NEW_USER_PASSWORD = "InitialPassword-123!"
CHANGED_PASSWORD = "ChangedPassword-456!"


def test_new_user_must_change_password_before_using_api(client, admin_headers):
    user = create_user(
        client,
        admin_headers,
        email="first-login@example.com",
        password=NEW_USER_PASSWORD,
        display_name="首次登录用户",
        role="requester",
    )
    assert user["must_change_password"] is True

    login_response = client.post(
        "/api/auth/login",
        json={"email": "first-login@example.com", "password": NEW_USER_PASSWORD},
    )
    assert login_response.status_code == 200
    data = login_response.json()
    assert data["must_change_password"] is True
    headers = {"Authorization": f"Bearer {data['access_token']}"}

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["must_change_password"] is True
    assert client.get("/api/meta", headers=headers).status_code == 403

    wrong_current = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "WrongPassword-123!", "new_password": CHANGED_PASSWORD},
    )
    assert wrong_current.status_code == 400
    same_password = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": NEW_USER_PASSWORD, "new_password": NEW_USER_PASSWORD},
    )
    assert same_password.status_code == 422
    weak_password = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": NEW_USER_PASSWORD, "new_password": "onlyletterspassword"},
    )
    assert weak_password.status_code == 422

    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": NEW_USER_PASSWORD, "new_password": CHANGED_PASSWORD},
    )
    assert changed.status_code == 200, changed.text
    changed_data = changed.json()
    assert changed_data["must_change_password"] is False
    new_headers = {"Authorization": f"Bearer {changed_data['access_token']}"}
    assert client.get("/api/meta", headers=new_headers).status_code == 200
    assert client.get("/api/meta", headers=headers).status_code == 401

    relogin = client.post(
        "/api/auth/login",
        json={"email": "first-login@example.com", "password": CHANGED_PASSWORD},
    )
    assert relogin.status_code == 200
    assert relogin.json()["must_change_password"] is False


def test_password_reset_invalidates_sessions_and_requires_change(client, admin_headers):
    user = create_user(
        client,
        admin_headers,
        email="reset@example.com",
        password=NEW_USER_PASSWORD,
        display_name="重置用户",
        role="requester",
    )
    old_headers = login(client, "reset@example.com", NEW_USER_PASSWORD)
    assert client.get("/api/auth/me", headers=old_headers).status_code == 200

    reset = client.post(
        f"/api/users/{user['id']}/reset-password",
        headers=admin_headers,
        json={"password": "ResetPassword-789!"},
    )
    assert reset.status_code == 204, reset.text
    assert client.get("/api/auth/me", headers=old_headers).status_code == 401

    login_response = client.post(
        "/api/auth/login",
        json={"email": "reset@example.com", "password": "ResetPassword-789!"},
    )
    assert login_response.status_code == 200
    assert login_response.json()["must_change_password"] is True


def test_password_policy_rejects_weak_or_email_password(client, admin_headers):
    weak = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "email": "weak@example.com",
            "password": "abcdefghijkl",
            "display_name": "弱密码",
            "role": "requester",
        },
    )
    assert weak.status_code == 422
    same_as_email = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "email": "same@example.com",
            "password": "same@example.com",
            "display_name": "邮箱密码",
            "role": "requester",
        },
    )
    assert same_as_email.status_code == 422


def _create_work_order_for_uploads(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    requester = create_user(
        client,
        admin_headers=login(client, ADMIN_EMAIL, ADMIN_PASSWORD),
        email="uploader@example.com",
        password=NEW_USER_PASSWORD,
        display_name="上传用户",
        role="requester",
    )
    assert requester["must_change_password"] is True
    headers = login(client, "uploader@example.com", NEW_USER_PASSWORD)
    response = client.post(
        "/api/work-orders",
        headers=headers,
        json={"title": "附件校验", "description": "测试附件魔数", "priority": "medium"},
    )
    assert response.status_code == 201, response.text
    return headers, response.json()["id"]


def test_attachment_upload_rejects_disguised_files(client, tmp_path, monkeypatch):
    headers, order_id = _create_work_order_for_uploads(client, tmp_path, monkeypatch)
    url = f"/api/work-orders/{order_id}/attachments"

    disguised_png = client.post(
        url,
        headers=headers,
        files={"file": ("fake.png", b"this is not a png", "image/png")},
    )
    assert disguised_png.status_code == 422
    disguised_pdf = client.post(
        url,
        headers=headers,
        files={"file": ("fake.pdf", b"plain text pretending to be pdf", "application/pdf")},
    )
    assert disguised_pdf.status_code == 422

    valid_png = client.post(
        url,
        headers=headers,
        files={"file": ("ok.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 16, "image/png")},
    )
    assert valid_png.status_code == 201, valid_png.text
    assert valid_png.json()["content_type"] == "image/png"
    valid_pdf = client.post(
        url,
        headers=headers,
        files={"file": ("ok.pdf", b"%PDF-1.7\n1 0 obj\n", "application/pdf")},
    )
    assert valid_pdf.status_code == 201, valid_pdf.text
    valid_txt = client.post(
        url,
        headers=headers,
        files={"file": ("note.txt", "中文说明".encode("utf-8"), "text/plain")},
    )
    assert valid_txt.status_code == 201, valid_txt.text
