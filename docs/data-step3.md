# Prompt、内容门禁与定向单次修复 Step 3

三步 AI 模块已在本地完成。默认 Demo、数据许可 false、真实行情和 LLM 密钥空值均保持；未提交、未部署、未消耗真实付费 API。公开报告仍为 16 根字段、七种 metric_id；Schema 与声明版本不变。

## 实现与边界

| 模块 | 本轮行为 |
| --- | --- |
| prompts.py / config.py | 固定中立角色，禁止猜测、联网、工具和计算；外部文本及前次输出作为不可信数据；禁止投资指令、保证收益和数字叙述。通过 metric_refs / evidence_ids 表达量化含义。版本 us-v2-policy1 隔离旧缓存。 |
| report_validation.py | 原严格 Schema、Unicode、引用和快照校验保留；补齐中英文 Hold/仓位/择时等、NFKC/零宽/Markdown 伪装、中文数字标题、缺失模块越界、无引用事实和仅元数据证据门禁。缺失章节仅允许受控的资料不足文案。 |
| agent.py | 仅一轮综合生成；内容、引用或结构失败时传入精确 previous_raw_output 和结构化 validation_errors，最多修复一次；完整报告校验也在修复循环内。失败输出不向前端发布。 |
| context_builder.py | 修复原文和错误列表完整保留；按解码消息与 Schema 的 UTF-8 字节上界加 1024 协议余量计预算。可继续裁剪新闻正文，不能删引用元数据；容不下完整修复输入时直接失败。 |
| worker.py / demo.py | 沿用任务冻结截止时间并传递 deadline；修复受剩余总时间与 15 秒限制。Demo 同样使用模块缺失占位规则。 |

所有模型请求固定 system/user 两条消息，提供严格 JSON Schema，不提供 tools；max_completion_tokens 为 3,000，输入上界为 10,000。Schema 发送副本只移除 UI title 注解，验证约束仍全部保留；发布前再用根契约验证。

错误列表包含 code、字段 path 和静态修正提示；Schema 长度错误同时提供规则名与限制值。诊断不包含被拒绝的正文。原始模型文本仅保留于当前进程的模型对象与下一次修复请求，不进入报告、任务 JSONB、SSE 或应用日志；任务快照仅保存预算、可见引用及错误代码。

首次网络/响应信封失败不触发盲重试。费用预留前验证上下文预算；第二次费用预留仍须通过持久预算账本。未知网络结果继续占用已预留调用。修复结构、内容或引用再次失败为 OUTPUT_INVALID；超时为 MODEL_TIMEOUT，无法容纳修复原文为 REPAIR_INPUT_TOO_LARGE。所有失败路径均无章节发布，Worker 记录失败并释放用户额度。落库完成后才有 section_ready / report_ready。

缺日线时不得用报价编造历史趋势；新闻空列表与服务失败保留不同状态，但均不能生成近期事件；财务缺失不能用其他来源编造财报分析。拆股调整不等同分红总回报，无新闻不等同无事件风险。8-K 未解析正文只能证明申报索引，SEC 原始正文不加入本轮模型上下文。

本地文字规则是可复验的确定性门禁，不声称穷尽自然语言幻觉或所有注入变体。MockTransport 注入用例证明指令/数据隔离、协议和失败处理，并不等同于真实供应商模型的攻击评测。

## 验证结果

2026-11-30（America/New_York）：全量 311 项，305 passed、6 skipped、0 failures、0 errors；新 test_model_policy.py 共 84 项全部通过；54 项契约检查通过。三条已知依赖弃用警告来自 passlib/crypt 与 Alembic path_separator，不是失败。

新增用例覆盖新闻/SEC 注入、输出指令回显、中英文评级/仓位/择时、阿拉伯/全角/中文金额标题、缺模块越界、裁剪正文引用、无引用事实、错误与重复引用、501 中文/emoji 定向修复、500 Unicode 边界、重复 JSON 键/非有限数/坏 JSON/截断输出、原文与快照冻结、修复输入溢出、费用耗尽、剩余 deadline、15 秒请求超时、最多两次调用，以及 Worker 成功/失败的数据库/API/SSE 文本隔离。

六项跳过是独立 PostgreSQL fresh 迁移与已有库迁移，以及真实 Redis 限流、流游标、验证码竞态和 SEC 滚动窗口。SQLite/隔离 Redis 替身用例不替代这些真实服务测试。本次未执行新远端 CI、Docker/浏览器或受限真实供应商调用。

本次本地命令（backend 内运行 pytest；验证 Schema 在根目录运行）：

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/ustrading-contract-venv/lib/python3.12/site-packages /tmp/ustrading-step1-venv/bin/python -m pytest -q -p no:cacheprovider --junitxml=/tmp/ustrading-step3-pytest.xml
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/ustrading-contract-venv/lib/python3.12/site-packages /tmp/ustrading-step1-venv/bin/python verify_report_schema.py
```

上述临时环境只是本机依赖位置。隔离 CI 安装 backend 的 `.[test]` 后，直接执行 `python -m pytest -q -p no:cacheprovider`、`python verify_report_schema.py` 和 `cmp report.schema.json backend/app/us_research/report.schema.json`。现有 `.github/workflows/isolated-acceptance.yml` 已提供两个 PostgreSQL 测试库及 Redis，并自动发现新用例，不需要真实付费凭据。测试默认拒绝外部 httpx transport，模型与适配器用 MockTransport，API 用 ASGITransport。

Schema 指纹：b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6。机器结果和测试源码指纹见 [data-step3-acceptance.json](data-step3-acceptance.json)，三步候选提交文件见 [ai-scientist-pending-files.md](ai-scientist-pending-files.md)。

## 交接

阶段 2 的 AI 代码与离线验收已完成；阶段 5 仅完成真实实现路径的离线验证。数据许可、私密凭据、真实费率/账单、供应商行为与生产异机恢复仍需后续验收，真实开关继续关闭。

本地无 Git 元数据，候选文件清单依据修改前快照生成，不能替代实际 checkout 的 git status / diff。转入真正 checkout 后逐项核对差异，执行隔离 CI；不批量暂存其他人的修改，不预填提交 SHA，不将本轮本地测试写成已发布或 CI 通过。
