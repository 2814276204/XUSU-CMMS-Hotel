from datetime import datetime, timedelta, timezone

from app.config import settings
from app.models import WorkOrder
from app.services import auto_close_completed_orders
from tests.conftest import create_user, login

PASSWORD = "HotelPassword-123!"


def setup_hotel(client, admin_headers):
    property_response = client.patch(
        "/api/admin/property",
        headers=admin_headers,
        json={"name": "测试酒店", "timezone": "Asia/Shanghai"},
    )
    assert property_response.status_code == 200, property_response.text
    department = client.post(
        "/api/admin/departments",
        headers=admin_headers,
        json={"name": "客房部", "code": "housekeeping", "kind": "housekeeping"},
    )
    assert department.status_code == 201, department.text
    department = department.json()
    category = client.post(
        "/api/admin/categories",
        headers=admin_headers,
        json={
            "name": "门锁钥匙",
            "default_priority": "urgent",
            "default_team_id": department["id"],
        },
    )
    assert category.status_code == 201, category.text
    policy = client.post(
        "/api/admin/sla-policies",
        headers=admin_headers,
        json={
            "name": "紧急 SLA",
            "priority": "urgent",
            "response_minutes": 5,
            "resolution_minutes": 30,
        },
    )
    assert policy.status_code == 201, policy.text
    room = client.post(
        "/api/admin/rooms",
        headers=admin_headers,
        json={
            "building": "主楼",
            "floor": "3",
            "room_no": "301",
            "area_type": "room",
            "room_status": "oos",
        },
    )
    assert room.status_code == 201, room.text
    return {
        "property": property_response.json(),
        "department": department,
        "category": category.json(),
        "policy": policy.json(),
        "room": room.json(),
    }


def create_requester(client, admin_headers, department_id, *, email="guest@example.com"):
    user = create_user(
        client,
        admin_headers,
        email=email,
        password=PASSWORD,
        display_name="报修员",
        role="requester",
    )
    updated = client.patch(
        f"/api/users/{user['id']}",
        headers=admin_headers,
        json={
            "department_id": department_id,
            "phone": "13800000000",
            "job_title": "前台",
            "is_on_duty": True,
        },
    )
    assert updated.status_code == 200, updated.text
    return user, login(client, email, PASSWORD)


def create_technician(client, admin_headers, *, email="engineer@example.com"):
    user = create_user(
        client,
        admin_headers,
        email=email,
        password=PASSWORD,
        display_name="工程技师",
        role="technician",
    )
    return user, login(client, email, PASSWORD)


def test_config_meta_qr_and_permissions(client, admin_headers):
    data = setup_hotel(client, admin_headers)
    requester, requester_headers = create_requester(
        client, admin_headers, data["department"]["id"]
    )

    meta = client.get("/api/meta", headers=requester_headers)
    assert meta.status_code == 200, meta.text
    meta_data = meta.json()
    assert meta_data["property"]["name"] == "测试酒店"
    assert any(item["id"] == data["category"]["id"] for item in meta_data["categories"])
    assert any(item["id"] == data["room"]["id"] for item in meta_data["rooms"])
    assert meta_data["categories"][0]["default_team_name"] == "客房部"

    qr = client.get(f"/api/rooms/qr/{data['room']['qr_token']}")
    assert qr.status_code == 200
    assert qr.json()["room_no"] == "301"
    assert qr.json()["room_status"] == "oos"

    assert client.get("/api/admin/departments", headers=requester_headers).status_code == 403
    assert (
        client.post(
            "/api/admin/rooms",
            headers=requester_headers,
            json={"building": "主楼", "floor": "2", "room_no": "201"},
        ).status_code
        == 403
    )

    duplicate = client.post(
        "/api/admin/rooms",
        headers=admin_headers,
        json={"building": "主楼", "floor": "3", "room_no": "301"},
    )
    assert duplicate.status_code == 409

    me = client.get("/api/auth/me", headers=requester_headers).json()
    assert me["department_name"] == "客房部"
    assert me["phone"] == "13800000000"
    assert me["is_on_duty"] is True

    room_off = client.delete(f"/api/admin/rooms/{data['room']['id']}", headers=admin_headers)
    assert room_off.status_code == 204
    assert client.get(f"/api/rooms/qr/{data['room']['qr_token']}").status_code == 404


