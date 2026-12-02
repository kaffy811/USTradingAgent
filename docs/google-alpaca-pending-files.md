# Google / 50 人准入 / Alpaca 待合入清单

基线为 main `2485dff6b4357270f1761b3c9a0cbb89cdbb0290`。工作目录仍没有 `.git` 元数据；本清单明确限定候选路径，不能使用 `git add .` 代替核对。审阅分支为 `google-alpaca-private-beta-20261201`，隔离测试通过不代表已合并或部署。

37 个候选文件已上传到审阅分支；GitHub 与 main 的差异为 37 个文件。测试提交 `0d015b0f20bbbf34396f575eaf63e91028737a6a` 的 [CI #13](https://github.com/kaffy811/USTradingAgent/actions/runs/46756331045) 全绿：370 项后端、42 项浏览器、54 项 Schema，以及前端构建、容器部署和隔离加密恢复。CI 后仅补齐 `STATUS.md`、本清单、交接说明及验收 JSON 四份文档，未更改受测源码；候选摘要对应这些文档补齐后的当前文件。

## 功能、测试与说明

```text
.env.example
compose.demo.yaml
STATUS.md
backend/app/core/config.py
backend/app/main.py
backend/app/demo_preflight.py
backend/app/routers/auth.py
backend/app/services/account_admission.py
backend/app/services/email_login.py
backend/app/services/google_auth.py
backend/app/us_research/routes.py
backend/app/us_research/runtime_mode.py
backend/app/us_research/tools.py
backend/app/us_research/cache.py
backend/app/us_research/context_builder.py
backend/app/us_research/repository.py
backend/app/us_research/worker.py
backend/app/us_research/adapters/alpaca.py
backend/app/us_research/adapters/massive.py
backend/app/us_research/adapters/common.py
backend/tests/conftest.py
backend/tests/test_context_builder.py
backend/tests/test_massive_adapter.py
backend/tests/test_google_auth_and_cap.py
backend/tests/test_alpaca_adapter.py
frontend/src/api.js
frontend/src/stores/auth.js
frontend/src/components/EmailLoginDialog.vue
frontend/src/lib/google.js
frontend/tests/browser-regression.cjs
deploy/Caddyfile
deploy/demo.env.example
docs/google-alpaca-private-beta.md
docs/google-alpaca-pending-files.md
docs/google-alpaca-acceptance-20261201.json
```

另保留上一轮管理员确认恢复密码已独立保存的两份文档变更，内容只有状态及确认依据，没有密码：

```text
docs/b4-offhost-restore-20261201.md
docs/b4-offhost-restore-20261201.json
```

共 37 个候选文件。新增主功能文件为共享准入服务、Google 验签服务、Alpaca 适配器、两份后端测试及前端 GIS 加载器；其余为已有文件修改和本轮说明。`.env.example` 是空凭据模板，不能上传 `.env`、`deploy/demo.env`、backup.env、restic.password、私钥、数据库导出、验证码或令牌。

## 兼容与复验

- 两条迁移链、公开报告 Schema、声明版本及三个页面不变；新增路由仅是认证 API。
- Massive 的旧回归显式选择 Massive，避免因新默认源为 Alpaca 而把供应商形状测试改成隐式选源测试；没有删除或跳过原断言。
- 离线测试统一忽略环境代理并继续禁止默认 HTTP transport，避免操作者的 SOCKS 设置影响测试客户端构造。生产 HTTP 逻辑没有通过测试替身放行。
- 本机缺少 Docker socket 权限，PostgreSQL/Redis、服务重启和 Chromium 完整回归在原隔离工作流执行；新增真实数据库并发用例不在 SQLite 上假装验证锁行为。
- 合入前以 [机器记录](google-alpaca-acceptance-20261201.json) 的源码摘要、实际 CI run 和附件为准。默认 Google Client ID 空值，Alpaca/Massive/LLM 真实密钥均空，不执行付费调用或生产迁移。
