def test_create_subnet(client, admin_token):
    resp = client.post(
        "/api/subnets",
        json={"name": "办公网", "cidr": "192.168.1.0/24", "zone": "内网"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "办公网"
    assert data["cidr"] == "192.168.1.0/24"


def test_create_subnet_duplicate_cidr(client, admin_token):
    client.post(
        "/api/subnets",
        json={"name": "办公网", "cidr": "192.168.1.0/24", "zone": "内网"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    resp = client.post(
        "/api/subnets",
        json={"name": "办公网2", "cidr": "192.168.1.0/24", "zone": "内网"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 400


def test_generate_ips(client, admin_token, subnet):
    subnet_id = subnet["id"]
    resp = client.get(
        f"/api/subnets/{subnet_id}/utilization",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_ips"] == 254
    assert data["free_ips"] == 254


def test_list_subnets(client, admin_token, subnet):
    resp = client.get("/api/subnets", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1


def test_delete_subnet_with_ips(client, admin_token, subnet):
    subnet_id = subnet["id"]
    resp = client.delete(
        f"/api/subnets/{subnet_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 400
