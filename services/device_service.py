from datetime import datetime
from typing import Optional

from services.ip_service import get_ip_by_address, _log_ip_change


def get_device_by_id(device_id: int, cursor) -> Optional[dict]:
    cursor.execute(
        """
        SELECT d.*, dp.name as department_name
        FROM devices d
        LEFT JOIN departments dp ON d.department_id = dp.id
        WHERE d.id=?
        """,
        [device_id],
    )
    row = cursor.fetchone()
    return dict(row) if row else None


def create_device(
    cursor,
    created_by: str,
    name: str,
    device_type: str,
    department_id: int,
    barcode: Optional[str] = None,
    ip_address: Optional[str] = None,
    mac_address: Optional[str] = None,
    user_name: Optional[str] = None,
    status: str = "unknown",
    notes: Optional[str] = None,
    assign_reason: Optional[str] = None,
) -> dict:
    """创建设备并尝试分配 IP"""
    now = datetime.now().isoformat()

    # 检查条形码唯一性
    if barcode:
        cursor.execute("SELECT id FROM devices WHERE barcode=?", [barcode])
        if cursor.fetchone():
            raise ValueError("条形码已存在")

    # 如果提供了 IP，检查是否可用
    ip_row = None
    if ip_address:
        ip_row = get_ip_by_address(ip_address, cursor)
        if not ip_row:
            raise ValueError(f"IP 地址 {ip_address} 不在地址池中，请先导入")
        if ip_row["status"] == "assigned":
            raise ValueError(f"IP 地址 {ip_address} 已被分配")
        if ip_row["status"] == "blocked":
            raise ValueError(f"IP 地址 {ip_address} 已被禁用")

    cursor.execute(
        """
        INSERT INTO devices (name, device_type, department_id, barcode, ip_address, mac_address, user_name, status, notes, created_at, updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """,
        [name, device_type, department_id, barcode, ip_address, mac_address, user_name, status, notes, now, now],
    )
    device_id = cursor.lastrowid

    # 分配 IP
    if ip_row:
        cursor.execute(
            """
            UPDATE ip_addresses
            SET status='assigned', device_id=?, department_id=?, mac_address=?, assigned_at=?, updated_by=?, updated_at=?
            WHERE id=?
            """,
            [device_id, department_id, mac_address, now, created_by, now, ip_row["id"]],
        )

        # 记录 IP 变更日志
        cursor.execute("SELECT name FROM departments WHERE id=?", [department_id])
        dept_row = cursor.fetchone()
        department_name = dept_row["name"] if dept_row else ""

        _log_ip_change(
            cursor=cursor,
            device_id=device_id,
            device_barcode=barcode,
            device_name=name,
            device_type=device_type,
            department_id=department_id,
            old_ip=None,
            new_ip=ip_address,
            changed_by=created_by,
            reason=assign_reason or "设备创建时分配 IP",
        )

    return get_device_by_id(device_id, cursor)


