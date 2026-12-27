# AIScientist：模型与月度费用交付（2026-12-26，America/New_York）

状态：实现与离线验证准备；真实验收未完成。公网继续 Demo，未改生产配置。
基线：远程 main `4ea77e4a9d580ba6d569b8e776c0040044ac69bc`（GitHub 页面核对）；独立 worktree/分支 `ai/model-budget-20261226`。

## 数据交接与协议阻塞

技术开发交付仍为草案：`5615b17` KICKOFF、`7c75981` 实现，分支 `backend/marketstack-foundation-20261228`。已读其 KICKOFF 与 coverage.json：EFX/CRWD/TSLA/AVGO 0/4，均无已验证的真实固定快照。用户确认尚未进入 main、尚无 PR。

冻结 Schema 指纹保持 `b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6`。quote.price_type 只有 minute_close，七个公开 metric_id 没有 EPS、股本、TTM、估值分位。EOD close/adj_close 不得套入旧报价；supplier adjusted 不能称为仅拆股调整。没有修改适配器、身份规则、报告 Schema、SSE 或错误码。日线研报标为待联调，所需协议决定交技术开发/产品，不创建平行报告实现。无新闻时按原部分失败路径，不调用模型补新闻。

## 首发候选与费率核对

候选：OpenAI `gpt-6-luna`，官方只列该 ID（没有可锁定日期快照，需每次验收记录 response_model/request ID）。这是待实测候选，不是质量已获认证的正式投产选择。保持现有 Chat Completions + strict JSON schema 综合分析，禁用工具，不增加路由器。请求 store=false、reasoning_effort=none、service_tier=default；不请求联网/搜索/长缓存。仅显式配置此候选时添加其专用请求参数；默认模型仍为空、运行模式 demo。

2026-12-26 核对：[模型页](https://developers.openai.com/api/docs/models/gpt-6-luna)、[官方价格](https://developers.openai.com/api/docs/pricing)、[退役表](https://developers.openai.com/api/docs/deprecations)。每百万 Token：标准输入 $0.10、输出 $0.50、缓存读取 $0.01、30 分钟缓存写入 $0.125。长上下文、Fast、区域费率不同，本项目不使用。避免选即将退役的 GPT-4.1 mini 或已停用的 GPT-5 mini。对照候选仅评估 `gpt-6.1-terra`（官方标准输入 $1、输出 $5、缓存读取 $0.05），不自动调用或投产切换。

限制：官方上下文 1,050,000、最大输出 128,000；本项目每调用输入<=10,000、输出<=3,000。初次超时70秒、结构修复15秒，仍受原任务剩余120秒限制；传输重试0、结构修复最多1；网络未知结果不修复不重发。正式请求仍先经持久费用预留。

候选配置（仅内部私密环境，不复制到公网 Demo）：

```
RESEARCH_LLM_MODEL=gpt-6-luna
RESEARCH_INPUT_USD_PER_MILLION=0.10
RESEARCH_OUTPUT_USD_PER_MILLION=0.50
RESEARCH_CACHED_INPUT_USD_PER_MILLION=0.01
RESEARCH_INPUT_RESERVE_USD_PER_MILLION=0.25
```

输入预留用 $0.25 覆盖额外缓存写入不确定性，结算按冻结实际费率、原始 usage 的 cached_tokens 区分，不把预留当实际支出。含未认识的 cache-write 用量时保留预留待核账，不猜费用。标准无缓存单次<= $0.0025；含修复<= $0.005；保守两次预留<= $0.008。每次按微美元向上取整，不能把供应商发票舍入差异说成已对账。已知 Token 核算与最终账单核对分别记录。

[数据控制](https://developers.openai.com/api/docs/guides/your-data)：API 数据默认不训练（除非主动选择共享）；滥用监测内容通常保留最多30天，例外可能更久；store=false 不等于零留存，ZDR 需供应商批准。Marketstack 数据许可必须允许外部模型处理及该留存安排；不提交账号、令牌或非必要个人信息。未核对供应商账户条款或 entitlement，不自动订阅服务。

## 月度与调用账本

复用 research_reports.token_usage_jsonb，无新账本/迁移。硬上限50,000,000微美元=每UTC自然月$50，统一UTC，常量不可由管理员请求绕过。原每日$2/30次及每用户每日3次保持更严格的附加门禁；缓存/在途加入不扣新额度。首调用连同一次最大结构修复预留金额；修复在同一事务中消费该hold，不重复加总；完成/失败释放未发送的修复hold，未知实际调用自身预留保留。每次实际调用有独立ID。

全项目使用原 PostgreSQL advisory transaction lock，月度统计包含全部持久费用记录；未知费用跨月仍占可用上限，Redis重启不能清空。正文与历史清理不删除带成本的孤立报告行（仅保留费用元数据）；以后若归档必须单独审阅、不得抹预算。无已核账未知费用的人工释放入口，本轮宁可保守阻断。

保存冻结费率、输入/输出上限、UTC账期、原始usage与供应商request ID。已结算冲突、终态写入、错误关联应拒绝；live成功保存和回读均核对实际usage关联与金额。SSE复用read_run检查，继续完整校验并保存后再发布，不提前展示未校验章节。旧live报告若无必要用量证据则fail closed；不回填或改写历史报告。

## 给技术开发2：内部联调与停止条件

1. 先合入经过审阅的终态/费用修复与技术开发正式数据映射；确认四个真实时点快照及授权，不能把本轮候选配置开启到公网。
2. 独立测试库、独立Redis、原Worker/原账本；复用 `backend/acceptance/research_chain.py` 默认mock入口。该现有脚本仍针对旧数据通路；Marketstack日线映射未解决前不得把它的成功当新数据通路通过。不得绕过脚本限制直接发模型HTTP。
3. 最小对照计划：四个相同PIT快照，两个候选各4份，最多8任务/16次模型调用；总预留上界$0.352，内部硬停止额度$0.40（算入项目$50月限额）。先跑一份人工复核，再继续；账户凭据/许可/模型价格未确认时执行0次。
4. 单次最多一修复；超时/无usage/写缓存费用不明/请求标识缺失、数据口径不一致、任一质量违规、预算不足立即停止。未知计费保持reserved，禁止更换幂等键重试规避。
5. 核对每个call ID、供应商request ID、response_model、原始usage、冻结费率、预留/实际/释放金额与发票。不同模型同快照只人工比较事实准确、引用完整、缺失披露、建议违规、修复率和耗时；不让评审模型产生额外费用。
6. `cases.json` 中的结果null表示待验。填入真实证据之前不允许标记正式报告可展示或真实模型验收通过。

测试证据见 tests.json；当前PR/固定SHA由提交后记录，不能把旧CI #31写成本轮通过。


默认模拟复现（backend 为工作目录，已安装项目依赖）：

```
python -m acceptance.research_chain --output /tmp/research-mock.json
python -m pytest -q
```

live 参数须沿用原脚本的私有 readiness/state-file 和 --execute-live，不在数据映射解决前执行。Mock 报告及 costs 模板不能作为真实发票附件。账期 UTC 与使用者本地时间不同，内部对账一律按 UTC；没有新增客户端费用字段。月限触发复用冻结 DAILY_BUDGET_REACHED 错误码，后端 message 明确说明月限，交部署负责人确认前端展示不会误称次日一定恢复。
