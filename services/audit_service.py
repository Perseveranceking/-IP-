from datetime import datetime
from typing import Optional


def log_audit(
    cursor,
    username: str,
    action: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    old_value: Optional[str] = None,
    new_value: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> None:
    """记录审计日志"""
    cursor.execute(
        """
        INSERT INTO audit_log (username, action, resource_type, resource_id, old_value, new_value, ip_address, created_at)
        VALUES (?,?,?,?,?,?,?,?)
        """,
        [username, action, resource_type, resource_id, old_value, new_value, ip_address, datetime.now().isoformat()],
    )


def list_audit_logs(cursor, page: int = 1, page_size: int = 50) -> dict:
    offset = (page - 1) * page_size
    cursor.execute("SELECT COUNT(*) FROM audit_log")
    total = cursor.fetchone()[0]

    cursor.execute(
        """
        SELECT * FROM audit_log
        ORDER BY created_at DESC
        LIMIT ? OFFSET ?
        """,
        [page_size, offset],
    )
    rows = [dict(r) for r in cursor.fetchall()]

    return {
        "items": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
    }
