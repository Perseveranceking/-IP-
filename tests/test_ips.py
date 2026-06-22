def test_list_ips(client, admin_token, subnet):
    resp = client.get("/api/ips", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 254


def test_get_free_ips(client, admin_token, subnet):
    resp = client.get("/api/ips/free?limit=5", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 5


def test_batch_import_ips(client, admin_token):
    # 创建一个未生成 IP 的新子网
    sub_resp = client.post(
        "/api/subnets",
        json={"name": "导入子网", "cidr": "10.10.0.0/24", "zone": "内网"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert sub_resp.status_code == 200
    resp = client.post(
        "/api/ips/batch-import",
        json={"subnet": "10.10.0.0/24", "start_ip": "10.10.0.1", "end_ip": "10.10.0.10"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["imported"] == 10


def test_assign_and_release_ip(client, admin_token, subnet, department):
    # 获取一个空闲 IP
    free_resp = client.get("/api/ips/free?limit=1", headers={"Authorization": f"Bearer {admin_token}"})
    ip_id = free_resp.json()[0]["id"]

    # 分配
    assign_resp = client.post(
        f"/api/ips/{ip_id}/assign",
        json={
            "device_name": "测试设备",
            "device_type": "电脑",
            "department_id": department["id"],
            "user_name": "测试用户",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["status"] == "assigned"

    # 释放
    release_resp = client.post(
        f"/api/ips/{ip_id}/release",
        json={"reason": "测试释放"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert release_resp.status_code == 200
    assert release_resp.json()["status"] == "free"


def test_reserve_and_block_ip(client, admin_token, subnet):
    free_resp = client.get("/api/ips/free?limit=1", headers={"Authorization": f"Bearer {admin_token}"})
    ip_id = free_resp.json()[0]["id"]

    reserve_resp = client.post(
        f"/api/ips/{ip_id}/reserve",
        json={"reserved_reason": "核心设备预留"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert reserve_resp.status_code == 200
    assert reserve_resp.json()["status"] == "reserved"

    block_resp = client.post(
        f"/api/ips/{ip_id}/block",
        json={"blocked_reason": "IP 冲突"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert block_resp.status_code == 200
    assert block_resp.json()["status"] == "blocked"


def test_ip_change_log(client, admin_token, subnet, department):
    free_resp = client.get("/api/ips/free?limit=1", headers={"Authorization": f"Bearer {admin_token}"})
    ip_id = free_resp.json()[0]["id"]
    client.post(
        f"/api/ips/{ip_id}/assign",
        json={"device_name": "测试设备", "device_type": "电脑", "department_id": department["id"]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    client.post(
        f"/api/ips/{ip_id}/release",
        json={"reason": "测试"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    resp = client.get("/api/ip-changes", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
