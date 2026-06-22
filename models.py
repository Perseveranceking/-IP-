from typing import Optional, List, Literal
from datetime import datetime
from pydantic import BaseModel, Field, field_validator

from config import settings

DeviceStatus = Literal["online", "offline", "unknown"]
IPStatus = Literal["free", "assigned", "reserved", "blocked", "conflict"]
UserRole = Literal["admin", "user"]


# ==================== 通用 ====================
class PaginationParams(BaseModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(settings.DEFAULT_PAGE_SIZE, ge=1, le=settings.MAX_PAGE_SIZE)


class PaginatedResponse(BaseModel):
    items: List[dict]
    total: int
    page: int
    page_size: int


# ==================== 认证 ====================
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50, description="用户名")
    password: str = Field(..., min_length=1, max_length=100, description="密码")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    display_name: Optional[str] = None
    role: str


class AuthMeResponse(BaseModel):
    id: int
    username: str
    display_name: Optional[str] = None
    role: str


# ==================== 用户 ====================
class UserCreate(BaseModel):
    username: str = Field(..., min_length=2, max_length=50, description="用户名")
    password: str = Field(..., min_length=6, max_length=100, description="密码")
    display_name: Optional[str] = Field(None, max_length=100, description="显示名称")
    role: UserRole = Field("user", description="角色")
    is_active: bool = Field(True, description="是否启用")


class UserUpdate(BaseModel):
    display_name: Optional[str] = Field(None, max_length=100, description="显示名称")
    role: Optional[UserRole] = Field(None, description="角色")
    is_active: Optional[bool] = Field(None, description="是否启用")


class UserOut(BaseModel):
    id: int
    username: str
    display_name: Optional[str] = None
    role: str
    is_active: bool
    created_at: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=6, max_length=100, description="新密码")


# ==================== 科室 ====================
class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="科室名称")
    code: str = Field(..., min_length=1, max_length=50, description="科室编码")


class DepartmentUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="科室名称")
    code: Optional[str] = Field(None, min_length=1, max_length=50, description="科室编码")


class DepartmentOut(BaseModel):
    id: int
    name: str
    code: str
    device_count: int = 0
    ip_count: int = 0
    created_at: Optional[str] = None


class DepartmentStats(BaseModel):
    department_id: int
    department_name: str
    total_devices: int
    total_ips: int
    computers: int
    printers: int
    servers: int
    network_devices: int
    other_devices: int


# ==================== 子网 ====================
class SubnetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="子网名称，如 办公网-内科楼")
    cidr: str = Field(..., min_length=9, max_length=50, description="CIDR 格式，如 192.168.10.0/24")
    vlan: Optional[str] = Field(None, max_length=20, description="VLAN ID")
    gateway: Optional[str] = Field(None, max_length=50, description="网关地址")
    dns: Optional[str] = Field(None, max_length=50, description="DNS 地址")
    zone: Optional[str] = Field(None, max_length=50, description="网络区域")
    department_id: Optional[int] = Field(None, description="专属科室ID")
    notes: Optional[str] = Field(None, max_length=500, description="备注")
    is_active: bool = Field(True, description="是否启用")

    @field_validator("cidr")
    @classmethod
    def validate_cidr(cls, v: str) -> str:
        import ipaddress
        try:
            ipaddress.ip_network(v, strict=False)
        except ValueError:
            raise ValueError("CIDR 格式不正确")
        return v


class SubnetUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="子网名称")
    vlan: Optional[str] = Field(None, max_length=20, description="VLAN ID")
    gateway: Optional[str] = Field(None, max_length=50, description="网关地址")
    dns: Optional[str] = Field(None, max_length=50, description="DNS 地址")
    zone: Optional[str] = Field(None, max_length=50, description="网络区域")
    department_id: Optional[int] = Field(None, description="专属科室ID")
    notes: Optional[str] = Field(None, max_length=500, description="备注")
    is_active: Optional[bool] = Field(None, description="是否启用")


class SubnetOut(BaseModel):
    id: int
    name: str
    cidr: str
    vlan: Optional[str] = None
    gateway: Optional[str] = None
    dns: Optional[str] = None
    zone: Optional[str] = None
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    notes: Optional[str] = None
    is_active: bool = True
    total_ips: int = 0
    free_ips: int = 0
    assigned_ips: int = 0
    reserved_ips: int = 0
    blocked_ips: int = 0
    conflict_ips: int = 0
    utilization_rate: float = 0.0
    created_at: Optional[str] = None


class SubnetUtilization(BaseModel):
    subnet_id: int
    total_ips: int
    free_ips: int
    assigned_ips: int
    reserved_ips: int
    blocked_ips: int
    conflict_ips: int
    utilization_rate: float


class GenerateIPsRequest(BaseModel):
    skip_network_address: bool = Field(True, description="跳过网络地址")
    skip_broadcast_address: bool = Field(True, description="跳过广播地址")


# ==================== IP 地址 ====================
class IPAddressCreate(BaseModel):
    ip_address: str = Field(..., description="IP 地址")
    subnet: str = Field(..., description="所属子网 CIDR")
    mac_address: Optional[str] = Field(None, max_length=50, description="MAC 地址")
    notes: Optional[str] = Field(None, max_length=500, description="备注")

    @field_validator("ip_address")
    @classmethod
    def validate_ip(cls, v: str) -> str:
        import ipaddress
        try:
            ipaddress.ip_address(v)
        except ValueError:
            raise ValueError("IP 地址格式不正确")
        return v


class IPAddressUpdate(BaseModel):
    mac_address: Optional[str] = Field(None, max_length=50, description="MAC 地址")
    notes: Optional[str] = Field(None, max_length=500, description="备注")


