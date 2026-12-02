# 给技术开发2：Alpaca 证券类型与成本交接

用户已确认复用既有 Massive 元数据适配器的技术方向；实际账户套餐、费用及本产品用途/缓存许可仍待核对。本轮没有开通套餐、采购服务、读取真实 Key 或调用真实供应商。以下是代码要求，不冒称已核验账户实际 entitlement 或账单。

| 环境 | 凭据及许可 | 本轮影响 |
| --- | --- | --- |
| 当前生产 Demo | 不要求新增真实供应商 Key | 保持关闭；不部署，不产生真实请求费用 |
| 未来 live Alpaca | 原 Alpaca Key/Secret、SEC User-Agent，加 MASSIVE_API_KEY 与实际 RESEARCH_MASSIVE_DAILY_LIMIT | 对仅有 Alpaca 凭据的部署，Massive 是新增必需依赖；已有有效 Massive Key 可复用，无需另建适配器或账号 |
| 订阅与费用 | 现有套餐须允许参考证券类型查询及本产品用途、缓存；实际额度与超额计费须由部署负责人从账户合同核实 | 不能承诺免费或零增费；需要升级或新采购时，先列出权限缺口、套餐和报价，不开通付费服务、不启用 live |

## 精确调用路径

新分析 → AlpacaAdapter → `GET https://paper-api.alpaca.markets/v2/assets/{ticker}`（仅资产元数据，不是交易接口）→ 原 MassiveAdapter 的 `GET https://api.massive.com/v3/reference/tickers?ticker=...&market=stocks&active=true&limit=10` → SEC `company_tickers_exchange.json` 核对精确代码、交易所、CIK。参考列表为空时，原适配器还会查询 active=false，区分不存在与已停牌/退市。失败重试继续使用原 HttpBudget。

报价、拆股调整日线、新闻继续由 Alpaca 提供；财报继续由 SEC 提供。Massive 只提供结构化身份类型，不自动切换行情来源，也不写成公开报告的报价来源。Header 各自使用所属供应商凭据，不交叉转发。

## 缓存、请求增量与上限

- 新身份缓存 `identity:alpaca:v2:massive-cs:<ticker>` 最多 86400 秒；命中经格式和来源标记校验后，无新参考请求。
- 每次身份缓存未命中强制刷新 Massive 参考证据，通常增加 1 次 Massive HTTP 请求；找不到活跃代码时可能增加第 2 次 inactive 查询。每个请求最多 2 次尝试，因此失败重试也占实际供应商额度。
- SEC 索引沿用原缓存；旧 v1 名称身份缓存不读，旧 Massive 缓存不为本次新身份延长有效期。Redis 缓存不可用时可能每次都重新查证，不能据此承诺每天只查一次。
- 全部尝试仍共享每次原有 12 次、25 秒预算；Massive 使用自己的实际日调用上限，Alpaca 使用原 200 次/分钟桶，SEC 使用独立限流。不把日上限等同于供应商每分钟权限。
- 原队列、完成缓存及合并键已隔离旧名称证明；历史报告仍私有只读。参考调用不是模型调用，不另触发模型重试；供应商可能计费的失败请求不退款。

## 不可用时的行为

- 生产显式 Demo 无需真实身份源。显式 live 且许可已确认时，缺 Massive Key 或实际日上限的新分析返回已有 `IDENTITY_UNAVAILABLE / 503`，不静默生成 Demo 或改用其他行情供应商。
- live 参考源超时、403、限额/限流依赖故障、格式错误或身份冲突均返回已有 `IDENTITY_UNAVAILABLE / 503`，不回退名称判定。明确 ETF/ADR/PFD 等非 CS 使用原 `UNSUPPORTED_SECURITY / 422`；Alpaca 确认不存在为原 `TICKER_NOT_FOUND / 404`。
- 直接调用身份函数时，缺供应商凭据沿用 `DATA_ACCESS_NOT_CONFIGURED / 503`，在上游请求前停止；公共新分析入口的 live 参考配置缺失如上一行所述。
- 当前 /api/config 仍报告配置完整性计算出的 mode；该诊断不构成 live 授权，也不让显式 live 的缺失参考配置静默生成 Demo。

## 由技术开发2接续

导入更新后的 bundle，核对提交清单和摘要，创建 PR 并完成隔离 CI。真实供应商 entitlement、响应覆盖和实际费用仍单独标为待验；不能用离线类型夹具或现有旧 CI 证明。供应商联调和任何付费采购不在本轮已执行范围。
