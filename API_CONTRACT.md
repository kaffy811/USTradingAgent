# API_CONTRACT.md

来源：原版《美股 AI 股票分析 Agent 系统 MVP PRD》，版本 1.0。
来源文件：[deliverables/USTradingAgents_MVP_PRD.md](deliverables/USTradingAgents_MVP_PRD.md)。
来源文件 SHA-256：`9d215805afb4a436e242de6a94ba10e08b10d67ab4bef7040d8e3e459026f023`。
整理日期：2026-12-02。状态：**报告 Schema 保持冻结；第 7 节 B1 兼容定义已随 PR #7 合并，main CI #30 完整隔离验收通过**。

本文件以原版 v1.0 为基线，不合并后续 v1.0.1 的声明或输出边界修订。第 5 节明确标注本轮报告 Schema 补充决策；现有实现仅用于兼容评估，不替代原 PRD。除明确标为 P1 的事项外，以下原 PRD 要求均为 P0。

原 PRD 没有定义完整的线上报文、全部必填性、错误文案和 SSE 载荷。原文抽取与补充决策分别标明；第 5 节是已冻结报告规则，第 7 节是本轮 REST/认证/SSE 兼容补充。前文“未定义”保留原 PRD 来源边界，不再冒充当前线上实现未知，也不将本轮补充包装成原 PRD 原文。

本文标记：

- **明确**：原 PRD 直接规定，可作为约束。
- **示例**：仅见于 PRD 示例，能确定该示例值的 JSON 类型，不能证明完整枚举、必填性或可空性。
- **未定义**：不擅自选择实现。第 5 节以新决策为准；其他表中的“未定义”不等同 Optional。
- **Required / Optional**：原文抽取仅在 PRD 可直接确定时标注；第 5、7 节为明确补充决策。对象出现于示例，不自动意味着全部子字段 Required。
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
| 数据缺失 | 缺失值为 `null`，不能填 `0`；示例中的空数组不改成 null；具体容器可空性见第 5 节冻结规则 | 2.2、3.2 |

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

### 5.1 本轮补充决策与边界

**本节为本轮产品补充决策，修订标识 report-20261130-01，不伪称原 PRD 原文。** PRD 基线仍为 v1.0，schema_version 仍为 `1.0`，disclaimer_version 固定 `2026_11_v1`；不采用 v1.0.1 声明。

机器可读的唯一 Schema 为根目录 [report.schema.json](report.schema.json)。本节 JSON 为同内容镜像，由 [verify_report_schema.py](verify_report_schema.py) 检查一致性，不能单独修改其中一份。

本 Schema 描述成功可读的 `GET /api/reports/{report_id}` 最终报告，不是 queued/fetching/analyzing/validating/failed 的任务响应，也不是工具快照。根对象仅允许原示例的 16 个字段；全部 Required，不能缺省；嵌套业务对象同样全部 Required 且 `additionalProperties:false`。Optional 字段数量为零；可空字段通过显式 null 表达。

本次只补齐报告协议；认证、错误体、REST 外层和 SSE 载荷的其他待确认项继续保留，不能宣称完整接口契约已经冻结。

### 5.2 完整字段、枚举与空值规则

以下均为本轮冻结规则。未指定 maxLength 的字符串有明确的“无字段级长度上限”含义，不是待定；仍受现有请求/模型总预算约束。

#### 根对象与归属

| 字段 | 类型 | 必填 / 可空 | 约束 / 归属 |
| --- | --- | --- | --- |
| schema_version | string | Required / 不可空 | const `1.0`；后端 |
| report_id | string | Required / 不可空 | id；后端，不要求 UUID，以兼容原 r_example |
| status | string | Required / 不可空 | enum `completed, partial`；后端，不能返回任务七状态中的其他值 |
| security | object | Required / 不可空 | 证券身份，后端 |
| generated_at | string | Required / 不可空 | utcTimestamp；后端 |
| analysis_as_of | string | Required / 不可空 | utcTimestamp；后端 |
| quote | object | Required / 不可空 | 合格最新可用分钟报价；缺失则不产生最终报告；后端 |
| price_bars | array<object> | Required / 不可空 | 0–120 根；缺失用 []；后端 |
| metrics | array<object> | Required / 不可空 | 可为空数组；缺失指标对象用明确 null 字段；后端 |
| source_status | object | Required / 不可空 | 固定五模块；后端 |
| summary | object | Required / 不可空 | LLM 生成，后端校验 |
| sections | object | Required / 不可空 | 固定四章；LLM 生成，缺失占位由后端写入 |
| sources | array<object> | Required / 不可空 | 至少 1 项，必须包含报价引用的来源；后端 |
| data_gaps | array<object> | Required / 不可空 | completed 必须 []；partial 至少 1 项；后端 |
| disclaimer_version | string | Required / 不可空 | const `2026_11_v1`；后端 |
| disclaimer_text | string | Required / 不可空 | const 原版报告顶部完整文案；后端 |

#### 共用类型

| 类型 | 冻结规则 |
| --- | --- |
| id | string，minLength=1，仅 ASCII 字母、数字、下划线、点、冒号、连字符；不允许空白；无字段级最大长度，不强制 UUID |
| utcTimestamp | string，真实 ISO 8601 UTC 时间；大写 T，Z 或 +00:00；允许小数秒；必须启用 date-time 格式校验 |
| date | string，真实日历日期 YYYY-MM-DD，长度恰为 10；必须启用 date 格式校验 |
| 工具/指标状态 | enum `ok, missing, stale, failed` |
| 引用数组 | array<string>，每项为 id，uniqueItems=true，可为空，不可 null |
| number | JSON 有限数；不接受 NaN/Infinity，也不把字符串或 boolean 转为数值 |

#### security 与 quote

所有字段 Required；仅表中标明者可空。

| 路径 | 类型 | 冻结规则 |
| --- | --- | --- |
| security.id | string | id；不得改名 security_id |
| security.ticker | string | minLength=1，maxLength=8；原 Ticker 正则及无空白；必须经主数据核验 |
| security.name | string | 至少 1 字符且含非空白字符；无字段级最大长度 |
| security.exchange | string | 4 位大写字母/数字 MIC 代码；不是封闭交易所枚举，实际支持市场由主数据核验 |
| security.currency | string | const USD；本 MVP 不做非 USD 财务换汇 |
| quote.price | number | >0；不得改名 close |
| quote.as_of | string | utcTimestamp，已完成分钟 bar 的结束时点 |
| quote.delay_seconds | integer | >=0；不把目标延迟固定死为 900 |
| quote.price_type | string | const minute_close |
| quote.source_id | string | id，必须存在于 sources[].id |

quote 不增加 currency、session、session_label；美元由 security.currency 给出。正常交易时段与上一时段的展示要求仍有效，现有展示逻辑需通过已有配置/任务信息完成兼容，不能因本 Schema 而静默丢失该标识。

#### price_bars 元素

每项是 object，以下 6 字段全部 Required、不可 null；不接受位置数组或 epoch time：

| 字段 | 类型 | 冻结规则 |
| --- | --- | --- |
| time | string | date；纽约交易日的日期，不是 UTC 秒/毫秒；只含已完成正常交易时段 |
| open | number | >0 |
| high | number | >0 |
| low | number | >0 |
| close | number | >0 |
| volume | number | >=0；允许小数，不由前端擅自取整 |

数组按 time 严格升序、日期不重复，最多 120 根。low <= min(open,close) <= max(open,close) <= high。排序、同日唯一性、OHLC 关系及真实交易日历校验为后端语义检查，不由标准 JSON Schema 独立完成。

source_status.bars=ok 时至少 1 根；bars 为 missing/stale/failed 时 price_bars 必须 []，不给新报告附带失效日线。所有价格保持同一证券与拆股调整口径，不含现金分红总回报。

#### metrics 与 period

每个 metric 以下 7 字段全部 Required：

| 字段 | 类型 | 冻结规则 |
| --- | --- | --- |
| metric_id | string | enum revenue, net_income, cash, liabilities, operating_cash_flow, profit_margin, price_change；每份报告同 ID 只出现一次 |
| value | number / null | ok 或 stale 为有限 number；missing 或 failed 为 null |
| unit | string | 前五项为 USD；profit_margin / price_change 为 ratio；ratio 用原始小数，0.1 表示 10%，前端格式化 |
| period | object / null | ok 或 stale 必须 object；missing 或 failed 为 null |
| as_of | string / null | ok 或 stale 为 utcTimestamp；missing 或 failed 为 null |
| status | string | enum ok, missing, stale, failed |
| source_id | string / null | ok 或 stale 为存在的来源 id；missing 或 failed 为 null |

