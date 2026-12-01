# 后端契约核对记录

基线：PRD v1.0，声明 `2026_11_v1`，报告补充 `report-20261130-01`。核对起始远端提交 `14d8b9d`。本轮不部署公网、不启用真实行情或模型。

## 已冻结范围的修复

| 检查面 | 原差异 | 本轮结果 |
| --- | --- | --- |
| GET report / GET run.report | 返回内部证券属性、quote.currency/session、metric.tag/evidence_ids、is_demo、cache_valid_until | 明确投影成冻结 16 根字段及闭合子对象；缓存与交易时段保留在原有私有任务快照；演示模式保留在 run.is_demo 与 /api/config |
| 身份状态 | 最终 source_status 没有 identity | 已经主数据验证的任务写入 identity=ok；不凭模型推断证券身份 |
| 发布边界 | 只校验模型部分 | Agent 完整验证后提交；Repository 再核对快照/报告 ID 后原子结算；校验或提交失败不发布章节和 report_ready |
| 历史兼容 | 旧持久报告不符合新公开对象 | 读取时只读投影并校验；不重写旧 JSONB、不自动付费重建；无效内容拒绝发布 |
| 数值与来源 | 未完整检查闭合对象及多来源派生引用 | 启用 Draft 2020-12 和 date/date-time/uri 格式断言；核验有限数、时间、OHLC、唯一来源/指标、期间、缺口、有效指标及完整派生证据依赖 |
| 模型输出 | 允许空文本、重复引用和宽松 JSON | 严格模型 Schema、Unicode 码点长度、拒绝 surrogate/NaN/Infinity/重复 JSON 键；引用与内容仍需现有校验，最多一次修复 |
| 缺失日线 | 非 ok 日线可能参与指标计算 | 非 ok 时公开 price_bars=[]，不计算依赖该日线的价格变化 |
| Ticker 错误 | 超过 128 字符先落通用 Pydantic 错误 | 统一由原 Ticker 校验返回冻结格式错误码和文案 |
| 前端兼容 | 报价币种和时段来自被移除的内部字段 | 币种取 security.currency，时段取已有 run.snapshot.quote.session_label；演示标识继续取 run.is_demo |

根目录 report.schema.json 保持原指纹不变。Docker 后端构建只包含 backend，故将同内容模式打包到 app.us_research；CI 比对两份内容，避免漂移。

真实模式另有快照核验：已完成交易日、分钟报价所属时段/授权延迟/新鲜度、SEC accession 文件匹配及新闻窗口。此处代码与离线校验不能替代 Step 5 的实际数据许可、供应商和模型验收。

## REST / SSE 尚未冻结的兼容边界

API_CONTRACT.md 明确说明只冻结报告。没有把现有实现反向宣布为产品协议。

| 接口 | 保持的现有行为 | 尚待产品冻结 |
| --- | --- | --- |
| POST /api/analysis/runs | Bearer 登录、UUID Idempotency-Key、新建 202、完成缓存 200、原子额度与共享任务 | 完整响应必填性、在途复用、额度重置字段、最终失败重放语义 |
| GET run | 私有 run，返回 status/module_status/error_code/report_id 及现有任务信息 | 外层字段、可空性、权限错误及 ID 编码 |
| GET history | 私有 items/next_cursor、倒序稳定游标，默认 20、上限 50 | 外层/分页字段和参数完整约定 |
| SSE 进度 | 原有 queued/fetching/analyzing/validating 事件和精确阶段提示；Redis Stream ID、sequence | 是否改为 stage_update、ID/sequence 编码和所有载荷 |
| SSE 成功 | 完整校验及持久化后按 price_context/fundamentals/catalysts/risks 发布 section_ready，再 report_ready | 章节标识/正文和终态完整载荷 |
| SSE 恢复 | snapshot、after_event_id 回放、15 秒注释心跳、终态兜底；Redis 丢失读持久结果 | 快照/失败事件名与封装、心跳是否改 ping、连接结束规则 |

现有事件帧通过回归检查，新增或改名 stage_update/ping/task_failed 仍需产品决策。`snapshot` 和终态兜底帧沿用现有无 ID 形式，不冒充已经满足待定的全部帧协议。

## 数据库

沿用 SQLAlchemy 异步会话和现有 Alembic。没有 DDL 或数据回填；账户外键仍引用 app_users，stock_master 主键/字段/旧数据不重建。缓存截止时间保存在原有 data_snapshot_jsonb，公开报告不再承载内部缓存字段。

现有数据库验收覆盖空库 fresh 迁移、旧表兼容增量迁移、20 用户同股票合并一个任务、持久预算、租约接管和留存清理。本轮已在真实 PostgreSQL / Redis 的隔离 CI 中重新执行并通过，旧记录不计作本轮证据。

## 验证

- 本地 Python 3.12：65 passed、5 skipped、0 failed；5 项跳过依赖真实 PostgreSQL/Redis。
- `python verify_report_schema.py`：51 项通过，冻结 Schema 指纹未变。
- `npm run build`：通过。
- 新增回归覆盖 HTTP 完整报告/错误、旧报告只读兼容、未验证内容不发布与额度释放、SSE 提交顺序/帧/游标、Unicode/类型/引用以及缓存键不受传输时间影响。
- [完整 GitHub 隔离 CI #6](https://github.com/kaffy811/USTradingAgent/actions/runs/46555671535)：成功；实现提交 `c9f18823b0c93034808617b74127091beb6e7996`。
- 下载的 JUnit：70 tests、0 failures、0 errors、0 skipped；browser_acceptance / deployment_acceptance / demo_deployment 均为 passed；真实供应商调用 0。
- 证据附件 SHA-256：`f4b792573c1d761773f8ac3ac8cadece4df2b4a115a0fd52f07d77696c93932e`。
- 加密恢复是 CI 中恢复到第二个独立空库，不是生产异机恢复；生产备份事项仍未收口。
- [机器可读验收结果](backend-contract-acceptance-20261130.json)。
- 本地不能访问 Docker socket；CLI 无法解析 GitHub。未因此改用生产数据库或假造 CI 结果。
