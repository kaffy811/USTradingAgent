# 美股 AI 股票分析 Agent 系统 MVP PRD

版本：1.0｜适用：1 名全栈开发者｜交付：响应式 Web｜优先级：P0 必做 / P1 视进度选做。

本版以最新任务为准，先验证“输入代码后，用户能否快速获得有证据的研究报告”。此前讨论的自动暴跌监控、独立内在价值模型、持仓接入和持续投资 Agent 暂缓，不纳入本版验收。数据接入、报告结构和任务记录保留后续复用空间，不提前开发通用平台。

## 1. MVP 范围与边界

### 1.1 核心闭环与实现约束

| 优先级 | 需求 | 可编码边界与完成条件 |
| --- | --- | --- |
| P0 必做 | 输入 Ticker → 校验证券身份 → 获取行情、财报、新闻 → 生成报告 → 展示来源与免责声明 → 保存历史 | 成功返回一个固定 Schema 的报告；部分数据缺失明确展示；不输出买卖指令 |
| P0 必做 | 覆盖美国主要交易所活跃挂牌的普通股 | 证券主数据确认市场、交易所、证券类型与发行人；有效证券不因财报缺失被误报为无效代码。ETF、基金、期权、加密货币、OTC 和退市证券暂不支持 |
| P0 必做 | 免费官方财报 + 已获相应用途授权的行情、新闻接口 | 行情目标约 15 分钟延迟；无法取得授权时，不开放公共真实数据版本。开发环境使用标明“演示数据”的固定样本 |
| P0 必做 | 并发数据工具 + 单次综合 LLM 分析 | 四个现有研究方向收敛为固定章节；复用数据工具、校验、报告与任务机制，不默认运行四次独立 LLM。最多额外一次结构修复 |
| P0 必做 | 复用盘晓工程基础 | Vue 3、FastAPI、PostgreSQL、Redis、SSE、操作鉴权。前端先验证可从源码构建；API 与 Worker 共用镜像、使用不同启动命令 |
| P0 必做 | 最小部署 | 复用已确认的单机 Docker Compose：Caddy、前端、API、Worker、PostgreSQL、Redis。持久任务使用 PostgreSQL；复用 Redis 状态与事件回放。首版不新增持续监控调度器 |
| P1 视进度选做 | 同行对比 | 仅在基础闭环通过验收后加入；不依赖新行业分类平台，不影响 P0 上线 |

### 1.2 首版绝对不做

以下均为 **P0 必做的范围约束**，不因开发过程顺手实现而加入：

| 优先级 | 排除项 |
| --- | --- |
| P0 必做 | 实时盘口、逐笔行情、WebSocket 高频推送、盘前盘后交易信号 |
| P0 必做 | 自动买卖、下单或撤单接口、资金划转、交易权限申请 |
| P0 必做 | 券商账户连接、交易 CSV 导入、复杂 Portfolio 管理、税务与收益归因 |
| P0 必做 | 持续暴跌扫描、价格或价值主动通知、邮件预警、策略回测 |
| P0 必做 | 独立 DCF 引擎、目标价、买卖评级、个性化仓位或交易时机建议 |
| P0 必做 | 自由聊天型 Copilot、长期用户画像、多语言切换、社交社区、管理后台、付费订阅 |
| P0 必做 | 全量财报 PDF/OCR/向量库工程；首版仅使用结构化财务与有来源的短文本 |

### 1.3 账号与防刷

| 优先级 | 规则 | 实现 |
| --- | --- | --- |
| P0 必做 | 复用已验证邮箱登录；分析、报告、历史都要求登录 | 不开放匿名生成；不增加 Google 登录。登录为首页内弹层，不增加第四个页面 |
| P0 必做 | 每用户每天最多 3 次新生成；同用户最多 1 个进行中的分析请求 | 按 UTC 日期计数，响应返回重置时间。命中完成缓存或加入已有同股票任务不扣生成额度 |
| P0 必做 | 创建分析每用户 5 次/分钟，每 IP 20 次/分钟 | Redis 原子计数；可信代理名单之外忽略转发 IP。额度不足返回 429 和 Retry-After |
| P0 必做 | 全站同时最多 2 个生成任务 | Worker 并发设为 2；其余排队。该数值为初始限制，依据实测调整 |
| P0 必做 | 幂等与费用预留 | 点击生成时创建 UUID Idempotency-Key；同用户同 Key 重复请求返回原 run_id，不重复调用或扣费 |
| P0 必做 | 新生成先原子预留额度，成功或部分成功后结算；最终失败释放 | 加入共享任务不产生第二笔预留。账号额度释放不代表外部 API 已花费用退回 |
| P0 必做 | Redis 限流不可用时暂停创建新分析 | 返回 503，不绕过成本控制；已保存报告和历史仍可读取 |