value 的真实 0 仅在确有证据时允许；不能用 0 代替缺失。stale 可供已有历史快照解释，但必须标注缺口，不能被 metric_refs 当作当前有效指标。

period 以下 3 字段全部 Required：

| 字段 | 类型 | 冻结规则 |
| --- | --- | --- |
| start | string / null | instant 必须 null；其他 basis 必须 date |
| end | string | date；不可 null |
| basis | string | enum FY, Q, YTD, instant, session |

- cash、liabilities 的有效 period.basis 必须 instant。
- revenue、net_income、operating_cash_flow、profit_margin 的有效 basis 只能 FY/Q/YTD。
- price_change 的有效 basis 必须 session；start 为比较交易日，end 为行情所属交易日。
- 有起始日时 start <= end；不混算年度、季度、累计或瞬时字段。
- 计算值仍由原确定性函数及快照核验；Schema 类型正确不等于公式正确。
- metric 不新增 tag、evidence_ids 等输出字段；多来源计算依赖保留在原始快照，由服务端核对。

#### source_status、sources 与 data_gaps

source_status 是固定 5 字段 Required object：

| 字段 | 值 |
| --- | --- |
| identity | const ok；身份无法确认则不能生成最终报告 |
| quote | const ok；报价缺失/失效则不能生成最终报告 |
| bars | enum ok, missing, stale, failed |
| fundamentals | enum ok, missing, stale, failed |
| news | enum ok, missing, stale, failed |

fundamentals=ok 表示模块取得可用内容，不保证每个指标都有值。单指标缺失由该 metric.status 和 data_gaps 表达。

sources 每项为固定 4 字段 Required object：

| 字段 | 类型 | 冻结规则 |
| --- | --- | --- |
| id | string | id；每份报告唯一 |
| provider | string | 至少 1 字符且含非空白；开放字符串，无封闭枚举，不增加新供应商接入 |
| url | string / null | 非空必须合法 http/https URI；禁止用户名/密码、密钥或 token；报价/演示可 null，真实新闻不可 null |
| as_of | string | utcTimestamp，不可 null |

SEC 真实财务来源必须指向实际 accession 申报文件；URI 语法通过不能替代出处核验。原 PRD 5.5 通用 SEC 检索链接只作为结构示例，不能作为生产来源通过验收。

data_gaps 每项为固定 2 字段 Required object：

| 字段 | 类型 | 冻结规则 |
| --- | --- | --- |
| module | string | enum bars, fundamentals, news, fundamentals:revenue, fundamentals:net_income, fundamentals:cash, fundamentals:liabilities, fundamentals:operating_cash_flow |
| reason_code | string | 大写字母开头，只含 A–Z、数字、下划线；开放原因码，不是未补齐的封闭枚举；如 NO_BARS、PROVIDER_TIMEOUT |

completed 必须没有 data_gaps、五个模块全部 ok；原始财报指标必须 ok。经用户批准，派生指标 profit_margin、price_change 可因零分母或缺少上一交易日而为 missing/null，不要求伪造 fundamentals 缺口。partial 必须有至少一个实际缺口。新闻成功但没有文章不构成源故障，不得仅因无新闻就伪造 data_gaps 或宣称没有事件风险。

#### summary、sections 与 LLM 边界

| 路径 | 类型 | Required / 冻结规则 |
| --- | --- | --- |
| summary.headline | string | Required，1–120 Unicode 码点 |
| summary.key_points | array<object> | Required，0–3 条，不可 null |
| key_points[].text | string | Required，1–200 Unicode 码点 |
| key_points[].evidence_ids | array<string> | Required，不重复，可为空；引用只能来自 sources[].id |
| key_points[].metric_refs | array<string> | Required，不重复，可为空；引用有效 metrics[].metric_id |
| sections.price_context | object | Required |
| sections.fundamentals | object | Required |
| sections.catalysts | object | Required |
| sections.risks | object | Required |
| sections.*.markdown | string | Required，1–500 Unicode 码点 |
| sections.*.evidence_ids | array<string> | Required，不重复，可为空；缺失章占位允许空引用 |
| sections.*.metric_refs | array<string> | Required，不重复，可为空 |

LLM 只输出 summary 与 sections，对应 `$defs.modelReport`；四章固定，不返回证券身份、数值、sources 或声明。服务端从确定快照补齐其他字段并校验完整报告后才持久化、推送。

### 5.3 Unicode 计数与严格 JSON Schema

本轮把“500 个中文字符”明确为：**JSON 解码后的 Unicode 码点总数**，而不是只数汉字、UTF-8 字节、UTF-16 code units 或用户可见字形。中文、英文、数字、标点、空格和换行均计入；不进行 Unicode 归一化或自动 trim 后再计数。

- `\n` 解码后算 1；CRLF 原字符串算 2。
- 单个 `😀` 算 1；`e` 加组合重音算 2；含 ZWJ 的 emoji 序列按各码点计数。
- 拒绝未配对 surrogate。
- Python：`len(text)`；JavaScript：`Array.from(text).length`，不能用 `text.length`。
- 每章 maxLength=500，标题 maxLength=120，要点 maxLength=200；边界 500 个 astral emoji 必须通过，501 个必须拒绝。

JSON Schema 使用 Draft 2020-12；必须显式启用 date、date-time、uri 的格式断言。仅 parse JSON 或默认关闭 format 检查不能算通过。原始 JSON 必须拒绝 NaN/Infinity，禁止隐式类型强转。

此文件用于公开 HTTP 报告验证，不能把整个报告作为 LLM 必须生成的 response_format。模型适配层只使用对应 summary/sections 规则，并处理供应商支持的 Schema 关键字范围。

