import os
import io
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Optional, List

from fastapi import FastAPI, HTTPException, Query, Request, Depends, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from config import settings
from database import init_database, seed_default_data, get_connection
from auth import (
    authenticate_user,
    create_access_token,
    get_current_user,
    get_password_hash,
    require_admin,
    UserOut as AuthUserOut,
)
from models import (
    LoginRequest,
    TokenResponse,
    AuthMeResponse,
    UserCreate,
    UserUpdate,
    UserOut,
    ResetPasswordRequest,
    DepartmentCreate,
    DepartmentUpdate,
    DepartmentOut,
    DepartmentStats,
    SubnetCreate,
    SubnetUpdate,
    SubnetOut,
    SubnetUtilization,
    GenerateIPsRequest,
    IPAddressCreate,
    IPAddressUpdate,
    IPAddressAssignRequest,
    IPAddressReleaseRequest,
    IPAddressReserveRequest,
    IPAddressBlockRequest,
    IPAddressOut,
    BatchImportIPs,
    IPListParams,
    FreeIPParams,
    DeviceCreate,
    DeviceUpdate,
    DeviceOut,
    DeviceListParams,
    IPChangeLogOut,
    IPChangeLogParams,
    AuditLogOut,
    DashboardStats,
    ExcelImportResponse,
)
from services.subnet_service import (
    calculate_subnet_utilization,
    generate_ips_for_subnet,
    validate_ip_range,
    ip_in_subnet,
)
from services.ip_service import (
    get_ip_by_id,
    assign_ip,
    release_ip,
    reserve_ip,
    block_ip,
    update_ip,
)
from services.device_service import (
    get_device_by_id,
    create_device,
    update_device,
    delete_device,
)
from services.audit_service import log_audit, list_audit_logs


# ==================== 生命周期 ====================
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    seed_default_data()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

# CORS
_cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
if not _cors_origins:
    _cors_origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False if "*" in _cors_origins else True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


# ==================== 异常处理 ====================
@app.exception_handler(ValidationError)
async def validation_exception_handler(request: Request, exc: ValidationError):
    return JSONResponse(status_code=422, content={"detail": exc.errors()})


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return HTMLResponse(
        content=f"<h1>{exc.status_code}</h1><p>{exc.detail}</p>",
        status_code=exc.status_code,
    )


# ==================== 首页 ====================
@app.get("/", response_class=HTMLResponse)
def index():
    p = os.path.join(static_dir, "index.html")
    if os.path.isfile(p):
        with open(p, "r", encoding="utf-8") as f:
            return f.read()
    return HTMLResponse("<h1>医院信息科 IP 地址管理系统</h1>")


# ==================== 认证 ====================
@app.post("/api/auth/login", response_model=TokenResponse)
def login(data: LoginRequest):
    user = authenticate_user(data.username, data.password)
    if not user:
        raise HTTPException(401, "用户名或密码错误")
    if not user.get("is_active", 1):
        raise HTTPException(403, "用户已被禁用")

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user["username"]}, expires_delta=access_token_expires
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "username": user["username"],
        "display_name": user.get("display_name"),
        "role": user["role"],
    }


@app.get("/api/auth/me", response_model=AuthMeResponse)
def auth_me(current_user: AuthUserOut = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "username": current_user.username,
        "display_name": current_user.display_name,
        "role": current_user.role,
    }


# ==================== 用户管理 ====================
@app.get("/api/users", response_model=List[UserOut])
def list_users(current_user: AuthUserOut = Depends(require_admin)):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id, username, display_name, role, is_active, created_at FROM users ORDER BY created_at DESC")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


@app.post("/api/users", response_model=UserOut)
def create_user(
    data: UserCreate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "INSERT INTO users (username, password, display_name, role, is_active, created_at) VALUES (?,?,?,?,?,?)",
            [
                data.username,
                get_password_hash(data.password),
                data.display_name,
                data.role,
                1 if data.is_active else 0,
                datetime.now().isoformat(),
            ],
        )
        user_id = c.lastrowid
        log_audit(c, current_user.username, "CREATE_USER", "user", str(user_id))
        conn.commit()
    except Exception as e:
        conn.close()
        if "UNIQUE" in str(e):
            raise HTTPException(400, "用户名已存在")
        raise HTTPException(400, f"创建用户失败: {str(e)}")

    c.execute("SELECT id, username, display_name, role, is_active, created_at FROM users WHERE id=?", [user_id])
    row = dict(c.fetchone())
    conn.close()
    return row


