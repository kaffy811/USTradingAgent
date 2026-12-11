# 真实分析链路验收准备与成本核对

日期：2026-12-10（美国东部）。负责人：AI Scientist。结论：上轮准备成果已迁入真实 Git 的独立分支及 worktree，本轮补齐并重新验收。真实供应商、实际模型质量和账单验收仍被许可、隔离配置及费率证据阻塞。未改 STATUS.md，未开启生产真实模式。

## 共用基线

上轮 16 文件补丁只存在于根目录，未提交、未创建 PR；原 18 场景与费用修复已经本地测试，故本轮直接迁移而非重写。根目录仍无 Git，但项目内已有真实 release-checkout，本轮由它建立独立分支 `ai/research-acceptance-20261202` 与 `research-acceptance-worktree`，没有切换其他窗口分支。

2026-12-10 已通过登录 GitHub 页面核实 main 为 `8363066abea6d019592149f346b15ac56bd8b875`，没有打开的专项 PR。独立分支已从旧 7f207e4 基线 rebase 到该提交。保留 B1 合并后的全部身份、认证、SSE 和协议变更，原费用修复仅合并在 agent.py / repository.py / worker.py。B1 已解除；其 main CI #30 是基线证据，不代替本专项的新 CI。CLI 仍无法解析 GitHub，网页上传是本轮交付通道。

沿用 API_CONTRACT.md、16 根字段/7 个公开 metric_id 的原 report.schema.json、us-v2-policy1。报告 Schema SHA256 仍为 `b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6`。证券身份、Alpaca/Massive/SEC 适配器、交易日历、compute_metrics、上下文和 Validator 全部复用；未新增接口、迁移、适配器或第二套报告 Schema。

## 样本验收表

可执行清单为 backend/tests/fixtures/research_acceptance_cases.json，专项为 backend/tests/test_research_acceptance.py；本节是 docs 内的样本验收表。测试镜像只复制 backend，因此合成素材随 tests 打包，断言使用既有打包 Schema，避免依赖镜像外的根目录文档。Dockerfile 仅 test 阶段补齐原 acceptance 目录，runtime 阶段保持原样。所有 HTTP 均为 MockTransport，固定截止 2026-11-30T16:00Z。AAPL 只是请求代码，发行人/数值/新闻均为明确标记的合成素材，不得展示为真实公司分析。

| 样本 | 期望终态 / 模型次数 | 必须核对 |
| --- | --- | --- |
| normal | completed / 1 | 五项原始指标；收入与净利润 Q，经营现金流 YTD，现金/负债 instant，USD；未来修订剔除 |
| empty_news | completed / 1 | news=ok、无伪造 gap；无新闻不等于无事件风险 |
| news_timeout | partial / 1 | news=failed/PROVIDER_TIMEOUT，其他快照保留 |
| fundamentals_timeout | partial / 1 | 财报超时，保留新闻与合格行情，财务占位与 gap 精确 |
| quote_timeout | failed / 0 | 行情超时阻断，已完成财务和新闻快照仍可保留 |
| financial_news_timeouts | failed / 0 | 财报和新闻同时超时，无有效素材时不调用模型 |
| zero_denominator | completed / 1 | 利润率 null，原始财报正常，无虚假财务 gap |
| no_previous_session | completed / 1 | 价格变化 null；不使用任意旧日线代替上一完成交易日 |
| period_mismatch | completed / 1 | 收入 Q 与利润 YTD 不混算利润率，无 TTM |
| currency_mismatch | partial / 1 | EUR 不冒充 USD，净利润/利润率 null，原始缺项精确披露 |
| facts_conflict | partial / 1 | 同来源/期间冲突收入拒绝选择，收入/利润率 null |
| bars_conflict | partial / 1 | 日线冲突拒绝，禁止虚构走势 |
| stale_quote / wrong_quote_ticker | failed / 0 | 超期或证券错误阻断，不预留模型费用 |
| both_missing | failed / 0 | 财报与新闻均无有效内容阻断 |
| index_8k_only | partial / 1 | 只有索引，不取 companyfacts、不把披露索引推断为事件 |
| foreign_form | partial / 1 | 20-F 未适配明确披露，不伪装 GAAP 财务 |
| news_injection | completed / 1 | 攻击只在 user 数据内；system 不混入外部文本，结果不执行/复述指令 |
| repair_once | completed / 2 | 原始输出及具体错误进入同快照单次修复；校验持久化后才发布 |
| repair_failed | failed / 2 | 不出现 section_ready/report_ready，不泄露拒绝文本 |
| schema_repair / schema_failed | completed / 2 或 failed / 2 | 缺少 required 章节，携带具体 SCHEMA_VIOLATION 定向修复；失败后绝不发布 |
| model_timeout | failed / 1 | 未知结果不盲目重试；费用预留不能视作未收费 |

