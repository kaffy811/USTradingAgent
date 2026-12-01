# 前端阶段 3 待提交清单

日期：2026-12-01。全部变更仅存在于本地工作目录；没有本轮 Git 提交 SHA 或远端 CI 记录。请在真正 Git checkout 比较既有文件后，按此明确清单审阅与暂存，不使用 git add .。

## 修改文件

- `.github/workflows/isolated-acceptance.yml`
- `STATUS.md`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/src/App.vue`
- `frontend/src/api.js`
- `frontend/src/style.css`
- `frontend/src/pages/Home.vue`
- `frontend/src/pages/Analysis.vue`
- `frontend/src/pages/History.vue`

## 新增文件

- `frontend/src/components/BaseDialog.vue`
- `frontend/src/components/DataGapNotice.vue`
- `frontend/src/components/DisclaimerDialog.vue`
- `frontend/src/components/EmailLoginDialog.vue`
- `frontend/src/components/EvidenceLinks.vue`
- `frontend/src/components/FinancialMetrics.vue`
- `frontend/src/components/PageSkeleton.vue`
- `frontend/src/components/PriceChart.vue`
- `frontend/src/components/ResearchSummary.vue`
- `frontend/src/components/StateNotice.vue`
- `frontend/src/components/StatusBadge.vue`
- `frontend/src/composables/useAnalysisRun.js`
- `frontend/src/lib/content.js`
- `frontend/src/lib/markdown.js`
- `frontend/src/lib/research.js`
- `frontend/src/styles/motion.css`
- `frontend/src/styles/tokens.css`
- `frontend/tests/browser-regression.cjs`
- `frontend/tests/compose.browser.yaml`
- `frontend/tests/run-browser.cjs`
- `docs/frontend-stage3.md`
- `docs/frontend-stage3-acceptance.json`
- `docs/frontend-stage3-pending-files.md`

## 可选验收附件

按需单独暂存 artifacts/frontend-stage3/ 下的：

- `final-browser.json`、`p0-browser.json`、`p0-browser-current.json`
- `core-pytest.xml`、`schema-check.log`
- `home-desktop.png`、`report-desktop.png`、`history-desktop.png`
- `home-mobile.png`、`report-mobile.png`、`history-mobile.png`

`backend-demo-report.json` 仅为本轮隔离后端固定 Demo 输出，供故障注入复验；可不提交，因为完整 test:browser 会重新从隔离后端取得。临时日志和 dist/node_modules 不作为源码提交。不要暂存 .env、签名密钥、验证码、令牌、测试 outbox 或数据库/备份内容。

## 保持原样

- backend/ 所有业务、测试、配置与迁移文件，及根目录 API_CONTRACT.md、report.schema.json：124 个文件 SHA-256 核对一致。
- 原认证 Store、三个路由、SSE 帧协议、数据库及真实开关。

## 本地验收

- npm run build：通过。
- 浏览器：34 passed / 0 failed / 0 page errors。
- 隔离 PostgreSQL/Redis 核心复验：311 passed / 0 failed / 0 skipped。
- Schema：54 项通过，指纹不变。
- P0 先通过，之后才加入 P1；最终含减少动态效果检查。
- CI 工作流已更新，但本轮未提交/推送、未运行远端 CI、未部署。

## Stage 3.5 续接范围（2026-12-01）

上面的 34 项浏览器、311 项核心测试和 54 项 Schema 结果属于 Stage 3 基线。当前工作目录已包含 Stage 3.5 改动，不能把这些历史结果当作新界面验收。

提交时在上方 Stage 3 清单基础上，继续核对以下文件：

- `frontend/index.html`
- `frontend/src/components/PriceChart.vue`
- `frontend/src/pages/Analysis.vue`
- `frontend/src/style.css`
- `frontend/src/styles/tokens.css`
- `frontend/src/styles/motion.css`
- `frontend/tests/browser-regression.cjs`
- `frontend/tests/run-browser.cjs`
- `STATUS.md`
- `docs/frontend-stage35.md`
- `docs/frontend-stage35-acceptance.json`
- `docs/frontend-stage35-baseline.json`
- `docs/frontend-stage35-review-20261201.json`

本轮构建、脚本语法、服务端展示核对和八组主题文字配色检查通过；124 个后端及契约文件、认证、三个路由、SSE 恢复和 Markdown 安全文件指纹保持一致。Docker 与浏览器启动受限，完整 38 项浏览器/服务检查仍待执行，远端 CI 与部署也尚未验证。独立复核证据见 `docs/frontend-stage35-review-20261201.json`。

`checkpoints/` 归档仅作本地恢复；`artifacts/frontend-stage35/render-check.json` 和 `build-review.log` 为可选附件。不要暂存 node_modules、dist、临时打包文件或测试私有数据。仍须在真正 Git checkout 与远端分支比较后提交，不以本清单代替 git diff。
