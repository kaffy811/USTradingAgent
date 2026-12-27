# 质量与费用问题清单

| ID | 问题 | 本轮处理 / 验收状态 |
| --- | --- | --- |
| AI-BUDGET-01 | 原日预算不保证每月50美元，清理可能删除月内计费记录 | 复用原PG锁与JSONB账本，增加UTC月限；含费用记录不随正文/历史删除；离线测试待tests.json最终结果 |
| AI-BUDGET-02 | 首次调用未提前保留单次修复费用 | 增加最大修复hold，第二次原子转移，终态释放未使用hold |
| AI-USAGE-01 | 原始usage未保存，无法核对缓存折扣；成功回读未关联usage | 原始usage与请求ID持久保存，冻结缓存费率，金额复算；成功保存/回读fail closed；未知写缓存费用待核账 |
| AI-QUALITY-01 | 隐含“现在上车”措辞 | 沿用同一Validator补齐过滤；原标题/摘要/四章门禁保留 |
| DATA-01 | EOD/adj_close与minute_close、split_adjusted契约不符 | 阻塞真实研报，由技术开发/产品确认；本轮不改Schema/适配器 |
| DATA-02 | 四案例真实快照覆盖0/4 | 待数据底座交付，所有真实费用/usage/报告为null，不伪造样本 |
| LIVE-01 | 内部许可、服务器凭据、账户费率及发票未就绪 | 真实调用0，候选未完成真实质量比较，不启用公网 |
| CI-01 | 本地可执行纯离线回归；真实PG/Redis及新的远端CI需执行 | 未执行不能记通过；以tests.json实际记录为准 |

历史SEC重述/PIT回归复用现有test_sec_adapter/test_xbrl_metrics；Marketstack历史重述快照及EPS/股本/TTM来自技术开发，不由AI重建。没有扩展七个公开metric_id。
