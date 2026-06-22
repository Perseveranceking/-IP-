import sqlite3
from typing import Generator

from config import settings


def get_connection() -> sqlite3.Connection:
    """获取数据库连接（行工厂为 sqlite3.Row，支持字典方式访问）"""
    conn = sqlite3.connect(settings.DATABASE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """FastAPI 依赖：生成数据库连接并在请求结束后关闭"""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def init_database() -> None:
    """初始化数据库表结构和默认数据"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.executescript(
        """
        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            code TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS subnets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            cidr TEXT UNIQUE NOT NULL,
            vlan TEXT,
            gateway TEXT,
            dns TEXT,
            zone TEXT,
            department_id INTEGER REFERENCES departments(id),
            notes TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS devices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            device_type TEXT NOT NULL,
            department_id INTEGER REFERENCES departments(id),
            barcode TEXT UNIQUE,
            ip_address TEXT,
            mac_address TEXT,
            user_name TEXT,
            status TEXT DEFAULT 'unknown',
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS ip_addresses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ip_address TEXT NOT NULL UNIQUE,
            subnet TEXT NOT NULL,
            status TEXT DEFAULT 'free',
            mac_address TEXT,
            department_id INTEGER REFERENCES departments(id),
            device_id INTEGER REFERENCES devices(id),
            assigned_at TIMESTAMP,
            reserved_reason TEXT,
            blocked_reason TEXT,
            notes TEXT,
            created_by TEXT,
            updated_by TEXT,
            last_seen_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS ip_change_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id INTEGER,
            device_barcode TEXT,
            device_name TEXT,
            device_type TEXT,
            department_name TEXT,
            old_ip TEXT,
            new_ip TEXT,
            changed_by TEXT,
            reason TEXT,
            changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            display_name TEXT,
            role TEXT DEFAULT 'user',
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            action TEXT,
            resource_type TEXT,
            resource_id TEXT,
            old_value TEXT,
            new_value TEXT,
            ip_address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_devices_barcode ON devices(barcode);
        CREATE INDEX IF NOT EXISTS idx_devices_department ON devices(department_id);
        CREATE INDEX IF NOT EXISTS idx_devices_ip ON devices(ip_address);
        CREATE INDEX IF NOT EXISTS idx_devices_mac ON devices(mac_address);
        CREATE INDEX IF NOT EXISTS idx_ip_addresses_subnet ON ip_addresses(subnet);
        CREATE INDEX IF NOT EXISTS idx_ip_addresses_status ON ip_addresses(status);
        CREATE INDEX IF NOT EXISTS idx_ip_addresses_status_subnet ON ip_addresses(status, subnet);
        CREATE INDEX IF NOT EXISTS idx_ip_addresses_mac ON ip_addresses(mac_address);
        CREATE INDEX IF NOT EXISTS idx_ip_change_log_device ON ip_change_log(device_id);
        CREATE INDEX IF NOT EXISTS idx_ip_change_log_barcode ON ip_change_log(device_barcode);
        CREATE INDEX IF NOT EXISTS idx_ip_change_log_changed_at ON ip_change_log(changed_at);
        CREATE INDEX IF NOT EXISTS idx_audit_log_created_at ON audit_log(created_at);
        """
    )

    conn.commit()
    conn.close()
    print(f"数据库初始化完成: {settings.DATABASE_PATH}")


def seed_default_data() -> None:
    """初始化默认管理员和示例科室（仅当不存在时）"""
    from auth import get_password_hash

    conn = get_connection()
    c = conn.cursor()

    # 默认管理员
    c.execute("SELECT id FROM users WHERE username=?", [settings.DEFAULT_ADMIN_USERNAME])
    if not c.fetchone():
        pwd_hash = get_password_hash(settings.DEFAULT_ADMIN_PASSWORD)
        c.execute(
            "INSERT INTO users (username, password, display_name, role) VALUES (?,?,?,?)",
            [settings.DEFAULT_ADMIN_USERNAME, pwd_hash, "系统管理员", "admin"],
        )
        print(f"已创建默认管理员: {settings.DEFAULT_ADMIN_USERNAME}")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_database()
    seed_default_data()
    print("数据库结构创建完成")
