# USTradingAgent

美股证券研究 MVP。Stage 3.5 暗黑界面已部署到 [公网演示站](https://us.aastock.cloud)，main CI 已通过 311 项后端和 38 项浏览器回归，源码可直接克隆构建。根目录 ZIP 是保留的 Step 2 原始交付附件，后续修复以源码目录和 Git 提交为准。

技术栈：Vue 3、Vite、FastAPI、SQLAlchemy AsyncSession、asyncpg、Alembic、PostgreSQL、Redis。认证沿用原工程的邮箱验证码与 Bearer access/refresh token，不新增 Cookie 认证，不使用 psycopg。

默认 `RESEARCH_MODE=demo`：所有报价和财务数字均为固定模拟样本，分析截止时间固定为 2026-11-20；生成时间另行显示，不能把样本称为当前行情。演示不调用金融 API 或模型。隔离测试使用假邮件，公网 Demo 使用 Brevo 发送登录验证码。

## 已实现

* 复用原 `app_users`、JWT、邮箱验证码服务、异步会话与连接池策略。
* 保留 `stock_master.id`、`market/symbol` 联合唯一约束及原字段；只追加 US 所需元数据。
* 两张新增业务表：`research_reports`（任务、快照、缓存、费用预留）和 `analysis_runs`（私有历史、幂等、用户额度）。
* Ticker 预检查、已验证别名映射、证券主数据确认。
* Massive/SEC 固定工具、超时和一次瞬态重试、独立降级、财报期间与实际 accession 来源。
* 确定性指标计算、一次模型分析与最多一次结构修复、严格 Schema 和引用检查。
* 持久任务、两执行槽 Worker、租约续租及旧 token 写入拦截；验证且提交后才发布章节事件。
* 每分钟执行留存清理：到期正文和原始快照写为 SQL NULL，保留尚在 30 天期限内的私有历史；费用日志独立于正文清理，不能重置当天预算。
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

本机执行环境不能创建本地 socket，也不能访问 Docker。真实服务验收放在 GitHub Actions 的临时 PostgreSQL 17、Redis 7 中运行。[最终隔离验收](https://github.com/kaffy811/USTradingAgent/actions/runs/46361584824) 成功：后端 32 项通过、0 跳过，另通过 Chromium 故障恢复和容器部署检查。增量迁移保留旧数据、20 用户合并任务、真实限流和事件回放已验证；完整结果及边界见 `docs/verification.md`。

提供了独立 Compose 测试环境，数据库使用 tmpfs，不挂载生产目录、不暴露数据库端口：

```sh
docker compose -f compose.test.yaml up --build --abort-on-container-exit --exit-code-from tests
docker compose -f compose.test.yaml down
```

该测试要求全新的 `*_test` 数据库，在测试中创建原账号/主数据基础表、插入保留校验记录，再应用增量迁移；检查主键和历史行不变，以及 20 个并发用户只创建一个任务并预留一份额度。测试内的 stamp 仅用于构造这个隔离夹具，绝不能对未知的现有数据库执行。

## 隔离浏览器与容器验收

`.github/workflows/isolated-acceptance.yml` 支持 main push、PR 和手动触发，仓库 token 权限为只读，不注入生产凭据。工作流依次运行真实数据库测试、前端构建、Chromium 浏览器交互与服务故障恢复，以及 Compose 镜像构建和 Caddy 路由检查。

`backend/acceptance/` 只供 CI：邮箱仍走原验证码流程，邮件写入临时私有测试文件供浏览器输入；该文件不上传。Worker 的测试延迟用于在任务执行中制造中断，不进入生产应用。工作流附件包括测试 XML、三页截图和恢复结果 JSON，不包含登录 token、验证码或真实供应商响应。

`compose.acceptance.yaml` 是一次性的部署夹具，使用独立空数据库、模拟邮件和固定演示数据。只绑定本机 4180 端口，数据库和 Redis 不发布端口。**不能拿它初始化或迁移现有数据库。** 正式环境迁移仍按下一节核实 revision、备份及真实模型。

## 接入现有工程

**Step 4 的新美股站使用独立空库，不复制 A 股数据。** 空库执行 `alembic -c alembic.fresh.ini upgrade head`；仅初始化当前四张业务表，不用测试夹具、不用 stamp。原 `alembic.ini` 及下面的旧数据接入步骤仅适用于保留旧数据的环境，两条谱系不能混用。

1. 以原工程备份和实际 Alembic revision 为准。当前已核实的本地原迁移 head 为 `j4e5f6g7h8i9`；US 迁移 `us20261130_01` 在其后追加。
2. 核实真实目标库 revision、表结构和备份，再在隔离副本运行迁移。存在偏差应另写迁移，不能直接 stamp、重建或改名账号/主数据表。
3. 保留原数据库连接、邮箱提供商、JWT 配置的兼容契约，但通过独立环境变量配置；本仓库不包含生产 `.env`、账户数据、密钥或数据库导出。
4. 启动 API：`uvicorn app.main:app --host 127.0.0.1 --port 8000`；启动 Worker：`python -m app.us_research.worker`。Worker 要求直连 PostgreSQL；不通过事务池持有 session advisory lock。
5. 开发前端：`npm run dev`。前端代理 `/api` 到本机 API。只有首页、报告及历史三个业务页面，登录在首页弹层。

## Step 4 演示站部署

见 [部署与恢复操作说明](docs/demo-deployment.md)。`compose.demo.yaml` 提供 API、Worker、PostgreSQL、Redis 和 Caddy 前端，固定关闭真实行情和模型；公网启动前要求真实邮件服务。`deploy/` 包含 HTTPS、私有配置模板、加密异机备份和恢复工具。真实秘密不在仓库中。

公网 HTTPS、真实邮件与暗黑版本已部署；独立 S3 加密备份、第二台 Lightsail 空库恢复、每日备份和系统重启验收均通过。恢复密码独立保管、新版登录后报告/历史复验仍待人工收口。见 [恢复证据](docs/b4-offhost-restore-20261201.md) 和 [阶段 5 准备清单](docs/stage5-readiness-20261201.md)。

## 真实数据启用条件

默认不开启。需要确认数据用于多用户展示、模型处理、缓存与留存的许可；配置 Massive 密钥及实际套餐每日请求上限、SEC 联系邮箱 User-Agent、交易日历依赖、模型名称、密钥和真实费率，然后执行真实供应商验收。缺少条件时关闭真实调用，不伪造数据。

费用按微美元保守预留，每 UTC 日最多 30 次模型调用且最多 2 美元；失败或未知调用不抹掉已预留的外部费用。用户每天最多 3 次新生成，失败释放原日生成额度；缓存及在途加入不扣额度。

真实供应商和模型联调、实际费率核对、正式服务器 HTTPS 与真实邮件投递不在本次隔离验收结论内，真实数据版本仍关闭。原生产前端 31/65 匹配仅作为旧站恢复的独立事项，不阻塞美股三页 MVP。

非投资建议（Not Financial Advice）。
