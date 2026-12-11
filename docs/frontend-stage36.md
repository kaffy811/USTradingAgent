# Stage 3.6 前端视觉与动效验收

更新时间：2026-12-10（America/New_York）。本轮仅前端、前端验收及本说明；不覆盖 STATUS.md，不合并或部署。

## 最新基线与实现状态

- 已从已登录 GitHub 页面核实 main 为 `5415222ff705d35af08dfdd526279ff710ffc93d`。本地已具备同一提交；远端独立分支 `frontend-stage36-review-20261210` 从该 main 创建。专属本地 worktree 为 `frontend-stage36-review-worktree-20261210/`。
- 已核实远端前端最近改动仍为 `7f207e4` 邮件倒计时；本地对比两个基线的 frontend/ 无差异。既有 Stage 3.6 尚未合入 main。远端唯一现存 PR #11 为 AI 专项，并非本轮前端交付。
- 本轮复用已有 Stage 3.6 实现，不重写极光、轨迹或章节。原分支已保留新版登录脚本和 60 秒重发冷却；所有源码保护检查以本轮 main 为基线。
- 本地网络 CLI 仍无法解析 GitHub，本地端口和 Docker 仍被拒绝。浏览器连接已恢复，因此改为通过 GitHub 审阅分支与既有隔离 CI 取得实际浏览器、截图和录屏证据。CI 通过前不标记完成。

## 视觉行为与保护范围

| 功能 | 实现 |
| --- | --- |
| 首页极光 | 青蓝/紫色低透明度 CSS 渐变，24 秒缓慢位移，仅搜索区 |
| 抽象装饰 | 少量网格及流动光线，不显示价格、成交量、市场活动、日志或百分比 |
| 研究轨迹 | 绑定既有 queued、fetching、analyzing、validating；当前阶段高光，终态停止，不补造未观察到的阶段 |
| 章节淡入 | 仅当前页面先观察到活动阶段、后取得已校验 report 时，章节容器淡入 240 毫秒；直接打开完成报告/历史无进入动画，正文与图表不持续运动 |
| 登录 | Google、邮箱备用、SDK 加载/失败、登录请求处理及内测满额原文；认证脚本、重发冷却与禁用逻辑不变 |
| 手机 | 640 像素以下只保留一层静态极光；移除网格、流光及重背景模糊 |
| 减少动态效果 | 关闭新增持续动画与章节淡入，保留静态状态 |
| 隐藏暂停 | visibilitychange 只暂停 CSS 动画；不暂停请求、SSE、任务恢复或计时器，卸载清理监听 |
| 可访问性 | 装饰 aria-hidden、inert、pointer-events:none，不参与点击、键盘焦点或屏幕阅读 |

仅三个路由 `/`、`/analysis/:runId`、`/history`。认证、API、SSE、额度、缓存、Schema、依赖、后端、部署及 STATUS.md 保持基线。保留 OHLCV 小数精度、来源与时间、缺失状态、Demo 标识及免责声明。

## 验收范围与证据状态

既有 45 项浏览器检查全部保留，新增 7 项视觉检查和 1 项实际任务录屏检查，完整预期为 53 项。

1. 桌面 1440、手机 360/390 像素：首页、报告、历史无横向溢出及全页截图。
2. 装饰不拦截点击、不进入焦点序列，搜索快捷键可用。
3. 背景最大叠加亮度下的文字对比度；同时核对已有终端配色。
4. 手机静态单层背景、减少动态效果、弹窗状态。
5. 隐藏时动画暂停而原任务继续读取；完成后高光停止。
6. 章节只在真实状态转为已校验报告时淡入，刷新完成报告不重复淡入。
7. Google SDK 加载、登录请求处理中、满额、SDK 失败及邮箱备用。
8. 真实隔离后端 Demo 任务的阶段推进与终态停止录屏。

记录来源严格区分：三页/故障截图使用隔离后端原始 Demo 报告与浏览器测试层故障注入；动效录屏直接进入新隔离任务页，阶段来自实际 GET/SSE 驱动，不伪造序列。复用原验收 Worker 的 8 秒取数等待，不修改后端。录屏不包含邮箱、验证码或令牌，也不调用真实金融或模型供应商。

预期 CI 附件位于 `artifacts/frontend-stage36/`：

- `home-1440.png`、`report-1440.png`、`history-1440.png` 及对应 360/390 像素截图。
- `login-loading-390.png`、`login-processing-390.png`、`login-full-390.png`、`login-failed-390.png`。
- `progress-reduced-360.png`、`overlay-contrast.json`、`final-browser.json`。
- `actual-progress-desktop.png`、`analysis-progress.webm`、`actual-progress.json`。

本地复验入口：

```sh
cd frontend
npm ci --no-audit --no-fund
npx playwright install --with-deps chromium
npm run build
npm run test:browser
```

附加源码保护与 Vue 生命周期检查：`node frontend/tests/verify-stage36.cjs`。服务端渲染与声明配色计算不能替代浏览器、截图或录屏验收。

当前正在提交专项分支并执行隔离验收；本节将在取得真实 CI 结果、检查截图和录屏后补充通过数、源码 SHA、工作流和附件校验值。没有证据的项目继续保留未完成。没有自行合并或部署。
