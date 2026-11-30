# USTradingAgents Step 1：架构与数据库设计

状态：设计评审稿。只完成 Step 1，尚未实现数据工具、Agent、API 和前端，也未向数据库执行 SQL。

依据：《USTradingAgents_MVP_PRD.md》1.0。用户本次 Input PRD 正文为空，采用此前已保存的完整 PRD。该 PRD 明确指定复用盘晓工程与单机部署，因此不采用请求中作为示例列出的 Next.js、Supabase 和 Vercel。

## 1. 技术选型与交付边界

| 层 | 选择 | 职责 |
| --- | --- | --- |
| Web | Vue 3、TypeScript、Vite、Vue Router | 三个页面；登录与声明均为弹层 |
| API | FastAPI、Pydantic、psycopg、httpx | 认证接入、权限、校验、缓存查询、任务创建、SSE |
| Worker | 同一 Python 镜像，不同启动命令 | PostgreSQL 取任务；全站两个执行槽；不依附浏览器连接 |
| 数据库 | PostgreSQL 17 | 持久任务、报告、用户请求历史、额度与费用审计 |
| Redis | 复用现有兼容版本，使用 Lua 与 Streams | 原子限流、工具缓存、报告索引、短期事件回放 |
| 模型 | 一家供应商的原生严格 JSON Schema 接口 | 一次综合分析，最多一次结构修复；部署配置模型与实际费率 |
| 数据 | Massive 候选接口、SEC 官方接口 | 行情及新闻、申报及结构化财务；真实用途授权是接入前提 |
| 部署 | 单机 Docker Compose、Caddy | HTTPS、同域静态资源与 API 反向代理；PostgreSQL、Redis 仅内网 |

当前工作目录仅发现 PRD，未发现可构建的 Vue 或 FastAPI 工程。以上是目标结构，不能据此声称已经复用现有登录或完成源码构建。认证集成前须读取盘晓源码和真实 users 表；不重新开发账号系统。

不开发：交易、券商连接、持仓、监控通知、DCF、目标价、评级、自由聊天、向量库、付费或管理后台。同行对比为 P1，本次不实现。

## 2. 系统数据流

```mermaid
flowchart TD
    U["Vue 三个页面"] --> A["FastAPI：登录、声明、限流、证券校验"]
    A --> C{"有效完成缓存？"}
    C -->|命中| H["记录用户 run，返回已有报告"]
    C -->|未命中| Q["合并在途任务或预留额度，创建持久任务"]
    Q --> P[("PostgreSQL")]
    P --> W["Worker：最多并发 2"]
    W --> T["并发取数：Massive、SEC"]
    T --> V["确定性计算、输入快照、证据缓存检查"]
    V --> L["一次 LLM 分析，最多一次修复"]
    L --> S["校验 Schema、来源、指标引用"]
    S --> P
    W --> R[("Redis：缓存、限流、阶段事件")]
    P --> A
    R --> A
    A -->|"SSE：状态与已验证章节"| U
    H --> U
```

图中为主路径；Worker 若核对证据后找到有效报告，直接复用，跳过 LLM。缓存路径只在身份、输入缓存及新鲜度检查均有效时零外部调用；过期缓存不算命中。

API 与 Worker 不跨越长事务等待金融接口或 LLM。PostgreSQL 只在任务认领、额度预留、费用预留及结果提交时使用短事务。

## 3. 三个页面与五个业务接口

| 页面 | 路由 | 关键行为 |
| --- | --- | --- |
| 首页 | `/` | Ticker；AAPL/NVDA 示例；登录与首次声明弹层；显示剩余额度 |
| 报告 | `/analysis/:runId` | 真实阶段、模块状态、最多 120 根日 K、财务卡、四章 Markdown、来源与缺失说明 |
| 历史 | `/history` | 只读当前用户 run；倒序游标分页；重试列表不会生成新报告 |

保留 PRD 五个接口：`POST /api/analysis/runs`、`GET /api/analysis/runs/{run_id}`、对应 `/events`、`GET /api/reports/{report_id}`、`GET /api/history`。认证 API 由原工程提供。