def test_qr_work_order_sla_filters_and_soft_delete(client, admin_headers):
    data = setup_hotel(client, admin_headers)
    _, requester_headers = create_requester(
        client, admin_headers, data["department"]["id"]
    )

    created = client.post(
        "/api/work-orders",
        headers=requester_headers,
        json={
            "title": "房门无法打开",
            "description": "客人反映门锁无反应",
            "category_id": data["category"]["id"],
            "room_qr_token": data["room"]["qr_token"],
        },
    )
    assert created.status_code == 201, created.text
    order = created.json()
    assert order["priority"] == "urgent"
    assert order["source"] == "qr_code"
    assert order["building"] == "主楼"
    assert order["floor"] == "3"
    assert order["room_no"] == "301"
    assert order["area_type"] == "room"
    assert order["room_status"] == "oos"
    assert order["category_name"] == "门锁钥匙"
    assert order["reporter_department_id"] == data["department"]["id"]
    assert order["sla_policy_id"] == data["policy"]["id"]

    created_at = datetime.fromisoformat(order["created_at"])
    response_due = datetime.fromisoformat(order["response_due_at"])
    resolution_due = datetime.fromisoformat(order["resolution_due_at"])
    assert response_due - created_at == timedelta(minutes=5)
    assert resolution_due - created_at == timedelta(minutes=30)

    manual = client.post(
        "/api/work-orders",
        headers=requester_headers,
        json={
            "title": "走廊灯闪烁",
            "priority": "low",
            "building": "主楼",
            "floor": "2",
            "room_no": "走廊",
            "area_type": "public",
            "location_note": "二层电梯口",
        },
    )
    assert manual.status_code == 201, manual.text

    filtered = client.get(
        "/api/work-orders",
        headers=requester_headers,
        params={"room_no": "301", "source": "qr_code", "q": "门锁"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == order["id"]

    paged = client.get(
        "/api/work-orders", headers=requester_headers, params={"page_size": 1}
    )
    assert paged.status_code == 200
    assert paged.json()["total"] == 2
    assert paged.json()["pages"] == 2
    assert len(paged.json()["items"]) == 1

    detail = client.get(f"/api/work-orders/{order['id']}", headers=requester_headers)
    assert detail.status_code == 200
    detail_data = detail.json()
    assert detail_data["events"][0]["event_type"] == "created"
    assert detail_data["comments"] == []
    assert detail_data["attachments"] == []

    assert client.get("/api/work-orders/deleted", headers=requester_headers).status_code == 403
    assert client.delete(f"/api/work-orders/{order['id']}", headers=requester_headers).status_code == 403
    deleted = client.delete(f"/api/work-orders/{order['id']}", headers=admin_headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/work-orders/{order['id']}", headers=admin_headers).status_code == 404
    deleted_list = client.get("/api/work-orders/deleted", headers=admin_headers)
    assert deleted_list.status_code == 200
    assert deleted_list.json()["total"] == 1
    restored = client.post(
        f"/api/work-orders/{order['id']}/restore", headers=admin_headers
    )
    assert restored.status_code == 200
    assert restored.json()["deleted_at"] is None


def test_transition_workflow_and_acceptance(client, admin_headers):
    data = setup_hotel(client, admin_headers)
    _, requester_headers = create_requester(
        client, admin_headers, data["department"]["id"]
    )
    technician, technician_headers = create_technician(client, admin_headers)

    order = client.post(
        "/api/work-orders",
        headers=requester_headers,
        json={"title": "空调不制冷", "priority": "high"},
    ).json()
    order_id = order["id"]

    started = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=technician_headers,
        json={"action": "start"},
    )
    assert started.status_code == 200, started.text
    started_data = started.json()
    assert started_data["status"] == "in_progress"
    assert started_data["assignee_id"] == technician["id"]
    assert started_data["first_responded_at"] is not None

    pending = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=technician_headers,
        json={"action": "pending", "note": "等待配件"},
    )
    assert pending.status_code == 200
    assert pending.json()["status"] == "pending"

    completed = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=technician_headers,
        json={"action": "complete", "note": "已更换电容"},
    )
    assert completed.status_code == 200
    completed_data = completed.json()
    assert completed_data["status"] == "completed"
    assert completed_data["completed_at"] is not None

    requester_return = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=requester_headers,
        json={"action": "return"},
    )
    assert requester_return.status_code == 422

    returned = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=requester_headers,
        json={"action": "return", "note": "仍然不制冷"},
    )
    assert returned.status_code == 200, returned.text
    returned_data = returned.json()
    assert returned_data["status"] == "in_progress"
    assert returned_data["reopen_count"] == 1
    assert returned_data["completed_at"] is None

    assert (
        client.post(
            f"/api/work-orders/{order_id}/transitions",
            headers=technician_headers,
            json={"action": "complete"},
        ).status_code
        == 200
    )
    accepted = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=requester_headers,
        json={"action": "accept", "rating": 5, "acceptance_note": "恢复良好"},
    )
    assert accepted.status_code == 200, accepted.text
    accepted_data = accepted.json()
    assert accepted_data["status"] == "closed"
    assert accepted_data["acceptance_rating"] == 5
    assert accepted_data["accepted_at"] is not None

    reopened = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=requester_headers,
        json={"action": "reopen", "note": "再次故障"},
    )
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["status"] == "in_progress"
    assert reopened.json()["reopen_count"] == 2
    assert reopened.json()["acceptance_rating"] is None

    requester_cancel = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=requester_headers,
        json={"action": "cancel", "reason": "不需要了"},
    )
    assert requester_cancel.status_code == 403

    canceled = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=technician_headers,
        json={"action": "cancel", "reason": "客人已离店"},
    )
    assert canceled.status_code == 200
    assert canceled.json()["status"] == "canceled"
    assert canceled.json()["cancel_reason"] == "客人已离店"

    invalid_complete = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=technician_headers,
        json={"action": "complete"},
    )
    assert invalid_complete.status_code == 422

    requester_reopen = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=requester_headers,
        json={"action": "reopen"},
    )
    assert requester_reopen.status_code == 403

    reopened_canceled = client.post(
        f"/api/work-orders/{order_id}/transitions",
        headers=technician_headers,
        json={"action": "reopen"},
    )
    assert reopened_canceled.status_code == 200
    assert reopened_canceled.json()["status"] == "in_progress"

    events = client.get(f"/api/work-orders/{order_id}/events", headers=admin_headers).json()
    event_types = [event["event_type"] for event in events]
    assert "assigned" in event_types
    assert "returned" in event_types
    assert "reopened" in event_types