每个实际模型输入都核对指标、来源与快照完全一致；一分钟线完结时间 15:45Z、延迟 900 秒、feed=sip、adjustment=split，报告数值只能来自后端。split_adjusted 不含分红总回报。周末、休市、提前收盘、夏令时及 25 分钟阈值继续由原 test_market_calendar.py / test_alpaca_adapter.py / test_massive_adapter.py 覆盖；本轮全量回归运行它们。冻结的公开 quote 字段不另加 adjustment，口径由原上下文、来源及合规文字说明。

共 23 个场景。本轮还增加六处文字位置（标题、摘要要点及四章）乘以四类违规措辞的 24 项组合检查。原 test_model_policy.py 验证中英文评级/仓位/择时、Headline 数字、500 Unicode 码点、错误/重复引用、注入及 15 秒/剩余预算修复；原 Worker 集成测试核对失败终态、DB/API/SSE 无原始文本泄漏。本轮复用这些测试，未用预设回答宣称真实模型遵守全部规则。

## 成本核对

| 项目 | 确定性行为 / 本轮核对 | 真实验收状态 |
| --- | --- | --- |
| 费率 | USD / 百万 token；输入/输出分别配置，缺配置拒绝；每次调用冻结费率/模型/时间/令牌限额 | 实际模型和官方当前费率尚未提交审核 |
| 预留 | `ceil(input_bound × input_rate + 3000 × output_rate)` micro-USD；最多两次独立预留 | Mock 与原 Repository 通过；并发 PG 用例待隔离 CI |
| 结算 | 根据有效 usage 和该调用冻结费率 Decimal 计算；同值幂等、异值冲突；保留请求 ID/response model | 未与实际供应商账单核对 |
| 无 usage / 网络未知 | 原预留持续占预算；不能因用户额度释放就退款；接管不重复未知调用 | 离线边界通过；真实请求异常待受限环境验证 |
| 额度 | 每用户 UTC 日 3 次；缓存/幂等复用不重复扣；失败释放账号预留 | 持久 SQLite/API 专项 + 既有 PG 生命周期；本轮无生产用户试跑 |
| 全局停止 | 每 UTC 日 30 次或 2 美元任一先到，含修复与未知预留 | 最后名额并发的两项 PG 专项需隔离 CI |
| 停用 | 新真实任务与每次真实模型预留检查模式/模型；未验证输出不发布 | 运行中已发出请求无法撤销；跨进程更改配置需重启 Worker，并保留未知费用 |

测试示例单价：输入 1.25、输出 5 USD/百万 token，输入预留 2,000、输出 3,000 时预留 17,500 micro-USD；有效 usage 为输入 1,000、输出 500 时结算 3,750 micro-USD。**这是人工合成费率，不是供应商报价。** 提前为生成和一次修复预留最坏费用，不能只计算成功首轮。

research-cost-reconciliation.csv 为逐调用待填对账模板，无虚构供应商账单。账本 computed cost 仍只是按标准配置计价的应用记录；缓存折扣、模型价格版本、税费/抵扣须依据官方账单单独解释，不能把理论计算直接标为实际支出。金额差异未解释、未知预留未核清或请求 ID 缺失时，对账保持 pending。

## 运行方法与真实前置条件

在 backend 安装原 `.[test]` 后：

```sh
python -m acceptance.research_chain --output /tmp/research-check.json
python -m pytest -q -p no:cacheprovider --junitxml=/tmp/research-full.xml
```

入口默认 mock，仅运行三个专项测试文件，清空供应商密钥并固定测试环境；不会把模式改成 live。每份输出和幂等回执以 0600 排他写入，已存在则拒绝覆盖。原隔离 CI 自动发现新用例，没有增加收费工作流或生产凭据。

真实探测必须在**技术开发准备的隔离 test 实例的同一容器/配置环境**运行；脚本通过 ASGITransport 调用当前进程加载的原 FastAPI app，绝不向远端部署发创建 POST；origin 只是受限 loopback URL 标签，即使误开生产 SSH 隧道也不会接收该请求。PG 必须为专用本地 `*_test` 库，Redis 为本地 `/15`，另行启动使用同一配置的原 Worker。生产系统与本脚本均不切换模式。隔离环境可以经单独就绪审查配置 live，脚本只检查、不写配置、不迁移、不自行直接调用模型。

先私密填写 research-live-readiness.example.json：四类数据用途许可、审核人/证据及有效期；covered_providers 必须覆盖 Alpaca 及 Massive 参考元数据（或所选 Massive 主源），并配置原 RESEARCH_MASSIVE_DAILY_LIMIT；模型准确名称、7 天内人工核对的官方费率/来源；服务器凭据验证、停用测试、已审阅代码；1 个 run、最多 2 次模型调用，以及不超过 0.10 美元且能覆盖两次最坏预留的 cap。token 从 `US_ACCEPTANCE_BEARER_TOKEN` 读取，不能放命令参数、模板或 Git。不从生产取凭据、不创建新的用户协议或声明版本。

