# AI Scientist 三步候选提交清单

依据本地 Step 1 开始前快照与当前文件逐项比对生成。当前目录没有 Git 元数据，因此这是候选清单，不能替代实际 checkout 的 git status / diff；没有提交或推送，也未预填 SHA。

累计 44 个候选文件；Step 3 本轮 14 个文件。已排除临时环境、缓存、凭据、数据库、JUnit 临时文件和无关既有文档。

## Step 3 本轮

| 状态 | 文件 |
| --- | --- |
| 修改 | [STATUS.md](../STATUS.md) |
| 修改 | [backend/app/core/config.py](../backend/app/core/config.py) |
| 修改 | [backend/app/us_research/agent.py](../backend/app/us_research/agent.py) |
| 修改 | [backend/app/us_research/context_builder.py](../backend/app/us_research/context_builder.py) |
| 修改 | [backend/app/us_research/demo.py](../backend/app/us_research/demo.py) |
| 修改 | [backend/app/us_research/prompts.py](../backend/app/us_research/prompts.py) |
| 修改 | [backend/app/us_research/report_validation.py](../backend/app/us_research/report_validation.py) |
| 修改 | [backend/app/us_research/worker.py](../backend/app/us_research/worker.py) |
| 修改 | [backend/tests/test_massive_adapter.py](../backend/tests/test_massive_adapter.py) |
| 新增 | [backend/tests/test_model_policy.py](../backend/tests/test_model_policy.py) |
| 修改 | [backend/tests/test_report_contract.py](../backend/tests/test_report_contract.py) |
| 新增 | [docs/ai-scientist-pending-files.md](../docs/ai-scientist-pending-files.md) |
| 新增 | [docs/data-step3-acceptance.json](../docs/data-step3-acceptance.json) |
| 新增 | [docs/data-step3.md](../docs/data-step3.md) |

## Step 1/2/3 累计

| 状态 | 文件 |
| --- | --- |
| 修改 | [API_CONTRACT.md](../API_CONTRACT.md) |
| 修改 | [STATUS.md](../STATUS.md) |
| 修改 | [backend/Dockerfile](../backend/Dockerfile) |
| 修改 | [backend/app/core/config.py](../backend/app/core/config.py) |
| 新增 | [backend/app/us_research/adapters/__init__.py](../backend/app/us_research/adapters/__init__.py) |
| 新增 | [backend/app/us_research/adapters/calendar.py](../backend/app/us_research/adapters/calendar.py) |
| 新增 | [backend/app/us_research/adapters/common.py](../backend/app/us_research/adapters/common.py) |
| 新增 | [backend/app/us_research/adapters/massive.py](../backend/app/us_research/adapters/massive.py) |
| 新增 | [backend/app/us_research/adapters/sec.py](../backend/app/us_research/adapters/sec.py) |
| 修改 | [backend/app/us_research/agent.py](../backend/app/us_research/agent.py) |
| 新增 | [backend/app/us_research/context_builder.py](../backend/app/us_research/context_builder.py) |
| 修改 | [backend/app/us_research/demo.py](../backend/app/us_research/demo.py) |
| 新增 | [backend/app/us_research/metrics.py](../backend/app/us_research/metrics.py) |
| 新增 | [backend/app/us_research/prompts.py](../backend/app/us_research/prompts.py) |
| 修改 | [backend/app/us_research/report.schema.json](../backend/app/us_research/report.schema.json) |
| 修改 | [backend/app/us_research/report_validation.py](../backend/app/us_research/report_validation.py) |
| 修改 | [backend/app/us_research/repository.py](../backend/app/us_research/repository.py) |
| 修改 | [backend/app/us_research/routes.py](../backend/app/us_research/routes.py) |
| 新增 | [backend/app/us_research/runtime_mode.py](../backend/app/us_research/runtime_mode.py) |
| 新增 | [backend/app/us_research/sec_tags.py](../backend/app/us_research/sec_tags.py) |
| 修改 | [backend/app/us_research/tools.py](../backend/app/us_research/tools.py) |
| 修改 | [backend/app/us_research/worker.py](../backend/app/us_research/worker.py) |
| 修改 | [backend/pyproject.toml](../backend/pyproject.toml) |
| 修改 | [backend/tests/conftest.py](../backend/tests/conftest.py) |
| 新增 | [backend/tests/data_helpers.py](../backend/tests/data_helpers.py) |
| 修改 | [backend/tests/lifecycle_cases.py](../backend/tests/lifecycle_cases.py) |
| 新增 | [backend/tests/test_context_builder.py](../backend/tests/test_context_builder.py) |
| 新增 | [backend/tests/test_market_calendar.py](../backend/tests/test_market_calendar.py) |
| 新增 | [backend/tests/test_massive_adapter.py](../backend/tests/test_massive_adapter.py) |
| 新增 | [backend/tests/test_model_policy.py](../backend/tests/test_model_policy.py) |
| 修改 | [backend/tests/test_redis_real.py](../backend/tests/test_redis_real.py) |
| 修改 | [backend/tests/test_report_contract.py](../backend/tests/test_report_contract.py) |
| 新增 | [backend/tests/test_sec_adapter.py](../backend/tests/test_sec_adapter.py) |
| 修改 | [backend/tests/test_tools_agent.py](../backend/tests/test_tools_agent.py) |
| 新增 | [backend/tests/test_xbrl_metrics.py](../backend/tests/test_xbrl_metrics.py) |
| 新增 | [docs/ai-scientist-pending-files.md](../docs/ai-scientist-pending-files.md) |
| 新增 | [docs/data-step1-acceptance.json](../docs/data-step1-acceptance.json) |
| 新增 | [docs/data-step1.md](../docs/data-step1.md) |
| 新增 | [docs/data-step2-acceptance.json](../docs/data-step2-acceptance.json) |
| 新增 | [docs/data-step2.md](../docs/data-step2.md) |
| 新增 | [docs/data-step3-acceptance.json](../docs/data-step3-acceptance.json) |
| 新增 | [docs/data-step3.md](../docs/data-step3.md) |
| 修改 | [report.schema.json](../report.schema.json) |
| 修改 | [verify_report_schema.py](../verify_report_schema.py) |

## 提交前核对

本地全量 305 passed / 6 skipped，54 项契约检查通过；六项真实 PostgreSQL/Redis 验证待隔离 CI。Prompt 版本 us-v2-policy1，Schema 指纹保持 Step 1 用户批准的派生 null 补充。Step 3 未修改公开契约。

在真正的 checkout 核对以上文件与他人工作，逐项暂存明确路径并检查 diff；运行现有 isolated-acceptance 工作流。保持默认 Demo 和真实密钥空值，不把提交当作发布，也不把旧 CI #6 当作本轮证据。
