# API_CONTRACT.md

来源：原版《美股 AI 股票分析 Agent 系统 MVP PRD》，版本 1.0。
来源文件：[deliverables/USTradingAgents_MVP_PRD.md](deliverables/USTradingAgents_MVP_PRD.md)。
来源文件 SHA-256：`9d215805afb4a436e242de6a94ba10e08b10d67ab4bef7040d8e3e459026f023`。
整理日期：2026-11-30。状态：**抽取完成，协议未完全冻结**。

本文件只抽取原版 v1.0，不合并后续 v1.0.1 的声明或输出边界修订，不以现有实现反向补充需求。除明确标为 P1 的事项外，以下原 PRD 要求均为 P0。

原 PRD 没有定义完整的线上报文、全部必填性、错误文案和 SSE 载荷。因此，“不新增规范”与“完整冻结、直接生成全部客户端/服务端代码”无法同时满足。本文对已明确内容提供共同依据；未定义项必须确认后才能冻结，不将自行假设包装成唯一真理源。

本文标记：

- **明确**：原 PRD 直接规定，可作为约束。
- **示例**：仅见于 PRD 示例，能确定该示例值的 JSON 类型，不能证明完整枚举、必填性或可空性。
- **未定义**：不擅自选择实现。表中的“未定义”不等同 Optional。
- **Required / Optional**：仅在原 PRD 可直接确定时标注。对象出现于示例，不自动意味着全部子字段 Required。
- JSON Schema 的 `$comment`、`$defs` 等属于模式元数据，不是新增 API 字段。

## 1. 全局通用规范

### 1.1 基础路径与认证

| 项目 | 契约 | 来源 |
| --- | --- | --- |
| 基础路径 | `/api` | 2.4 |
| 认证 | 复用已验证邮箱登录态；分析、报告和历史均要求登录 | 1.3、2.4 |
| 未登录 | `401`；原 PRD 未定义对应 error.code 和精确 message | 2.4 |
| 登录接口 | 复用现有邮箱认证 API；原 PRD 未列出路由、令牌字段、认证 Header 或 Cookie 形式，不新增 | 2.4 |
| 用户隔离 | run 只能由所属用户读取；共享报告通过当前用户的 run 关联授权 | 2.4 |
| 公开分享 | 不提供 | 2.4 |
| 时间戳 | 统一 ISO 8601 UTC；示例 `2026-11-20T21:00:00Z`。展示明确 ET 或用户本地时区 | 3.2 示例、4.1 |
| 日期 | `period.start/end` 示例为 `YYYY-MM-DD`，属于期间日期，不改写成时间戳 | 3.2 示例 |
| ID | 不将 run_id、report_id、security.id 或 source.id 强制规定为 UUID；原 PRD 没有此要求 | 2.4、3.2 |
| 数据缺失 | 缺失值为 `null`，不能填 `0`；示例中的空数组不改成 null；具体容器可空性见第 5 节缺口 | 2.2、3.2 |

认证传输形式、令牌有效期、接口 Content-Type、GET 成功状态码、未知字段拒绝策略及通用请求长度未在原 PRD 中完整定义。本文不补造登录路由、用户字段或权限码。

### 1.2 统一错误体

原 PRD 结构：

```text
{error:{code,message,retryable,retry_after_seconds},request_id}
```

| JSON 路径 | 类型依据 | 必填性 | 枚举 / 格式 |
| --- | --- | --- | --- |
| error | object | Required，统一错误体列明 | 子字段如下 |
| error.code | string，错误字典为字符串码 | Required，统一错误体列明 | 已明确的 8 个码见 2.1；原 PRD 未声明其为全部可能值 |
| error.message | string，中文提示文案 | Required，统一错误体列明 | 已给文案必须保持原文；其余未定义 |
| error.retryable | boolean，表示是否可重试 | Required，统一错误体列明 | 逐错误 true/false 映射未定义 |
| error.retry_after_seconds | 未定义 | Required，统一错误体列明 | 单位由名称指向秒；integer/number/null、无等待时的取值均未定义 |
| request_id | 未定义 | Required，统一错误体列明 | 类型、长度、生成格式均未定义 |

不得为了填满示例自行给 retry_after_seconds 选择 null/0，或给 request_id 规定 UUID。逐错误的 retryable 取值也不能仅凭 HTTP 状态码补齐。

错误响应及日志不向客户端暴露上游密钥或原始堆栈；日志隐藏邮箱与认证凭据。

### 1.3 幂等、额度与缓存

- 创建分析携带 UUID `Idempotency-Key`；UUID 版本、大小写和序列化长度未单独规定。
- 同用户、同 Key 重复请求返回原 run_id，不重复调用或扣费。
- 每用户每 UTC 日最多 3 次新生成；同用户最多 1 个进行中的分析请求。
- 命中完成缓存或加入已有同股票任务不扣生成额度。
- 新生成先原子预留，成功或部分成功后结算，最终失败释放。释放账号额度不代表上游费用退款。
- 创建分析每用户 5 次/分钟、每 IP 20 次/分钟；全站最多同时 2 个生成任务，其余排队。
- 额度不足返回 429 和 Retry-After；Redis 限流不可用暂停新分析，返回 503。已保存报告和历史仍可读取。
- 原 PRD 要求响应返回额度重置时间，但没有给出字段名和归属接口；本文不新增 quota_reset_at 等字段。
- 完成报告内容不可变；刷新生成新 report_id。缓存失效不自动付费重建历史报告。
- 综合报告盘中最多复用 15 分钟、闭市最多 1 小时；降级报告最多复用 5 分钟，且不能晚于输入可用截止时间。新披露、新新闻或证据变化使原缓存失效。
- 全站初始上限为 30 次 LLM 调用及 $2/UTC 日，任一先到暂停新生成；模型费率未配置时禁止真实调用。

