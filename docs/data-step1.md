# 数据与计算 Step 1

本轮在本地源码完成，未部署、未启用真实行情/模型，未提交或推送 Git。远端 CI 仍须在真正 checkout 执行；旧的 70 项通过记录不作为本次证据。

## 行为

- `adapters/massive.py`：BRK-B 候选别名经 BRK.B 主数据确认；普通股/USD 范围提前校验；分钟线只选正常时段且满足授权延迟、时效；核验证券和 adjusted；日线排序、去重、校验并限制 120 根。拆股调整元数据留内部快照，不含分红总回报。
- `adapters/sec.py`、`sec_tags.py`：仅标准 US-GAAP 核心五项；按完整期间/币种分组，再选择截止时公开的修订和标签；异常期间不猜测，不从累计强推单季或 TTM。8-K 仅索引；20-F/6-K 明示未适配。缺少精确公开时间时，按 ET 申报日期结束后的保守边界处理。
- `metrics.py`：七种公开指标固定；缺值 null；实际上一交易日匹配；同期间同币种利润率。内部五个完整交易日首尾价格方向仅供定性描述，引用 bars，不新增公开 metric_id。
- `worker.py`、`repository.py`：SEC Redis TIME 滚动窗口五次/秒；限速等待受 HTTP 总预算限制；分析截止保存在原 JSONB，接管不重置；旧租约仍拒写。
- `agent.py`：使用新数据结构并保持公开投影；内部趋势进入模型上下文；初始 headline/趋势提示约束接入。完整上下文裁剪与 Prompt 修复工程留后续阶段。
- Demo：固定截止 2026-11-20T21:15:00Z，分钟收盘价时点 21:00:00Z；固定日线已完成且经过授权延迟。新任务和配置继续显示演示标识，旧报告不重写。
- 日历进入基础依赖；Docker 基础镜像增加日历导入检查，CI 原有 backend[test] 安装即可运行真实日历测试。

## 用户批准的契约补充

七种公开指标与 16 根字段不变，schema_version 仍为 1.0。仅调整 completed 指标条件：原始财务指标必须 ok；profit_margin/price_change 不可计算时允许 missing/null，无需虚构财务故障。缺失原始财务指标仍须 data_gaps。headline 不能包含具体价格、涨跌幅、金额或倍数。

根 Schema、打包副本与 API_CONTRACT 镜像一致。新指纹：`b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6`。

## 验证

本地 147 项：141 passed、6 skipped、0 failed、0 errors。Schema 检查 54 项通过。六项跳过为真实 PostgreSQL/Redis 测试，包括新增 Lua 滚动限速；无隔离服务时不冒充通过。Docker socket 不可用，未重建镜像或运行浏览器验收。

四组新增测试为 `test_massive_adapter.py`、`test_market_calendar.py`、`test_sec_adapter.py`、`test_xbrl_metrics.py`。测试禁止实际外部 HTTP，通过 MockTransport 验证请求、响应和完整真实适配器到最终报告的链路；ASGITransport 验证 API。覆盖真实日历、修订截止、期间/币种、前收盘、零分母、内部趋势、可空派生报告、headline、接管与预算。

在已安装项目依赖的隔离环境执行：

```sh
cd backend
python -m pytest -q -p no:cacheprovider
cd ..
python verify_report_schema.py
```

现有 CI 提供临时 PostgreSQL/Redis并运行全部测试、Schema 镜像比对、浏览器、容器和恢复验收；新增 Lua 测试不需外部 SEC 请求。所有真实生产开关保留关闭。

机器结果见 [data-step1-acceptance.json](data-step1-acceptance.json)。