## 2. Agent 工作流与数据源规范

### 2.1 输入校验与错误文案

P0 必做：前端与后端都执行 trim 和 ASCII 大写转换；后端为最终裁决方。` aapl ` 规范为 `AAPL`。格式仅是预检查，不能据此认定证券存在。

P0 必做：格式使用 `^[A-Z]{1,5}(?:[.-][A-Z]{1,2})?$`，输入长度最多 8 个字符。`BRK.B` 可通过；`BRK-B` 仅通过主数据中的别名映射转换，不全局替换符号。有效但超出首版格式或证券范围的代码返回明确的暂不支持提示。

| 优先级 | 情况 | HTTP / error_code | 精确提示 |
| --- | --- | --- | --- |
| P0 必做 | 空输入 | 422 / TICKER_REQUIRED | 请输入美股代码，例如 AAPL 或 NVDA。 |
| P0 必做 | 明确的其他市场格式，如 600519、0700.HK | 422 / UNSUPPORTED_MARKET | 首版仅支持美国交易所挂牌股票，请输入美股代码。 |
| P0 必做 | 其他格式错误或超长 | 422 / INVALID_TICKER_FORMAT | 代码格式不正确。请输入 AAPL、NVDA 或 BRK.B 这类代码。 |
| P0 必做 | 权威主数据成功响应但没有该证券 | 404 / TICKER_NOT_FOUND | 未找到该股票代码，请检查拼写后重试。 |
| P0 必做 | 已查到但属于 ETF、OTC、退市等范围外证券 | 422 / UNSUPPORTED_SECURITY | 该证券暂不支持分析。首版仅支持活跃挂牌普通股。 |
| P0 必做 | 主数据超时或无有效缓存 | 503 / IDENTITY_UNAVAILABLE | 股票代码校验服务暂时不可用，请稍后重试。 |

P0 必做：不把上游超时、限流或权限错误转换成“股票不存在”；海外发行人在美国挂牌，不因发行人国籍被判为非美股。

P0 必做：格式与证券身份校验在创建持久任务前完成；主数据未命中时首页立即显示“正在校验股票代码……”，等待后端校验结果。校验通过后才创建 run 并跳转；校验失败不预留生成额度。

### 2.2 Tools 与外部接口

P0 必做：后端固定编排下列工具；LLM 不拥有网络、任意 URL、数据库写入或交易工具。数据源仅一个行情/新闻供应商与 SEC，不做多供应商路由平台。Massive 为具体接入候选，正式可用性以商业授权、套餐与实测为准。[1][2][3][4]

| 优先级 | 工具 / 维度 | 外部接口与输入 | 标准化输出 |
| --- | --- | --- | --- |
| P0 必做 | resolve_security / 身份 | Massive `GET /v3/reference/tickers`；ticker、market=stocks、active=true；读取并核对 locale、primary_exchange、type | security_id、canonical_ticker、aliases、name、exchange、security_type、cik、active |
| P0 必做 | fetch_price / 最新可用行情 | Massive `GET /v2/aggs/ticker/{ticker}/range/1/minute/{from}/{to}`；adjusted=true；只选纽约正常交易时段内、已完成且在授权延迟截止时间之前的 bar | close、currency、bar_start、as_of=bar_end、delay_seconds、session、provider。该 close 是分钟收盘价，不称实时成交价 |
| P0 必做 | fetch_bars / 历史行情 | 同一 aggregates 接口，timespan=day；回看约 1 年，取最近最多 120 根已完成日线 | bars=[time,open,high,low,close,volume]、adjustment=split_adjusted、as_of；原始 o/h/l/c/v/t 映射至标准字段 |
| P0 必做 | fetch_filings / 财报身份 | SEC `GET https://data.sec.gov/submissions/CIK{10位CIK}.json` | form、accession、filed_at、report_date、primary_document；选取 10-K、10-Q 及相关修订，列出近期 8-K 索引 |
| P0 必做 | fetch_facts / 基本面 | SEC `GET https://data.sec.gov/api/xbrl/companyfacts/CIK{10位CIK}.json` | metric_id、value、unit、start、end、form、filed_at、accession、tag。首版字段：收入、净利润、现金、负债、经营现金流 |
| P0 必做 | fetch_news / 近期事件 | Massive `GET /v2/reference/news`；ticker、published_utc.gte=最近7天、sort=published_utc、order=desc、limit=10 | id、title、description、publisher、published_at、url、related_tickers；最多 10 条，去重后按发布时间排序 |
| P0 必做 | compute_metrics / 数值计算 | 本地确定性函数；只读已校验数据 | 相对前一完成交易日的价格变化、简单价格趋势；利润率仅用同期间同币种收入和利润。缺项输出 null |
| P1 视进度选做 | 同行比较 / 简单估值倍数 | 已审核的同行映射与相同口径指标 | peer_id、metric_id、period、value；不自动生成内在价值或目标价 |