前端携带同域安全 HttpOnly 会话 cookie；写请求校验 Origin 并沿用现有 CSRF 机制。API 从认证上下文确定 user_id，不接受客户端指定用户身份。SSE 与报告读取必须通过当前用户 analysis_runs 关联鉴权，不能直接订阅任意 report_id。代理关闭 SSE 缓冲；每 15 秒心跳。

## 4. 目录结构

以下为计划结构，Step 1 不创建空壳业务代码。

```text
USTradingAgents/
  frontend/
    src/
      pages/Home.vue
      pages/Analysis.vue
      pages/History.vue
      components/Disclaimer.vue
      components/ReportSections.vue
      components/MetricCards.vue
      components/PriceChart.vue
      api.ts
      router.ts
      App.vue
  backend/
    app/
      main.py
      routes.py
      auth.py
      config.py
      db.py
      schemas.py
      cache.py
      limits.py
      tools.py
      agent.py
      worker.py
      constants.py
    migrations/001_analysis.sql
    Dockerfile
  compose.yaml
  Caddyfile
  .env.example
  deliverables/
    USTradingAgents_Step1_Architecture.md
    001_analysis_schema.sql
```

API 与 Worker 共用 app；不用 Celery、LangGraph 或微服务。工具先集中 tools.py，出现明确维护需求再拆分。constants.py 固定声明版本、文案及阶段文案，不让模型生成。

## 5. 数据库 Schema

完整 SQL：同目录 `001_analysis_schema.sql`。SQL 为一次性评审草案，依赖现有 `public.users(id uuid)`，缺少该表则主动报错并回滚。真实用户 ID 类型、schema、stock_master 表结构尚未核实，接入时须据实修改；不得在现有生产库直接试跑。

| 对象 | 用途 | 关键约束 |
| --- | --- | --- |
| users，复用 | 邮箱认证与声明接受记录 | 仅追加声明版本、时间；邮箱验证仍由原认证负责 |
| stock_master，复用或最小适配 | 持久证券身份及别名、CIK | security_id 为主键；CIK 不作为证券唯一键 |
| research_reports | 唯一持久任务表，同时存报告快照与缓存 | 在途合并、租约、总时限、输入及输出 JSON、保留期限 |
| analysis_runs | 当前用户请求与历史，同一报告可关联多用户 | `(user_id,idempotency_key)` 唯一；发起用户预留，加入者不扣额度 |

仅两张新增业务表。主数据与账号是 PRD 明确要求的既有依赖，不能为满足“两表”而删除。无需额外 history、queue、events、rate_limit SQL 表。

### 5.1 报告任务与缓存

状态为 queued → fetching → analyzing → validating → completed / partial / failed。status 为事实状态；stage 与之保持一致，模块状态在 source_status_jsonb；不虚构进度百分比。

两个 Key 的目的不同：

1. admission_key：取数前合并刷新任务，包含证券、交易时段、UTC 时间桶、版本与 live/demo 模式。它不是完成报告的有效性证明。
2. cache_key：使用 PRD 完整格式，包含归一化 evidence_hash、证券、session_date、UTC 15 分钟桶、模型、提示词及 Schema 版本。拿到快照后才确定。

PRD 要求在创建 run 后由 Worker 取数，但完整缓存 Key 又依赖取数结果。增加 admission_key 是为衔接这两者，避免在首页等待整套取数。两个在途部分唯一索引分别防止刷新请求重复和同证据重复生成。不同 admission_key 最终得到相同 cache_key 时，先通过数据库冲突合并关联，再调用 LLM。

命中完成报告时创建用户自己的 run，cache_hit=true，不调用 LLM、不扣生成额度。Worker 若取数后命中，则将原 run 关联有效报告并释放预留；中间任务在同事务内终结，不留下永久排队记录。在途加入的 cache_hit=false，quota_state=not_charged。

