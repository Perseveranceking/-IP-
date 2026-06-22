def test_create_device(client, admin_token, subnet, department):
    resp = client.post(
        "/api/devices",
        json={
            "name": "张三的电脑",
            "device_type": "电脑",
            "department_id": department["id"],
            "ip_address": "10.0.0.100",
            "user_name": "张三",
            "assign_reason": "入职",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "张三的电脑"
    assert data["ip_address"] == "10.0.0.100"


def test_create_device_without_ip(client, admin_token, department):
    resp = client.post(
        "/api/devices",
        json={"name": "备用设备", "device_type": "打印机", "department_id": department["id"]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["ip_address"] is None


def test_device_ip_conflict(client, admin_token, subnet, department):
    # 先分配一个 IP
    client.post(
        "/api/devices",
        json={"name": "设备A", "device_type": "电脑", "department_id": department["id"], "ip_address": "10.0.0.50"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    # 再尝试分配同一个 IP
    resp = client.post(
        "/api/devices",
        json={"name": "设备B", "device_type": "电脑", "department_id": department["id"], "ip_address": "10.0.0.50"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 400


def test_update_device_ip(client, admin_token, subnet, department):
    create_resp = client.post(
        "/api/devices",
        json={"name": "设备A", "device_type": "电脑", "department_id": department["id"], "ip_address": "10.0.0.50"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    device_id = create_resp.json()["id"]

    update_resp = client.put(
        f"/api/devices/{device_id}",
        json={"ip_address": "10.0.0.51", "reason": "IP 变更"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["ip_address"] == "10.0.0.51"


def test_delete_device_release_ip(client, admin_token, subnet, department):
    create_resp = client.post(
        "/api/devices",
        json={"name": "设备A", "device_type": "电脑", "department_id": department["id"], "ip_address": "10.0.0.50"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    device_id = create_resp.json()["id"]

    delete_resp = client.delete(
        f"/api/devices/{device_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert delete_resp.status_code == 200

    # 验证 IP 已释放
    ip_resp = client.get("/api/ips?search=10.0.0.50", headers={"Authorization": f"Bearer {admin_token}"})
    ip_data = ip_resp.json()["items"][0]
    assert ip_data["status"] == "free"
    assert ip_data["device_id"] is None
