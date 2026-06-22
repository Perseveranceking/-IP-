# 医院信息科 IP 地址管理系统

一个面向医院信息科的 IP 地址管理软件，支持子网管理、IP 分配与回收、设备关联、审计日志、Excel 导入导出等功能。

## 技术栈

- 后端：FastAPI + SQLite
- 前端：原生 JavaScript SPA
- 认证：JWT + bcrypt
- 测试：pytest + FastAPI TestClient

## 功能特性

- **子网管理**：支持 CIDR 格式子网，可按 VLAN、网络区域、科室分类
- **IP 地址池**：自动生成网段 IP，支持批量导入
- **IP 状态管理**：空闲 / 已分配 / 已预留 / 已禁用 / 冲突
- **设备管理**：记录设备信息并关联 IP 地址
- **审计日志**：记录 IP 变更和关键操作
- **Excel 导入导出**：方便数据交接和盘点
- **扫码查询**：支持扫描设备条形码查询信息
- **权限控制**：管理员和普通用户角色分离

## 快速开始

### 1. 克隆并进入项目

```bash
cd 信息科资产管理系统
```

### 2. 创建虚拟环境并安装依赖

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. 配置环境变量（可选）

```bash
export DEFAULT_ADMIN_USERNAME=admin
export DEFAULT_ADMIN_PASSWORD=your_secure_password
export SECRET_KEY=your_random_secret_key
export SERVER_PORT=8080
```

### 4. 启动服务

```bash
python main.py
```

或使用启动脚本：

```bash
./start.sh        # Linux/macOS
start.bat         # Windows
```

### 5. 访问系统

打开浏览器访问 http://localhost:8080

默认管理员账号：`admin / admin123`（生产环境请务必修改）

## 配置说明

| 环境变量 | 默认值 | 说明 |
|---------|--------|------|
| `DATABASE_PATH` | `asset_management.db` | SQLite 数据库路径 |
| `SECRET_KEY` | 随机生成 | JWT 签名密钥 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 480 | Token 过期时间（分钟） |
| `CORS_ORIGINS` | `*` | CORS 允许来源，多个用逗号分隔 |
| `SERVER_HOST` | `0.0.0.0` | 服务器监听地址 |
| `SERVER_PORT` | `8080` | 服务器端口 |
| `DEFAULT_ADMIN_USERNAME` | `admin` | 默认管理员用户名 |
| `DEFAULT_ADMIN_PASSWORD` | `admin123` | 默认管理员密码 |

## Docker 部署

```bash
docker build -t hospital-ip-manager .
docker run -d -p 8080:8080 -e SECRET_KEY=your_secret_key hospital-ip-manager
```

注意：Docker 运行时应挂载卷持久化 SQLite 数据库文件。

## 运行测试

```bash
pytest -v
```

## 项目结构

```
.
├── main.py              # FastAPI 路由入口
├── auth.py              # JWT 认证与密码工具
├── config.py            # 配置管理
├── database.py          # 数据库初始化与连接
├── models.py            # Pydantic 模型
├── services/            # 业务逻辑层
│   ├── ip_service.py
│   ├── subnet_service.py
│   ├── device_service.py
│   └── audit_service.py
├── static/              # 前端静态资源
│   ├── index.html
│   ├── css/
│   └── js/
├── tests/               # 测试用例
├── Dockerfile
├── start.sh
└── start.bat
```

## 安全建议

1. 生产环境必须设置强随机的 `SECRET_KEY`
2. 修改默认管理员密码
3. 限制 `CORS_ORIGINS` 为实际前端域名
4. 使用 HTTPS 部署
5. 定期备份 SQLite 数据库文件

## 许可证

MIT