标准依据：[JSON Schema Validation](https://json-schema.org/draft/2020-12/json-schema-validation)、[字符串规则](https://json-schema.org/understanding-json-schema/reference/string)、[python-jsonschema 格式检查](https://python-jsonschema.readthedocs.io/en/stable/validate/)。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "MVP v1.0 final research report",
  "$comment": "Report-only product supplement report-20261130-01. Public GET /api/reports/{report_id} shape; not a tool snapshot or an in-flight run. PRD and disclaimer baseline remain 1.0 / 2026_11_v1. Requires date/date-time/uri format assertion plus API_CONTRACT.md semantic checks.",
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "schema_version": {
      "const": "1.0"
    },
    "report_id": {
      "$ref": "#/$defs/id"
    },
    "status": {
      "enum": [
        "completed",
        "partial"
      ]
    },
    "security": {
      "$ref": "#/$defs/security"
    },
    "generated_at": {
      "$ref": "#/$defs/utcTimestamp"
    },
    "analysis_as_of": {
      "$ref": "#/$defs/utcTimestamp"
    },
    "quote": {
      "$ref": "#/$defs/quote"
    },
    "price_bars": {
      "type": "array",
      "maxItems": 120,
      "items": {
        "$ref": "#/$defs/priceBar"
      }
    },
    "metrics": {
      "type": "array",
      "items": {
        "$ref": "#/$defs/metric"
      }
    },
    "source_status": {
      "$ref": "#/$defs/sourceStatus"
    },
    "summary": {
      "$ref": "#/$defs/summary"
    },
    "sections": {
      "$ref": "#/$defs/sections"
    },
    "sources": {
      "type": "array",
      "minItems": 1,
      "items": {
        "$ref": "#/$defs/source"
      }
    },
    "data_gaps": {
      "type": "array",
      "items": {
        "$ref": "#/$defs/dataGap"
      }
    },
    "disclaimer_version": {
      "const": "2026_11_v1"
    },
    "disclaimer_text": {
      "const": "本报告由 AI 生成，仅供一般研究与教育参考，不构成针对你的投资建议或买卖指令。数据可能延迟、缺失或出错，估算与分析不保证准确或未来表现。请核对原始资料并独立判断；投资可能损失本金。"
    }
  },
  "required": [
    "schema_version",
    "report_id",
    "status",
    "security",
    "generated_at",
    "analysis_as_of",
    "quote",
    "price_bars",
    "metrics",
    "source_status",
    "summary",
    "sections",
    "sources",
    "data_gaps",
    "disclaimer_version",
    "disclaimer_text"
  ],
  "allOf": [
    {
      "if": {
        "properties": {
          "status": {
            "const": "completed"
          }
        }
      },
      "then": {
        "properties": {
          "data_gaps": {
            "maxItems": 0
          },
          "source_status": {
            "properties": {
              "identity": {
                "const": "ok"
              },
              "quote": {
                "const": "ok"
              },
              "bars": {
                "const": "ok"
              },
              "fundamentals": {
                "const": "ok"
              },
              "news": {
                "const": "ok"
              }
            }
          },
          "metrics": {
            "items": {
              "if": {
                "properties": {
                  "metric_id": {
                    "enum": [
                      "revenue",
                      "net_income",
                      "cash",
                      "liabilities",
                      "operating_cash_flow"
                    ]
                  }
                }
              },
              "then": {
                "properties": {
                  "status": {
                    "const": "ok"
                  }
                }
              },
              "else": {
                "properties": {
                  "status": {
                    "enum": [
                      "ok",
                      "missing"
                    ]
                  }
                }
              }
            }
          }
        }
      },
      "else": {
        "properties": {
          "data_gaps": {
            "minItems": 1
          }
        }
      }
    },
    {
      "if": {
        "properties": {
          "source_status": {
            "properties": {
              "bars": {
                "const": "ok"
              }
            }
          }
        }
      },
      "then": {
        "properties": {
          "price_bars": {
            "minItems": 1
          }
        }
      },
      "else": {
        "properties": {
          "price_bars": {
            "maxItems": 0
          }
        }
      }
    }
  ],
  "$defs": {
    "id": {
      "type": "string",
      "minLength": 1,
      "pattern": "^[A-Za-z0-9_.:-]+$",
      "not": {
        "pattern": "\\s"
      }
    },
    "utcTimestamp": {
      "type": "string",
      "format": "date-time",
      "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\\.[0-9]+)?(?:Z|\\+00:00)$"
    },
    "date": {
      "type": "string",
      "format": "date",
      "minLength": 10,
      "maxLength": 10,
      "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
    },
    "security": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "id": {
          "$ref": "#/$defs/id"
        },
        "ticker": {
          "type": "string",
          "minLength": 1,
          "maxLength": 8,
          "pattern": "^[A-Z]{1,5}(?:[.-][A-Z]{1,2})?$",
          "not": {
            "pattern": "\\s"
          }
        },
        "name": {
          "type": "string",
          "minLength": 1,
          "pattern": "\\S"
        },
        "exchange": {
          "type": "string",
          "minLength": 4,
          "maxLength": 4,
          "pattern": "^[A-Z0-9]{4}$"
        },
        "currency": {
          "const": "USD"
        }
      },
      "required": [
        "id",
        "ticker",
        "name",
        "exchange",
        "currency"
      ]
    },
    "quote": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "price": {
          "type": "number",
          "exclusiveMinimum": 0
        },
        "as_of": {
          "$ref": "#/$defs/utcTimestamp"
        },
        "delay_seconds": {
          "type": "integer",
          "minimum": 0
        },
        "price_type": {
          "const": "minute_close"
        },
        "source_id": {
          "$ref": "#/$defs/id"
        }
      },
      "required": [
        "price",
        "as_of",
        "delay_seconds",
        "price_type",
        "source_id"
      ]
    },
    "priceBar": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "time": {
          "$ref": "#/$defs/date"
        },
        "open": {
          "type": "number",
          "exclusiveMinimum": 0
        },
        "high": {
          "type": "number",
          "exclusiveMinimum": 0
        },
        "low": {
          "type": "number",
          "exclusiveMinimum": 0
        },
        "close": {
          "type": "number",
          "exclusiveMinimum": 0
        },
        "volume": {
          "type": "number",
          "minimum": 0
        }
      },
      "required": [
        "time",
        "open",
        "high",
        "low",
        "close",
        "volume"
      ]
    },
    "period": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "start": {
          "anyOf": [
            {
              "$ref": "#/$defs/date"
            },
            {
              "type": "null"
            }
          ]
        },
        "end": {
          "$ref": "#/$defs/date"
        },
        "basis": {
          "enum": [
            "FY",
            "Q",
            "YTD",
            "instant",
            "session"
          ]
        }
      },
      "required": [
        "start",
        "end",
        "basis"
      ],
      "allOf": [
        {
          "if": {
            "properties": {
              "basis": {
                "const": "instant"
              }
            }
          },
          "then": {
            "properties": {
              "start": {
                "type": "null"
              }
            }
          },
          "else": {
            "properties": {
              "start": {
                "$ref": "#/$defs/date"
              }
            }
          }
        }
      ]
    },
    "metric": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "metric_id": {
          "enum": [
            "revenue",
            "net_income",
            "cash",
            "liabilities",
            "operating_cash_flow",
            "profit_margin",
            "price_change"
          ]
        },
        "value": {
          "type": [
            "number",
            "null"
          ]
        },
        "unit": {
          "enum": [
            "USD",
            "ratio"
          ]
        },
        "period": {
          "anyOf": [
            {
              "$ref": "#/$defs/period"
            },
            {
              "type": "null"
            }
          ]
        },
        "as_of": {
          "anyOf": [
            {
              "$ref": "#/$defs/utcTimestamp"
            },
            {
              "type": "null"
            }
          ]
        },
        "status": {
          "enum": [
            "ok",
            "missing",
            "stale",
            "failed"
          ]
        },
        "source_id": {
          "anyOf": [
            {
              "$ref": "#/$defs/id"
            },
            {
              "type": "null"
            }
          ]
        }
      },
      "required": [
        "metric_id",
        "value",
        "unit",
        "period",
        "as_of",
        "status",
        "source_id"
      ],
      "allOf": [
        {
          "if": {
            "properties": {
              "status": {
                "enum": [
                  "ok",
                  "stale"
                ]
              }
            }
          },
          "then": {
            "properties": {
              "value": {
                "type": "number"
              },
              "period": {
                "$ref": "#/$defs/period"
              },
              "as_of": {
                "$ref": "#/$defs/utcTimestamp"
              },
              "source_id": {
                "$ref": "#/$defs/id"
              }
            }
          },
          "else": {
            "properties": {
              "value": {
                "type": "null"
              },
              "period": {
                "type": "null"
              },
              "as_of": {
                "type": "null"
              },
              "source_id": {
                "type": "null"
              }
            }
          }
        },
        {
          "if": {
            "properties": {
              "metric_id": {
                "enum": [
                  "profit_margin",
                  "price_change"
                ]
              }
            }
          },
          "then": {
            "properties": {
              "unit": {
                "const": "ratio"
              }
            }
          },
          "else": {
            "properties": {
              "unit": {
                "const": "USD"
              }
            }
          }
        },
        {
          "if": {
            "properties": {
              "metric_id": {
                "enum": [
                  "cash",
                  "liabilities"
                ]
              },
              "status": {
                "enum": [
                  "ok",
                  "stale"
                ]
              }
            }
          },
          "then": {
            "properties": {
              "period": {
                "properties": {
                  "basis": {
                    "const": "instant"
                  }
                }
              }
            }
          }
        },
        {
          "if": {
            "properties": {
              "metric_id": {
                "enum": [
                  "revenue",
                  "net_income",
                  "operating_cash_flow",
                  "profit_margin"
                ]
              },
              "status": {
                "enum": [
                  "ok",
                  "stale"
                ]
              }
            }
          },
          "then": {
            "properties": {
              "period": {
                "properties": {
                  "basis": {
                    "enum": [
                      "FY",
                      "Q",
                      "YTD"
                    ]
                  }
                }
              }
            }
          }
        },
        {
          "if": {
            "properties": {
              "metric_id": {
                "const": "price_change"
              },
              "status": {
                "enum": [
                  "ok",
                  "stale"
                ]
              }
            }
          },
          "then": {
            "properties": {
              "period": {
                "properties": {
                  "basis": {
                    "const": "session"
                  }
                }
              }
            }
          }
        }
      ]
    },
    "sourceStatus": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "identity": {
          "const": "ok"
        },
        "quote": {
          "const": "ok"
        },
        "bars": {
          "enum": [
            "ok",
            "missing",
            "stale",
            "failed"
          ]
        },
        "fundamentals": {
          "enum": [
            "ok",
            "missing",
            "stale",
            "failed"
          ]
        },
        "news": {
          "enum": [
            "ok",
            "missing",
            "stale",
            "failed"
          ]
        }
      },
      "required": [
        "identity",
        "quote",
        "bars",
        "fundamentals",
        "news"
      ]
    },
    "summary": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "headline": {
          "type": "string",
          "minLength": 1,
          "maxLength": 120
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
        "headline",
        "key_points"
      ]
    },
    "keyPoint": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "text": {
          "type": "string",
          "minLength": 1,
          "maxLength": 200
        },
        "evidence_ids": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/id"
          },
          "uniqueItems": true
        },
        "metric_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/id"
          },
          "uniqueItems": true
        }
      },
      "required": [
        "text",
        "evidence_ids",
        "metric_refs"
      ]
    },
    "section": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "markdown": {
          "type": "string",
          "minLength": 1,
          "maxLength": 500
        },
        "evidence_ids": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/id"
          },
          "uniqueItems": true
        },
        "metric_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/id"
          },
          "uniqueItems": true
        }
      },
      "required": [
        "markdown",
        "evidence_ids",
        "metric_refs"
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
    "source": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "id": {
          "$ref": "#/$defs/id"
        },
        "provider": {
          "type": "string",
          "minLength": 1,
          "pattern": "\\S"
        },
        "url": {
          "anyOf": [
            {
              "type": "string",
              "format": "uri",
              "pattern": "^https?://[^\\s]+$"
            },
            {
              "type": "null"
            }
          ]
        },
        "as_of": {
          "$ref": "#/$defs/utcTimestamp"
        }
      },
      "required": [
        "id",
        "provider",
        "url",
        "as_of"
      ]
    },
    "dataGap": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "module": {
          "enum": [
            "bars",
            "fundamentals",
            "news",
            "fundamentals:revenue",
            "fundamentals:net_income",
            "fundamentals:cash",
            "fundamentals:liabilities",
            "fundamentals:operating_cash_flow"
          ]
        },
        "reason_code": {
          "type": "string",
          "minLength": 1,
          "pattern": "^[A-Z][A-Z0-9_]*$",
          "not": {
            "pattern": "\\s"
          }
        }
      },
      "required": [
        "module",
        "reason_code"
      ]
    },
    "modelReport": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "summary": {
          "$ref": "#/$defs/summary"
        },
        "sections": {
          "$ref": "#/$defs/sections"
        }
      },
      "required": [
        "summary",
        "sections"
      ]
    }
  }
}
```

### 5.4 JSON Schema 之外的校验与实现交接

以下检查不可仅依赖 Schema，均须在报告对外发布前执行：

1. source.id 与 metric_id 在各自数组中唯一；报价/指标 source_id 和全部 evidence_ids 均能解析。
2. metric_refs 只能引用 status=ok 且 value 非 null 的指标；该指标 source_id 必须包含在对应段落 evidence_ids。确定性计算涉及多个来源时，从快照核验完整依赖。
3. 证券主数据、日历、行情新鲜度、拆股口径、财务单位与期间一致，filed_at 不晚于 analysis_as_of；不能用 Schema 取代来源和授权核验。
4. generated_at >= analysis_as_of；quote、source、metric 的有效 as_of 不得晚于截止时间。新闻发布时间窗及财报期间仍按原 PRD 处理。
5. 日线严格升序、同日唯一、OHLC 关系及实际完成交易日正确；period.start <= period.end。
6. 模块状态、单指标状态、partial/completed 及 data_gaps 一致；非 ok 模块有真实原因；不能伪造缺口使结构通过。
7. 真实 SEC 来源链接指向匹配 accession；真实新闻链接存在且可靠；来源 URL 不含凭据或密钥。
8. 模型无自行写入的新数字、收益率、概率、目标价、交易指令或链接；Markdown 禁原始 HTML 并净化。只解析语法不能代替内容校验。
9. 结构或引用异常最多修复一次；仍失败不得展示原始输出。完整验证且持久化成功后才能发布章节和报告。
10. 这只降低幻觉风险，不保证分析结论完全正确。

**Schema 补齐时记录的实现差异（本轮适配进度见下方核对记录）：**

| 位置 | 与本 Schema 的差异 | 必须处理的行为 |
| --- | --- | --- |
| agent.py / Repository.security | security 带 aliases、active、cik、security_type 等内部字段 | 显式投影为公开 5 字段，原快照保留内部信息 |
| agent.py / select_quote | quote 带 currency、session、session_label | 显式投影为公开 5 字段；保持交易时段/延迟标识在现有任务信息和 UI 可用，不能直接丢弃展示语义 |
| parse_facts / compute_metrics | metric 可能带 tag、evidence_ids 等内部元数据 | 公开 metric 只返回 7 字段；多来源依赖仍用于服务端校验 |
| agent.py | source_status 当前来自四个取数模块，没有 identity | 成功身份校验补 identity=ok |
| agent.py | 最终对象带 is_demo、cache_valid_until | 内部模式/缓存元数据留在既有配置/任务/快照，不未经确认扩展公开报告 |
| contracts.py | LLM 字符上限已有；未规定全部 minLength、去重和完整公开报告类型 | 将生成/验证层对齐本 Schema，并加入完整报告发布前验证 |
| 路由 / 前端 | 目前读取原始持久报告 | 在适配并通过联调前，不把旧报告直接宣称符合新 Schema；不可通过删除字段导致演示标识消失 |

本轮只交付契约、机器 Schema 与独立检查脚本，不修改上述业务代码、不迁移数据库、不启用真实行情或模型、不部署。剩余 API/SSE 缺口继续按第 6.6 节推进。

后续后端适配已接入公开投影、identity 状态、完整验证和旧报告只读兼容，见 [后端契约核对记录](docs/backend-contract-audit-20261130.md)。此记录不改变本节冻结规则，也不表示第 6.6 节 REST/SSE 缺口已获批准；本轮业务变更未部署公网。

### 5.5 原 PRD r_example 完整响应

原示例逐字保留。以下价格、时间和指标只演示结构，不代表真实 AAPL 数据。该示例通过本 Schema 结构校验；其通用 SEC 搜索链接按原 PRD 明确不能通过生产出处核验。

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

### 5.6 验证方式

安装独立检查依赖，不改变业务运行依赖：

```sh
python3 -m pip install "jsonschema[format]==4.26.0"
python3 verify_report_schema.py
```

脚本检查 Schema 元模式、date/date-time/uri 断言、文档镜像、原 PRD 示例及正反例。测试数字为隔离夹具，不进入前端或业务数据。它不访问真实服务，也不替代完整的 AI 内容、原始来源、授权或日历验收。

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

### 6.6 B1 补充定义与发布完成清单

以下勾选表示本轮分支已补齐兼容定义，来源为现有实现与本轮补充决策，不冒称原 PRD 全文规定。它们不表示 PR 已合并、远端 CI 已通过或生产已更新。

- [x] Bearer、Google/邮箱入口、401 和 report 404 错误体与文案：第 7.1、7.2 节。
- [x] 429、Redis 503、声明、异步预算失败及 retry 映射：第 7.1 节。
- [x] request_id 与等待秒数的类型、空值、实际生成范围：第 7.1 节。
- [x] POST 的非空 report_id、在途 cache_hit、额度与重置字段：第 7.2 节。
- [x] GET run/history/report 的字段、成功 HTTP、nullable、分页与所有权：第 7.2 节。
- [x] 模块状态与可扩展 snapshot 的条件字段：第 7.2、7.5 节。
- [x] SSE event、注释心跳、ID/sequence、query 恢复、快照、章节与终态例外：第 7.3 节。
- [x] Google/邮箱共享准入、满额、管理员例外、停用及缓存语义：第 7.4、7.7 节。
- [x] 报告 Required/nullable、price_bars、Unicode 码点和闭合 Schema：第 5 节；本轮不改 Schema。
- [x] 继续 PRD v1.0 / schema 1.0 / 声明 2026_11_v1，不混入 v1.0.1。
- [x] PR #7 合入 main `d4b3c470647b195afc815fa5d594da1744288cb3`；[main CI #30](https://github.com/kaffy811/USTradingAgent/actions/runs/46933837922) 为 479 后端零跳过、45 浏览器、54 Schema、11 配置诊断及容器/隔离加密恢复通过。原 17 项真实 PostgreSQL/Redis 检查均实际执行，见 [B1 验收记录](docs/b1-p0-20261202/release-acceptance.md)。

## 数据层 Step 1 补充决定

经用户确认：七种公开 metric_id 保持不变；确定性趋势仅保存在内部上下文。仅原始财报指标非 ok 时要求 fundamentals 或字段级 data_gaps；派生指标不可计算时允许 missing/null，不伪造故障。summary.headline 只允许定性概括，不含具体价格、涨跌幅或金额。此决定对 completed 指标状态约束作最小补充，schema_version 仍为 1.0，其他字段与声明保持不变。

## 7. B1 兼容协议补充决策（b1-compat-20261202）

本节为本轮补充决策，不冒充原 PRD 原文。第 1–4 节和第 6 节保留原 PRD 抽取及历史缺口描述；其中的“未定义”不再表示本节对应字段尚未整理。当前实现的传输兼容性以本节为准。第 5 节严格报告 Schema、schema_version=1.0、disclaimer_version=2026_11_v1 和全部原始声明不变。

核对基线：生产 `7f207e457c6d1f4f8709848901e01865a76ba328`；main `40bc36ddcf403034b3a23d0205d3b24728f3220d` 的 tree=`6706285971dda6429de2aef9758d4d864ffa4fa0`，与用户从云端提供的指纹及本地 PR #5 受审树 `5d1eb7d` 完全一致。main 原始提交对象已在本地核实，独立分支以该提交为基线。生产与 main 的 backend、frontend、Compose、迁移、原契约及报告 Schema 无差异。本节依据实际路由、持久仓库、Worker、认证服务和专项测试记录现有线协议；新增的字段规则均解释其原有序列化行为，没有新造进度事件或统一替换认证错误体。

“Required”表示该响应对象出现时该键必须存在；“nullable”只表示值可为 null，不允许据此省略键。非报告响应允许向后兼容的额外字段，客户端忽略未知键；请求的 extra 规则按各请求模型执行；冻结 Report 仍禁止额外字段。代码存在或本地通过不等于已合并、CI 全绿或生产已部署，专项交付状态见 docs/b1-p0-20261202/README.md。

### 7.1. 补充决策 S1：认证与错误体兼容基线

#### 7.1.1 路由及身份

| 路由 | 方法 / 成功 HTTP | 请求 Required / nullable | 成功响应 |
| --- | --- | --- | --- |
| `/api/config` | GET / 200，公开 | 无 | `mode:string`，`disclaimer_version:string`，`real_data_enabled:boolean`，`google_client_id:string|null`，`max_registered_users:integer`；均出现 |
| `/api/auth/google` | POST / 200 | `credential:string`，1–16384 字符，Required，不可 null；禁止额外 Body 字段 | TokenResponse |
| `/api/v1/auth/google` | POST / 200 | 同上，兼容入口 | 同上 |
| `/api/v1/auth/email/config` | GET / 200，公开 | 无 | `enabled:boolean`、`admission_mode:"capped_self_service"`、`max_registered_users:integer`；均 Required，不可 null |
| `/api/v1/auth/email/challenge` | POST / 202 | `email:EmailStr`，最多 254 字符，Required，不可 null；禁止额外字段 | `challenge_id:string`（32 字符）、`retry_after:integer`；均 Required，不可 null；当前值为 60 秒；202 不证明已送达或已获准入 |
| `/api/v1/auth/email/verify` | POST / 200 | `email`；`challenge_id` 满足 `^[A-Za-z0-9_-]{32}$`；`code` 满足 `^[0-9]{6}$`；均 Required，不可 null；禁止额外字段 | TokenResponse |
| `/api/v1/auth/refresh` | POST / 200 | `refresh_token:string`，Required，不可 null；当前模型未声明禁止额外字段 | TokenResponse |
| `/api/v1/auth/me` | GET / 200，认证 | Authorization Header | UserPublic |

TokenResponse 的输出字段均存在、非 null：`access_token:string`、`refresh_token:string`、`token_type:string`（当前固定输出 `bearer`）。UserPublic 的输出字段均存在、非 null：`id:UUID string`、`username:string`、`email:email string`、`is_active:boolean`、`is_admin:boolean`、`email_verified:boolean`、`created_at:ISO datetime string`。

研究、历史、报告与 SSE 通过 `Authorization: Bearer <access_token>` 鉴权；不以邮箱字符串、查询参数或 report_id 本身授权。SSE 使用带 Header 的 fetch 流，不能无依据改成原生 EventSource 的 Cookie 协议。access/refresh 有效期当前默认分别 60 分钟 / 30 天，属于配置值，不是固定原 PRD 文案。

#### 7.1.2 实际存在的错误体家族

| 触发路径 | HTTP | 当前 JSON，Required / nullable | 兼容结论 |
| --- | --- | --- | --- |
| ResearchError | 异常指定 | `error:{code:string,message:string,retryable:boolean,retry_after_seconds:integer|null}`、`request_id:UUID string`；全部 Required；仅等待秒数可 null | 符合原 PRD 的外层结构；当前 request_id 是错误处理时新生成的 UUIDv4，不能冒称全链路请求追踪 ID |
| 研究请求解析失败 | 422 | 同上；code=`INVALID_REQUEST`，message=`请求格式无效。`，retryable=false，等待 null | 不回显被拒绝的输入 |
| auth_error / SafeAuthRoute | 指定 HTTP | `detail:{error_code:string,message:string}`；三个键均 Required，不可 null | 当前没有 error 外层、request_id、retryable 或等待字段；不得在文档中伪装成上一行 |
| Bearer 缺失、非法 JWT、refresh 当 access | 401 | `detail:string`，Required，不可 null；例如 `Not authenticated`、`Invalid or expired token`、`Not an access token` | 研究接口的鉴权失败也可能使用此形状；不是仅登录接口的例外 |
| 用户不存在 / 已停用 | 401 / 403 | `detail:string`，如 `User not found` / `User disabled` | `get_current_user` 的现有行为 |
| 账户查询不可用 | 503 | `detail:{status:"failed",error_code:string,message:string,retryable:true}`；超时另有 `phase:string`；`Retry-After: 3` | 不能简化成仅两字段 auth_error，须保留分支差异 |
| 未被业务处理器捕获的异常 | 500 | 没有冻结的 JSON 业务形状 | 不保证所有 500 都有 error 或 request_id |

**本轮补充决策：**保留并明确上述兼容形状，不改变认证报文。若未来统一错误体，须单独列明客户端读取 `detail.error_code` / `detail.message` 的影响与迁移策略；该建议不是当前已实施协议。

#### 7.1.3 关键错误的实际映射

| 场景 / code | HTTP | message | retryable / 等待 |
| --- | --- | --- | --- |
| `DISCLAIMER_REQUIRED` | 409 | 请阅读并确认最新声明。 | false / null；确认后由用户明确续发 |
| `NOT_FOUND` | 404 | 记录不存在或无权访问。 | false / null；不区分他人记录与不存在 |
| `REPORT_EXPIRED` | 410 | 记录已过期。 | false / null |
| `REPORT_NOT_READY` | 409 | 报告尚未完成。 | true / null；不可据此新建任务 |
| `INVALID_CURSOR` | 422 | 分页参数无效。 | false / null |
| `INVALID_EVENT_ID` | 422 | 事件游标无效。 | false / null |
| `RATE_LIMITED` | 429 | 请求过于频繁，请稍后重试。 | true / 距当前分钟结束的整数秒，同时 Retry-After |
| `QUOTA_EXCEEDED` | 429 | 今日生成额度已用完，请明天再试。 | false / 距下一 UTC 日的整数秒，同时 Retry-After；false 表示不能立即再生成 |
| `LIMITER_UNAVAILABLE`，创建请求限流 | 503 | 服务暂不可用，请稍后重试。 | true / null；读取接口不依赖该创建限流 |
| `INVITE_LIMIT_REACHED` | 403 | 内测名额已满（上限 50 人），如需开通请联系管理员 | 认证 detail 体，无 retryable 字段；50 是默认配置，测试或自定义部署随上限变化 |
| `EMAIL_SEND_UNAVAILABLE` | 503 | 验证码暂时无法发送，请稍后重试或使用 Google 登录。 | 认证 detail 体，无 JSON 等待字段；Header Retry-After=60；PR #4 的现有行为 |
| `ACCOUNT_MIGRATION_REQUIRED` | 409 | 此邮箱无法关联，请登录原账户或联系管理员核实。 | 认证 detail 体 |
| `DAILY_BUDGET_REACHED` | Worker 任务失败码 | 今日分析预算已用完。 | ResearchError 默认 503 / true / null，但实际异步路径只把 error_code 存入任务；不能宣称 GET run 因此直接返回 HTTP 503 或完整该错误体 |

错误码为开放字符串集合；不把此表冒称完整闭合枚举。模块缺失 reason_code、Worker error_code 和 HTTP error.code 是不同字段。限流错误的 Retry-After 为秒数字符串；当前研究处理器仅在等待为真值时加 Header。

### 7.2. 补充决策 S2：REST 成功报文

#### 7.2.1 RunEnvelope 字段矩阵

以下为当前 `Repository.read_run` 的实际输出。R=Required，N=可为 null。POST 去掉 snapshot/report；history 条目再去掉 module_status。因此不能把报告 JSON 当作任务外层，也不能把这些响应差异当 Optional 随机省略。

| 字段 | 类型 / 枚举 | GET run | POST run | history item | 语义 |
| --- | --- | --- | --- | --- | --- |
| run_id | UUID string | R，非 N | R，非 N | R，非 N | 用户请求身份；不等于共享任务身份 |
| report_id | UUID string | R，非 N | R，非 N | R，非 N | 排队时已分配；任务合并时可能改变，不得假定永远绑定旧 report_id |
| status | queued / fetching / analyzing / validating / completed / partial / failed | R，非 N | R，非 N | R，非 N | expired 是独立布尔字段，不新增第八个状态 |
| cache_hit | boolean | R，非 N | R，非 N | R，非 N | 完成缓存复用才为 true；加入在途任务通常 false，不扣额度不能反推 cache_hit=true |
| ticker | string | R，非 N | R，非 N | R，非 N | 已解析的规范代码 |
| company_name | string | R，非 N | R，非 N | R，非 N | 创建请求时保存的公司名称，不是 generated_at |
| created_at | ISO datetime string | R，非 N | R，非 N | R，非 N | 发起时间；生产 PostgreSQL 为带时区时间，SQLite 测试可能返回无偏移格式，不能拿该测试差异当生产 UTC 规则 |
| quota_remaining | integer，当前 0–3 | R，非 N | R，非 N | R，非 N | 3 减去当前 UTC 日 reserved/settled 请求数，最小 0；共享在途/缓存不占新额度 |
| quota_reset_at | ISO UTC datetime string | R，非 N | R，非 N | R，非 N | 下一 UTC 日 00:00:00；当前为 +00:00 格式，不强制字面 Z |
| module_status | object | R，非 N | R，非 N | 不出现 | 初始可能 `{}`；取数快照后五模块，见下 |
| error_code | string | R，N | R，N | R，N | 持久任务错误码；没有完整 retryable / message / 等待信息 |
| expired | boolean | R，非 N | R，非 N | R，非 N | 内容保留期到期，或成功报告正文已移除 |
| is_demo | boolean | R，非 N | R，非 N | R，非 N | 来自任务 model_version，不由当前全局开关重贴标签 |
| snapshot | object | R，N | 不出现 | 不出现 | 过期为 null；未取数时仅部分内部字段；不是冻结的报告 Schema |
| report | Report object | R，N | 不出现 | 不出现 | 未完成、失败或过期通常为 null；可读时遵守原第 5 节 16 字段 Schema |

GET run 成功为 200，包括仍在运行、失败或内容过期的保留历史。POST 在当前 status 属于 completed/partial/failed 时返回 200，其余返回 202；同幂等键重放旧失败任务也可能 200，不能把 HTTP 200 一律解释成研究成功。

`module_status` 的已出现模块键为 identity、quote、bars、fundamentals、news；值为 `ok|missing|stale|failed`，不是 ToolResult 对象。初始空对象允许；不能要求 queued 一定有五个键。最终报告的 `source_status` 则严格要求五个键，规则不变。SSE 进度帧的 module_status 还允许 null，不能与 REST 容器可空性混淆。

#### 7.2.2 请求与权限

- POST Body 的 ticker、disclaimer_version 为 Required string、非 null；禁止额外字段。ticker 由现有 normalize_ticker 进行 trim、ASCII 转大写、最长 8 字符及正则验证；声明版本要求精确匹配 `2026_11_v1`。
- Idempotency-Key 是 Required Header，由 UUID 解析器验证；缺失或无效走 INVALID_REQUEST / 422。并未限定 UUIDv4，不能在文档中增加未实现限制。
- 指纹在别名解析前，由规范化 ticker 和声明版本计算。BRK-B 与 BRK.B 即使指向同一证券，复用同 Key 仍可能冲突；客户端改变请求内容须换 Key。
- 声明检查、创建限流在幂等重放之前，因此旧 Key 重放也可能被新声明或限流阻断。不得承诺重放完全不触及限流。
- 只读 run、SSE、history 都按当前 principal.id 查询 AnalysisRun.user_id；报告读取必须存在该用户仍在保留期内的关联 run。知道 report_id、同股票或同 CIK 不授予读取权。
- 别人的有效 UUID 与不存在的有效 UUID 使用相同 NOT_FOUND / 404。路径不是 UUID 时为 INVALID_REQUEST / 422；这属于语法校验，不能一律写成 404。
- 共享报告可以经不同用户各自的 run 读取；各用户历史、run、额度保持私有。当前 GET report 不允许仅凭公共链接访问。

#### 7.2.3 History 与 Report

| 项目 | 当前实现 |
| --- | --- |
| history 认证与成功 HTTP | Required Bearer；200 |
| query | limit 为 Optional integer，默认 20，1–50；cursor 为 Optional string，默认 null；未知 query 当前被忽略 |
| response | `items:array<HistoryItem>` 和 `next_cursor:string|null` 均 Required；空历史 items=[]、next_cursor=null |
| 顺序 | created_at 降序，再 UUID 降序，复合游标分页 |
| 游标 | 当前生成 `created_at + "|" + run_id`；客户应原样 URL 编码回传，视为不透明值，不自行拼接 |
| 已知校验不足 | datetime.fromisoformat 接受的时间格式比严格 UTC 更宽；未规定游标最大长度。推荐严格 UTC/长度校验，但不能把未实施限制写成当前规则 |
| report 认证 / 成功 HTTP | 通过本人关联 run 授权；200 返回第 5 节 Report，无新外层 |
| report 过期 / 未就绪 | 内容过期 410 / REPORT_EXPIRED；尚未完成 409 / REPORT_NOT_READY；无本人关联 404 / NOT_FOUND |

JSON 成功报文 Content-Type 为 application/json；本轮记录已输出字段，不把 ORM 或 Python dict 当作 `additionalProperties:false` 的运行时执行证据。请求 extra 策略、响应投影和严格报告 Schema 分开说明。新增严格响应模型或统一拒绝未知 query 需要单独兼容评估。

### 7.3. 补充决策 S3：SSE 当前线协议

#### 7.3.1 入口、帧与 ID

入口：`GET /api/analysis/runs/{run_id}/events?after_event_id=0-0`，Required Bearer。授权和 run 存在性在返回 StreamingResponse 前验证。成功 HTTP 200；Content-Type 为 text/event-stream（框架附 charset）；Cache-Control 为 no-store，X-Accel-Buffering 为 no。

after_event_id 为 Optional string，默认 `0-0`，当前校验为 Python `re.fullmatch(r'\d+-\d+', value)`。业务值是 Redis Stream ID 字符串，不是 JSON sequence，不是 UUID。当前正则没有限制 ASCII 数字、位数或 Redis 64 位边界；文档不能声称已有限制。`Last-Event-ID` Header 当前不参与恢复；query 是唯一实际输入。

| 帧类别 | id | event | data 的 Required / nullable |
| --- | --- | --- | --- |
| 初始快照 | 不出现 | snapshot | POST RunEnvelope 的全部字段；无 snapshot/report 正文；无 sequence/stage/message |
| Redis 持久阶段 | Required，Redis ID | fetching / analyzing / validating；publish 支持 STAGES 中其他名字但 Worker 正常路径不保证发送 queued/completed/partial | sequence:integer、stage:string、message:string、module_status:object|null、report_id:string；均 Required；module_status 可 null |
| Redis 章节 | Required | section_ready | 上行五字段仍存在；stage=section_ready、message=""、module_status=null；另 Required chapter、markdown、evidence_ids、metric_refs，均非 null |
| Redis 就绪 | Required | report_ready | 通用五字段；另 Required status=completed|partial；report_id 非 null |
| Redis 失败 | Required | failed | 通用五字段，message 为失败阶段原文；module_status 为 `{error_code:string}`，不是五模块状态；当前没有根级 error_code |
| 终态补发 | 不出现 | report_ready / failed / expired | 仅 report_id:string、status:任务状态；均 Required，非 null；没有 sequence、stage、message、error_code |
| 心跳 | 不出现 | 不出现 | SSE 注释 `: heartbeat`，无 JSON data，约 15 秒检查发送 |

通用持久帧：

```text
id: 1770000000000-0
event: analyzing
data: {"sequence":3,"stage":"analyzing","message":"正在分析价格变化、财务表现和近期事件……","module_status":{"identity":"ok","quote":"ok","bars":"ok","fundamentals":"ok","news":"ok"},"report_id":"<实际报告UUID>"}

