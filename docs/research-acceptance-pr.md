# PR：质量样本与模型费用验收准备

本轮日期：2026-12-10（美国东部）。独立分支 `ai/research-acceptance-20261202`，已对齐 GitHub 页面核实的 main `8363066abea6d019592149f346b15ac56bd8b875`。CLI DNS 不通，使用已登录网页上传；PR URL 和实际 CI 状态以 GitHub 本 PR 为准。

## 问题与结果

模型调用预留后更改费率，原费用按结算时配置重新计算；相同调用的不同用量还能覆盖旧记录。现将费率、模型、令牌限额及时间冻结在原 JSONB 费用记录中，用 Decimal 计算 micro-USD，结算幂等并拒绝冲突、未知调用及异常用量。保留合规格式的供应商请求 ID 和 response model，支持后续账单关联。

排队模型版本变更及停用后的新修复预留也会在收费前被阻断。继续使用原每日 30 次 / 2 美元、每用户 3 次、最多两次模型调用的账本和原 Worker；未知结果继续保守预留，不退款或盲目重试。

沿用上轮未提交的 18 个场景与修复，补齐到 23 个供应商格式场景及 24 个全位置合规检查，使用原 Alpaca/SEC、compute_metrics、上下文、NativeModel 与 Validator。默认 mock 入口、逐句人工质量表、账单 CSV 和逐用途许可/费率就绪模板均已提供。受限真实路径通过本地加载的原 FastAPI ASGI app 创建最多一个任务，不向远端生产 API 发 POST；复用隔离原 Worker，不新写分析链路。

报告 Schema、API_CONTRACT.md、STATUS.md、7 个公开指标、身份与适配器均未改变；没有数据库迁移或生产开关变更。Dockerfile 仅 test 阶段复制 acceptance，以便专项随测试镜像运行。

## 历史本地验证（2026-12-02）

- 本轮完整本地后端：483 collected，464 passed / 19 skipped / 0 failed / 0 errors。
- 90 项专项：88 passed / 2 skipped；23 个场景全部通过。包含上轮 61 项及本轮补齐 29 项，不将迁移当作全部新开发。
- 54 项冻结报告契约检查通过，两份原 Schema 保持原摘要。
- 19 项跳过为 6 项 PG（含新增预算争用）与 13 项 Redis（含当前合并基线的邮件流程）；需本轮隔离 CI。新并发测试仅用专用 `*_test` 数据库随机 schema，不清空公共表。
- 默认入口实际运行通过；缺许可/凭据/费率时真实前检 blocked，实际金融与模型调用 0。
- 本机禁止 loopback 端口绑定，Docker socket 也无权限；真实服务、镜像构建和本轮新 CI 尚未执行，不能用历史 CI 代替。
- 结果与逐文件指纹：research-acceptance-results.json。质量缺陷、尚未完成的真实验收与模板：research-quality-defects.md / research-acceptance.md。

## 当前验证与真实联调边界

- 23 场景、93 项专项（含 B1 reference fixture 适配和许可/额度门禁），预计与原 479 项合计 572。新计数及是否通过以本 PR 的 JUnit 为准。
- 本轮 Python 3.12 AST、JSON、git diff --check 和保护文件不变检查完成。临时本机 pytest 依赖被清理，锁定版本恢复受缓存缺失/DNS 阻塞，未冒充本轮本地运行通过。
- B1 的普通股识别、协议、认证和 SSE 变更保持原样；费用修复只涉及原三文件，Dockerfile 只补 test 阶段 acceptance 目录。
- 真实探测默认 mock；当前凭据、真实费率和逐用途许可未核验，真实供应商调用 0。Massive 参考源的许可、凭据、原每日请求额度也是就绪条件。
- 不改 STATUS.md，不部署或开启生产真实模式；账单和真实模型逐句核验尚未完成。部署负责人使用独立汇总回执。

## 精确候选文件

1. backend/Dockerfile
2. backend/app/us_research/agent.py
3. backend/app/us_research/repository.py
4. backend/app/us_research/worker.py
5. backend/acceptance/research_chain.py
6. backend/tests/fixtures/research_acceptance_cases.json
7. backend/tests/test_research_acceptance.py
8. backend/tests/test_research_costs.py
9. backend/tests/test_research_probe.py
10. docs/research-acceptance.md
11. docs/research-quality-defects.md
12. docs/research-live-readiness.example.json
13. docs/research-cost-reconciliation.csv
14. docs/research-human-review.csv
15. docs/research-acceptance-results.json
16. docs/research-acceptance-pr.md
17. docs/research-deployment-handoff-20261202.md

不包含 .env、实际凭据、用户数据、账单或许可正文。模板中的合成口令和单价仅用于离线测试，不能部署为真实凭据或声称是当前供应商费率。
