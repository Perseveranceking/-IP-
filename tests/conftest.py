import os
import sqlite3
from typing import Generator

import pytest
from fastapi.testclient import TestClient

import config
import database
from database import init_database, seed_default_data


@pytest.fixture(scope="session")
def test_db_path(tmp_path_factory) -> str:
    """创建全局临时测试数据库"""
    path = str(tmp_path_factory.mktemp("db") / "test.db")

    # 覆盖全局数据库路径
    config.settings.DATABASE_PATH = path
    config.DATABASE_PATH = path

    # 覆盖 get_connection 以使用 DELETE journal mode
    def _test_get_connection() -> sqlite3.Connection:
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    database.get_connection = _test_get_connection

    init_database()
    seed_default_data()

    yield path

    # 测试会话结束时尝试清理（忽略 Windows 文件锁）
    for ext in ["", "-journal", "-wal", "-shm"]:
        f = path + ext
        if os.path.exists(f):
            try:
                os.unlink(f)
            except (PermissionError, OSError):
                pass


def _reset_database(path: str):
    """重置数据库（清空业务表数据）"""
    conn = sqlite3.connect(path)
    c = conn.cursor()
    c.execute("PRAGMA foreign_keys=OFF")
    for table in [
        "audit_log", "ip_change_log", "ip_addresses", "devices", "subnets", "departments", "users"
    ]:
        try:
            c.execute(f"DELETE FROM {table}")
        except Exception:
            pass
    c.execute("PRAGMA foreign_keys=ON")
    conn.commit()
    conn.close()
    # 重新创建默认管理员
    seed_default_data()


@pytest.fixture(scope="function")
def test_db(test_db_path) -> Generator[None, None, None]:
    """每个测试前重置数据库"""
    _reset_database(test_db_path)
    yield


@pytest.fixture(scope="function")
def client(test_db) -> Generator[TestClient, None, None]:
    """创建 FastAPI 测试客户端"""
    from main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="function")
def admin_token(client) -> str:
    """获取管理员 token"""
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest.fixture(scope="function")
def department(client, admin_token):
    """创建测试科室"""
    resp = client.post(
        "/api/departments",
        json={"name": "测试科室", "code": "TEST"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    return resp.json()


@pytest.fixture(scope="function")
def subnet(client, admin_token):
    """创建测试子网并生成 IP"""
    resp = client.post(
        "/api/subnets",
        json={"name": "测试子网", "cidr": "10.0.0.0/24", "zone": "内网"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    subnet_id = resp.json()["id"]

    client.post(
        f"/api/subnets/{subnet_id}/generate-ips",
        json={},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    return resp.json()
