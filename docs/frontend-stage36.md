# Stage 3.6 前端视觉与动效验收

更新时间：2026-12-10（America/New_York）。本轮仅前端、前端验收及本说明；不覆盖 STATUS.md，不合并或部署。

## 最新基线与实现状态

- 已从已登录 GitHub 页面核实 main 为 `5415222ff705d35af08dfdd526279ff710ffc93d`。本地已具备同一提交；远端独立分支 `frontend-stage36-review-20261210` 从该 main 创建。专属本地 worktree 为 `frontend-stage36-review-worktree-20261210/`。
- 已核实远端前端最近改动仍为 `7f207e4` 邮件倒计时；本地对比两个基线的 frontend/ 无差异。既有 Stage 3.6 尚未合入 main。创建本分支前，远端 PR #11 为 AI 专项，并无 Stage 3.6 专项 PR；本轮已创建 [PR #12](https://github.com/kaffy811/USTradingAgent/pull/12)，保持 Open。
- 本轮复用已有 Stage 3.6 实现，不重写极光、轨迹或章节。原分支已保留新版登录脚本和 60 秒重发冷却；所有源码保护检查以本轮 main 为基线。
- 本地网络 CLI 仍无法解析 GitHub，本地端口和 Docker 仍被拒绝。浏览器连接已恢复，因此改为通过 GitHub 审阅分支与既有隔离 CI 取得实际浏览器、截图和录屏证据。CI #33 已通过，并已人工复核最终录屏末帧。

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

既有 45 项浏览器检查全部保留，新增 7 项视觉检查和 1 项实际任务录屏检查，共 53 项。最终 CI #33 已实际全部通过。

1. 桌面 1440、手机 360/390 像素：首页、报告、历史无横向溢出及全页截图。
2. 装饰不拦截点击、不进入焦点序列，搜索快捷键可用。
3. 背景最大叠加亮度下的文字对比度；同时核对已有终端配色。
4. 手机静态单层背景、减少动态效果、弹窗状态。
5. 隐藏时动画暂停而原任务继续读取；完成后高光停止。
6. 章节只在真实状态转为已校验报告时淡入，刷新完成报告不重复淡入。
7. Google SDK 加载、登录请求处理中、满额、SDK 失败及邮箱备用。
8. 真实隔离后端 Demo 任务的阶段推进与终态停止录屏。

记录来源严格区分：三页/故障截图使用隔离后端原始 Demo 报告与浏览器测试层故障注入；动效录屏直接进入新隔离任务页，阶段来自实际 GET/SSE 驱动，不伪造序列。复用原验收 Worker 的 8 秒取数等待，不修改后端。录屏不包含邮箱、验证码或令牌，也不调用真实金融或模型供应商。

CI 附件位于 `artifacts/frontend-stage36/`：

- `home-1440.png`、`report-1440.png`、`history-1440.png` 及对应 360/390 像素截图。
- `login-loading-390.png`、`login-processing-390.png`、`login-full-390.png`、`login-failed-390.png`。
- `progress-reduced-360.png`、`overlay-contrast.json`、`final-browser.json`。
- `actual-progress-desktop.png`、`actual-terminal-desktop.png`、`analysis-progress.webm`、`actual-progress.json`。

本地复验入口：

```sh
cd frontend
npm ci --no-audit --no-fund
npx playwright install --with-deps chromium
npm run build
npm run test:browser
```

附加源码保护与 Vue 生命周期检查：`node frontend/tests/verify-stage36.cjs`。服务端渲染与声明配色计算不能替代浏览器、截图或录屏验收。

## 实测结果与审阅记录

| 项目 | 结果 |
| --- | --- |
| 本地前端构建 | 通过，60 个模块，未增依赖 |
| 源码保护、Vue 生命周期与 OHLCV SSR | 通过；仅补充检查，不代替浏览器 |
| CI #32 | 479 后端、53 浏览器、54 Schema、11 配置诊断通过；后端零跳过，浏览器零错误 |
| 手机与桌面 | 三页 × 1440/360/390，9 张截图，无横向溢出；已逐张目视检查 |
| 登录弹窗 | Google SDK 加载、请求处理中、失败、满额均截图；邮箱备用可见，焦点环清楚 |
| 背景叠加对比度 | 浏览器取得实际文字颜色，以全部装饰层白色最大亮度叠加作保守上界，最低 5.74:1，高于 4.5:1；非像素抽样 |
| 减少动态效果/隐藏暂停 | 浏览器断言通过；手机静态单层，无重背景模糊；隐藏不停止任务读取 |
| 录屏人工复验 | 首版视频末帧未绘出终态，已修正；新版 11.84 秒视频逐帧核对，活动阶段高光可见，末尾完成报告稳定，独立终态截图及无动画断言通过，保留两秒终态 |
| CI #33 | 全绿：479 后端零跳过、53 浏览器零失败；Schema、配置、容器和加密恢复通过；代码 SHA `1784242f4507a2f48a8247c23134029b9a02c8a4` |

- [CI #32](https://github.com/kaffy811/USTradingAgent/actions/runs/48703130808)，测试提交 `53759ead9e8c5b867a3a167c6d77da4af1699991`。
- [CI #33](https://github.com/kaffy811/USTradingAgent/actions/runs/48705063047)，仅补强前端录屏验收，应用源码不变。
- [最终 CI #33 附件](https://github.com/kaffy811/USTradingAgent/actions/runs/48705063047/artifacts/16483926520)，5,410,593 字节；SHA256：`e68538d4664147f3bb5b517305d330abff75798e3df0732ffedb80d986f6de92`。
- 最终证据包中的 `frontend-stage36/analysis-progress.webm` 与 `actual-terminal-desktop.png` 为本轮录屏及终态证据。首次 #32 视频已被替代。文档收尾为仅文档提交，应用与验收脚本仍固定到上述 #33 测试 SHA。
- GitHub 下载源码逐字节检查：12 个交付文件与本地一致，167 个保护文件与 main 一致。原检查归档保留在本地 `artifacts/frontend-stage36/remote-source-verification.json`。
- 录屏由实际新建隔离 Demo 任务推进，不调用真实行情或模型供应商；只声称实际捕获的 `queued → fetching → completed`，不声称录到了全部四个阶段。静态截图中的故障与样例状态由浏览器测试层注入，均有 Demo 标识，不能当作生产实盘证据。
- 本轮未合并、未部署；生产版本不因本 PR 改变。STATUS.md 未修改。