## 2. 全量错误码与精确前端提示文案字典

### 2.1 原 PRD 已命名的错误码

| HTTP | error.code | 触发条件 | 精确中文提示 |
| --- | --- | --- | --- |
| 422 | TICKER_REQUIRED | 空输入 | 请输入美股代码，例如 AAPL 或 NVDA。 |
| 422 | UNSUPPORTED_MARKET | 明确的其他市场格式，如 600519、0700.HK | 首版仅支持美国交易所挂牌股票，请输入美股代码。 |
| 422 | INVALID_TICKER_FORMAT | 其他格式错误或超长 | 代码格式不正确。请输入 AAPL、NVDA 或 BRK.B 这类代码。 |
| 404 | TICKER_NOT_FOUND | 权威主数据成功响应，但没有该证券 | 未找到该股票代码，请检查拼写后重试。 |
| 422 | UNSUPPORTED_SECURITY | 查到证券，但属于 ETF、OTC、退市等范围外证券 | 该证券暂不支持分析。首版仅支持活跃挂牌普通股。 |
| 503 | IDENTITY_UNAVAILABLE | 主数据超时或无有效缓存 | 股票代码校验服务暂时不可用，请稍后重试。 |
| 409 | DISCLAIMER_REQUIRED | 提交旧声明版本 | **未定义**；前端打开声明弹窗，确认后继续原操作 |
| 503 | DAILY_BUDGET_REACHED | 达到全站日调用次数或费用预算 | **未定义** |

这些码的 retryable、retry_after_seconds 逐项取值均未定义，不能伪装成已有精确契约。

### 2.2 已规定 HTTP，但未命名业务错误码的情况

| HTTP | 触发条件 | error.code | 精确中文提示 / 前端行为 |
| --- | --- | --- | --- |
| 401 | 未登录访问受保护分析接口 | 未定义 | 精确文案未定义；未登录生成先打开首页登录弹层 |
| 404 | 读取 report_id 时不存在当前用户的 run 关联 | 未定义 | 3.1 的页面提示为“记录不存在或无权访问”；未明确是否直接作为 error.message |
| 429 | 账号额度不足或创建分析触发限流 | 未定义 | 精确文案未定义；返回 Retry-After |
| 503 | Redis 限流不可用，暂停创建新分析 | 未定义 | 精确文案未定义；已保存报告和历史仍可读取 |

原 PRD 没有规定无权读取 run 时的 HTTP 状态码和业务错误码；不能自动补成 403 或把 report 的 404 规则直接移植为 run 的既定响应。

### 2.3 上游错误与本网站错误的边界

| 上游响应 | 处理要求 |
| --- | --- |
| 网络错误或 5xx | 最多重试一次，等待 1 秒加随机抖动，并受剩余总时限限制 |
| 429 | 尊重 Retry-After；超过剩余预算则降级 |
| 401 / 403 | 不盲目重试 |

上述 401、403、429、5xx 指工具访问上游的处理规则，不自动等于本网站对前端返回相同状态。超时、任务失败和降级的 error.code 未在原 PRD 中全部命名。

### 2.4 失败、降级及恢复提示原文

以下是页面/模块提示，不擅自认定为统一错误体的 message；未注明的 HTTP 和 error.code 均为未定义。

| 场景 | 精确提示 | 行为 |
| --- | --- | --- |
| 主数据未命中、正在校验 | 正在校验股票代码…… | 校验通过后才创建持久任务；失败不预留额度 |
| SSE 重连失败 | 连接中断，后台分析仍在进行 | 后台继续；重连或轮询，不新建 LLM 请求 |
| 任务最终失败 | 分析未完成，请稍后重试。 | 显示具体 error_code、可否重试和重试按钮 |
| 身份无法确认 | 股票代码校验服务暂时不可用，请稍后重试。 | 阻断，不调用 LLM |
| 最新可用报价缺失、超时效或口径异常 | 行情暂不可用，无法生成新的研究报告。可查看历史快照。 | 阻断新分析；不拿旧行情冒充当前行情 |
| 日 K 线缺失 | 历史行情不足，已跳过价格趋势分析。 | 继续，partial |
| 财报不可用 | 财务数据暂不可用，已跳过财务分析。 | 有新闻则继续，partial；有效缓存须标时间 |
| 新闻成功返回空列表 | 最近 7 天未从当前数据源获取相关新闻，不代表没有相关事件。 | 继续；不宣称事件风险不存在 |
| 新闻服务失败 | 新闻服务暂不可用，近期事件可能不完整。 | 有财务数据则继续，partial |
| 财报与新闻均无有效内容 | 有效资料不足，暂时无法生成研究报告。 | 阻断，不调用 LLM；页面可保留行情 |
| LLM 超时、费用不足或输出校验最终失败 | AI 分析暂未完成，已获取的数据仍可查看 | failed；不展示未验证分析，可保留行情与财务卡 |
| 历史加载失败 | 加载失败，请重试。 | 只重新读取列表 |
| 内容留存到期 | 记录已过期 | 不自动付费重建 |
| 持久化失败 | 未定义 | 不发布 report_ready，返回失败 |

### 2.5 原示例中的 reason_code

