from datetime import datetime
from typing import Optional, List

from services.subnet_service import ip_in_subnet


def get_ip_by_id(ip_id: int, cursor) -> Optional[dict]:
    cursor.execute(
        """
        SELECT i.*, d.name as device_name, dp.name as department_name
        FROM ip_addresses i
        LEFT JOIN devices d ON i.device_id = d.id
        LEFT JOIN departments dp ON i.department_id = dp.id
        WHERE i.id=?
        """,
        [ip_id],
    )
    row = cursor.fetchone()
    return dict(row) if row else None


def get_ip_by_address(ip_address: str, cursor) -> Optional[dict]:
    cursor.execute(
        """
        SELECT i.*, d.name as device_name, dp.name as department_name
        FROM ip_addresses i
        LEFT JOIN devices d ON i.device_id = d.id
        LEFT JOIN departments dp ON i.department_id = dp.id
        WHERE i.ip_address=?
        """,
        [ip_address],
    )
    row = cursor.fetchone()
    return dict(row) if row else None


def assign_ip(
    ip_id: int,
    cursor,
    assigned_by: str,
    device_id: Optional[int] = None,
    device_name: Optional[str] = None,
    device_type: Optional[str] = None,
    department_id: Optional[int] = None,
    user_name: Optional[str] = None,
    mac_address: Optional[str] = None,
    reason: Optional[str] = None,
) -> dict:
    """分配 IP 地址"""
    ip = get_ip_by_id(ip_id, cursor)
    if not ip:
        raise ValueError("IP 地址不存在")
    if ip["status"] == "assigned":
        raise ValueError("该 IP 已被分配")
    if ip["status"] == "blocked":
        raise ValueError("该 IP 已被禁用，无法分配")

    now = datetime.now().isoformat()

    # 如果没有提供 device_id 但有 device_name，创建一个简化的设备记录
    if device_id is None and device_name:
        dept_id = department_id
        cursor.execute(
            """
            INSERT INTO devices (name, device_type, department_id, ip_address, mac_address, user_name, status, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?)
            """,
            [device_name, device_type or "其他", dept_id, ip["ip_address"], mac_address, user_name, "unknown", now, now],
        )
        device_id = cursor.lastrowid

    cursor.execute(
        """
        UPDATE ip_addresses
        SET status='assigned', device_id=?, department_id=?, mac_address=?, assigned_at=?, reserved_reason=NULL, blocked_reason=NULL, updated_by=?, updated_at=?
        WHERE id=?
        """,
        [device_id, department_id, mac_address, now, assigned_by, now, ip_id],
    )

    # 如果关联了设备，同步更新设备的 IP 和科室
    if device_id:
        cursor.execute(
            "UPDATE devices SET ip_address=?, department_id=?, mac_address=?, updated_at=? WHERE id=?",
            [ip["ip_address"], department_id, mac_address, now, device_id],
        )

    # 记录变更日志
    _log_ip_change(
        cursor=cursor,
        device_id=device_id,
        device_barcode=None,
        device_name=device_name,
        device_type=device_type,
        department_id=department_id,
        old_ip=None,
        new_ip=ip["ip_address"],
        changed_by=assigned_by,
        reason=reason or "IP 分配",
    )

    return get_ip_by_id(ip_id, cursor)


def release_ip(ip_id: int, cursor, released_by: str, reason: Optional[str] = None) -> dict:
    """释放 IP 地址"""
    ip = get_ip_by_id(ip_id, cursor)
    if not ip:
        raise ValueError("IP 地址不存在")
    if ip["status"] != "assigned":
        raise ValueError("只有已分配状态的 IP 才能释放")

    now = datetime.now().isoformat()
    old_device_id = ip["device_id"]

    # 解除设备上的 IP 关联
    if old_device_id:
        cursor.execute(
            "UPDATE devices SET ip_address=NULL, updated_at=? WHERE id=?",
            [now, old_device_id],
        )

    cursor.execute(
        """
        UPDATE ip_addresses
        SET status='free', device_id=NULL, department_id=NULL, mac_address=NULL, assigned_at=NULL, updated_by=?, updated_at=?
        WHERE id=?
        """,
        [released_by, now, ip_id],
    )

    _log_ip_change(
        cursor=cursor,
        device_id=old_device_id,
        device_barcode=None,
        device_name=ip.get("device_name"),
        device_type=None,
        department_id=ip.get("department_id"),
        old_ip=ip["ip_address"],
        new_ip=None,
        changed_by=released_by,
        reason=reason or "IP 释放",
    )

    return get_ip_by_id(ip_id, cursor)