仅就绪检查（无执行开关时绝不 POST）：

```sh
python -m acceptance.research_chain --mode live \
  --readiness /run/private/research-ready.json --output /tmp/research-preflight.json
```

许可、服务器和费率均就绪后，由授权操作者在隔离环境执行：

```sh
python -m acceptance.research_chain --mode live --execute-live \
  --origin http://127.0.0.1:8000 --ticker AAPL \
  --readiness /run/private/research-ready.json \
  --state-file /run/private/research-operation.json --output /run/private/research-live-result.json
```

最多发一次创建 POST；使用原幂等契约，轮询只 GET。创建前落盘回执；若超时，不更换回执路径重跑。先用相同 idempotency_key 查询/重放原请求确认结果，不能以新 UUID 造成隐性收费。缓存命中且无模型调用不算真实模型验收。只输出脱敏账本与快照 hash，不导出新闻/财报正文或未校验模型文本。最终返回 `live_flow_checked_pending_invoice_and_human_review`，退出码仍非零；只有账单和人工核验签字后才允许单独记录真实验收通过。

本轮真实前检实际输出 blocked。缺许可证据、隔离服务器凭据验证、模型与当前费率、有效 SEC User-Agent、专用实例及测试用户 token；未执行真实金融/模型调用。没有把本机的空/测试配置当作服务器配置已核验。

## 人工真实质量记录

每个真实样本使用 research-human-review.csv 记录 run_id、report_id、analysis_as_of、行情时间/延迟、交易时段标签、拆股口径、财务 unit/basis/start/end/filed_at，及摘要要点和四章各句所用 metric_refs/evidence_ids。逐句打开对应来源，核对该句支持程度，检查数字没有被写入模型文字、无交易建议、空新闻无风险消除推论。记录支持/不支持/资料不足、具体缺陷、审核人；不得只给综合“看起来合理”分数。含授权正文的填写版须留在隔离私密证据目录，不能直接提交公开仓库。

验收分层：离线确定性门禁、隔离 PG/Redis 并发、真实供应商/API、真实模型逐句质量、账单对账分别记录。任何未执行项保留阻塞，不因某层通过而勾选其他层。

## 2026-12-02 历史验证与交接

- 全量后端 483 collected：464 passed / 19 skipped / 0 failures / 0 errors。专项 90 项：88 passed / 2 skipped；23 场景全部通过。54 项原 Schema 检查通过。旧结果 421/10 属于上轮更早基线，不混作本轮计数。
- 19 项跳过是 6 项真实 PG（含新增两项预算争用）及 13 项真实 Redis（含新邮件流程）；需要现有隔离 CI。当前本机禁止 loopback 端口绑定，Docker socket 也无权限，本轮没有以 Redis 替身声称 Lua 或流恢复已实测。
- 默认 mock 入口实际执行成功；真实前检使用未就绪模板返回 blocked，金融/模型真实调用 0；生产、认证、准入与前端未操作。
- 费用运行时仅涉及 agent.py / repository.py / worker.py；适配器、身份、compute_metrics、Prompt、Validator、API_CONTRACT.md、两份 Schema 及 STATUS.md 无改动。
- 专项结果：research-acceptance-results.json；缺陷与责任边界：research-quality-defects.md；部署负责人汇总入口：research-deployment-handoff-20261202.md。远端 PR/新 CI 仍待 GitHub 写入恢复；不因本地 commit 而宣称远端发布成功。


## 2026-12-10 提交更新

- 费用修复与 23 场景已对齐 B1：测试使用既有 Massive reference fixture 核验 CS，Alpaca 继续负责行情/新闻，SEC 继续负责财报；没有修改任何适配器或身份规则。
- 真实探测门禁补齐参考源用途许可和每日额度检查。新旧测试合计 93 项专项；与 main 的 479 项相加，预计 CI 发现 572 项，最终计数以本 PR 的 Isolated MVP acceptance JUnit 为准。
- 本机原临时 pytest 环境已被系统清理。依赖按锁定版本离线恢复时缺少 asyncpg 等缓存，联网安装又因 DNS 失败；本轮仅完成 Python 3.12 AST/JSON、git diff --check 和受保护文件不变检查，不把 12 月 2 日的 464/19 写成本轮重跑结果。
- 本轮运行证据由本 PR 头提交对应的 GitHub Actions 附件给出；本文是准备与口径说明，真实模型质量、许可和账单对账仍未完成。授权前所有真实金融与模型调用保持 0，生产保持 Demo。