| 位置 | 示例值 | 边界 |
| --- | --- | --- |
| data_gaps[].reason_code | NO_BARS | 示例原因码，不是已声明的 HTTP error.code |
| data_gaps[].reason_code | PROVIDER_TIMEOUT | 示例原因码，不是已声明的 HTTP error.code |

完整 reason_code 枚举未定义。

## 3. 核心 REST API 接口详单

### 3.1 POST /api/analysis/runs

认证：Required。证券格式与身份校验发生在持久任务创建之前。

请求 Header：

| 字段 | 类型 | 必填性 | 约束 |
| --- | --- | --- | --- |
| Idempotency-Key | string | Required | UUID；同用户同 Key 返回原 run_id。缺失/格式错误时的错误码和文案未定义 |

请求体：

| 字段 | 类型 | 必填性 | 约束 |
| --- | --- | --- | --- |
| ticker | string | Required | trim、ASCII 转大写；最长 8；正则见下；随后核验主数据 |
| disclaimer_version | string | Required | 与后端当前声明版本匹配；示例为 2026_11_v1。字符串长度与版本枚举未定义 |

```regex
^[A-Z]{1,5}(?:[.-][A-Z]{1,2})?$
```

- ` aapl ` 规范为 `AAPL`。
- `BRK.B` 可通过格式检查。
- `BRK-B` 只按主数据别名映射转换，不全局替换符号。
- 海外发行人不因国籍被判为非美股。
- 上游超时、限流和权限错误不能转换为“股票不存在”。
- 只支持美国主要交易所活跃挂牌普通股；ETF、基金、期权、加密货币、OTC 和退市证券不支持。

请求示例：

```http
POST /api/analysis/runs
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
```

```json
{"ticker":"AAPL","disclaimer_version":"2026_11_v1"}
```

响应字段，原 PRD 列明以下五项：

| 字段 | 类型 | 必填性 | 约束与缺口 |
| --- | --- | --- | --- |
| run_id | string，ID 语义 | Required，响应字段表列明 | 当前用户的请求 ID；长度/格式未定义 |
| report_id | string，报告示例 | Required，响应字段表列明 | 非终态是否可为 null 未定义 |
| status | string | Required，响应字段表列明 | 任务七状态见 4.1 |
| cache_hit | boolean | Required，响应字段表列明 | 完成缓存命中为 true；在途复用的具体取值未定义 |
| quota_remaining | integer，剩余次数语义 | Required，响应字段表列明 | 是否计入在途预留、精确上下界未定义 |

| HTTP | 含义 | 额度 |
| --- | --- | --- |
| 202 | 新任务或复用在途任务 | 新任务预留；在途复用不扣新生成额度 |
| 200 | 命中完成报告缓存 | 不扣新生成额度 |

以下为基于上述字段的数值示意，不是原 PRD 新增的固定值，也不规定所有非终态 report_id 的可空性。

202，新建排队请求示意：

```json
{"run_id":"run_example","report_id":"r_example","status":"queued","cache_hit":false,"quota_remaining":2}
```

200，复用 partial 报告示意：

```json
{"run_id":"run_cached_example","report_id":"r_example","status":"partial","cache_hit":true,"quota_remaining":3}
```

命中缓存或复用在途任务后，每个用户仍取得自己的 run_id，不泄露其他用户历史。200/202 不用于判断是否应扣额度，应遵循服务端响应与预留规则。

### 3.2 GET /api/analysis/runs/{run_id}

```http
GET /api/analysis/runs/run_example
```

| 输入 | 类型 | 必填性 | 约束 |
| --- | --- | --- | --- |
| run_id | string | Required | 路径参数；长度、编码未定义 |
| 邮箱登录态 | 复用既有认证 | Required | 只能读自己的 run |

原 PRD 明确返回“当前状态、模块状态、错误、最终 report_id”，但没有完整的响应 JSON：

| 返回信息 | 已明确字段名 | 类型 / 约束 |
| --- | --- | --- |
| 当前状态 | 此接口未单独规定 JSON 键；生命周期称 status | string；七状态见 4.1；接口映射待确认 |
| 模块状态 | 此接口未单独规定 JSON 键；SSE 使用 module_status | 具体容器、模块键和状态结构未定义 |
| 错误 | 未定义 | 不得自行决定是 error 对象、error_code 或统一错误体嵌套 |
| 最终报告 ID | report_id | string，报告示例；非终态缺省/null 规则未定义 |

未定义本接口成功 HTTP、完整必填表和响应封装，因此不编造可被误用的完整 JSON 示例。请求示例如上；响应结构是冻结阻塞项。3.2 的报告 JSON 不能冒充本接口完整响应。

### 3.3 GET /api/reports/{report_id}

```http
GET /api/reports/r_example
```

| 输入 | 类型 | 必填性 | 约束 |
| --- | --- | --- | --- |
| report_id | string | Required | 路径参数；长度、编码未定义 |
| 邮箱登录态 | 复用既有认证 | Required | 必须存在当前用户的 run 关联 |

- 无当前用户 run 关联时返回 404；不提供公开分享。
- 成功响应为第 5 节报告 JSON，完整原始示例见 5.5。
- 成功 HTTP 状态在原 PRD 中未单独列明，不以猜测补成既定契约。
- 3.1 页面不存在/无权访问的统一提示为“记录不存在或无权访问”。

### 3.4 GET /api/history

```http
GET /api/history?cursor=...&limit=20
```

