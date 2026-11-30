# USTradingAgents 架构适配稿 1.1

技术方向已确认。本稿修正 Step 1 的基础设施假设，以实际本地模型、认证和迁移记录为依据。真实 PostgreSQL 迁移、供应商联调与生产部署尚未验收。

| 原假设 | 已核实实现 |
| --- | --- |
| public.users | app_users，UUID 主键、email_verified_at |
| 新建 stock_master | 保留原表及 id、market/symbol 联合唯一约束；只追加字段 |
| Cookie 会话 | 原邮箱验证码与 Bearer access/refresh token |
| psycopg | 原 SQLAlchemy AsyncSession、asyncpg、连接池策略 |
| 独立 SQL 建表 | 原 Alembic head j4e5f6g7h8i9 后追加 us20261130_01 |

技术栈：Vue 3 + Vite、FastAPI、PostgreSQL、Redis。API 与 Worker 共用 Python 应用；Worker 直连 PostgreSQL，固定两个执行槽。不引入重型 Agent 框架或额外队列平台。

```mermaid
flowchart TD
    UI["Vue 三页：搜索、报告、历史"] --> API["FastAPI：Bearer、声明、限流、证券校验"]
    API --> C{"有效缓存或在途任务？"}
    C -->|有| RUN["创建私有 run 关联，不扣新生成额度"]
    C -->|无| JOB["事务预留额度，写持久任务"]
    JOB --> PG[("PostgreSQL")]
    PG --> W["Worker：固定工具并发取数"]
    W --> L["确定性指标与一次模型分析"]
    L --> V["Schema、指标引用和证据校验"]
    V --> PG
    W --> E["Redis 阶段事件"]
    PG --> S["提交成功后推送验证章节"]
    E --> S
    S -->|SSE| UI
    RUN --> UI
```

## 数据库

只新增 research_reports 与 analysis_runs 两张业务表。research_reports 兼任持久任务和报告表，保存输入快照、费用预留、版本、缓存 Key、租约与 deadline。analysis_runs 保存私有历史、幂等和额度；user_id 外键指向 app_users.id。security_id 外键直接指向 stock_master.id，不新增第二个证券主键。

stock_master 仅追加 aliases、cik、security_type、verified_at；原 symbol varchar(32) 不缩窄。app_users 仅追加声明接受版本、时间。旧证券数据、主键和已有约束保持不变。

admission_key 用于取数前合并任务；完整 cache_key 包含证据 hash 与版本，用于核验最终缓存。当前 status 同时表达阶段，SSE stage 从它映射，避免重复状态不一致。完成内容只能在有效活跃租约下提交；历史不拼接新报价。

## 源码

```text
backend/app/core/            原数据库、JWT、认证可靠性与配置
backend/app/models/          原账号/主数据，新增 research.py
backend/app/routers/auth.py  原邮箱与 token 接口
backend/app/services/        原邮箱服务及认证限流
backend/app/us_research/     contracts、cache、tools、demo、agent
                            repository、worker、routes
backend/alembic/             原历史与 US 增量迁移
backend/tests/               离线集成与 PostgreSQL 验收
frontend/src/pages/          Home、Analysis、History
frontend/src/stores/auth.js  原 token 持久化与刷新行为
compose.test.yaml            隔离 PostgreSQL 验收环境
source_provenance.json       提取前 hash 与来源边界
```

## 执行和安全

状态 queued → fetching → analyzing → validating → completed / partial / failed。只推真实阶段；报告校验并提交后再推章节。不展示思维链或未验证 token。SSE 可重连与轮询恢复，离开页面不取消任务。

原账号认证契约保持兼容；研究接口统一错误体。每个 run、报告和事件读取都校验当前用户关联。共用报告不含个人账号信息。用户额度和费用预留以 PostgreSQL 为持久事实，Redis 用于请求限流、工具缓存和短期事件；Redis 不可用时拒绝新分析。

价格与财务数字只来自工具。单次模型分析最多一次结构修复，仅生成 summary 和四个固定章节；校验来源、指标引用、长度和禁止的交易内容。真实数据需要许可、配置及联调；演示使用明确标记的固定样本。

每用户每天 3 次新生成、一个进行中任务；每用户每分钟 5 次创建、每 IP 20 次；全站每天 30 次模型调用且最多 2 美元。修复计费，未知调用结果保守预留，不因失败或接管抹掉费用。

三个页面和报告均展示非投资建议（Not Financial Advice）。不加入交易、持仓、监控、DCF、目标价、自由聊天、付费或后台。

## 当前验收边界

完整本地 Vue 源码已在不含环境文件的临时副本成功构建，新三页前端也构建成功。不宣称与线上发布物字节等价。邮箱/Bearer 与演示闭环通过隔离 ASGI 测试，不等于线上登录回归。

初始 001_analysis_schema.sql 已撤回为无变更的弃用提示。真实变更仅以 Alembic 增量迁移为准。当前无法连接 Docker，也没有可运行的本地 PostgreSQL，因此真实迁移和 PostgreSQL 并发验收仍未完成。

详情见根目录 README.md 与 docs/compatibility.md。该版本不是已经通过全部 PRD 验收的生产版本。