缓存必须同时满足 expires_at、retain_until、输入依赖及版本有效；Redis 索引遗失时回查 PostgreSQL。盘中最多 15 分钟，闭市最多 1 小时，partial 最多 5 分钟；取输入期限与授权期限的最小值。

“发现新披露立即失效”指下一次请求中的缓存/轻量元数据检查发现变化；本 MVP 不增加持续扫描器，因此不承诺在无请求时主动发现。元数据或输入过期时走刷新路径，不把金融 API 调用伪称为完成缓存命中。不能在不检查上游的前提下保证新闻绝对最新。

### 5.2 幂等、额度与权限

POST 顺序：认证与声明 → Redis 用户/IP 限流 → 查幂等请求 → 输入及证券身份 → 用户行锁下检查进行中任务 → 完成缓存/在途关联 → 新任务额度预留。幂等重放返回原 run，不再扣生成额度；同 Key 换请求体返回 409。无效证券不预留生成额度。

用户行锁串行化该用户的创建操作，在事务内查询 runs 所关联的活跃 reports，保证最多一个进行中分析。相同幂等请求直接返回；同股票可复用该用户活跃 run；不同股票且已有活跃请求返回明确冲突，不再排第二个用户任务。

每 UTC 日 reserved + settled 最多 3。analysis_runs 是持久额度依据；quota_date 记录原预留日，跨午夜失败仍释放原日额度。成功和 partial 结算，最终失败释放；加入者始终不收费。用户额度检查和新 run、report 插入同事务提交，冲突回滚不会残留预留。

全站每日 30 次模型调用且最多 2 美元，两项都含结构修复。费用以整数微美元记录，实际费率必须配置。使用一个固定的 PostgreSQL 事务 advisory lock 串行化费用检查与预留，持久记录放在 research_reports.token_usage_jsonb.calls；提交预留后才发请求，返回后再短事务结算。调用跨 UTC 日按发起日归属。未知调用结果保守占用费用和次数，接管不能抹掉旧记录。Redis 可以缓存这些计数，但不得成为崩溃后自动清零的唯一预算账本。此规模每日最多 30 次，不需额外账本表。

所有 GET 先校验 user_id 与 run 关联，返回报告时也检查留存期限。共用报告中不放邮箱、个人历史或用户偏好。数据库仅后端内网访问，前端没有数据库密钥；此设计不是供浏览器直接使用的 Supabase 公共 schema。

### 5.3 Worker 与恢复

单 Worker 服务固定两个执行槽，不水平扩容。使用 `FOR UPDATE SKIP LOCKED` 短事务认领，不能靠 Redis 锁替代持久任务事实。每 10 秒续租，租约 45 秒；attempt 从 0 开始，首次领取为 1，最多接管到 2。

排队截止为 created_at + 60 秒；首次领取设置 started_at 与 deadline_at=min(started_at+120秒,created_at+180秒)。接管沿用原 deadline，不重新给 120 秒。续租、数据保存、费用记录及结果提交都校验当前 lease_token；到期租约不可继续提交，旧 Worker 不能覆盖新结果。

接管前确认原执行槽已停止或进程已退出；本单机版本不启动第二个并行 Worker 来抢仍可能在外部调用中的旧任务。不能确认外部调用结果时按已尝试记账，且未验证原调用已结束前不发重复调用。额度不足或剩余时限不足就明确失败，不追求假定的恰好一次外部调用。

阶段事件写 Redis Stream，使用 Redis Stream ID 作为 SSE id/after_event_id，data.sequence 为另行递增数值；不能把整数直接误当成 Stream ID。事件建议保留 1 小时，完成/失败后也保留同一短期回放窗口。最终报告先校验、持久化并提交，再发 section_ready、report_ready。Redis 写事件失败不撤销已持久成功状态，重连读取数据库快照恢复；事件丢失不能触发重新生成。

客户端按 1、2、5 秒重连三次，仍失败则每 5 秒 GET 状态；离开页面不取消任务。Worker 自带短周期恢复和留存清理循环，不新增监控调度器。

