# 开发规范

## 项目架构

本项目采用分层架构：

- **路由层（main.py）**：只负责 HTTP 请求处理、参数校验、依赖注入
- **业务逻辑层（services/）**：包含核心领域逻辑
- **数据访问层（database.py / services）**：通过 SQL 直接操作 SQLite
- **模型层（models.py）**：Pydantic 请求/响应模型

## 代码规范

1. 后端使用同步 SQLite（`sqlite3`），不引入 ORM
2. 所有路由参数使用 Pydantic 模型校验
3. 管理员操作使用 `Depends(require_admin)` 保护
4. 认证接口使用 `Depends(get_current_user)`
5. 业务错误抛出 `ValueError`，由路由层转换为 `HTTPException`
6. 所有数据库连接必须在使用后关闭

## 数据库约定

- 表名使用小写复数形式：`devices`, `ip_addresses`, `subnets`
- 时间戳字段：`created_at`, `updated_at`
- 状态字段使用英文小写：`free`, `assigned`, `reserved`, `blocked`, `conflict`
- 外键字段命名：`{table}_id`

## 测试规范

- 测试文件放在 `tests/` 目录
- 使用 `pytest` 运行
- 使用 `TestClient` 进行接口测试
- 每个测试通过 `test_db` fixture 获得干净的数据库状态

## 修改注意事项

- 修改数据库 schema 后，需同步更新 `database.py` 和 `models.py`
- 修改配置项后，需同步更新 `README.md` 的环境变量表格
- 新增 API 端点后，需在前端 `static/js/app.js` 中添加对应调用
- 不要提交 `asset_management.db`、日志文件或 `__pycache__`

## 安全底线

- 禁止在代码中硬编码密码
- 禁止返回原始异常堆栈给客户端
- 所有管理操作必须记录审计日志