| 参数 | 类型 | 必填性 | 约束 |
| --- | --- | --- | --- |
| cursor | string，查询参数承载游标 | 未定义 | 编码、首屏省略方式、过期处理未定义 |
| limit | integer，条数语义 | 未定义 | 示例为 20；未明确默认值、最小值和最大值 |

- 仅返回当前用户请求，按 created_at 倒序。
- 原 PRD 列出的信息为 run_id、ticker、公司名、状态、生成时间、cache_hit。
- run_id / ticker 为 string；cache_hit 为 boolean。公司名和生成时间的具体 JSON 键未定义。
- 数据库中的 created_at 是排序字段，不能据此把“生成时间”自行映射成 created_at 或 generated_at。
- 任务状态取值见 4.1，但历史列表中的具体键名未单独定义。
- 列表外层、下一页游标字段、空页结构、成功 HTTP、字段必填性均未定义。不得新增 items、next_cursor、total 等报文约定。
- 因完整结构缺失，不能提供忠于原 PRD 的完整响应 JSON。
- 空状态原文为“还没有分析记录，去分析。”；失败为“加载失败，请重试。”，重试只重新读取列表。
- 默认账号历史最多 30 天；底层内容按授权更短期限清理，过期显示“记录已过期”。

## 4. SSE 实时进度与流式输出契约

### 4.1 接口与状态机

```http
GET /api/analysis/runs/{run_id}/events?after_event_id=N
```

| 输入 | 类型 | 必填性 | 约束 |
| --- | --- | --- | --- |
| run_id | string | Required | 当前用户 run；通过该关联映射共享任务 |
| after_event_id | 未定义 | 未定义；重连必须携带 | PRD 的 N 是占位符，没有确定 integer、UUID、Redis Stream ID 或其他编码 |

生命周期：

```text
queued → fetching → analyzing → validating → completed | partial | failed
```

| status | 精确进度文案 | 行为 |
| --- | --- | --- |
| queued | 已加入队列，正在等待分析。 | 返回 run_id 后立即进入报告页，显示真实排队状态 |
| fetching | 正在获取行情、最新财报和近期新闻…… | 并行取数；各模块独立显示成功/缺失 |
| analyzing | 正在分析价格变化、财务表现和近期事件…… | 对确定快照进行一次综合 LLM 请求 |
| validating | 正在核对数据来源并整理报告…… | 校验 Schema、引用和数值；不发送未校验模型文本 |
| completed | 分析完成。 | 推送已验证章节及结果链接 |
| partial | 报告已生成，部分数据暂不可用。 | 保留可用模块，顶部列出缺失及原因 |
| failed | 分析未完成，请稍后重试。 | 显示 error_code、可否重试及按钮 |

completed、partial、failed 为终态。客户端断网不是任务终态。上述顺序是生命周期描述；错误/超时的每条提前终止边未逐项列出，不要求失败请求走完全部正常阶段。

### 4.2 帧与通用 data

原 PRD 只明确 SSE 帧含 `id,event,data`，data 含下列字段：

| data 字段 | 类型 | 必填性 | 约束 |
| --- | --- | --- | --- |
| sequence | 未定义 | 通用描述列明；适用事件待确认 | 未定义初始值、递增单位及与 id 的关系 |
| stage | string，阶段语义 | 通用描述列明；适用事件待确认 | 与 status 七状态的具体映射、终态值未明确 |
| message | string | 通用描述列明；适用事件待确认 | 阶段提示采用 4.1 原文 |
| module_status | 未定义 | 通用描述列明；适用事件待确认 | 模块名称、容器及子字段未定义 |
| report_id | string，报告 ID 语义 | 通用描述列明；适用事件待确认 | 非终态可空性未定义 |

id 的类型、编码、排序、是否与 sequence 相同均未定义。不得将任务状态 status、SSE 阶段 stage、工具状态 status 三者无条件混用。

原 PRD 工具包装体为：

```text
{status,provider,as_of,fetched_at,source_url,reason_code,data}
```

该工具 status 的明确枚举为 `ok | missing | stale | failed`。这是工具输出约定，不等于已经定义了 REST module_status 或 SSE module_status 的线上结构。

### 4.3 event 类型与载荷边界

| 事件用途 | event 名称 | 已明确规则 | 专属 data JSON |
| --- | --- | --- | --- |
| 阶段进度 | 未定义 | 发送真实阶段；使用 4.1 文案 | 只规定了 4.2 的通用字段，没有完整载荷 |
| 15 秒心跳 | 未定义 | 每 15 秒一次 | 未定义是 SSE 注释、具名事件还是其他形态 |
| 逐章输出 | section_ready | 最终 JSON 校验通过且持久化成功后，按固定顺序逐章发送 | 未定义章节标识字段、是否携带正文及事件专属载荷 |
| 报告就绪 | report_ready | 在校验及持久化成功后发送，提供结果；持久化失败不得发送 | 未定义完整载荷及是否含独立 status |

原 PRD 未命名 progress、heartbeat、done、error 等 event；本文件不将这些名字补成既定协议。

原 PRD 明确“固定顺序”，但没有单独冻结 section_ready 的事件顺序或章节标识字段。报告包含的四章为 price_context、fundamentals、catalysts、risks，不自动推导 section_id、section_key 或 content 字段。

report_ready 是成功持久化后报告可读的事件；原 PRD 未要求失败任务发送该事件。failed 的 SSE 终态事件名及关闭连接行为未定义。

由于以上缺口，不能在不新增协议的前提下给出完整可发送的 event/data JSON 实例。**事件用途已抽取，具体帧格式尚未冻结。**