P0 必做的数据语义规则：

1. 行情的 `adjusted=true` 在该接口表示拆股调整，不能标注为已包含现金分红的总回报。[2] 分钟价格与前收盘必须使用同一证券与调整口径。
2. 纽约交易日历用于识别休市、节假日、提前收盘和夏令时。闭市时最新正常时段价格应标注为“上一交易时段数据”。
3. SEC 标签按维护的字段映射读取；缺少标准标签不得以模型猜测补齐。季度、累计、年度及瞬时资产负债字段分别标注，不混算。首版不强制生成 TTM。
4. `filed_at <= 分析截止时间`；使用截止时已公开的修订版本。8-K 索引仅证明有披露；未取得或解析正文时，不推断具体事件内容。20-F、6-K 的深度财务适配暂不做，涉及证券展示财务模块限制。[4]
5. 新闻只使用获得相应用途许可的标题与摘要，不抓取付费墙全文；无新闻与新闻接口失败分别记录。
6. SEC 仅由后端调用，提供应用与联系邮箱的 User-Agent；服务端全局限速 5 请求/秒，低于官方目前每用户合计 10 请求/秒的上限。[5]

P0 必做：每份工具结果统一包装为 `{status,provider,as_of,fetched_at,source_url,reason_code,data}`；status 仅为 `ok|missing|stale|failed`。模块缺失是 null，不是 0。

### 2.3 执行与前端反馈

P0 必做的状态：`queued → fetching → analyzing → validating → completed|partial|failed`。`completed/partial/failed` 为终态；客户端断网不是终态。

| 优先级 | 状态 | 精确进度文案 | 行为 |
| --- | --- | --- | --- |
| P0 必做 | queued | 已加入队列，正在等待分析。 | 返回 run_id 后立即进入报告页；显示实际排队状态，不显示虚构百分比 |
| P0 必做 | fetching | 正在获取行情、最新财报和近期新闻…… | 数据并行请求；各模块返回后独立显示成功或缺失 |
| P0 必做 | analyzing | 正在分析价格变化、财务表现和近期事件…… | 对确定的数据快照执行一次综合 LLM 请求 |
| P0 必做 | validating | 正在核对数据来源并整理报告…… | 检查 JSON Schema、引用与数值来源，不向前端发送未校验模型文本 |
| P0 必做 | completed | 分析完成。 | 推送经验证的报告章节和结果链接 |
| P0 必做 | partial | 报告已生成，部分数据暂不可用。 | 正文保留可用模块，顶部列出缺失模块与原因 |
| P0 必做 | failed | 分析未完成，请稍后重试。 | 展示具体 error_code、是否可重试与重试按钮 |

P0 必做的超时和恢复规则：

