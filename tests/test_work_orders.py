from tests.conftest import create_user, login

REQUESTER_PASSWORD = "RequesterPassword-123!"
TECHNICIAN_PASSWORD = "TechnicianPassword-123!"


def setup_users(client, admin_headers):
    requester = create_user(
        client,
        admin_headers,
        email="requester@example.com",
        password=REQUESTER_PASSWORD,
        display_name="报修人",
        role="requester",
    )
    technician = create_user(
        client,
        admin_headers,
        email="technician@example.com",
        password=TECHNICIAN_PASSWORD,
        display_name="技术员",
        role="technician",
    )
    requester_headers = login(client, "requester@example.com", REQUESTER_PASSWORD)
    technician_headers = login(client, "technician@example.com", TECHNICIAN_PASSWORD)
    return requester, technician, requester_headers, technician_headers


def create_work_order(client, headers, *, title: str, priority: str = "medium"):
    response = client.post(
        "/api/work-orders",
        headers=headers,
        json={"title": title, "description": "测试描述", "priority": priority},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_requester_visibility_and_restrictions(client, admin_headers):
    requester, technician, requester_headers, technician_headers = setup_users(client, admin_headers)
    own = create_work_order(client, requester_headers, title="本人报修")
    other = create_work_order(client, technician_headers, title="技术员工单")

    listed = client.get("/api/work-orders", headers=requester_headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [own["id"]]

    assert client.get(f"/api/work-orders/{other['id']}", headers=requester_headers).status_code == 404
    assert (
        client.patch(
            f"/api/work-orders/{own['id']}",
            headers=requester_headers,
            json={"status": "in_progress"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/work-orders/{own['id']}",
            headers=requester_headers,
            json={"assignee_id": technician["id"]},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/work-orders/{own['id']}",
            headers=requester_headers,
            json={"title": "更新后的标题"},
        ).status_code
        == 200
    )
    assert (
        client.delete(f"/api/work-orders/{own['id']}", headers=requester_headers).status_code
        == 403
    )


def test_technician_flow_and_invalid_transitions(client, admin_headers):
    requester, technician, requester_headers, technician_headers = setup_users(client, admin_headers)
    work_order = create_work_order(client, requester_headers, title="设备故障", priority="high")

    listed = client.get("/api/work-orders", headers=technician_headers)
    assert listed.status_code == 200
    assert {item["id"] for item in listed.json()["items"]} == {work_order["id"]}

    assign = client.patch(
        f"/api/work-orders/{work_order['id']}",
        headers=technician_headers,
        json={"assignee_id": technician["id"], "status": "in_progress"},
    )
    assert assign.status_code == 200, assign.text
    assert assign.json()["assignee_name"] == "技术员"
    assert assign.json()["status"] == "in_progress"

    invalid_reopen = client.patch(
        f"/api/work-orders/{work_order['id']}",
        headers=technician_headers,
        json={"status": "open"},
    )
    assert invalid_reopen.status_code == 422

    requester_locked = client.patch(
        f"/api/work-orders/{work_order['id']}",
        headers=requester_headers,
        json={"title": "不能再改"},
    )
    assert requester_locked.status_code == 403

    closed = client.patch(
        f"/api/work-orders/{work_order['id']}",
        headers=technician_headers,
        json={"status": "closed"},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    assert (
        client.patch(
            f"/api/work-orders/{work_order['id']}",
            headers=technician_headers,
            json={"status": "pending"},
        ).status_code
        == 422
    )


def test_invalid_assignee_and_admin_delete(client, admin_headers):
    requester, technician, requester_headers, technician_headers = setup_users(client, admin_headers)
    work_order = create_work_order(client, requester_headers, title="待分配工单")

    invalid = client.patch(
        f"/api/work-orders/{work_order['id']}",
        headers=admin_headers,
        json={"assignee_id": requester["id"]},
    )
    assert invalid.status_code == 422

    assert (
        client.delete(f"/api/work-orders/{work_order['id']}", headers=technician_headers).status_code
        == 403
    )
    assert client.delete(f"/api/work-orders/{work_order['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/work-orders/{work_order['id']}", headers=admin_headers).status_code == 404


def test_null_required_fields_are_rejected(client, admin_headers):
    _, _, requester_headers, _ = setup_users(client, admin_headers)
    work_order = create_work_order(client, requester_headers, title="字段校验")
    response = client.patch(
        f"/api/work-orders/{work_order['id']}",
        headers=admin_headers,
        json={"title": None},
    )
    assert response.status_code == 422
    response = client.patch(
        f"/api/work-orders/{work_order['id']}",
        headers=admin_headers,
        json={"status": None},
    )
    assert response.status_code == 422