### 4.4 恢复、重试及时间预算

- SSE 断开后按 1、2、5 秒退避，最多 3 次，携带 after_event_id。
- 重连仍失败则每 5 秒查询当前任务状态，显示“连接中断，后台分析仍在进行”。
- 离开、刷新页面不取消任务；通过 run_id 恢复，历史页可以找到。
- 首版不提供共享任务取消按钮。
- 事件历史到期时返回当前状态快照；已完成则直接读取报告，不重新生成。到期响应的 HTTP、SSE event 与快照封装未定义。
- 最终失败后由用户点击才新建请求，使用新 Idempotency-Key；前端不能自动再次触发 LLM。
- 排队最长 60 秒；取数总预算 25 秒，单源一次最长 8 秒；LLM 70 秒；结构修复 15 秒；执行总上限 120 秒，受剩余总时限约束。
- 排队加执行硬上限 180 秒；新报告目标 P95 不超过 120 秒，不能永久加载。
- Worker 每 10 秒续租，租约 45 秒；过期最多接管一次，不重置原 deadline_at，结果写入校验 lease_token。内部租约字段不因此成为前端 API 字段。

## 5. 核心研究报告 JSON Schema（严格模式）

### 5.1 归属与类型依据

原 PRD 3.2 的字段表与完整示例共同确定以下输出内容；必填性没有逐项冻结的地方，不能仅凭示例补成 Required。

| 字段 | 类型 | 归属 | Required / Optional 及约束 |
| --- | --- | --- | --- |
| schema_version | string（示例） | 后端 | 必填性未单列；示例 1.0，不是已定义的完整版本枚举 |
| report_id | string（示例） | 后端 | 必填性未单列；元数据不得由模型改写 |
| status | string（示例） | 后端 | 只见于完整示例，值 partial；报告 status 的独立枚举未定义 |
| security | object（示例） | 后端 | 必填性未单列；身份由工具确定 |
| generated_at | string，ISO 8601 UTC | 后端 | 必填性未单列；示例见 5.5 |
| analysis_as_of | string，ISO 8601 UTC | 后端 | 必填性未单列；分析公开信息截止时间 |
| quote | object（示例） | 后端 | 必填性及 nullable 未单列；新分析缺合格报价则阻断 |
| price_bars | array（示例） | 后端 | 最多 120 根；示例空数组；元素编码未定义 |
| metrics | array（示例） | 后端 | 数值来自工具/确定性计算；缺失值 null |
| source_status | object（示例） | 后端 | 模块状态及失败/无数据不能混淆；完整映射规范未定义 |
| sources | array（示例） | 后端 | 来源链接只取可信工具结果 |
| data_gaps | array（示例） | 后端 | 缺失与原因，不由 LLM 编造 |
| summary | object（示例） | LLM | 模型输出固定模块；1 个 headline、最多 3 个 key_points |
| sections | object（示例） | LLM | 固定四章；缺失章节由后端写固定占位文案 |
| disclaimer_version | string（示例） | 后端 | 固定版本；模型无权修改 |
| disclaimer_text | string（示例） | 后端 | 固定文案；模型无权修改 |

LLM 只生成 summary 和 sections。证券身份、数值、时间戳、来源、缺失状态和声明均由后端确定。原 PRD 将 additionalProperties=false 明确用于模型输出约束，但没有附完整的后端报告 JSON Schema。

### 5.2 子对象字段字典

下表“示例类型”不代表已经冻结该字段的 Required/Optional、nullable 或长度。除明确列出的约束外，其余均未定义。

