# 前端 Stage 3.5 续接记录

日期：2026-12-01。采用 PRD v1.0 / 声明 2026_11_v1。

本轮续接 `frontend-stage35-baseline.json` 后已存在的终端界面改动。基线归档为 `checkpoints/frontend-stage3-before-terminal.tar.gz`；原 Stage 3 验收记录保留为历史证据。

## 源码范围

- 报告页头显示延迟报价及后端 price_change；缺失仍显示 —。
- 只读十字准星显示原始日线 OHLCV；本轮修正价格明细两位小数舍入，成交量零值保持为 0。
- 深色主题、等宽数字、紧凑财务矩阵、桌面双列章节、手机单列、骨架及弹层已有源码。
- 浏览器入口默认启用终端检查和减少动态效果检查。新增 4 项终端检查，完整服务回归预期为原 34 项加 4 项；尚未取得本轮完整运行结果。
- 证据标明 Stage 3.5 范围以及是否请求真实服务集成，避免把仅故障注入的检查写成完整集成验收。

相对 Stage 3 基线的源码清单：

```text
frontend/index.html
frontend/src/components/PriceChart.vue
frontend/src/pages/Analysis.vue
frontend/src/style.css
frontend/src/styles/motion.css
frontend/src/styles/tokens.css
frontend/tests/browser-regression.cjs
frontend/tests/run-browser.cjs
```

本轮另更新 STATUS.md，新增本说明与机器验收记录。提交时仍需与真实远端 checkout 比较，并保留原 Stage 3 待提交文件范围；本地没有 Git 元数据，清单不能替代 git diff。

## 本轮实际验证

| 检查 | 结果与限制 |
| --- | --- |
| Vite 构建 | 通过，55 modules |
| 两个回归脚本语法 | node --check 通过 |
| 主题文字对比度 | 8 组通过，最低 4.747:1；仅核对声明的主题配色，不替代浏览器视觉验收 |
| OHLCV 服务端渲染 | 通过：五字段、小数价格原值、零成交量、缺失日线提示及不输出 OHLCV 明细 |
| Schema 与契约指纹 | 根 Schema、后端打包 Schema、API_CONTRACT.md 与基线一致；未重跑 Schema 测试，当前 Python 缺少 jsonschema |
| 浏览器与预览 | 启动浏览器失败，127.0.0.1:4173 监听被拒；无本轮交互、截图或布局通过证据 |
| Docker 集成 | Docker socket 访问被拒，未运行本轮临时 PostgreSQL/Redis 集成 |
| GitHub | CLI DNS 解析失败、浏览器连接运行时不可用；没有本轮提交或远端 CI 结果 |

服务端渲染检查不会挂载图表，不能验证 canvas、十字准星事件、响应式布局或真实服务链路。原 34 项浏览器、311 项后端和 54 项 Schema 通过记录仅对应先前基线。

## 下一步

在可访问 Docker、Chromium 和 GitHub 的真实 checkout 中，先比对并保留已有远端分支改动，再执行：

```sh
cd frontend
npm run build
npm run test:browser
```

macOS 可设置 CHROME_BIN 为已安装 Chrome 的可执行路径。完整入口使用临时项目、临时端口及新隔离数据库；不读取生产配置。提交后执行仓库现有 Isolated MVP acceptance，核对 311 项后端、54 项 Schema、本轮完整浏览器、容器及加密恢复。全部通过后才能升级演示站；生产异机恢复仍属于 B4，不能被隔离 CI 恢复替代。

当前未发布，真实行情和 LLM 保持关闭。

## 远端交付续接（2026-12-01）

此前“未提交、浏览器受限”描述属于本地续接时的历史状态。后续已通过 PR #2 合入 main，发布代码为 `fa75a30`。PR CI #10 的 311 项后端、38 项浏览器、54 项 Schema、容器与隔离加密恢复全部通过，并已核对附件摘要及桌面/手机报告截图。主分支复验与公网部署状态以 [frontend-stage35-release-20261201.json](frontend-stage35-release-20261201.json) 和 STATUS.md 最新记录为准。生产异机恢复及真实模式仍未完成。

### 公网部署结果

2026-12-01 已部署 `a12c681`，业务代码与 CI #11 全绿的 `fa75a30` 一致。公网首页暗黑视觉、HTTPS 健康、390×844 手机首页和登录弹窗已检查。原浏览器登录过期，公网报告/历史复验待重新邮箱登录；本轮 CI 的完整报告/历史与桌面/手机截图验收通过。私有 S3 桶已创建，实际加密异机上传、第二台机器恢复及每日备份仍未完成，B4/B5 保持未关闭。详细事实见发布机器记录。
