from app.config import settings
from tests.conftest import create_user, login

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
ICO_BYTES = b"\x00\x00\x01\x00" + b"\x00" * 64


def test_branding_defaults_and_admin_update(client, admin_headers):
    public = client.get("/api/branding")
    assert public.status_code == 200
    assert public.json() == {
        "property_name": "",
        "app_title": "酒店工单系统",
        "login_subtitle": "客房报修、工程派工、验收与 SLA 管理",
        "primary_color": "#0f766e",
        "logo_url": None,
        "favicon_url": None,
    }

    updated = client.patch(
        "/api/admin/property",
        headers=admin_headers,
        json={
            "name": "滨海酒店",
            "app_title": "滨海工程派单",
            "login_subtitle": "客房报修一站式入口",
            "primary_color": "#1D4ED8",
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["app_title"] == "滨海工程派单"
    assert body["login_subtitle"] == "客房报修一站式入口"
    assert body["primary_color"] == "#1d4ed8"

    branding = client.get("/api/branding").json()
    assert branding["property_name"] == "滨海酒店"
    assert branding["app_title"] == "滨海工程派单"
    assert branding["login_subtitle"] == "客房报修一站式入口"
    assert branding["primary_color"] == "#1d4ed8"

    meta = client.get("/api/meta", headers=admin_headers).json()
    assert meta["property"]["app_title"] == "滨海工程派单"
    assert meta["property"]["primary_color"] == "#1d4ed8"

    invalid = client.patch(
        "/api/admin/property", headers=admin_headers, json={"primary_color": "blue"}
    )
    assert invalid.status_code == 422

    cleared = client.patch(
        "/api/admin/property",
        headers=admin_headers,
        json={"app_title": "  ", "login_subtitle": None, "primary_color": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["app_title"] is None
    assert cleared.json()["login_subtitle"] is None
    fallback = client.get("/api/branding").json()
    assert fallback["app_title"] == "酒店工单系统"
    assert fallback["login_subtitle"] == "客房报修、工程派工、验收与 SLA 管理"
    assert fallback["primary_color"] == "#0f766e"


def test_branding_logo_upload_replace_and_reset(client, admin_headers, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))

    assert client.get("/api/branding/logo").status_code == 404

    uploaded = client.post(
        "/api/admin/property/logo",
        headers=admin_headers,
        files={"file": ("logo.png", PNG_BYTES, "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    logo_url = uploaded.json()["logo_url"]
    assert logo_url.startswith("/api/branding/logo?v=")

    fetched = client.get("/api/branding/logo")
    assert fetched.status_code == 200
    assert fetched.content == PNG_BYTES
    assert fetched.headers["content-type"].startswith("image/png")
    first_files = list((tmp_path / "branding").iterdir())
    assert len(first_files) == 1

    replaced = client.post(
        "/api/admin/property/logo",
        headers=admin_headers,
        files={"file": ("logo2.ico", ICO_BYTES, "image/x-icon")},
    )
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["logo_url"] != logo_url
    remaining = list((tmp_path / "branding").iterdir())
    assert len(remaining) == 1
    assert not first_files[0].exists()

    favicon = client.post(
        "/api/admin/property/favicon",
        headers=admin_headers,
        files={"file": ("favicon.ico", ICO_BYTES, "image/x-icon")},
    )
    assert favicon.status_code == 200, favicon.text
    assert favicon.json()["favicon_url"].startswith("/api/branding/favicon?v=")
    assert client.get("/api/branding/favicon").content == ICO_BYTES

    removed = client.delete("/api/admin/property/logo", headers=admin_headers)
    assert removed.status_code == 204
    assert client.get("/api/branding").json()["logo_url"] is None
    assert client.get("/api/branding/logo").status_code == 404
    assert client.get("/api/branding/favicon").status_code == 200


def test_branding_upload_validation_and_permissions(client, admin_headers, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    create_user(
        client,
        admin_headers,
        email="requester@example.com",
        password="BrandingPass-123!",
        display_name="报修员",
        role="requester",
    )
    requester_headers = login(client, "requester@example.com", "BrandingPass-123!")

    forbidden_patch = client.patch(
        "/api/admin/property", headers=requester_headers, json={"app_title": "越权"}
    )
    assert forbidden_patch.status_code == 403
    forbidden_upload = client.post(
        "/api/admin/property/logo",
        headers=requester_headers,
        files={"file": ("logo.png", PNG_BYTES, "image/png")},
    )
    assert forbidden_upload.status_code == 403
    forbidden_delete = client.delete("/api/admin/property/logo", headers=requester_headers)
    assert forbidden_delete.status_code == 403

    svg = client.post(
        "/api/admin/property/logo",
        headers=admin_headers,
        files={"file": ("logo.svg", b"<svg></svg>", "image/svg+xml")},
    )
    assert svg.status_code == 422
    fake = client.post(
        "/api/admin/property/logo",
        headers=admin_headers,
        files={"file": ("logo.png", b"<html>not an image</html>", "image/png")},
    )
    assert fake.status_code == 422
    text = client.post(
        "/api/admin/property/favicon",
        headers=admin_headers,
        files={"file": ("favicon.txt", b"hello", "text/plain")},
    )
    assert text.status_code == 422
    empty = client.post(
        "/api/admin/property/logo",
        headers=admin_headers,
        files={"file": ("logo.png", b"", "image/png")},
    )
    assert empty.status_code == 422
    assert not list((tmp_path / "branding").iterdir()) if (tmp_path / "branding").exists() else True

    monkeypatch.setattr(settings, "max_branding_bytes", 8)
    too_big = client.post(
        "/api/admin/property/logo",
        headers=admin_headers,
        files={"file": ("logo.png", PNG_BYTES, "image/png")},
    )
    assert too_big.status_code == 413
