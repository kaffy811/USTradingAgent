# Step 2 兼容性记录

原源码位置经本机确认，来源仓库为 `kaffy811/AStockTradingAgents`。本地 Git HEAD 为 `e457475a99acd7c6d475d27abb379854fc741206`，包含大量未提交修改，因此 HEAD 不能单独代表本次提取内容。提取前文件 SHA256 保存在根目录 `source_provenance.json`。

| 原实现 | 本次处理 |
| --- | --- |
| User.__tablename__ = app_users；UUID id；email_verified_at | 保留。新增两列声明接受记录，研究历史外键指向 app_users.id |
| stock_master.id；market/symbol 联合唯一；symbol varchar(32) | 保留，不缩窄字段，不重建表，不修改既有行的证券代码与主键 |
| Bearer access/refresh token；邮箱挑战与一次性验证码 | 复用原实现；只接出邮箱、refresh、me 路由；不加入 Google 页面或 Cookie 会话 |
| SQLAlchemy AsyncSessionLocal、get_db、asyncpg、连接池策略 | 复用；API 和 Worker 各自使用短事务；不引入 psycopg |
| 原 Alembic migration head j4e5f6g7h8i9 | 保留全部迁移历史，新 revision us20261130_01 追加其后 |
| 本地完整 Vue 源码 | 临时副本构建成功：978 modules。按原公开构建配置再次构建后，对 e84 发布清单的 65 个产物，31 个匹配、1 个内容不同、33 个预期文件名未产生；原生产等价源码恢复未完成 |

必要改动：

* 原 runtime AuthPrincipal 未传递 email_verified，导致 me 接口无法正确显示验证状态；现在传递原 email_verified_at 的布尔结果。
* FakeEmailSender 仍可供隔离测试捕获验证码，但不再把验证码或邮箱写入日志。
* 数据库 create_all 默认关闭，目标环境依靠 Alembic，不在 API 启动时擅自创建或迁移表。
* 初始独立 SQL 草案已撤回为无变更提示；真实变更仅以 Alembic 增量迁移为准。
* Alembic autogenerate 限定到复用基础表和 US 业务表，忽略不在当前应用模型中的旧表、旧字段，防止把未接入的旧模块误识别为待删除对象。新迁移仍须人工核对。

完整原项目的无关研究、聊天、持仓和管理后台模块没有接入本 MVP。保留原迁移历史用于识别和衔接既有环境，不表示新增这些产品功能。

## 验收边界

离线集成测试使用原邮箱服务及 JWT 签名逻辑、隔离 SQLite 和测试 Redis 替身，通过真实 ASGI 路由走完流程。没有用伪造 token 跳过认证。它能验证接口行为与流程，不验证 PostgreSQL 行锁、部分唯一索引和真实 Redis Lua 的并发语义。

`test_postgres_migration.py` 承担真实 PostgreSQL 的迁移和 20 用户并发验证，只有明确提供全新隔离测试库才运行。Step 3 已在 GitHub Actions 的临时 PostgreSQL 17 中执行，通过保留数据和并发合并检查；留存清理、租约恢复也加入同一真实数据库用例。真实 Redis Lua、验证码竞争和事件游标检查另由 `test_redis_real.py` 验证。详细执行结果以 `docs/verification.md` 为准。没有接触线上数据库或发送真实邮件。

前端原发布清单比对详情在 `docs/frontend_release_comparison.json`。该比对使用本机已有 e84 发布清单，不是此次重新从线上服务器取证。当前三页 MVP 来自可构建本地基线，不能替代原生产源码的完整恢复证明。

按本轮确认，旧站恢复作为独立事项保留；美股前端以独立源码构建和浏览器验收为准，不要求旧产物达到 65/65 匹配。Step 3 没有增加监控、持仓或交易功能。