### 5.4 缓存到期与留存清理

expires_at 只决定能否复用，不决定用户能否阅读历史。retain_until 是授权与个人历史保留期的上界；输入各模块如有更短许可期，则在该模块的快照元数据保存独立 retain_until，最短期限也约束整体报告。

30 天内的历史可指向过期但仍允许保存的快照，并明确显示原分析时点。授权先到期时，清空 report_jsonb、data_snapshot_jsonb、source_status_jsonb，设置 purged_at，仅保留不受相同许可限制的最少状态记录，历史显示“记录已过期”。若授权也限制标识信息，应进一步清理对应字段/记录；不假定 tombstone 永久可留。

analysis_runs 最长 30 天后删除。清理时保留当日预算审计所需最少字段直到结算完成，敏感/授权内容仍按更短期限清空；没有 run 引用且预算审计已结束的 reports 可删除。stock_master 也遵循供应商保存许可。历史读取绝不自动付费重建。

## 6. Redis 记录与故障行为

| Key/用途 | 策略 |
| --- | --- |
| rl:user:{id}:{UTC分钟} | Lua 原子计数与到期；每分钟最多 5 次创建请求 |
| rl:ip:{HMAC(IP)}:{UTC分钟} | 每分钟最多 20 次；只信任配置的代理；不保存明文 IP |
| secmeta / quote / bars / filings / facts / news | 遵循 PRD 各自 Key、期限、来源状态；不得用 failed 代替空数据 |
| report:{完整 Key} | 仅 report_id 索引；有效期限不超过 PostgreSQL expires_at |
| events:{report_id} | 短期 Streams；API 鉴权后将共享事件映射到当前用户 run |
| sec:rate | 全站 SEC 请求总速率最多每秒 5 次，所有 Worker 槽共用 |

Redis 不可用：暂停新创建与新的真实外部调用，返回 503；已持久报告、历史和任务状态仍能读取。已在飞调用可收尾并保存，停止新增调用直到限速状态恢复。Redis 重启后，分钟防刷计数在当前窗口结束前保守关闭创建，预算从 PostgreSQL 恢复；不把丢失计数视为无限额度。开启持久化并禁止额度/限流键被内存淘汰。

## 7. 数据与模型边界

报价、日线、财务卡及确定性指标由工具产生；LLM 只输出 summary 与固定四章 sections。额外属性禁用；每章最多 500 个中文字符；核验 metric_refs、evidence_ids 与不允许的交易指令；缺失为 null。Markdown 禁原始 HTML，只允许安全来源链接。

行情不可用，或财报与新闻均无有效内容，均不调用 LLM。新闻空结果与接口失败区别记录。未验证模型 token 不进入 SSE；仅真实阶段和最终验证章节流式呈现。全局页脚、首次弹层、报告顶部使用后端/前端常量文案，包含“非投资建议（Not Financial Advice）”。

单源请求最长 8 秒，取数总计 25 秒，LLM 70 秒，结构修复 15 秒，总执行以 120 秒剩余期限为准；取数和重试包含在每任务最多 12 次上游 HTTP 尝试中。模型调用次数另计。详细工具及降级代码留到 Step 2。

## 8. 本步检查与后续入口

本步交付设计与 SQL；不执行数据库迁移、不部署、不进入 Step 2。SQL 的 CHECK 和索引不等于已完成 Worker、权限和预算逻辑；这些事务规则必须在后续代码中实现并做并发与恢复验证。

先确认本架构，再接入现有 Vue/FastAPI/认证源码，核实 users 主键类型与已有 stock_master，调整迁移后进入 Step 2。没有数据授权时仅使用标注演示数据的固定样本。

技术依据：

* PostgreSQL 17 SELECT： https://www.postgresql.org/docs/17/sql-select.html
* PostgreSQL 17 部分索引： https://www.postgresql.org/docs/17/indexes-partial.html
* Redis INCR 与 Lua 原子限流： https://redis.io/docs/latest/commands/incr/