```

上述为格式示意，不是实际抓包或合法完整测试数据。sequence 由每 report 的 Redis INCR 产生；id 由 XADD 产生，两者不能互换。发布失败被忽略，序列可能有缺口，TTL 到期后也不能保证永久递增。初始 snapshot 和补发终态无 ID，客户端不可用它们覆盖最后持久游标。

#### 7.3.2 顺序、回放、结束

- 每次连接先发送当前 snapshot，然后从 after_event_id 排他回放 Redis 事件；因此 snapshot 可能比紧接的旧阶段帧更新，客户端不得被旧帧回退状态。
- 四个 section_ready 固定为 price_context → fundamentals → catalysts → risks；仅在最终报告完成校验并成功持久化之后发布，不是未经校验模型 token 流。
- 流键按 report_id 隔离，最多约 200 条事件，TTL 为最后发布后 3600 秒。历史丢失时仍有当前 snapshot；Redis 失效或读取错误时继续查询持久状态，不生成新任务。
- 每轮 read_run 若发现 run 已被合并到另一 report_id，当前实现重置内部游标到 `0-0` 读取新报告流；没有额外显式 remap 事件。客户端必须以 run 状态为准，不能把所有收到事件永久绑定旧 report_id。
- 状态进入 completed/partial/failed 后发送 compact 终态并结束连接。若同一轮已回放持久 report_ready / failed，还会再补发 compact 终态，因此**当前至少一次通知，不能承诺恰好一次**。
- compact 事件选择的实际优先级：failed 状态先选 failed；否则 expired=true 选 expired；否则 report_ready。expired 的 data.status 仍是原任务状态，不能改成不存在的 status=expired。
- 当前判断过期终态放在 DONE 分支内；运行中却已超出内容保留期的异常情况没有单独冻结行为。
- 已确认产品决策：停用提交生效后，新请求每次强制查库，旧 Token、重连和 query 回放同样立即拒绝；不会用 60 秒 principal 缓存或熔断器旧身份放行。已建立 SSE 每至多 10 秒重新查库并检查 token 到期，数据库、报告读取、Redis 读取及发送均有 5 秒等待上限；含等待的停止推送和关闭期限为停用后最迟 30 秒。流内拒绝或状态不可核实时直接关闭，不新增事件，也不把用户停用写为共用任务 failed；尚未发 Header 的请求继续返回原 HTTP 错误体。
- 流已发送 HTTP Header 后发生的未捕获错误不能变成普通 JSON 错误体；客户端应断线恢复，再 GET 原 run。不得从断线自动创建分析。
- 前端已有 1/2/5 秒三次退避，之后每 5 秒 GET 同一 run。维持该协议；本轮不更名成 stage_update、ping 或 task_failed。

### 7.4. 补充决策 S4：Google／邮箱共用准入与私有权限

- 两条注册路径先取同一 PostgreSQL 注册事务锁，再取邮箱所有权锁，完成查询、总人数检查、建号及提交。总人数包含既有、停用、管理员及特批账号。
- 验证 Google 签名身份或成功消费邮箱验证码后才决定注册；challenge 的 202 不表示获得名额。新账号在人数低于上限时创建；第 51 个默认返回 INVITE_LIMIT_REACHED / 403；EXTRA_ALLOWED_EMAILS 为精确标准化邮箱特批，特批账号仍计数。
- 老账号不因人数达到 50 而拒绝。已确认产品决策：管理员支持邮箱验证码备用登录，必须已有精确 email_login_address 绑定及 email_verified_at，且账户 active；缺少已验证绑定的管理员仍以原 EMAIL_ACCOUNT_UNAVAILABLE / 403 拒绝，不能凭联系邮箱自动附加高权限。OTP 必须正常验证且一次性消费；账户冲突沿用 ACCOUNT_MIGRATION_REQUIRED，停用检查保留。Google 已绑定 subject 不重绑或重置权限，按邮箱新绑定管理员仍拒绝。管理员身份不给新注册自动特批，仍按共享 50 人上限和原 EXTRA_ALLOWED_EMAILS 处理；既有账号登录沿用所有既有用户的免重复注册计数规则。
- Google subject 冲突、多账号邮箱归属冲突、既有不同登录邮箱都不自动合并，返回 ACCOUNT_MIGRATION_REQUIRED。相同 CIK、ticker、邮箱字面相似或 Google 的点号习惯不能用于合并身份。
- 两条成功登录得到相同 Bearer 会话体系；run/report/history 权限按 User.id 关联，不按登录渠道。刷新令牌不会绕过新用户注册上限，因为不创建账号。
- 本地 SQLite 测试可观察路由和账号复用，不能证明 PostgreSQL advisory lock 的并发原子性。原两项跨渠道真实数据库测试仍需完整隔离 CI 执行。



#### 7.4.1. 2026-12-26 批准的 100 人准入候选

本轮用户批准将候选默认配置与模板的 MAX_REGISTERED_USERS 从 50 调整为 100。上方 50 人描述是原 B1 发布时点；有效限制继续以当前私密配置为准，不能把候选变更当作生产已经调整。普通新账号在总行数 < 上限时创建，默认第 101 人返回原 INVITE_LIMIT_REACHED / 403；提示为 `内测名额已满（上限 100 人），如需开通请联系管理员`，非默认配置按实际数值显示。

全部账号计数（含停用、管理员、特批）、特批例外、老账号免重复注册、同身份跨渠道复用、管理员正常 OTP 与冲突/停用规则均不变。没有新增字段、事件或迁移。候选 100 人测试不代表批准邀请或真实数据开放；生产调整仍需独立发布指令与邮箱/恢复/许可前置条件。

### 7.5. Snapshot 的条件字段与内部扩展

snapshot 根字段在 GET run 中 Required/nullable：内容过期为 null；非 null 时是可扩展 object，不与严格 Report 混用。其 security、mode、probe_failures 为当前持久仓库写入的 Required 字段；mode=demo|live，probe_failures 为可为空对象，不可 null。security 至少含 id、ticker、name、exchange、security_type、cik、active、aliases、currency；这些键存在，cik 可 null，其余不为 null。live 快照另含 market_data_provider；Alpaca 新验证身份另含 security_type_source=massive，均为内部元数据，不能加入公开报告 security。

| 条件字段 | 类型 / nullable | 出现条件 |
| --- | --- | --- |
| analysis_as_of | UTC datetime string，不可 null | 首次领取任务后写入，接管不重置；queued 初始可不出现 |
| quote | object|null | 构建取数快照后出现；失败时可能 null；可用时含 price、currency、as_of、delay_seconds、price_type、source_id、adjustment、session、bar_start 等内部口径字段；session_label 仅存在时展示 |
| price_bars | array<object>，不可 null | 取数快照后；元素沿用报告日线六字段，缺失 [] |
| metrics | array<object>，不可 null | 取数快照后；公开七字段外可含 evidence_ids、reason_code 等内部证据字段；公开投影规则不变 |
| news | array<object>，不可 null | 取数快照后；每项 id/title/description/publisher/published_at/url/related_tickers，供应商可能另含 updated_at；新闻模块非 ok 时 [] |
| sources | array<object>，不可 null | 取数快照后；沿用来源四字段，未获取到来源时可 [] |
| source_status | object，不可 null | 取数快照后；固定五模块，值为 ok|missing|stale|failed |
| data_gaps | array<object>，不可 null | 取数快照后；module/reason_code，不等于异常 HTTP error 对象 |
| is_demo | boolean，不可 null | 取数快照后，与冻结任务模式一致 |
| tool_results | object，不可 null | 取数快照后；quote/bars/fundamentals/news 的 ToolResult 包装，字段 status/provider/as_of/fetched_at/source_url/reason_code/data；as_of/source_url/reason_code/data 可 null，其余不可 null |
| price_trend | object | 取数快照后；仅内部确定性指标，不作为新公开 metric_id |
| evidence_signature | object，不可 null | 取数快照后；包含 filings_hash/news_hash 两个 string；内部证据签名，不是客户端生成依据 |
| cache_valid_until | UTC datetime string，不可 null | 取数快照后；内部缓存截止，不是报告保留期 |
| context_budget | array<object>，不可 null | 仅模型调用预留前记账时出现；不可据此臆测实时进度或自行计算费用 |

可扩展 snapshot 的其他内部字段不参与客户端功能决策。客户端只读取本节定义的可见字段并按缺失降级；请求、响应、SSE 都不返回原始模型 token、API Key、OTP 或未验证模型文本。ToolResult.data 依模块而异，属于工具内部数据，不是另建一套报告 Schema。

### 7.6. Alpaca 证券身份修正（已按用户本轮决策复用 Massive）

- Alpaca 的 us_equity、active、tradable、交易所及币种只作可用性检查，不证明是普通股；不再检查公司名称是否包含 Common Stock，也不因发行人名含 Trust/Fund 而拒绝。
- 复用现有 MassiveAdapter 的结构化 type=CS、active、locale=us、market=stocks、primary_exchange 和 USD 核验；ETF、ADRC、ADRP、PFD 等非 CS 类型明确拒绝，返回原 UNSUPPORTED_SECURITY / 422。
- 类型缺失或格式无效、参考源不可用、代码/交易所/CIK 跨源冲突均不得降级成名称判断，返回已有 IDENTITY_UNAVAILABLE / 503。Alpaca 自身确认资产不存在仍是 TICKER_NOT_FOUND / 404。
- 每次新身份查证，先读 Alpaca 资产可用性，再使用新鲜 Massive 参考元数据，并与 SEC 精确 ticker/交易所/CIK 交叉核对。只保留已审阅的 BRK-B → BRK.B 别名，不通用替换标点，不按 CIK 合并不同股类。名称允许不同，不作为匹配主键。
- 新身份缓存键为 identity:alpaca:v2:massive-cs:<ticker>，最长 86400 秒，带内部 security_type_source=massive 标记。旧 v1 名称缓存不再读取；缓存缺少正确字段、类型或来源标记时安全失败，不返回错误身份或未捕获异常。Alpaca 身份缓存未命中时强制刷新参考证据，避免旧 Massive 缓存再延长一天。
- 新 live Alpaca 任务的合并键增加内部 massive-cs-v2 隔离；旧报告不作为新完成缓存候选，旧证据也不能由轻量探测认证。旧排队/接管任务缺少类型来源证明时，在模型或行情请求前以 IDENTITY_UNAVAILABLE 失败并按原规则释放预留额度；不改写旧报告，历史仍按本人关联和冻结 Schema 只读校验。
- Alpaca 仍提供价格、日线及新闻，SEC 提供财报；公开报告来源不把参考类型查询误写为 Massive 提供报价。内部 security_type_source 不进入冻结五字段 report.security。
- 凭据与数据用途许可需覆盖两家数据源。Alpaca live 模式还需 MASSIVE_API_KEY 和 RESEARCH_MASSIVE_DAILY_LIMIT，沿用原预算/限流，不与 Alpaca 的 200 次/分钟计数混用。显式设置 live 且确认数据许可时，缺少参考 Key 或实际日上限的新分析返回原 IDENTITY_UNAVAILABLE / 503，不静默生成 Demo。现有生产显式 Demo 不需要这些凭据；公开 config 的配置完整性诊断仍沿用 effective_mode。具体身份函数缺供应商凭据时在上游请求前返回已有 DATA_ACCESS_NOT_CONFIGURED。完整费用和调用交接见 docs/b1-p0-20261202/MASSIVE_HANDOFF.md；本轮不采购或开通付费服务。
- 参考查询与其他上游请求共用原 HttpBudget：最多 12 次尝试、25 秒取数预算和现有持久计费边界。没有自动切换行情供应商、没有真实开关启用、没有交易调用或新报告字段。
- 本规则验证代码的传输及类型处理正确性，不替代真实供应商 entitlement/展示/缓存/模型处理许可及受限联调。用户已确认复用既有 Massive 参考元数据适配器的技术方向；实际账户套餐、费用及产品用途/缓存许可仍待核对。本轮不索取或使用真实凭据，不开通付费服务。

### 7.7. 已确认产品决策与兼容性

本轮以补充决策记录并保留：两套认证/研究错误体、query 型 SSE 游标、无 ID 快照/compact 终态和至少一次终态通知；不需要客户端迁移。将它们统一或改成恰好一次不属于本轮协议。

用户在本轮直接确认，无需额外产品批准：停用后的新请求立即拒绝，已建立 SSE 最迟 30 秒内关闭；管理员支持基于已验证绑定的 OTP 备用登录；本版不扩展 CS 之外证券。实施细节见 7.3、7.4、7.6。这些是明确的补充决策，不是原 PRD 原文。兼容影响是停用/不可验证连接更早关闭、停用旧 Token 不再命中缓存放行、合格管理员可正常 OTP 登录；事件类型、帧、错误体、冻结报告字段均保持。前端按已有重连和 HTTP 错误流程处理，其他用户的共用研究任务继续运行。

after_event_id 的 ASCII/Redis 数值边界限制、所有私有 REST 的 no-store、全链路请求 ID 是后续改进建议，当前未实施，不作为已经通过的行为。B1 的兼容字段定义完成不等于这些建议或真实数据上线门禁自动解除。

### 7.8. 既有健康接口与邮件回执入口

`GET /api/health` 公开，200/application/json，Required 非 null `status:string`，当前固定 `ok`。该静态响应不单独证明所有上游、数据库或邮箱投递可用。

`POST /api/webhooks/brevo` 为 PR #4 已有的服务端邮件回执入口，不是第四个页面，也不能用它登录。鉴权使用独立私密 BREVO_WEBHOOK_TOKEN 的 Authorization Bearer Header，不接受普通用户 JWT；未配置或少于 32 字符返回 404，错误凭据 401。Body 最多 32768 字节，超出 413。

| 字段 | Required / nullable | 规则 |
| --- | --- | --- |
| event | Required string，不可 null | request/delivered/deferred/hard_bounce/soft_bounce/blocked/spam/invalid/error；hardBounce、softBounce 转对应下划线值；其他字符串返回 204 并忽略 |
| message-id | Required string，不可 null | 原代码正则 `<?[A-Za-z0-9._+@=\-]{1,250}>?`；身份仅作回执哈希，不授予账号权限 |
| ts_event | Optional integer，不可 null（提供时） | 非 bool、>=0；存在时优先 |
| ts | Optional integer，不可 null（被采用时） | ts_event 不存在才采用；两者皆缺省时为 0 |
| 其他回调字段 | Optional | 忽略，不存储原始 payload 或收件人 |

成功、未知 event 和重复回执均为 204，无 JSON Body。格式错误 400/detail:string（明确文案 Invalid delivery event），依赖/告警处理失败或回执租约忙 503/detail:string；401/404/413 也使用框架 detail:string，不能伪装成 ResearchError。按 Message-ID 哈希、event、时间做 24 小时去重，不用迟到 request 覆盖 delivered；失败保留重试机会。当前外部告警按用户决定不接通，只保留错误日志；不把日志留存写成外部提醒已经验收。