def test_comments_internal_visibility_and_attachment_flow(
    client, admin_headers, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    data = setup_hotel(client, admin_headers)
    _, requester_headers = create_requester(
        client, admin_headers, data["department"]["id"]
    )
    _, technician_headers = create_technician(client, admin_headers)

    order = client.post(
        "/api/work-orders",
        headers=requester_headers,
        json={"title": "浴室漏水", "building": "主楼", "floor": "4", "room_no": "402"},
    ).json()
    order_id = order["id"]

    public_comment = client.post(
        f"/api/work-orders/{order_id}/comments",
        headers=requester_headers,
        json={"content": "水从天花板滴下来"},
    )
    assert public_comment.status_code == 201, public_comment.text
    assert public_comment.json()["author_name"] == "报修员"

    forbidden_internal = client.post(
        f"/api/work-orders/{order_id}/comments",
        headers=requester_headers,
        json={"content": "悄悄话", "is_internal": True},
    )
    assert forbidden_internal.status_code == 403

    internal_comment = client.post(
        f"/api/work-orders/{order_id}/comments",
        headers=technician_headers,
        json={"content": "内部：需要关闭总阀", "is_internal": True},
    )
    assert internal_comment.status_code == 201, internal_comment.text

    requester_comments = client.get(
        f"/api/work-orders/{order_id}/comments", headers=requester_headers
    ).json()
    assert len(requester_comments) == 1
    assert requester_comments[0]["content"] == "水从天花板滴下来"

    technician_comments = client.get(
        f"/api/work-orders/{order_id}/comments", headers=technician_headers
    ).json()
    assert len(technician_comments) == 2

    detail = client.get(f"/api/work-orders/{order_id}", headers=requester_headers).json()
    assert len(detail["comments"]) == 1
    assert detail["first_responded_at"] is not None

    tech_public = client.post(
        f"/api/work-orders/{order_id}/comments",
        headers=technician_headers,
        json={"content": "已到场处理"},
    ).json()
    assert (
        client.delete(
            f"/api/work-orders/{order_id}/comments/{tech_public['id']}",
            headers=requester_headers,
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/work-orders/{order_id}/comments/{public_comment.json()['id']}",
            headers=requester_headers,
        ).status_code
        == 204
    )

    upload = client.post(
        f"/api/work-orders/{order_id}/attachments",
        headers=requester_headers,
        files={"file": ("现场照片.txt", b"hello attachment", "text/plain")},
        data={"kind": "onsite"},
    )
    assert upload.status_code == 201, upload.text
    attachment = upload.json()
    assert attachment["filename"] == "现场照片.txt"
    assert attachment["size_bytes"] == len(b"hello attachment")
    assert attachment["uploaded_by_name"] == "报修员"

    downloaded = client.get(
        f"/api/work-orders/{order_id}/attachments/{attachment['id']}/download",
        headers=requester_headers,
    )
    assert downloaded.status_code == 200
    assert downloaded.content == b"hello attachment"
    assert "attachment" in downloaded.headers["content-disposition"]

    bad_type = client.post(
        f"/api/work-orders/{order_id}/attachments",
        headers=requester_headers,
        files={"file": ("virus.exe", b"not allowed", "application/x-msdownload")},
    )
    assert bad_type.status_code == 422

    monkeypatch.setattr(settings, "max_upload_bytes", 5)
    too_large = client.post(
        f"/api/work-orders/{order_id}/attachments",
        headers=requester_headers,
        files={"file": ("big.txt", b"way too large", "text/plain")},
    )
    assert too_large.status_code == 413

    assert (
        client.delete(
            f"/api/work-orders/{order_id}/attachments/{attachment['id']}",
            headers=technician_headers,
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/work-orders/{order_id}/attachments/{attachment['id']}",
            headers=requester_headers,
        ).status_code
        == 204
    )
    assert not list(tmp_path.iterdir())


def test_reports_csv_and_department_manager_scope(client, admin_headers):
    data = setup_hotel(client, admin_headers)
    _, requester_headers = create_requester(
        client, admin_headers, data["department"]["id"]
    )
    _, technician_headers = create_technician(client, admin_headers)
    manager = create_user(
        client,
        admin_headers,
        email="manager@example.com",
        password=PASSWORD,
        display_name="客房经理",
        role="department_manager",
    )
    manager_update = client.patch(
        f"/api/users/{manager['id']}",
        headers=admin_headers,
        json={"department_id": data["department"]["id"]},
    )
    assert manager_update.status_code == 200
    manager_headers = login(client, "manager@example.com", PASSWORD)

    order = client.post(
        "/api/work-orders",
        headers=requester_headers,
        json={
            "title": "地毯污渍",
            "building": "主楼",
            "room_no": "301",
            "category_id": data["category"]["id"],
            "room_qr_token": data["room"]["qr_token"],
        },
    ).json()
    assert (
        client.post(
            f"/api/work-orders/{order['id']}/transitions",
            headers=technician_headers,
            json={"action": "complete"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/work-orders/{order['id']}/transitions",
            headers=requester_headers,
            json={"action": "accept", "rating": 4},
        ).status_code
        == 200
    )
    client.post(
        "/api/work-orders",
        headers=requester_headers,
        json={"title": "待处理事项", "priority": "low", "building": "主楼"},
    )

    assert client.get("/api/reports/summary", headers=requester_headers).status_code == 403

    summary = client.get("/api/reports/summary", headers=manager_headers)
    assert summary.status_code == 200, summary.text
    summary_data = summary.json()
    assert summary_data["total"] == 2
    assert summary_data["closed"] == 1
    assert summary_data["open"] == 1
    assert summary_data["avg_acceptance_rating"] == 4
    assert summary_data["acceptance_rate"] == 1
    assert summary_data["avg_resolution_minutes"] is not None
    assert any(bucket["label"] == "门锁钥匙" for bucket in summary_data["by_category"])
    assert any(bucket["label"] == "客房部" for bucket in summary_data["by_department"])
    assert any(bucket["label"] == "主楼" for bucket in summary_data["by_building"])

    csv_response = client.get("/api/reports/export.csv", headers=manager_headers)
    assert csv_response.status_code == 200
    assert csv_response.content.startswith(b"\xef\xbb\xbf")
    text = csv_response.content.decode("utf-8-sig")
    assert "工单号" in text
    assert "地毯污渍" in text


def test_user_management_password_reset_and_login_rate_limit(
    client, admin_headers, monkeypatch
):
    user = create_user(
        client,
        admin_headers,
        email="staff@example.com",
        password=PASSWORD,
        display_name="前台员工",
        role="requester",
    )
    updated = client.patch(
        f"/api/users/{user['id']}",
        headers=admin_headers,
        json={"display_name": "前台主管", "job_title": "主管", "phone": "13900000000"},
    )
    assert updated.status_code == 200
    assert updated.json()["job_title"] == "主管"

    reset = client.post(
        f"/api/users/{user['id']}/reset-password",
        headers=admin_headers,
        json={"password": "NewPassword-12345!"},
    )
    assert reset.status_code == 204
    assert (
        client.post(
            "/api/auth/login", json={"email": "staff@example.com", "password": PASSWORD}
        ).status_code
        == 401
    )
    headers = login(client, "staff@example.com", "NewPassword-12345!")
    assert client.get("/api/auth/me", headers=headers).json()["display_name"] == "前台主管"

    disabled = client.patch(
        f"/api/users/{user['id']}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False
    assert client.get("/api/auth/me", headers=headers).status_code == 401

    me = client.get("/api/auth/me", headers=admin_headers).json()
    assert (
        client.patch(
            f"/api/users/{me['id']}", headers=admin_headers, json={"is_active": False}
        ).status_code
        == 409
    )

    monkeypatch.setattr(settings, "login_rate_limit", 2)
    monkeypatch.setattr(settings, "login_rate_window_seconds", 300)
    for _ in range(2):
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "ratelimit@example.com", "password": "WrongPassword-123!"},
            ).status_code
            == 401
        )
    limited = client.post(
        "/api/auth/login",
        json={"email": "ratelimit@example.com", "password": "WrongPassword-123!"},
    )
    assert limited.status_code == 429


def test_auto_close_and_health(client, admin_headers, session_factory):
    data = setup_hotel(client, admin_headers)
    _, requester_headers = create_requester(
        client, admin_headers, data["department"]["id"]
    )
    order = client.post(
        "/api/work-orders", headers=requester_headers, json={"title": "已完成待关闭"}
    ).json()
    with session_factory.begin() as session:
        stored = session.get(WorkOrder, order["id"])
        stored.status = "completed"
        stored.completed_at = datetime.now(timezone.utc) - timedelta(hours=48)

    with session_factory() as session:
        assert auto_close_completed_orders(session) == 1

    refreshed = client.get(
        f"/api/work-orders/{order['id']}", headers=requester_headers
    ).json()
    assert refreshed["status"] == "closed"
    assert refreshed["closed_at"] is not None

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