| 优先级 | 场景 | 规则 |
| --- | --- | --- |
| P0 必做 | 时间预算 | 排队最长 60 秒；取数阶段总预算 25 秒，单源一次请求最长 8 秒；LLM 70 秒；结构修复 15 秒；执行总上限 120 秒。预算以剩余总时限为上界 |
| P0 必做 | 上游瞬态失败 | 网络错误或 5xx 最多重试一次，等待 1 秒加随机抖动；429 尊重 Retry-After，超过剩余预算则降级；401/403 不盲目重试 |
| P0 必做 | SSE 断开 | 1、2、5 秒退避，最多 3 次，携带 after_event_id；仍失败则每 5 秒查询状态，页面显示“连接中断，后台分析仍在进行” |
| P0 必做 | 离开或刷新页面 | 任务继续；通过 run_id 恢复，历史页可找到。首版不提供共享任务取消按钮 |
| P0 必做 | Worker 中断 | PostgreSQL 保存任务；每 10 秒续租，租约 45 秒。租约过期最多接管一次；旧 Worker 写结果时必须校验 lease_token，防止覆盖新结果；外部调用是否重复不确定时也计入预算。接管不重置原 deadline_at，剩余时间不足则明确失败 |
| P0 必做 | 最终失败后重试 | 用户点击才新建请求；新 Idempotency-Key；服务端先查缓存与在途任务，再预留额度。前端不自动重新触发 LLM |
| P0 必做 | 事件历史到期 | 返回当前状态快照；若已完成直接读取报告，不重新生成。SSE 心跳每 15 秒一次 |

### 2.4 最小 API 与持久化

| 优先级 | API | 契约 |
| --- | --- | --- |
| P0 必做 | 复用现有邮箱认证 API | 不另造用户系统；未登录访问分析接口返回 401 |
| P0 必做 | `POST /api/analysis/runs` | 请求 `{ticker,disclaimer_version}`，Header `Idempotency-Key`；新任务/在途复用返回 202，完成缓存返回 200；响应 `{run_id,report_id,status,cache_hit,quota_remaining}` |
| P0 必做 | `GET /api/analysis/runs/{run_id}` | 当前状态、模块状态、错误、最终 report_id；只能读自己的 run |
| P0 必做 | `GET /api/analysis/runs/{run_id}/events?after_event_id=N` | SSE：`id,event,data`；data 含 sequence、stage、message、module_status、report_id；通过当前用户 run 映射共享任务 |
| P0 必做 | `GET /api/reports/{report_id}` | 返回第 3 节定义的 JSON；必须存在当前用户的 run 关联，否则 404；不提供公开分享 |
| P0 必做 | `GET /api/history?cursor=...&limit=20` | 当前用户请求，按 created_at 倒序；返回 run_id、ticker、公司名、状态、生成时间、cache_hit |

P0 必做：统一错误体 `{error:{code,message,retryable,retry_after_seconds},request_id}`；错误日志不向客户端暴露上游密钥或原始堆栈。

| 优先级 | 表 | 最少字段与约束 |
| --- | --- | --- |
| P0 必做 | 复用 users | id、email、verified_at；新增 accepted_disclaimer_version、accepted_disclaimer_at |
| P0 必做 | 复用并扩展 stock_master | security_id、ticker、aliases、exchange、security_type、cik、active、verified_at；持久证券 ID 不以 CIK 单独代替，不依赖六位代码 |
| P0 必做 | research_reports | id、cache_key、security_id、status、stage、attempt、lease_token、lease_until、deadline_at、created_at、started_at、finished_at、expires_at、data_snapshot_jsonb、source_status_jsonb、report_jsonb、error_code、model_version、prompt_version、schema_version、token_usage_jsonb |
| P0 必做 | analysis_runs | id、user_id、report_id、idempotency_key、cache_hit、quota_state、created_at；唯一约束 `(user_id,idempotency_key)`；历史页直接查询本表 |

P0 必做：research_reports 同时充当最小任务表和报告表，避免新增队列平台。对 queued/fetching/analyzing/validating 状态的 cache_key 建立部分唯一索引，数据库事务解决并发抢占；冲突请求关联已有 report。完成报告内容不可变，刷新生成新 report_id。Redis 仅存缓存索引、额度与短期事件，不承担唯一持久记录。

## 3. 核心页面与结构化输出规范

### 3.1 仅三个页面