class IPAddressAssignRequest(BaseModel):
    device_id: Optional[int] = Field(None, description="关联设备ID")
    device_name: Optional[str] = Field(None, max_length=100, description="设备名称")
    device_type: Optional[str] = Field(None, max_length=50, description="设备类型")
    department_id: Optional[int] = Field(None, description="所属科室ID")
    user_name: Optional[str] = Field(None, max_length=50, description="使用人")
    mac_address: Optional[str] = Field(None, max_length=50, description="MAC 地址")
    reason: Optional[str] = Field(None, max_length=200, description="分配原因")


class IPAddressReleaseRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=200, description="释放原因")


class IPAddressReserveRequest(BaseModel):
    reserved_reason: str = Field(..., min_length=1, max_length=200, description="预留原因")


class IPAddressBlockRequest(BaseModel):
    blocked_reason: str = Field(..., min_length=1, max_length=200, description="禁用原因")


class IPAddressOut(BaseModel):
    id: int
    ip_address: str
    subnet: str
    status: str
    mac_address: Optional[str] = None
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    device_id: Optional[int] = None
    device_name: Optional[str] = None
    assigned_at: Optional[str] = None
    reserved_reason: Optional[str] = None
    blocked_reason: Optional[str] = None
    notes: Optional[str] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    last_seen_at: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class BatchImportIPs(BaseModel):
    subnet: str = Field(..., description="子网 CIDR")
    start_ip: str = Field(..., description="起始 IP")
    end_ip: str = Field(..., description="结束 IP")

    @field_validator("start_ip", "end_ip")
    @classmethod
    def validate_ip(cls, v: str) -> str:
        import ipaddress
        try:
            ipaddress.ip_address(v)
        except ValueError:
            raise ValueError("IP 地址格式不正确")
        return v


class IPListParams(PaginationParams):
    status: Optional[IPStatus] = Field(None, description="IP 状态")
    subnet: Optional[str] = Field(None, description="子网 CIDR")
    department_id: Optional[int] = Field(None, description="科室ID")
    search: Optional[str] = Field(None, description="搜索 IP/MAC/备注")


class FreeIPParams(BaseModel):
    subnet: Optional[str] = Field(None, description="子网 CIDR")
    limit: int = Field(10, ge=1, le=100)


# ==================== 设备 ====================
class DeviceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="设备名称")
    device_type: str = Field(..., min_length=1, max_length=50, description="设备类型")
    department_id: int = Field(..., description="所属科室ID")
    barcode: Optional[str] = Field(None, max_length=100, description="条形码")
    ip_address: Optional[str] = Field(None, max_length=50, description="IP 地址")
    mac_address: Optional[str] = Field(None, max_length=50, description="MAC 地址")
    user_name: Optional[str] = Field(None, max_length=50, description="使用人")
    status: DeviceStatus = Field("unknown", description="在线状态")
    notes: Optional[str] = Field(None, max_length=500, description="备注")
    assign_reason: Optional[str] = Field(None, max_length=200, description="IP 分配原因")


class DeviceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="设备名称")
    device_type: Optional[str] = Field(None, min_length=1, max_length=50, description="设备类型")
    department_id: Optional[int] = Field(None, description="所属科室ID")
    barcode: Optional[str] = Field(None, max_length=100, description="条形码")
    ip_address: Optional[str] = Field(None, max_length=50, description="IP 地址")
    mac_address: Optional[str] = Field(None, max_length=50, description="MAC 地址")
    user_name: Optional[str] = Field(None, max_length=50, description="使用人")
    status: Optional[DeviceStatus] = Field(None, description="在线状态")
    notes: Optional[str] = Field(None, max_length=500, description="备注")
    reason: Optional[str] = Field(None, max_length=200, description="变更原因")


class DeviceOut(BaseModel):
    id: int
    name: str
    device_type: str
    department_id: int
    department_name: Optional[str] = None
    barcode: Optional[str] = None
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    user_name: Optional[str] = None
    status: str
    notes: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class DeviceListParams(PaginationParams):
    department_id: Optional[int] = None
    device_type: Optional[str] = None
    status: Optional[DeviceStatus] = None
    search: Optional[str] = None


# ==================== IP 变更日志 ====================
class IPChangeLogOut(BaseModel):
    id: int
    device_id: Optional[int] = None
    device_barcode: Optional[str] = None
    device_name: Optional[str] = None
    device_type: Optional[str] = None
    department_name: Optional[str] = None
    old_ip: Optional[str] = None
    new_ip: Optional[str] = None
    changed_by: Optional[str] = None
    reason: Optional[str] = None
    changed_at: Optional[str] = None


class IPChangeLogParams(PaginationParams):
    device_id: Optional[int] = None
    barcode: Optional[str] = None
    subnet: Optional[str] = None
    changed_by: Optional[str] = None


# ==================== 审计日志 ====================
class AuditLogOut(BaseModel):
    id: int
    username: Optional[str] = None
    action: str
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: Optional[str] = None


# ==================== 仪表盘 ====================
class DashboardStats(BaseModel):
    total_devices: int
    total_departments: int
    total_subnets: int
    total_ips: int
    free_ips: int
    assigned_ips: int
    reserved_ips: int
    blocked_ips: int
    conflict_ips: int
    online_devices: int
    offline_devices: int
    unknown_devices: int
    devices_by_type: dict
    devices_by_department: List[dict]
    ips_by_status: dict
    subnet_utilization: List[dict]
    recent_changes: List[dict]
    recent_audit_logs: List[dict]


# ==================== Excel ====================
class ExcelImportResponse(BaseModel):
    imported: int
    updated: int
    errors: int
    details: List[dict]