def update_device(
    device_id: int,
    cursor,
    updated_by: str,
    name: Optional[str] = None,
    device_type: Optional[str] = None,
    department_id: Optional[int] = None,
    barcode: Optional[str] = None,
    ip_address: Optional[str] = None,
    mac_address: Optional[str] = None,
    user_name: Optional[str] = None,
    status: Optional[str] = None,
    notes: Optional[str] = None,
    reason: Optional[str] = None,
) -> dict:
    """更新设备信息，处理 IP 变更"""
    device = get_device_by_id(device_id, cursor)
    if not device:
        raise ValueError("设备不存在")

    now = datetime.now().isoformat()
    old_ip = device["ip_address"]

    # 条形码唯一性检查
    if barcode and barcode != device.get("barcode"):
        cursor.execute("SELECT id FROM devices WHERE barcode=? AND id!=?", [barcode, device_id])
        if cursor.fetchone():
            raise ValueError("条形码已存在")

    # 如果 IP 要变更
    new_ip = ip_address if ip_address is not None else old_ip
    if new_ip != old_ip:
        # 释放旧 IP
        if old_ip:
            cursor.execute(
                """
                UPDATE ip_addresses
                SET status='free', device_id=NULL, department_id=NULL, mac_address=NULL, assigned_at=NULL, updated_by=?, updated_at=?
                WHERE ip_address=?
                """,
                [updated_by, now, old_ip],
            )

        # 分配新 IP
        if new_ip:
            ip_row = get_ip_by_address(new_ip, cursor)
            if not ip_row:
                raise ValueError(f"IP 地址 {new_ip} 不在地址池中，请先导入")
            if ip_row["status"] == "assigned":
                raise ValueError(f"IP 地址 {new_ip} 已被分配")
            if ip_row["status"] == "blocked":
                raise ValueError(f"IP 地址 {new_ip} 已被禁用")

            target_dept_id = department_id if department_id is not None else device["department_id"]
            cursor.execute(
                """
                UPDATE ip_addresses
                SET status='assigned', device_id=?, department_id=?, mac_address=?, assigned_at=?, updated_by=?, updated_at=?
                WHERE id=?
                """,
                [device_id, target_dept_id, mac_address, now, updated_by, now, ip_row["id"]],
            )

    # 更新设备字段
    fields = {}
    if name is not None:
        fields["name"] = name
    if device_type is not None:
        fields["device_type"] = device_type
    if department_id is not None:
        fields["department_id"] = department_id
    if barcode is not None:
        fields["barcode"] = barcode
    if ip_address is not None:
        fields["ip_address"] = ip_address
    if mac_address is not None:
        fields["mac_address"] = mac_address
    if user_name is not None:
        fields["user_name"] = user_name
    if status is not None:
        fields["status"] = status
    if notes is not None:
        fields["notes"] = notes

    if fields:
        fields["updated_at"] = now
        set_clause = ", ".join([f"{k}=?" for k in fields.keys()])
        values = list(fields.values()) + [device_id]
        cursor.execute(f"UPDATE devices SET {set_clause} WHERE id=?", values)

    # 如果科室变了，同步更新 IP 表的 department_id
    if department_id is not None and old_ip and old_ip == new_ip:
        cursor.execute(
            "UPDATE ip_addresses SET department_id=?, updated_by=?, updated_at=? WHERE ip_address=?",
            [department_id, updated_by, now, old_ip],
        )

    # 记录 IP 变更日志
    if new_ip != old_ip:
        cursor.execute("SELECT name FROM departments WHERE id=?", [department_id if department_id is not None else device["department_id"]])
        dept_row = cursor.fetchone()
        department_name = dept_row["name"] if dept_row else ""

        _log_ip_change(
            cursor=cursor,
            device_id=device_id,
            device_barcode=device.get("barcode"),
            device_name=name if name is not None else device["name"],
            device_type=device_type if device_type is not None else device["device_type"],
            department_id=department_id if department_id is not None else device["department_id"],
            old_ip=old_ip,
            new_ip=new_ip,
            changed_by=updated_by,
            reason=reason or "设备信息更新",
        )

    return get_device_by_id(device_id, cursor)


def delete_device(device_id: int, cursor, deleted_by: str) -> None:
    """删除设备并释放关联 IP"""
    device = get_device_by_id(device_id, cursor)
    if not device:
        raise ValueError("设备不存在")

    now = datetime.now().isoformat()
    ip_address = device["ip_address"]

    if ip_address:
        cursor.execute(
            """
            UPDATE ip_addresses
            SET status='free', device_id=NULL, department_id=NULL, mac_address=NULL, assigned_at=NULL, updated_by=?, updated_at=?
            WHERE ip_address=?
            """,
            [deleted_by, now, ip_address],
        )

        _log_ip_change(
            cursor=cursor,
            device_id=device_id,
            device_barcode=device.get("barcode"),
            device_name=device["name"],
            device_type=device["device_type"],
            department_id=device.get("department_id"),
            old_ip=ip_address,
            new_ip=None,
            changed_by=deleted_by,
            reason="设备删除，释放 IP",
        )

    cursor.execute("DELETE FROM devices WHERE id=?", [device_id])