| 优先级 | 页面与路由 | 组件 | 空状态 / 加载 / 成功 / 失败与跳转 |
| --- | --- | --- | --- |
| P0 必做 | 首页 `/` | Ticker 搜索框、分析按钮、AAPL/NVDA 示例、剩余额度、历史入口、登录及首次声明弹层 | 空：输入美股代码开始研究。提交：按钮防重复。成功：跳 `/analysis/{run_id}`。校验失败：框下展示精确文案；未登录先打开登录弹层 |
| P0 必做 | 报告 `/analysis/{run_id}` | 公司身份、报价时间与延迟标识、阶段进度、日 K 线、核心财务卡、报告章节、来源、缺失提示、免责声明 | 首次加载：骨架屏。进行中：阶段流与模块状态。成功：完整报告。部分成功：缺失模块占位。失败：原因及重试。不存在或无权：统一“记录不存在或无权访问” |
| P0 必做 | 历史 `/history` | 最近请求列表、Ticker、时间、状态、缓存标记、分页 | 空：还没有分析记录，去分析。加载：列表骨架。成功：点击进入原 run。失败：加载失败，请重试。页面重试仅重新读取列表 |

P0 必做：移动端单列；桌面指标卡与图表可并排；刷新或后退不丢失 run_id。状态不只依赖颜色。

P0 必做：K 线使用工具返回的日线，不由模型生成；最多 120 根、仅正常交易日、显示“拆股调整，不含分红总回报”。日线缺失只隐藏图表并说明原因。财务卡展示收入、净利润、现金、负债、经营现金流，统一显示币种、单位、期间、披露时间与来源。

P0 必做：流式反馈包含真实阶段事件；模型最终 JSON 验证通过且持久化成功后，服务端按固定顺序发送 `section_ready` 章节事件与 `report_ready`，前端逐章渲染。首版不展示未验证的 token，不展示思维链。

### 3.2 报告 Schema

| 优先级 | 字段 | 类型 / 归属 | 约束 |
| --- | --- | --- | --- |
| P0 必做 | schema_version、report_id、security、generated_at | JSON / 后端 | 证券身份与元数据禁止由模型改写 |
| P0 必做 | analysis_as_of、quote、price_bars、metrics | JSON / 后端 | 所有数值由工具或计算模块产生；每个指标有 metric_id、source_id、unit、period、as_of、status；缺失为 null |
| P0 必做 | source_status、sources、data_gaps | JSON / 后端 | 区分无数据与源故障；链接只取可信工具结果，模型只引用 source_id |
| P0 必做 | summary | JSON / LLM | 1 个 headline、最多 3 个 key_points；每条带 evidence_ids；不包含买卖评级 |
| P0 必做 | price_context、fundamentals、catalysts、risks | JSON 内 Markdown 字符串 / LLM | 固定四章，各不超过 500 个中文字符；每章附 evidence_ids；缺失章节由后端写固定占位文案 |
| P0 必做 | disclaimer_version、disclaimer_text | JSON / 后端 | 固定版本和文案，模型无权编辑 |

P0 必做的模型输出约束：严格 Schema，`additionalProperties=false`；模型只输出 summary 与 sections。量化表达通过 metric_refs 指向后端指标；Markdown 以定性解释为主，不手写新的价格、收益率、概率或目标价。服务端核验 metric_refs、evidence_ids、字段长度与不允许的交易指令；异常最多修复一次，仍不合格则失败，不展示原始输出。此机制降低幻觉风险，不承诺完全消除模型事实错误。

P0 必做的完整响应示例：以下价格、时间和指标仅为接口演示，不代表真实 AAPL 数据。

