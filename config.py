import os
import secrets
from typing import List
from pydantic import ConfigDict
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 应用信息
    APP_NAME: str = "医院信息科 IP 地址管理系统"
    APP_VERSION: str = "2.0.0"

    # 数据库
    BASE_DIR: str = os.path.dirname(os.path.abspath(__file__))
    DATABASE_PATH: str = os.path.join(BASE_DIR, "asset_management.db")

    # 服务器
    SERVER_HOST: str = "0.0.0.0"
    SERVER_PORT: int = 8080

    # 安全
    SECRET_KEY: str = secrets.token_urlsafe(32)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    ALGORITHM: str = "HS256"

    # CORS
    CORS_ORIGINS: str = ""

    # 默认管理员
    DEFAULT_ADMIN_USERNAME: str = "admin"
    DEFAULT_ADMIN_PASSWORD: str = "admin123"

    # 业务默认值
    DEVICE_TYPES: List[str] = [
        "电脑",
        "打印机",
        "服务器",
        "路由器",
        "防火墙",
        "交换机",
        "UPS电源",
        "监控设备",
        "投影仪",
        "扫描仪",
        "自助机",
        "PDA",
        "其他",
    ]

    NETWORK_ZONES: List[str] = [
        "内网",
        "外网",
        "医保网",
        "设备网",
        "无线网",
        "管理网",
    ]

    IP_STATUSES: List[str] = [
        "free",
        "assigned",
        "reserved",
        "blocked",
        "conflict",
    ]

    # 业务限制
    MAX_IP_BATCH_SIZE: int = 256
    DEFAULT_PAGE_SIZE: int = 50
    MAX_PAGE_SIZE: int = 500

    model_config = ConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()

# 兼容性导出（旧代码可直接 import）
APP_NAME = settings.APP_NAME
APP_VERSION = settings.APP_VERSION
DATABASE_PATH = settings.DATABASE_PATH
SERVER_HOST = settings.SERVER_HOST
SERVER_PORT = settings.SERVER_PORT
DEVICE_TYPES = settings.DEVICE_TYPES
NETWORK_ZONES = settings.NETWORK_ZONES
IP_STATUSES = settings.IP_STATUSES
