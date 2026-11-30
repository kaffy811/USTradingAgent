# USTradingAgent

美股证券研究 MVP。当前是 Step 2 的源码接入、兼容迁移、Tools/Agent 与最小演示集成版本。

技术栈：Vue 3、Vite、FastAPI、SQLAlchemy AsyncSession、asyncpg、Alembic、PostgreSQL、Redis。认证沿用原工程的邮箱验证码与 Bearer access/refresh token，不新增 Cookie 认证，不使用 psycopg。

默认 `RESEARCH_MODE=demo`：所有报价和财务数字均为固定模拟样本，分析截止时间固定为 2026-11-20；生成时间另行显示，不能把样本称为当前行情。演示不调用金融 API 或模型，不发送真实邮件。

## 已实现

* 复用原 `app_users`、JWT、邮箱验证码服务、异步会话与连接池策略。
* 保留 `stock_master.id`、`market/symbol` 联合唯一约束及原字段；只追加 US 所需元数据。
* 两张新增业务表：`research_reports`（任务、快照、缓存、费用预留）和 `analysis_runs`（私有历史、幂等、用户额度）。
* Ticker 预检查、已验证别名映射、证券主数据确认。
* Massive/SEC 固定工具、超时和一次瞬态重试、独立降级、财报期间与实际 accession 来源。
* 确定性指标计算、一次模型分析与最多一次结构修复、严格 Schema 和引用检查。
* 持久任务、两执行槽 Worker、租约续租及旧 token 写入拦截；验证且提交后才发布章节事件。
* 同域三页演示界面：搜索、报告、历史；Bearer fetch SSE、重连及轮询恢复；固定免责声明。

## 本机校验

在有相应依赖的环境中：

```sh
cd backend
python -m pip install '.[test,live]'
python -m pytest -q
cd ../frontend
npm ci
npm run build
```

测试默认不访问生产数据库、真实邮件或模型。SQLite 只用于离线测试，不是生产数据库降级选项。完整原 Vue 源码另在临时副本成功构建；当前 `frontend/` 是从可构建基线收敛的三页版本，不是对线上发布文件字节等价的声明。

## PostgreSQL 验收

当前主机未能连接 Docker，也未找到可运行的本地 PostgreSQL。**真实 PostgreSQL 迁移及 20 用户并发测试仍待执行；不能将离线成功解释为可直接上线。**

提供了独立 Compose 测试环境，数据库使用 tmpfs，不挂载生产目录、不暴露数据库端口：

```sh
docker compose -f compose.test.yaml up --build --abort-on-container-exit --exit-code-from tests
docker compose -f compose.test.yaml down
```

该测试要求全新的 `*_test` 数据库，在测试中创建原账号/主数据基础表、插入保留校验记录，再应用增量迁移；检查主键和历史行不变，以及 20 个并发用户只创建一个任务并预留一份额度。测试内的 stamp 仅用于构造这个隔离夹具，绝不能对未知的现有数据库执行。

## 接入现有工程

1. 以原工程备份和实际 Alembic revision 为准。当前已核实的本地原迁移 head 为 `j4e5f6g7h8i9`；US 迁移 `us20261130_01` 在其后追加。
2. 核实真实目标库 revision、表结构和备份，再在隔离副本运行迁移。存在偏差应另写迁移，不能直接 stamp、重建或改名账号/主数据表。
3. 保留原数据库连接、邮箱提供商、JWT 配置的兼容契约，但通过独立环境变量配置；本仓库不包含生产 `.env`、账户数据、密钥或数据库导出。
4. 启动 API：`uvicorn app.main:app --host 127.0.0.1 --port 8000`；启动 Worker：`python -m app.us_research.worker`。Worker 要求直连 PostgreSQL；不通过事务池持有 session advisory lock。
5. 开发前端：`npm run dev`。前端代理 `/api` 到本机 API。只有首页、报告及历史三个业务页面，登录在首页弹层。

## 真实数据启用条件

默认不开启。需要确认数据用于多用户展示、模型处理、缓存与留存的许可；配置 Massive 密钥及实际套餐每日请求上限、SEC 联系邮箱 User-Agent、交易日历依赖、模型名称、密钥和真实费率，然后执行真实供应商验收。缺少条件时关闭真实调用，不伪造数据。

费用按微美元保守预留，每 UTC 日最多 30 次模型调用且最多 2 美元；失败或未知调用不抹掉已预留的外部费用。用户每天最多 3 次新生成，失败释放原日生成额度；缓存及在途加入不扣额度。

还未完成：原生产前端源码完整恢复（65 个发布产物仅 31 个匹配）、生产部署与 Caddy 配置、真实供应商联调、真实 PostgreSQL 验收、生产级完整前端交互验收，以及留存清理任务和 Redis 重启窗口恢复。当前代码不能作为已通过全部 PRD 验收的发布版本。

非投资建议（Not Financial Advice）。