```json
{
  "schema_version": "1.0",
  "report_id": "r_example",
  "status": "partial",
  "security": {"id": "s_example", "ticker": "AAPL", "name": "Apple Inc.", "exchange": "XNAS", "currency": "USD"},
  "generated_at": "2026-11-20T21:00:00Z",
  "analysis_as_of": "2026-11-20T21:00:00Z",
  "quote": {"price": 100.0, "as_of": "2026-11-20T20:45:00Z", "delay_seconds": 900, "price_type": "minute_close", "source_id": "q1"},
  "price_bars": [],
  "metrics": [{"metric_id": "revenue", "value": 100000000, "unit": "USD", "period": {"start": "2025-01-01", "end": "2025-12-31", "basis": "FY"}, "as_of": "2026-02-20T00:00:00Z", "status": "ok", "source_id": "f1"}],
  "source_status": {"identity": "ok", "quote": "ok", "bars": "missing", "fundamentals": "ok", "news": "failed"},
  "summary": {"headline": "现有资料支持财务研究，近期事件信息不完整", "key_points": [{"text": "可结合已披露财务数据进一步核查经营表现。", "evidence_ids": ["f1"], "metric_refs": ["revenue"]}]},
  "sections": {
    "price_context": {"markdown": "历史日线暂缺，无法评价价格趋势。", "evidence_ids": ["q1"], "metric_refs": []},
    "fundamentals": {"markdown": "## 财务观察\n收入指标来自年度披露；当前资料不足以判断未来增长。", "evidence_ids": ["f1"], "metric_refs": ["revenue"]},
    "catalysts": {"markdown": "新闻服务暂不可用，未进行近期催化剂分析。", "evidence_ids": [], "metric_refs": []},
    "risks": {"markdown": "近期事件信息缺失，报告可能未反映新发生的风险。", "evidence_ids": ["f1"], "metric_refs": []}
  },
  "sources": [{"id": "q1", "provider": "Massive", "url": null, "as_of": "2026-11-20T20:45:00Z"}, {"id": "f1", "provider": "SEC", "url": "https://www.sec.gov/edgar/search/", "as_of": "2026-02-20T00:00:00Z"}],
  "data_gaps": [{"module": "bars", "reason_code": "NO_BARS"}, {"module": "news", "reason_code": "PROVIDER_TIMEOUT"}],
  "disclaimer_version": "2026_11_v1",
  "disclaimer_text": "本报告由 AI 生成，仅供一般研究与教育参考，不构成针对你的投资建议或买卖指令。数据可能延迟、缺失或出错，估算与分析不保证准确或未来表现。请核对原始资料并独立判断；投资可能损失本金。"
}
```

P0 必做：生产 sources 中的 SEC 财务数据必须链接到实际对应 accession 的申报文件；上例通用检索链接仅为展示结构。新闻来源没有可靠链接的条目不进入报告；报价不公开带密钥的请求地址。

P0 必做：Markdown 禁用原始 HTML，净化输出，仅允许 http/https 来源链接；外部链接增加 noopener/noreferrer。新闻与申报文本均视为不可信资料，不能改变提示词、调用工具或指示执行操作。

## 4. 成本、性能与合规风控

### 4.1 缓存与预算

P0 必做：相同公开证据、同一模型和提示词版本的报告可跨用户复用，前提是数据授权允许。个人历史与账号信息不进入共享报告。缓存只复用明确时点快照，不把旧报告与新报价拼接后伪装成刚生成的分析。

| 优先级 | 对象 | Key 与有效期 | 刷新规则 |
| --- | --- | --- | --- |
| P0 必做 | 股票主数据 | `secmeta:v1:{security_id}`，24 小时；不存在结果负缓存 5 分钟 | 过期重新校验；主数据失效时不调用 LLM |
| P0 必做 | 行情 | `quote:v1:{security_id}:{effective_minute}`，正常交易时段缓存 5 分钟 | effective_minute 为授权延迟截止时间；每份结果保留真实 as_of。闭市按最后完成交易时段取值 |
| P0 必做 | 日 K 线 | `bars:v1:{security_id}:{last_session}:split`，1 小时 | 新完成交易时段或拆股口径变化后失效；供应商限制更短则服从限制 |
| P0 必做 | SEC 申报索引 / 财务 | `filings:v1:{cik}`，15 分钟；`facts:v1:{cik}:{revision_hash}`，最长 24 小时 | 新 accession 或修订版本使报告缓存失效；索引检查失败时不得假设“没有新财报” |
| P0 必做 | 新闻 | `news:v1:{security_id}:{utc_15m_bucket}`，15 分钟 | 新文章集合 hash 影响报告 Key；不把空结果与失败结果混淆 |
| P0 必做 | 综合报告 | `report:v1:{security_id}:{session_date}:{utc_15m_bucket}:{evidence_hash}:{model_version}:{prompt_version}:{schema_version}` | 盘中最多复用 15 分钟；闭市最多 1 小时，发现新披露或新新闻即换 Key。有效期取所有输入可用期与合同保存期的最小值 |

P0 必做：计算 report Key 前先读取各工具有效缓存，必要时更新轻量元数据；evidence_hash 基于归一化输入、版本与来源状态。仅同一交易日不足以证明报告仍新鲜。服务端持久保存 UTC，显示时明确 ET/用户本地时区。