| 路径 / 字段 | 类型 | 必填性 / 枚举 / 格式 |
| --- | --- | --- |
| security.id | string（示例） | 未定义；不改名为 security_id |
| security.ticker | string | 最长 8，遵循证券校验；子字段必填性未单列 |
| security.name | string（示例） | 必填性、长度未定义 |
| security.exchange | string（示例） | 示例 XNAS；完整枚举未定义 |
| security.currency | string（示例） | 示例 USD；完整枚举未定义 |
| quote.price | number（示例） | 必填性、数值范围未定义；不改名为 close |
| quote.as_of | string，ISO 8601 UTC | 必填性未单列；实际行情时点 |
| quote.delay_seconds | integer（示例值 900） | 是否只允许 integer、是否可空未定义 |
| quote.price_type | string（示例） | 示例 minute_close；完整枚举未定义 |
| quote.source_id | string（示例） | 引用来源；长度和必填性未单列 |
| price_bars[] | 未定义 | 工具给出 time/open/high/low/close/volume，但未确定元素 object/array |
| price_bars 的 time | 未定义 | 日线日期或时间戳、单位、时区编码未冻结 |
| price_bars 的 open/high/low/close/volume | 数值语义 | 字段线上承载方式、number/integer/nullable 与必填性未定义 |
| metrics[].metric_id | string（示例） | Required，3.2 明确每指标有此字段；完整指标 ID 枚举未定义 |
| metrics[].value | number 或 null | 示例数值；缺失 null，不能填 0；必填性未单列 |
| metrics[].unit | string（示例） | Required；示例 USD，完整枚举未定义 |
| metrics[].period | object（示例） | Required；瞬时/累计/季度/年度须分别标注，具体编码未完全定义 |
| metrics[].period.start | string，日期（示例） | 示例 YYYY-MM-DD；必填性、nullable 未定义 |
| metrics[].period.end | string，日期（示例） | 同上 |
| metrics[].period.basis | string（示例） | 示例 FY，完整枚举未定义 |
| metrics[].as_of | string，ISO 8601 UTC | Required |
| metrics[].status | string（示例） | Required；示例 ok，未明确是否复用工具四状态 |
| metrics[].source_id | string（示例） | Required；关联来源 |
| source_status.identity/quote/bars/fundamentals/news | string（示例） | 示例键；五键必填性与完整枚举未明确 |
| summary.headline | string | Required，明确为 1 个；长度未定义 |
| summary.key_points | array | 最多 3 条；数组是否必须出现未单独规定 |
| summary.key_points[].text | string（示例） | 必填性、长度未定义 |
| summary.key_points[].evidence_ids | array<string> | Required，每条带 evidence_ids；最小条数、去重规则未定义 |
| summary.key_points[].metric_refs | array<string>（示例） | 必填性未单列；量化表达通过 metric_refs 引用后端指标 |
| sections.price_context | object（示例） | Required，固定章：价格背景 |
| sections.fundamentals | object（示例） | Required，固定章：基本面/财务 |
| sections.catalysts | object（示例） | Required，固定章：近期事件 |
| sections.risks | object（示例） | Required，固定章：风险 |
| sections.*.markdown | string | Required，每章 Markdown；每章不超过 500 个中文字符 |
| sections.*.evidence_ids | array<string> | Required，每章附引用；缺失章示例允许空数组 |
| sections.*.metric_refs | array<string>（示例） | 必填性未单列；量化表达引用后端指标 |
| sources[].id | string（示例） | 必填性、长度未定义 |
| sources[].provider | string（示例） | 示例 Massive、SEC，不当作完整枚举 |
| sources[].url | string 或 null（示例） | 仅允许可信 http/https；新闻没有可靠链接不进入报告；报价不公开带密钥地址 |
| sources[].as_of | string，ISO 8601 UTC | 必填性未单列 |
| data_gaps[].module | string（示例） | 示例 bars、news；完整枚举和必填性未定义 |
| data_gaps[].reason_code | string（示例） | 示例 NO_BARS、PROVIDER_TIMEOUT；完整枚举和必填性未定义 |

### 5.3 JSON Schema 抽取表达

**这是包含未冻结部分的约束表达，不是完整生产 Schema。** 所有已展开 object 均 additionalProperties=false。缺少 required 不意味着已经确认 Optional。price_bars 元素、完整 nullable 规则、状态枚举和中文字符计数尚未定义，不能据此声称完成严格模式验收。