def reserve_ip(ip_id: int, cursor, reserved_by: str, reserved_reason: str) -> dict:
    """预留 IP 地址"""
    ip = get_ip_by_id(ip_id, cursor)
    if not ip:
        raise ValueError("IP 地址不存在")
    if ip["status"] == "assigned":
        raise ValueError("该 IP 已被分配，无法预留")

    now = datetime.now().isoformat()
    cursor.execute(
        """
        UPDATE ip_addresses
        SET status='reserved', reserved_reason=?, blocked_reason=NULL, updated_by=?, updated_at=?
        WHERE id=?
        """,
        [reserved_reason, reserved_by, now, ip_id],
    )

    return get_ip_by_id(ip_id, cursor)


def block_ip(ip_id: int, cursor, blocked_by: str, blocked_reason: str) -> dict:
    """禁用 IP 地址"""
    ip = get_ip_by_id(ip_id, cursor)
    if not ip:
        raise ValueError("IP 地址不存在")

    now = datetime.now().isoformat()
    old_device_id = ip["device_id"]

    # 如果 IP 已分配，先解除设备关联
    if old_device_id:
        cursor.execute(
            "UPDATE devices SET ip_address=NULL, updated_at=? WHERE id=?",
            [now, old_device_id],
        )

    cursor.execute(
        """
        UPDATE ip_addresses
        SET status='blocked', device_id=NULL, department_id=NULL, mac_address=NULL, assigned_at=NULL, reserved_reason=NULL, blocked_reason=?, updated_by=?, updated_at=?
        WHERE id=?
        """,
        [blocked_reason, blocked_by, now, ip_id],
    )

    if ip["status"] == "assigned":
        _log_ip_change(
            cursor=cursor,
            device_id=old_device_id,
            device_barcode=None,
            device_name=ip.get("device_name"),
            device_type=None,
            department_id=ip.get("department_id"),
            old_ip=ip["ip_address"],
            new_ip=None,
            changed_by=blocked_by,
            reason=f"IP 禁用: {blocked_reason}",
        )

    return get_ip_by_id(ip_id, cursor)


def update_ip(
    ip_id: int,
    cursor,
    updated_by: str,
    mac_address: Optional[str] = None,
    notes: Optional[str] = None,
) -> dict:
    ip = get_ip_by_id(ip_id, cursor)
    if not ip:
        raise ValueError("IP 地址不存在")

    now = datetime.now().isoformat()
    cursor.execute(
        """
        UPDATE ip_addresses
        SET mac_address=?, notes=?, updated_by=?, updated_at=?
        WHERE id=?
        """,
        [mac_address, notes, updated_by, now, ip_id],
    )

    # 如果已分配，同步更新设备 MAC
    if ip["device_id"] and mac_address:
        cursor.execute(
            "UPDATE devices SET mac_address=?, updated_at=? WHERE id=?",
            [mac_address, now, ip["device_id"]],
        )

    return get_ip_by_id(ip_id, cursor)


def _log_ip_change(
    cursor,
    device_id: Optional[int],
    device_barcode: Optional[str],
    device_name: Optional[str],
    device_type: Optional[str],
    department_id: Optional[int],
    old_ip: Optional[str],
    new_ip: Optional[str],
    changed_by: str,
    reason: str,
) -> None:
    """记录 IP 变更日志"""
    department_name = ""
    if department_id:
        cursor.execute("SELECT name FROM departments WHERE id=?", [department_id])
        row = cursor.fetchone()
        if row:
            department_name = row["name"]

    cursor.execute(
        """
        INSERT INTO ip_change_log (device_id, device_barcode, device_name, device_type, department_name, old_ip, new_ip, changed_by, reason)
        VALUES (?,?,?,?,?,?,?,?,?)
        """,
        [device_id, device_barcode, device_name, device_type, department_name, old_ip, new_ip, changed_by, reason],
    )