P0 必做：降级报告仅复用 5 分钟，且不晚于输入的可用截止时间。依赖恢复或证据变化后生成新报告；不修改历史报告。Redis 索引丢失先查 PostgreSQL 有效结果，在途任务用数据库唯一约束合并，防止缓存击穿。

| 优先级 | 成本控制 | 初始值与行为 |
| --- | --- | --- |
| P0 必做 | 模型次数 | 每份报告 1 次生成 + 最多 1 次结构修复；修复也纳入全站预算 |
| P0 必做 | Token 上限 | 每次生成最多 10,000 输入 Token、3,000 输出 Token；按 tokenizer/提供商估算裁剪摘要和字段，不发送整份财报或历史 K 线全文 |
| P0 必做 | 全站日预算 | 初始最多 30 次 LLM 调用且预估费用不超过 $2/UTC 日，两者任一先到即停新生成；价格来自配置中的实际模型费率，不写死假定单价 |
| P0 必做 | 原子预算预留 | 发起调用前预留输入估算费用与输出上限费用，完成后结算；模型费率未配置时禁止真实调用。达到预算返回 503 / DAILY_BUDGET_REACHED |
| P0 必做 | 上游调用预算 | 每次生成最多 12 次上游 HTTP 尝试，含重试；各源请求次数按套餐剩余额度再设上限；超过则按降级矩阵处理 |
| P0 必做 | 行情采购边界 | 每月 $50 为询价目标上限，不作为已获得的商业报价；行情、新闻的多用户展示、模型处理、缓存与报告保存用途须获得许可 |
| P0 必做 | 数据留存 | 账号历史默认最多保留 30 天；原始快照、价格、新闻及派生报告按授权更短期限清理。历史到期显示“记录已过期”，不自动付费重建 |

### 4.2 降级矩阵与性能验收

| 优先级 | 故障 | 行为与精确提示 |
| --- | --- | --- |
| P0 必做 | 身份无法确认 | 阻断，不调用 LLM；股票代码校验服务暂时不可用，请稍后重试。 |
| P0 必做 | 最新可用报价缺失、超出允许时效或价格口径异常 | 阻断新分析；行情暂不可用，无法生成新的研究报告。可查看历史快照。不得拿旧行情伪装当前行情 |
| P0 必做 | 日 K 线缺失 | 继续，partial；历史行情不足，已跳过价格趋势分析。 |
| P0 必做 | 财报超时、限流、无可用标签或仅有未适配报表 | 有新闻则继续，partial；财务数据暂不可用，已跳过财务分析。有效财报缓存可用时使用缓存并标注时间 |
| P0 必做 | 新闻成功返回空列表 | 继续；最近 7 天未从当前数据源获取相关新闻，不代表没有相关事件。不宣称事件风险不存在 |
| P0 必做 | 新闻服务失败 | 有财务数据则继续，partial；新闻服务暂不可用，近期事件可能不完整。 |
| P0 必做 | 财报与新闻均无有效内容 | 阻断，不调用 LLM；有效资料不足，暂时无法生成研究报告。页面可保留已取得的行情 |
| P0 必做 | LLM 超时、费用不足、输出校验最终失败 | failed，不展示未验证分析；现有行情和财务卡可保留。提示“AI 分析暂未完成，已获取的数据仍可查看” |
| P0 必做 | 持久化失败 | 不发布 report_ready；返回失败，防止用户看到无法恢复的成功结果 |

P0 必做：正常交易时段，15 分钟延迟配置下，报价时间相对当前时间不得超过 25 分钟；开盘最初尚未形成延迟 bar 时可展示上一交易时段收盘并清楚标记。闭市用交易日历定位最近完成时段，不用固定“超过 24 小时即失效”。超期快照只能在历史报告中查看，首版不提供用户强制绕过时效开关。