下列模式仅描述已经出现的字段；不增加 currency 到 quote、不增加 company_name 到 security、不替换 security.id，也不新增报告字段。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$comment": "PRD v1.0 抽取的非冻结约束表达。除明确列出的 required 外，省略 required 不表示已确认 Optional。示例推得的类型与对象闭合范围需确认；price_bars 元素和中文字符计数未定义，不能作为完整生产校验器。",
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "schema_version": {
      "type": "string",
      "$comment": "示例为 1.0，PRD 未提供版本枚举。"
    },
    "report_id": {
      "type": "string"
    },
    "status": {
      "type": "string",
      "$comment": "仅报告示例给出 partial；报告 status 的独立枚举未明确，不与任务七状态强行等同。"
    },
    "security": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "id": {
          "type": "string"
        },
        "ticker": {
          "type": "string",
          "maxLength": 8,
          "pattern": "^[A-Z]{1,5}(?:[.-][A-Z]{1,2})?$"
        },
        "name": {
          "type": "string"
        },
        "exchange": {
          "type": "string"
        },
        "currency": {
          "type": "string"
        }
      }
    },
    "generated_at": {
      "type": "string",
      "format": "date-time",
      "description": "ISO 8601 UTC 时间戳；展示时明确时区。"
    },
    "analysis_as_of": {
      "type": "string",
      "format": "date-time",
      "description": "ISO 8601 UTC 时间戳；展示时明确时区。"
    },
    "quote": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "price": {
          "type": "number"
        },
        "as_of": {
          "type": "string",
          "format": "date-time",
          "description": "ISO 8601 UTC 时间戳；展示时明确时区。"
        },
        "delay_seconds": {
          "type": "number",
          "$comment": "示例 900；是否只允许 integer 未定义。"
        },
        "price_type": {
          "type": "string",
          "$comment": "示例 minute_close，完整枚举未定义。"
        },
        "source_id": {
          "type": "string"
        }
      }
    },
    "price_bars": {
      "type": "array",
      "maxItems": 120,
      "items": {
        "$comment": "PRD 仅给出空数组与工具字段 time/open/high/low/close/volume，未定义元素是 object 或 array、time 编码和各字段必填性。"
      }
    },
    "metrics": {
      "type": "array",
      "items": {
        "$ref": "#/$defs/metric"
      }
    },
    "source_status": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "identity": {
          "type": "string",
          "$comment": "示例映射键；是否直接复用工具 status 四值枚举未明确。"
        },
        "quote": {
          "type": "string",
          "$comment": "示例映射键；是否直接复用工具 status 四值枚举未明确。"
        },
        "bars": {
          "type": "string",
          "$comment": "示例映射键；是否直接复用工具 status 四值枚举未明确。"
        },
        "fundamentals": {
          "type": "string",
          "$comment": "示例映射键；是否直接复用工具 status 四值枚举未明确。"
        },
        "news": {
          "type": "string",
          "$comment": "示例映射键；是否直接复用工具 status 四值枚举未明确。"
        }
      }
    },
    "summary": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "headline": {
          "type": "string"
        },
        "key_points": {
          "type": "array",
          "maxItems": 3,
          "items": {
            "$ref": "#/$defs/keyPoint"
          }
        }
      },
      "required": [
        "headline"
      ]
    },
    "sections": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "price_context": {
          "$ref": "#/$defs/section"
        },
        "fundamentals": {
          "$ref": "#/$defs/section"
        },
        "catalysts": {
          "$ref": "#/$defs/section"
        },
        "risks": {
          "$ref": "#/$defs/section"
        }
      },
      "required": [
        "price_context",
        "fundamentals",
        "catalysts",
        "risks"
      ]
    },
    "sources": {
      "type": "array",
      "items": {
        "$ref": "#/$defs/source"
      }
    },
    "data_gaps": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "properties": {
          "module": {
            "type": "string"
          },
          "reason_code": {
            "type": "string"
          }
        }
      }
    },
    "disclaimer_version": {
      "type": "string",
      "$comment": "原版示例为 2026_11_v1；不得由模型改写。"
    },
    "disclaimer_text": {
      "type": "string",
      "$comment": "固定后端文案，见本文 6.3；不得由模型改写。"
    }
  },
  "$defs": {
    "keyPoint": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "text": {
          "type": "string"
        },
        "evidence_ids": {
          "type": "array",
          "items": {
            "type": "string"
          }
        },
        "metric_refs": {
          "type": "array",
          "items": {
            "type": "string"
          }
        }
      },
      "required": [
        "evidence_ids"
      ]
    },
    "section": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "markdown": {
          "type": "string",
          "$comment": "原文：每章不超过 500 个中文字符；字符计数方法未定义，不擅自转成 JSON Schema maxLength:500。"
        },
        "evidence_ids": {
          "type": "array",
          "items": {
            "type": "string"
          }
        },
        "metric_refs": {
          "type": "array",
          "items": {
            "type": "string"
          }
        }
      },
      "required": [
        "markdown",
        "evidence_ids"
      ]
    },
    "metric": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "metric_id": {
          "type": "string"
        },
        "value": {
          "type": [
            "number",
            "null"
          ]
        },
        "unit": {
          "type": "string"
        },
        "period": {
          "type": "object",
          "additionalProperties": false,
          "properties": {
            "start": {
              "type": "string",
              "format": "date"
            },
            "end": {
              "type": "string",
              "format": "date"
            },
            "basis": {
              "type": "string"
            }
          }
        },
        "as_of": {
          "type": "string",
          "format": "date-time",
          "description": "ISO 8601 UTC 时间戳；展示时明确时区。"
        },
        "status": {
          "type": "string",
          "$comment": "示例 ok；指标状态完整枚举未定义。"
        },
        "source_id": {
          "type": "string"
        }
      },
      "required": [
        "metric_id",
        "source_id",
        "unit",
        "period",
        "as_of",
        "status"
      ]
    },
    "source": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "id": {
          "type": "string"
        },
        "provider": {
          "type": "string"
        },
        "url": {
          "type": [
            "string",
            "null"
          ],
          "description": "非空时仅 http/https 可信来源；不含密钥。"
        },
        "as_of": {
          "type": "string",
          "format": "date-time",
          "description": "ISO 8601 UTC 时间戳；展示时明确时区。"
        }
      }
    }
  }
}
```

### 5.4 结构之外的校验规则

1. 原 PRD 要求严格 Schema；模型只输出 summary 与 sections，额外属性不允许。
2. 所有数值由工具或确定性函数产生；模型通过 metric_refs 引用后端 metric_id。引用必须存在于保存的指标集合。
3. evidence_ids 关联有效证据来源；服务端验证引用存在。原 PRD 同时使用 source_id、sources[].id 和 evidence_ids，未定义独立 evidence 对象，不新增该对象。
4. Markdown 以定性解释为主，不手写新的价格、收益率、概率或目标价。
5. 服务端核验 metric_refs、evidence_ids、字段长度及不允许的交易指令；异常最多修复一次，仍不合格则失败，不展示原始输出。
6. 每章不超过 500 个中文字符；是否按 Unicode 字符、汉字数量或其他口径计数未定义，不能擅自用 maxLength=500 冒充等价约束。
7. 缺失为 null，不是 0；但原示例 price_bars=[]、data_gaps=[] 类容器与缺失值不同，不能统一改成 null。
8. 缺失章节由后端填固定占位文案；没有新事实证据不得由模型补齐。
9. sources 中 SEC 财务数据必须链接到实际 accession 的申报文件；5.5 的通用检索链接仅演示结构。
10. 来源、新闻、申报文本均不可信，不能修改系统提示词、调用工具或指示执行操作。
11. 原 PRD 未给 metric_refs/evidence_ids 的完整跨字段校验算法，以上关系校验不由标准 JSON Schema 独自完成。
12. 该机制降低幻觉风险，不承诺完全消除模型事实错误。

### 5.5 原 PRD r_example 完整响应

以下价格、时间和指标仅为接口演示，不代表真实 AAPL 数据。保留原版 v1.0 示例及其声明版本，不混入后续修订。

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

## 6. 前端渲染与合规契约备忘

### 6.1 页面与数据展示

- 仅首页 /、报告 /analysis/{run_id}、历史 /history 三页；登录和首次声明采用首页内弹层。
- 手机单列，桌面指标卡与图表可并排；状态不能只依赖颜色。
- 返回 run_id 后进入报告页；刷新、后退不丢失 run_id，不自动重新生成。
- K 线来自工具返回日线，不由模型生成，最多 120 根、仅正常交易日。
- K 线固定说明原文：“拆股调整，不含分红总回报”。
- 闭市最新正常时段价格标注原文：“上一交易时段数据”。
- 分钟 close 是分钟收盘价，不称实时成交价。adjusted=true 只表示拆股调整，不含现金分红总回报。
- 财务卡展示收入、净利润、现金、负债、经营现金流，以及币种、单位、期间、披露时间、来源。
- 日线缺失只隐藏图表并说明原因；partial 顶部列出缺失模块与原因，不把缺失当作零。
- 行情正常交易时段配置 15 分钟延迟时，as_of 距当前不得超过 25 分钟；开盘最初未形成延迟 bar 时可展示并标记上一交易时段收盘。闭市按交易日历，不按固定 24 小时。
- 骨架屏、进度、成功、partial、失败、无权/不存在必须区分；不显示虚构百分比。
- 流式阶段真实可见；最终 JSON 校验通过且持久化成功后才逐章显示；不展示未验证 token 或思维链。
- Markdown 禁用原始 HTML，净化输出；来源链接只允许 http/https，外链使用 noopener/noreferrer。
- 演示环境固定样本须标明“演示数据”；不作为真实行情展示。

### 6.2 全局页脚原文

所有三个页面可见：

> 仅供研究与教育参考，不构成投资建议（Not Financial Advice）。AI 内容可能有误，市场数据可能延迟；投资可能损失本金。

### 6.3 首次弹窗与报告顶部原文

首次使用弹窗：

> 本网站提供 AI 生成的证券研究信息，不提供针对你的个人财务状况的投资建议，也不执行交易。数据和分析可能延迟、缺失或出错，不能保证收益。请核对原始资料，独立决定是否交易；投资可能损失本金。

按钮：

> 我已阅读并了解，继续研究

不得默认勾选，不要求放弃法定权利。

每份报告顶部：

> 本报告由 AI 生成，仅供一般研究与教育参考，不构成针对你的投资建议或买卖指令。数据可能延迟、缺失或出错，估算与分析不保证准确或未来表现。请核对原始资料并独立判断；投资可能损失本金。

报告顶部相邻展示生成时间、行情时间及数据缺口。

### 6.4 声明版本与产品边界

- 原版完整示例 disclaimer_version 为 `2026_11_v1`；实际当前版本由后端控制，原 PRD 没有版本枚举或版本发现接口。
- 后端保存 disclaimer_version 与 accepted_at；首次生成及版本变更需再次确认。
- 提交旧版本返回 409 / DISCLAIMER_REQUIRED，打开弹窗后继续原操作；精确错误 message 未定义。
- 模型不能改声明版本或文案。
- 首版不提供自动买卖、下单/撤单、资金划转、券商连接、目标价、买卖评级、个性化仓位或交易时机建议、持续预警或自由聊天 Copilot。
- 不输出保证收益、必涨必跌、个性化买卖数量、杠杆、止盈止损指令或确定性下跌归因；估计与事实分开，数据源不代表 SEC 为结论背书。
- 后续审阅的 v1.0.1 文案不自动替换此 v1.0 契约；若采用，须明确更新来源版本和声明版本。

### 6.5 授权与风险披露

免责声明是风险披露，不能独自确保合规。即使用户自行下单，证券分析业务仍可能涉及联邦或州监管；实际商业安排上线前须按 PRD 4.3 评估，不能假定“免费”或标签自动排除监管。

个人订阅不能当作多用户分发授权；缓存及 AI 衍生输出也需核实许可。未获许可时真实数据公共发布为阻断项。数据源与模型密钥只在服务端；PostgreSQL、Redis 不暴露公网；历史与内容按用户权限和授权期限管理。

### 6.6 协议冻结前必须确认的缺口

- [ ] 邮箱认证传输形式；401 及 report 404 的业务码和精确 error.message。
- [ ] 429、Redis 503、DISCLAIMER_REQUIRED、DAILY_BUDGET_REACHED 的精确文案与 retryable/retry_after_seconds 映射。
- [ ] request_id、retry_after_seconds 的具体类型、可空性和格式。
- [ ] POST 响应非终态 report_id 可空性、在途复用 cache_hit、quota_remaining 口径。
- [ ] 额度重置时间的字段名、类型和所在响应；不能先行新增。
- [ ] GET run 的外层、键名、模块状态、错误结构、无权时状态码和必填性。
- [ ] GET history 的外层、公司名/生成时间键名、分页返回字段、参数默认和上下界。
- [ ] GET 各接口的成功 HTTP，以及通用 Content-Type 与未知字段策略。
- [ ] SSE 进度 event 名、15 秒心跳形态、id/sequence/after_event_id 编码及初始值。
- [ ] section_ready 的章节标识、载荷和固定顺序；report_ready 完整载荷；failed 通知及连接结束方式。
- [ ] 事件回放到期的状态快照封装。
- [ ] 报告全部字段 Required/Optional/nullable、子对象闭合范围、指标/期间/来源/原因枚举。
- [ ] price_bars 元素结构、time 类型及单位、OHLCV 类型和必填性。
- [ ] 500 个中文字符的计数方法。
- [ ] 明确是否保持 v1.0 基线，或另行批准切换为已审阅的 v1.0.1；不混合两个版本。

这些缺口解决前，可以提交本文件锁定抽取结果，但不能把“文档已提交”表述为“完整线上协议已冻结”。