@app.put("/api/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    data: UserUpdate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE id=?", [user_id])
    if not c.fetchone():
        conn.close()
        raise HTTPException(404, "用户不存在")

    fields = {}
    if data.display_name is not None:
        fields["display_name"] = data.display_name
    if data.role is not None:
        fields["role"] = data.role
    if data.is_active is not None:
        fields["is_active"] = 1 if data.is_active else 0

    if not fields:
        conn.close()
        raise HTTPException(400, "没有要更新的字段")

    set_clause = ", ".join([f"{k}=?" for k in fields.keys()])
    values = list(fields.values()) + [user_id]
    c.execute(f"UPDATE users SET {set_clause} WHERE id=?", values)
    log_audit(c, current_user.username, "UPDATE_USER", "user", str(user_id))
    conn.commit()

    c.execute("SELECT id, username, display_name, role, is_active, created_at FROM users WHERE id=?", [user_id])
    row = dict(c.fetchone())
    conn.close()
    return row


@app.post("/api/users/{user_id}/reset-password")
def reset_user_password(
    user_id: int,
    data: ResetPasswordRequest,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE id=?", [user_id])
    if not c.fetchone():
        conn.close()
        raise HTTPException(404, "用户不存在")

    c.execute(
        "UPDATE users SET password=? WHERE id=?",
        [get_password_hash(data.new_password), user_id],
    )
    log_audit(c, current_user.username, "RESET_PASSWORD", "user", str(user_id))
    conn.commit()
    conn.close()
    return {"message": "密码重置成功"}


@app.delete("/api/users/{user_id}")
def delete_user(
    user_id: int,
    current_user: AuthUserOut = Depends(require_admin),
):
    if user_id == 1:
        raise HTTPException(400, "不能删除默认管理员")
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM users WHERE id=?", [user_id])
    if c.rowcount == 0:
        conn.close()
        raise HTTPException(404, "用户不存在")
    log_audit(c, current_user.username, "DELETE_USER", "user", str(user_id))
    conn.commit()
    conn.close()
    return {"message": "删除成功"}


# ==================== 科室管理 ====================
@app.get("/api/departments", response_model=List[DepartmentOut])
def list_departments():
    conn = get_connection()
    c = conn.cursor()
    sql = """
        SELECT d.*,
            (SELECT COUNT(*) FROM devices WHERE department_id=d.id) as device_count,
            (SELECT COUNT(*) FROM ip_addresses WHERE department_id=d.id AND status='assigned') as ip_count
        FROM departments d
        ORDER BY d.name
    """
    c.execute(sql)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


@app.post("/api/departments", response_model=DepartmentOut)
def create_dept(
    data: DepartmentCreate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("INSERT INTO departments (name, code) VALUES (?,?)", [data.name, data.code])
        dept_id = c.lastrowid
        log_audit(c, current_user.username, "CREATE_DEPARTMENT", "department", str(dept_id))
        conn.commit()
    except Exception as e:
        conn.close()
        if "UNIQUE" in str(e):
            raise HTTPException(400, "科室编码已存在")
        raise HTTPException(400, f"创建科室失败: {str(e)}")

    c.execute(
        """
        SELECT d.*,
            (SELECT COUNT(*) FROM devices WHERE department_id=d.id) as device_count,
            (SELECT COUNT(*) FROM ip_addresses WHERE department_id=d.id AND status='assigned') as ip_count
        FROM departments d
        WHERE d.id=?
        """,
        [dept_id],
    )
    row = dict(c.fetchone())
    conn.close()
    return row


@app.put("/api/departments/{dept_id}", response_model=DepartmentOut)
def update_dept(
    dept_id: int,
    data: DepartmentUpdate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id FROM departments WHERE id=?", [dept_id])
    if not c.fetchone():
        conn.close()
        raise HTTPException(404, "科室不存在")

    fields = {}
    if data.name is not None:
        fields["name"] = data.name
    if data.code is not None:
        fields["code"] = data.code

    if not fields:
        conn.close()
        raise HTTPException(400, "没有要更新的字段")

    try:
        set_clause = ", ".join([f"{k}=?" for k in fields.keys()])
        values = list(fields.values()) + [dept_id]
        c.execute(f"UPDATE departments SET {set_clause} WHERE id=?", values)
        log_audit(c, current_user.username, "UPDATE_DEPARTMENT", "department", str(dept_id))
        conn.commit()
    except Exception as e:
        conn.close()
        if "UNIQUE" in str(e):
            raise HTTPException(400, "科室编码已存在")
        raise HTTPException(400, f"更新科室失败: {str(e)}")

    c.execute(
        """
        SELECT d.*,
            (SELECT COUNT(*) FROM devices WHERE department_id=d.id) as device_count,
            (SELECT COUNT(*) FROM ip_addresses WHERE department_id=d.id AND status='assigned') as ip_count
        FROM departments d
        WHERE d.id=?
        """,
        [dept_id],
    )
    row = dict(c.fetchone())
    conn.close()
    return row


@app.delete("/api/departments/{dept_id}")
def delete_dept(
    dept_id: int,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id FROM devices WHERE department_id=? LIMIT 1", [dept_id])
    if c.fetchone():
        conn.close()
        raise HTTPException(400, "该科室下还有设备，无法删除")
    c.execute("DELETE FROM departments WHERE id=?", [dept_id])
    if c.rowcount == 0:
        conn.close()
        raise HTTPException(404, "科室不存在")
    log_audit(c, current_user.username, "DELETE_DEPARTMENT", "department", str(dept_id))
    conn.commit()
    conn.close()
    return {"message": "删除成功"}


# ==================== 子网管理 ====================
@app.get("/api/subnets", response_model=List[SubnetOut])
def list_subnets(
    zone: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
):
    conn = get_connection()
    c = conn.cursor()

    conds = ["1=1"]
    params = []
    if zone:
        conds.append("s.zone=?")
        params.append(zone)
    if department_id:
        conds.append("s.department_id=?")
        params.append(department_id)

    c.execute(
        f"""
        SELECT s.*, dp.name as department_name
        FROM subnets s
        LEFT JOIN departments dp ON s.department_id = dp.id
        WHERE {' AND '.join(conds)}
        ORDER BY s.cidr
        """,
        params,
    )
    rows = c.fetchall()
    result = []
    for r in rows:
        row = dict(r)
        util = calculate_subnet_utilization(row["id"], row["cidr"], c)
        row.update(util)
        result.append(row)
    conn.close()
    return result


@app.get("/api/subnets/{subnet_id}", response_model=SubnetOut)
def get_subnet(subnet_id: int):
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        """
        SELECT s.*, dp.name as department_name
        FROM subnets s
        LEFT JOIN departments dp ON s.department_id = dp.id
        WHERE s.id=?
        """,
        [subnet_id],
    )
    row = c.fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "子网不存在")
    row = dict(row)
    util = calculate_subnet_utilization(subnet_id, row["cidr"], c)
    row.update(util)
    conn.close()
    return row


@app.post("/api/subnets", response_model=SubnetOut)
def create_subnet(
    data: SubnetCreate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            """
            INSERT INTO subnets (name, cidr, vlan, gateway, dns, zone, department_id, notes, is_active, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            [
                data.name,
                data.cidr,
                data.vlan,
                data.gateway,
                data.dns,
                data.zone,
                data.department_id,
                data.notes,
                1 if data.is_active else 0,
                datetime.now().isoformat(),
            ],
        )
        subnet_id = c.lastrowid
        log_audit(c, current_user.username, "CREATE_SUBNET", "subnet", str(subnet_id))
        conn.commit()
    except Exception as e:
        conn.close()
        if "UNIQUE" in str(e):
            raise HTTPException(400, "子网 CIDR 已存在")
        raise HTTPException(400, f"创建子网失败: {str(e)}")

    return get_subnet(subnet_id)


@app.put("/api/subnets/{subnet_id}", response_model=SubnetOut)
def update_subnet(
    subnet_id: int,
    data: SubnetUpdate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id FROM subnets WHERE id=?", [subnet_id])
    if not c.fetchone():
        conn.close()
        raise HTTPException(404, "子网不存在")

    fields = {}
    for field in ["name", "vlan", "gateway", "dns", "zone", "department_id", "notes"]:
        value = getattr(data, field)
        if value is not None:
            fields[field] = value
    if data.is_active is not None:
        fields["is_active"] = 1 if data.is_active else 0

    if not fields:
        conn.close()
        raise HTTPException(400, "没有要更新的字段")

    set_clause = ", ".join([f"{k}=?" for k in fields.keys()])
    values = list(fields.values()) + [subnet_id]
    c.execute(f"UPDATE subnets SET {set_clause} WHERE id=?", values)
    log_audit(c, current_user.username, "UPDATE_SUBNET", "subnet", str(subnet_id))
    conn.commit()
    return get_subnet(subnet_id)


@app.delete("/api/subnets/{subnet_id}")
def delete_subnet(
    subnet_id: int,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id, cidr FROM subnets WHERE id=?", [subnet_id])
    row = c.fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "子网不存在")

    cidr = row["cidr"]
    c.execute("SELECT id FROM ip_addresses WHERE subnet=? LIMIT 1", [cidr])
    if c.fetchone():
        conn.close()
        raise HTTPException(400, "该子网下还有 IP 地址，无法删除")

    c.execute("DELETE FROM subnets WHERE id=?", [subnet_id])
    log_audit(c, current_user.username, "DELETE_SUBNET", "subnet", str(subnet_id))
    conn.commit()
    conn.close()
    return {"message": "删除成功"}


@app.get("/api/subnets/{subnet_id}/utilization", response_model=SubnetUtilization)
def subnet_utilization(subnet_id: int):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id, cidr FROM subnets WHERE id=?", [subnet_id])
    row = c.fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "子网不存在")
    result = calculate_subnet_utilization(row["id"], row["cidr"], c)
    conn.close()
    return result


@app.post("/api/subnets/{subnet_id}/generate-ips")
def generate_subnet_ips(
    subnet_id: int,
    data: GenerateIPsRequest,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        result = generate_ips_for_subnet(
            subnet_id,
            c,
            skip_network=data.skip_network_address,
            skip_broadcast=data.skip_broadcast_address,
            created_by=current_user.username,
        )
        log_audit(c, current_user.username, "GENERATE_IPS", "subnet", str(subnet_id))
        conn.commit()
        conn.close()
        return result
    except ValueError as e:
        conn.close()
        raise HTTPException(400, str(e))


# ==================== IP 地址管理 ====================
@app.get("/api/ips")
def list_ips(
    status: Optional[str] = Query(None),
    subnet: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(settings.DEFAULT_PAGE_SIZE, ge=1, le=settings.MAX_PAGE_SIZE),
):
    conn = get_connection()
    c = conn.cursor()

    conds = ["1=1"]
    params = []
    if status:
        conds.append("i.status=?")
        params.append(status)
    if subnet:
        conds.append("i.subnet=?")
        params.append(subnet)
    if department_id:
        conds.append("i.department_id=?")
        params.append(department_id)
    if search:
        conds.append("(i.ip_address LIKE ? OR i.mac_address LIKE ? OR i.notes LIKE ?)")
        like = f"%{search}%"
        params.extend([like, like, like])

    where = " AND ".join(conds)
    c.execute(f"SELECT COUNT(*) FROM ip_addresses i WHERE {where}", params)
    total = c.fetchone()[0]

    off = (page - 1) * page_size
    c.execute(
        f"""
        SELECT i.*, d.name as device_name, dp.name as department_name
        FROM ip_addresses i
        LEFT JOIN devices d ON i.device_id=d.id
        LEFT JOIN departments dp ON i.department_id=dp.id
        WHERE {where}
        ORDER BY i.ip_address
        LIMIT ? OFFSET ?
        """,
        params + [page_size, off],
    )
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


@app.get("/api/ips/free")
def get_free_ips(
    subnet: Optional[str] = Query(None),
    limit: int = Query(10, ge=1, le=100),
):
    conn = get_connection()
    c = conn.cursor()
    params = ["free", limit]
    sql = """
        SELECT i.*, d.name as device_name, dp.name as department_name
        FROM ip_addresses i
        LEFT JOIN devices d ON i.device_id=d.id
        LEFT JOIN departments dp ON i.department_id=dp.id
        WHERE i.status=?
    """
    if subnet:
        sql += " AND i.subnet=?"
        params = ["free", subnet, limit]
    sql += " ORDER BY i.ip_address LIMIT ?"
    c.execute(sql, params)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


@app.post("/api/ips/batch-import")
def batch_import_ips(
    data: BatchImportIPs,
    current_user: AuthUserOut = Depends(require_admin),
):
    # 检查子网是否存在
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT cidr FROM subnets WHERE cidr=?", [data.subnet])
    if not c.fetchone():
        conn.close()
        raise HTTPException(400, f"子网 {data.subnet} 不存在，请先创建子网")

    try:
        ips, total = validate_ip_range(data.start_ip, data.end_ip)
    except ValueError as e:
        conn.close()
        raise HTTPException(400, str(e))

    now = datetime.now().isoformat()
    imp = 0
    errs = []
    for ip in ips:
        if not ip_in_subnet(ip, data.subnet):
            errs.append({"ip": ip, "error": "不在指定子网内"})
            continue
        try:
            c.execute(
                "INSERT OR IGNORE INTO ip_addresses (ip_address, subnet, status, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                [ip, data.subnet, "free", current_user.username, now, now],
            )
            if c.rowcount > 0:
                imp += 1
        except Exception as e:
            errs.append({"ip": ip, "error": str(e)})

    log_audit(c, current_user.username, "BATCH_IMPORT_IPS", "subnet", data.subnet)
    conn.commit()
    conn.close()
    return {"imported": imp, "total": total, "errors": errs}


# ==================== Excel 导入导出 ====================
@app.post("/api/ips/import-excel")
async def import_ips_excel(
    file: UploadFile = File(...),
    current_user: AuthUserOut = Depends(require_admin),
):
    from openpyxl import load_workbook

    if not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(400, "只支持 Excel 文件")

    contents = await file.read()
    wb = load_workbook(filename=io.BytesIO(contents))
    ws = wb.active

    conn = get_connection()
    c = conn.cursor()
    imported = 0
    updated = 0
    errors = []
    now = datetime.now().isoformat()

    # 假设表头：IP地址, 子网, MAC地址, 状态, 备注
    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        try:
            ip_address = str(row[0]).strip() if row[0] else None
            subnet = str(row[1]).strip() if row[1] else None
            mac_address = str(row[2]).strip() if row[2] else None
            status = str(row[3]).strip() if row[3] else "free"
            notes = str(row[4]).strip() if row[4] else None

            if not ip_address or not subnet:
                errors.append({"row": idx, "error": "IP 地址和子网不能为空"})
                continue

            c.execute("SELECT id, status FROM ip_addresses WHERE ip_address=?", [ip_address])
            existing = c.fetchone()
            if existing:
                c.execute(
                    "UPDATE ip_addresses SET subnet=?, mac_address=?, notes=?, updated_by=?, updated_at=? WHERE id=?",
                    [subnet, mac_address, notes, current_user.username, now, existing["id"]],
                )
                updated += 1
            else:
                c.execute(
                    "INSERT INTO ip_addresses (ip_address, subnet, status, mac_address, notes, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                    [ip_address, subnet, status, mac_address, notes, current_user.username, now, now],
                )
                imported += 1
        except Exception as e:
            errors.append({"row": idx, "error": str(e)})

    log_audit(c, current_user.username, "IMPORT_IPS_EXCEL", "ip", file.filename)
    conn.commit()
    conn.close()
    return {"imported": imported, "updated": updated, "errors": len(errors), "details": errors}


@app.get("/api/ips/export-excel")
def export_ips_excel(
    subnet: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    current_user: AuthUserOut = Depends(get_current_user),
):
    from openpyxl import Workbook

    conn = get_connection()
    c = conn.cursor()

    conds = ["1=1"]
    params = []
    if subnet:
        conds.append("i.subnet=?")
        params.append(subnet)
    if status:
        conds.append("i.status=?")
        params.append(status)

    c.execute(
        f"""
        SELECT i.*, d.name as device_name, dp.name as department_name
        FROM ip_addresses i
        LEFT JOIN devices d ON i.device_id=d.id
        LEFT JOIN departments dp ON i.department_id=dp.id
        WHERE {' AND '.join(conds)}
        ORDER BY i.ip_address
        """,
        params,
    )
    rows = c.fetchall()
    conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "IP地址分配表"
    ws.append(["IP地址", "子网", "状态", "MAC地址", "设备名称", "科室", "使用人", "分配时间", "备注"])

    status_map = {
        "free": "空闲",
        "assigned": "已分配",
        "reserved": "已预留",
        "blocked": "已禁用",
        "conflict": "冲突",
    }

    for r in rows:
        ws.append([
            r["ip_address"],
            r["subnet"],
            status_map.get(r["status"], r["status"]),
            r["mac_address"] or "",
            r["device_name"] or "",
            r["department_name"] or "",
            r.get("user_name") or "",
            r["assigned_at"] or "",
            r["notes"] or "",
        ])

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = f"ip_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )




@app.get("/api/ips/{ip_id}", response_model=IPAddressOut)
def get_ip(ip_id: int):
    conn = get_connection()
    c = conn.cursor()
    ip = get_ip_by_id(ip_id, c)
    conn.close()
    if not ip:
        raise HTTPException(404, "IP 地址不存在")
    return ip


@app.post("/api/ips", response_model=IPAddressOut)
def create_ip(
    data: IPAddressCreate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()

    # 检查子网是否存在
    c.execute("SELECT cidr FROM subnets WHERE cidr=?", [data.subnet])
    if not c.fetchone():
        conn.close()
        raise HTTPException(400, f"子网 {data.subnet} 不存在，请先创建子网")

    # 检查 IP 是否属于该子网
    if not ip_in_subnet(data.ip_address, data.subnet):
        conn.close()
        raise HTTPException(400, f"IP {data.ip_address} 不属于子网 {data.subnet}")

    now = datetime.now().isoformat()
    try:
        c.execute(
            "INSERT INTO ip_addresses (ip_address, subnet, status, mac_address, notes, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            [data.ip_address, data.subnet, "free", data.mac_address, data.notes, current_user.username, now, now],
        )
        ip_id = c.lastrowid
        log_audit(c, current_user.username, "CREATE_IP", "ip", data.ip_address)
        conn.commit()
    except Exception as e:
        conn.close()
        if "UNIQUE" in str(e):
            raise HTTPException(400, "IP 地址已存在")
        raise HTTPException(400, f"创建 IP 失败: {str(e)}")

    ip = get_ip_by_id(ip_id, c)
    conn.close()
    return ip


@app.put("/api/ips/{ip_id}", response_model=IPAddressOut)
def update_ip_endpoint(
    ip_id: int,
    data: IPAddressUpdate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        ip = update_ip(
            ip_id,
            c,
            updated_by=current_user.username,
            mac_address=data.mac_address,
            notes=data.notes,
        )
        log_audit(c, current_user.username, "UPDATE_IP", "ip", str(ip_id))
        conn.commit()
        conn.close()
        return ip
    except ValueError as e:
        conn.close()
        raise HTTPException(404, str(e))


@app.delete("/api/ips/{ip_id}")
def delete_ip(
    ip_id: int,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id, ip_address, status FROM ip_addresses WHERE id=?", [ip_id])
    row = c.fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "IP 地址不存在")
    if row["status"] == "assigned":
        conn.close()
        raise HTTPException(400, "IP 处于已分配状态，请先释放")

    c.execute("DELETE FROM ip_addresses WHERE id=?", [ip_id])
    log_audit(c, current_user.username, "DELETE_IP", "ip", row["ip_address"])
    conn.commit()
    conn.close()
    return {"message": "删除成功"}




@app.post("/api/ips/{ip_id}/assign", response_model=IPAddressOut)
def assign_ip_endpoint(
    ip_id: int,
    data: IPAddressAssignRequest,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        ip = assign_ip(
            ip_id,
            c,
            assigned_by=current_user.username,
            device_id=data.device_id,
            device_name=data.device_name,
            device_type=data.device_type,
            department_id=data.department_id,
            user_name=data.user_name,
            mac_address=data.mac_address,
            reason=data.reason,
        )
        log_audit(c, current_user.username, "ASSIGN_IP", "ip", str(ip_id))
        conn.commit()
        conn.close()
        return ip
    except ValueError as e:
        conn.close()
        raise HTTPException(400, str(e))


@app.post("/api/ips/{ip_id}/release", response_model=IPAddressOut)
def release_ip_endpoint(
    ip_id: int,
    data: IPAddressReleaseRequest,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        ip = release_ip(ip_id, c, released_by=current_user.username, reason=data.reason)
        log_audit(c, current_user.username, "RELEASE_IP", "ip", str(ip_id))
        conn.commit()
        conn.close()
        return ip
    except ValueError as e:
        conn.close()
        raise HTTPException(400, str(e))


@app.post("/api/ips/{ip_id}/reserve", response_model=IPAddressOut)
def reserve_ip_endpoint(
    ip_id: int,
    data: IPAddressReserveRequest,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        ip = reserve_ip(ip_id, c, reserved_by=current_user.username, reserved_reason=data.reserved_reason)
        log_audit(c, current_user.username, "RESERVE_IP", "ip", str(ip_id))
        conn.commit()
        conn.close()
        return ip
    except ValueError as e:
        conn.close()
        raise HTTPException(400, str(e))


@app.post("/api/ips/{ip_id}/block", response_model=IPAddressOut)
def block_ip_endpoint(
    ip_id: int,
    data: IPAddressBlockRequest,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        ip = block_ip(ip_id, c, blocked_by=current_user.username, blocked_reason=data.blocked_reason)
        log_audit(c, current_user.username, "BLOCK_IP", "ip", str(ip_id))
        conn.commit()
        conn.close()
        return ip
    except ValueError as e:
        conn.close()
        raise HTTPException(400, str(e))


# ==================== 设备管理 ====================
@app.get("/api/devices")
def list_devices(
    department_id: Optional[int] = Query(None),
    device_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(settings.DEFAULT_PAGE_SIZE, ge=1, le=settings.MAX_PAGE_SIZE),
):
    conn = get_connection()
    c = conn.cursor()

    conds = ["1=1"]
    params = []
    if department_id:
        conds.append("d.department_id=?")
        params.append(department_id)
    if device_type:
        conds.append("d.device_type=?")
        params.append(device_type)
    if status:
        conds.append("d.status=?")
        params.append(status)
    if search:
        conds.append("(d.name LIKE ? OR d.barcode LIKE ? OR d.ip_address LIKE ? OR d.user_name LIKE ?)")
        like = f"%{search}%"
        params.extend([like, like, like, like])

    where = " AND ".join(conds)
    c.execute(f"SELECT COUNT(*) FROM devices d WHERE {where}", params)
    total = c.fetchone()[0]

    off = (page - 1) * page_size
    c.execute(
        f"""
        SELECT d.*, dp.name as department_name
        FROM devices d
        LEFT JOIN departments dp ON d.department_id=dp.id
        WHERE {where}
        ORDER BY d.updated_at DESC
        LIMIT ? OFFSET ?
        """,
        params + [page_size, off],
    )
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


@app.get("/api/devices/{device_id}", response_model=DeviceOut)
def get_device(device_id: int):
    conn = get_connection()
    c = conn.cursor()
    device = get_device_by_id(device_id, c)
    conn.close()
    if not device:
        raise HTTPException(404, "设备不存在")
    return device


@app.post("/api/devices", response_model=DeviceOut)
def create_device_endpoint(
    data: DeviceCreate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        device = create_device(
            c,
            created_by=current_user.username,
            name=data.name,
            device_type=data.device_type,
            department_id=data.department_id,
            barcode=data.barcode,
            ip_address=data.ip_address,
            mac_address=data.mac_address,
            user_name=data.user_name,
            status=data.status,
            notes=data.notes,
            assign_reason=data.assign_reason,
        )
        log_audit(c, current_user.username, "CREATE_DEVICE", "device", str(device["id"]))
        conn.commit()
        conn.close()
        return device
    except ValueError as e:
        conn.close()
        raise HTTPException(400, str(e))


@app.put("/api/devices/{device_id}", response_model=DeviceOut)
def update_device_endpoint(
    device_id: int,
    data: DeviceUpdate,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        device = update_device(
            device_id,
            c,
            updated_by=current_user.username,
            name=data.name,
            device_type=data.device_type,
            department_id=data.department_id,
            barcode=data.barcode,
            ip_address=data.ip_address,
            mac_address=data.mac_address,
            user_name=data.user_name,
            status=data.status,
            notes=data.notes,
            reason=data.reason,
        )
        log_audit(c, current_user.username, "UPDATE_DEVICE", "device", str(device_id))
        conn.commit()
        conn.close()
        return device
    except ValueError as e:
        conn.close()
        raise HTTPException(400, str(e))


@app.delete("/api/devices/{device_id}")
def delete_device_endpoint(
    device_id: int,
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    try:
        delete_device(device_id, c, deleted_by=current_user.username)
        log_audit(c, current_user.username, "DELETE_DEVICE", "device", str(device_id))
        conn.commit()
        conn.close()
        return {"message": "删除成功"}
    except ValueError as e:
        conn.close()
        raise HTTPException(404, str(e))


@app.get("/api/devices/by-barcode/{barcode}")
def get_device_by_barcode(barcode: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        """
        SELECT d.*, dp.name as department_name
        FROM devices d
        LEFT JOIN departments dp ON d.department_id=dp.id
        WHERE d.barcode=?
        """,
        [barcode],
    )
    dv = c.fetchone()
    if not dv:
        conn.close()
        raise HTTPException(404, "未找到该条形码对应的设备")
    dv = dict(dv)
    c.execute(
        "SELECT * FROM ip_change_log WHERE device_id=? OR device_barcode=? ORDER BY changed_at DESC LIMIT 50",
        [dv["id"], barcode],
    )
    changes = [dict(r) for r in c.fetchall()]
    conn.close()
    return {"device": dv, "ip_changes": changes}


# ==================== IP 变更日志 ====================
@app.get("/api/ip-changes")
def list_ip_changes(
    device_id: Optional[int] = Query(None),
    barcode: Optional[str] = Query(None),
    subnet: Optional[str] = Query(None),
    changed_by: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(settings.DEFAULT_PAGE_SIZE, ge=1, le=settings.MAX_PAGE_SIZE),
):
    conn = get_connection()
    c = conn.cursor()

    conds = ["1=1"]
    params = []
    if device_id:
        conds.append("device_id=?")
        params.append(device_id)
    if barcode:
        conds.append("device_barcode=?")
        params.append(barcode)
    if changed_by:
        conds.append("changed_by=?")
        params.append(changed_by)

    where = " AND ".join(conds)
    c.execute(f"SELECT COUNT(*) FROM ip_change_log WHERE {where}", params)
    total = c.fetchone()[0]

    off = (page - 1) * page_size
    c.execute(
        f"SELECT * FROM ip_change_log WHERE {where} ORDER BY changed_at DESC LIMIT ? OFFSET ?",
        params + [page_size, off],
    )
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


# ==================== 审计日志 ====================
@app.get("/api/audit-logs")
def list_audit_logs_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: AuthUserOut = Depends(require_admin),
):
    conn = get_connection()
    c = conn.cursor()
    result = list_audit_logs(c, page=page, page_size=page_size)
    conn.close()
    return result


# ==================== 统计 ====================
@app.get("/api/stats/dashboard", response_model=DashboardStats)
def dashboard_stats(current_user: AuthUserOut = Depends(get_current_user)):
    conn = get_connection()
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM devices")
    total_dev = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM departments")
    total_dept = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM subnets")
    total_subnet = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM ip_addresses")
    total_ips = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM ip_addresses WHERE status='free'")
    free_ips = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM ip_addresses WHERE status='assigned'")
    assigned_ips = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM ip_addresses WHERE status='reserved'")
    reserved_ips = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM ip_addresses WHERE status='blocked'")
    blocked_ips = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM ip_addresses WHERE status='conflict'")
    conflict_ips = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM devices WHERE status='online'")
    online_dev = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM devices WHERE status='offline'")
    offline_dev = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM devices WHERE status='unknown'")
    unknown_dev = c.fetchone()[0]

    c.execute("SELECT device_type, COUNT(*) as ct FROM devices GROUP BY device_type ORDER BY ct DESC")
    by_type = {r["device_type"]: r["ct"] for r in c.fetchall()}

    c.execute(
        """
        SELECT dp.name, COUNT(d.id) as ct
        FROM departments dp
        LEFT JOIN devices d ON dp.id=d.department_id
        GROUP BY dp.id
        ORDER BY ct DESC
        """
    )
    by_dept = [{"name": r["name"], "count": r["ct"]} for r in c.fetchall()]

    c.execute("SELECT status, COUNT(*) as ct FROM ip_addresses GROUP BY status")
    ips_by_status = {r["status"]: r["ct"] for r in c.fetchall()}

    # 子网利用率
    c.execute("SELECT id, cidr, name FROM subnets ORDER BY cidr")
    subnet_util = []
    for r in c.fetchall():
        util = calculate_subnet_utilization(r["id"], r["cidr"], c)
        subnet_util.append({
            "id": r["id"],
            "name": r["name"],
            "cidr": r["cidr"],
            "utilization_rate": util["utilization_rate"],
            "total_ips": util["total_ips"],
            "free_ips": util["free_ips"],
            "assigned_ips": util["assigned_ips"],
        })

    c.execute(
        """
        SELECT l.*, d.name as device_name
        FROM ip_change_log l
        LEFT JOIN devices d ON l.device_id=d.id
        ORDER BY l.changed_at DESC
        LIMIT 10
        """
    )
    recent_changes = [dict(r) for r in c.fetchall()]

    c.execute("SELECT * FROM audit_log ORDER BY created_at DESC LIMIT 10")
    recent_audit = [dict(r) for r in c.fetchall()]

    conn.close()
    return {
        "total_devices": total_dev,
        "total_departments": total_dept,
        "total_subnets": total_subnet,
        "total_ips": total_ips,
        "free_ips": free_ips,
        "assigned_ips": assigned_ips,
        "reserved_ips": reserved_ips,
        "blocked_ips": blocked_ips,
        "conflict_ips": conflict_ips,
        "online_devices": online_dev,
        "offline_devices": offline_dev,
        "unknown_devices": unknown_dev,
        "devices_by_type": by_type,
        "devices_by_department": by_dept,
        "ips_by_status": ips_by_status,
        "subnet_utilization": subnet_util,
        "recent_changes": recent_changes,
        "recent_audit_logs": recent_audit,
    }


@app.get("/api/stats/departments", response_model=List[DepartmentStats])
def department_stats():
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        """
        SELECT
            dp.id as department_id,
            dp.name as department_name,
            COUNT(d.id) as total_devices,
            (SELECT COUNT(*) FROM ip_addresses WHERE department_id=dp.id AND status='assigned') as total_ips,
            SUM(CASE WHEN d.device_type='电脑' THEN 1 ELSE 0 END) as computers,
            SUM(CASE WHEN d.device_type='打印机' THEN 1 ELSE 0 END) as printers,
            SUM(CASE WHEN d.device_type='服务器' THEN 1 ELSE 0 END) as servers,
            SUM(CASE WHEN d.device_type IN ('路由器','防火墙','交换机') THEN 1 ELSE 0 END) as network_devices,
            SUM(CASE WHEN d.device_type NOT IN ('电脑','打印机','服务器','路由器','防火墙','交换机') THEN 1 ELSE 0 END) as other_devices
        FROM departments dp
        LEFT JOIN devices d ON dp.id=d.department_id
        GROUP BY dp.id
        ORDER BY dp.name
        """
    )
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


# ==================== 元数据 ====================
@app.get("/api/device-types")
def get_device_types():
    return settings.DEVICE_TYPES


@app.get("/api/network-zones")
def get_network_zones():
    return settings.NETWORK_ZONES


@app.get("/api/ip-statuses")
def get_ip_statuses():
    return [
        {"value": "free", "label": "空闲"},
        {"value": "assigned", "label": "已分配"},
        {"value": "reserved", "label": "已预留"},
        {"value": "blocked", "label": "已禁用"},
        {"value": "conflict", "label": "冲突"},
    ]


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.SERVER_HOST, port=settings.SERVER_PORT)