| 优先级 | 验收项 | 可执行通过条件 |
| --- | --- | --- |
| P0 必做 | 首次反馈 | 无上游依赖的请求接收与 queued 反馈目标不超过 2 秒；未命中身份缓存可先进入校验状态 |
| P0 必做 | 总耗时 | 正常供应商条件下，新报告目标 P95 不超过 120 秒；排队加执行硬上限 180 秒。超限必须进入可恢复或失败状态，不永久加载 |
| P0 必做 | 缓存与并发 | 同一证据 Key 的 20 个并发用户请求最多启动一个生成任务；用户分别取得自己的 run_id，不得暴露其他用户历史 |
| P0 必做 | 数据异常 | 模拟新闻超时得到 partial；行情缺失不调用 LLM；财报与新闻均缺失不生成空泛报告 |
| P0 必做 | 安全与恢复 | 用户 A 无法读取用户 B 的 run；断开 SSE 再连接恢复；重启 Worker 可接管或明确失败；旧租约不能覆写结果 |
| P0 必做 | 来源与数值 | 随机抽取 10 份报告，所有指标可回到保存快照，所有来源 ID 存在；缺项无伪造填值；结构校验失败不展示原始模型文本 |
| P1 视进度选做 | 运行指标展示 | 用日志统计完成率、partial 率、生成耗时、缓存命中率和单报告成本；不开发运营后台 |

### 4.3 免责声明与合规边界

P0 必做：免责声明是风险披露，不能独自确保合规。美国投资顾问法律定义涉及收费、业务性质及证券建议/分析，即使用户自行下单，证券分析业务仍可能涉及联邦或州监管。对外收费、个性化建议、广告/导流收入等商业安排上线前，需要根据实际功能由美国证券律师评估注册或豁免路径；不能假定“免费”或“非投资建议”标签自动排除监管。[6]

| 优先级 | 位置 | 必须展示的文案与交互 |
| --- | --- | --- |
| P0 必做 | 全局页脚 | “仅供研究与教育参考，不构成投资建议（Not Financial Advice）。AI 内容可能有误，市场数据可能延迟；投资可能损失本金。”所有三个页面可见 |
| P0 必做 | 首次使用弹窗 | “本网站提供 AI 生成的证券研究信息，不提供针对你的个人财务状况的投资建议，也不执行交易。数据和分析可能延迟、缺失或出错，不能保证收益。请核对原始资料，独立决定是否交易；投资可能损失本金。”按钮“我已阅读并了解，继续研究”；不默认勾选，不要求放弃法定权利 |
| P0 必做 | 每份报告顶部 | “本报告由 AI 生成，仅供一般研究与教育参考，不构成针对你的投资建议或买卖指令。数据可能延迟、缺失或出错，估算与分析不保证准确或未来表现。请核对原始资料并独立判断；投资可能损失本金。”相邻展示生成时间、行情时间和数据缺口 |
| P0 必做 | 版本记录 | 接受声明后由后端保存 disclaimer_version 与 accepted_at；首次生成和版本变更需再次确认。提交旧版本返回 409 / DISCLAIMER_REQUIRED，打开弹窗后继续原操作 |
| P0 必做 | 内容约束 | 不输出保证收益、必涨必跌、个性化买卖数量、杠杆、止盈止损指令或确定性下跌归因。估计与事实分开，数据源不代表 SEC 为结论背书 |
| P0 必做 | 上线数据授权 | 个人订阅不能当作多用户分发授权；缓存与 AI 衍生输出也需核实许可。[3] 未获许可时真实数据公共发布为阻断项，不能以免责声明替代 |
| P0 必做 | 基础数据保护 | 模型密钥、行情密钥只在服务端；数据库和 Redis 不暴露公网；原始数据与账号历史按用户权限、留存期限管理；错误日志隐藏密钥、邮箱和认证凭据 |

### 4.4 接口与法律核对依据

以下为本 PRD 的外部事实依据；阈值、限额、页面与超时均为产品初始配置，不是供应商承诺。接口套餐、授权和技术参数实施前再次以账户合同与官方文档确认。

1. [Massive All Tickers](https://massive.com/docs/rest/stocks/tickers/all-tickers)：证券身份与字段。
2. [Massive Custom Bars](https://massive.com/docs/rest/stocks/aggregates/custom-bars)：行情参数、OHLCV、拆股调整语义；[News](https://massive.com/docs/rest/stocks/news)：新闻参数与字段。
3. [Massive Redistribution](https://massive.com/knowledge-base/article/how-can-i-redistribute-massives-market-data)：多用户分发与商业授权。
4. [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)：申报历史、XBRL 与标准标签覆盖边界。
5. [SEC Developer Resources](https://www.sec.gov/about/developer-resources)：程序化访问与请求速率。
6. [15 U.S.C. § 80b–2](https://uscode.house.gov/us/usc/t15/s80b-2/)：投资顾问法相关定义与排除项。
