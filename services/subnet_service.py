import ipaddress
from typing import List, Optional
from datetime import datetime

from config import settings


def parse_cidr(cidr: str) -> ipaddress.IPv4Network:
    """解析 CIDR 字符串为 IPv4Network 对象"""
    return ipaddress.ip_network(cidr, strict=False)


def get_subnet_hosts(
    cidr: str,
    skip_network: bool = True,
    skip_broadcast: bool = True,
) -> List[str]:
    """获取子网内所有可用主机 IP"""
    network = parse_cidr(cidr)
    hosts = []
    for host in network.hosts():
        hosts.append(str(host))
    # network.hosts() 已经排除了网络地址和广播地址（对于 IPv4）
    # 但如果前缀是 /31 或 /32 需要特殊处理，这里忽略极端情况
    return hosts


def ip_in_subnet(ip: str, cidr: str) -> bool:
    """检查 IP 是否属于指定子网"""
    try:
        return ipaddress.ip_address(ip) in parse_cidr(cidr)
    except ValueError:
        return False


def validate_ip_range(start_ip: str, end_ip: str, max_size: int = None):
    """验证并生成 IP 范围列表，返回 (ips, total)"""
    if max_size is None:
        max_size = settings.MAX_IP_BATCH_SIZE
    start = ipaddress.IPv4Address(start_ip)
    end = ipaddress.IPv4Address(end_ip)
    if end < start:
        raise ValueError("结束 IP 不能小于起始 IP")
    total = int(end) - int(start) + 1
    if total > max_size:
        raise ValueError(f"单次导入 IP 数量不能超过 {max_size} 个")
    ips = [str(ipaddress.IPv4Address(i)) for i in range(int(start), int(end) + 1)]
    return ips, total


def calculate_subnet_utilization(
    subnet_id: int,
    cidr: str,
    cursor,
) -> dict:
    """计算子网利用率"""
    try:
        network = parse_cidr(cidr)
        # 可用主机数
        total_hosts = network.num_addresses - 2 if network.prefixlen < 31 else network.num_addresses
        if total_hosts <= 0:
            total_hosts = network.num_addresses
    except ValueError:
        total_hosts = 0

    cursor.execute(
        """
        SELECT status, COUNT(*) as cnt
        FROM ip_addresses
        WHERE subnet = ?
        GROUP BY status
        """,
        [cidr],
    )
    rows = {r["status"]: r["cnt"] for r in cursor.fetchall()}

    free = rows.get("free", 0)
    assigned = rows.get("assigned", 0)
    reserved = rows.get("reserved", 0)
    blocked = rows.get("blocked", 0)
    conflict = rows.get("conflict", 0)
    total_ips = free + assigned + reserved + blocked + conflict

    # 利用率 = (已分配 + 预留 + 禁用) / 总 IP 数
    used = assigned + reserved + blocked + conflict
    utilization_rate = round(used / total_hosts * 100, 2) if total_hosts > 0 else 0.0

    return {
        "subnet_id": subnet_id,
        "total_hosts": total_hosts,
        "total_ips": total_ips,
        "free_ips": free,
        "assigned_ips": assigned,
        "reserved_ips": reserved,
        "blocked_ips": blocked,
        "conflict_ips": conflict,
        "utilization_rate": utilization_rate,
    }


def generate_ips_for_subnet(
    subnet_id: int,
    cursor,
    skip_network: bool = True,
    skip_broadcast: bool = True,
    created_by: Optional[str] = None,
) -> dict:
    """为子网生成 IP 地址池"""
    cursor.execute("SELECT cidr FROM subnets WHERE id=?", [subnet_id])
    row = cursor.fetchone()
    if not row:
        raise ValueError("子网不存在")

    cidr = row["cidr"]
    network = parse_cidr(cidr)

    # 限制最大网段
    if network.num_addresses > settings.MAX_IP_BATCH_SIZE:
        raise ValueError(f"网段过大，仅支持 /{32 - (settings.MAX_IP_BATCH_SIZE - 1).bit_length()} 及以上")

    hosts = get_subnet_hosts(cidr, skip_network, skip_broadcast)
    now = datetime.now().isoformat()
    inserted = 0
    existed = 0

    for ip in hosts:
        try:
            cursor.execute(
                "INSERT INTO ip_addresses (ip_address, subnet, status, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                [ip, cidr, "free", created_by, now, now],
            )
            inserted += 1
        except Exception as e:
            if "UNIQUE" in str(e):
                existed += 1
            else:
                raise

    return {
        "subnet_id": subnet_id,
        "generated": inserted,
        "existed": existed,
        "total": len(hosts),
    }
