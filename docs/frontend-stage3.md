# 前端阶段 3 验收

日期：2026-12-01（America/New_York）。采用 PRD v1.0、声明 `2026_11_v1`、现有报告 Schema。原远端代码参考基线为 `69bc5c9`；本地没有 Git 元数据，本轮未提交、推送或部署。

## 完成范围

保留 `/`、`/analysis/:runId`、`/history` 三个路由及原邮箱认证 Store。新增独立展示组件、Design Tokens、任务恢复 composable 和仅位于首页的邮箱/声明弹层。

- 首页：ASCII 大写和 trim、最长 8 字符与正则校验、超长粘贴提示、AAPL/NVDA/BRK.B 示例、精确业务错误、真实额度或“暂无数据”；首次声明及 409 再确认后续发。BRK.B/BRK-B 不自行互换。
- 报告：摘要及引用、图表/财务桌面双列和手机单列、五项原始财务与两项后端派生指标、期间/币种/单位/时间/来源、四章固定顺序、完整免责声明、演示标识与缺口说明。
- 恢复：监听 runId 并取消旧前端请求/流/计时器；组件销毁图表；保持实际 SSE 事件、注释心跳、游标回放、1/2/5 秒重连和 5 秒轮询。刷新、断线及过期不会自动生成研究，失败重试需要用户点击并生成新幂等键。
- 安全：Markdown 原始 HTML 在解析阶段被禁用，输出再净化；只保留 HTTP/HTTPS 链接并附外链属性。状态更新的瞬态故障保留证据，401/403/404/410 等永久访问问题清除受保护内容。
- 历史：列名明确为“分析发起时间”，游标分页失败保留已有记录，重试只重新读取失败列表页。
- P1：仅搜索聚焦和分析进行中区域有边框/阶段微动效，按钮有轻量悬停反馈；支持减少动态效果。正文无动画。

## 本轮证据

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 最终 Vite 构建 | 通过，55 modules | 两次隔离镜像构建亦执行 npm ci 与 npm run build |
| 后端核心隔离复验 | 311 passed，0 failures/errors/skipped | `artifacts/frontend-stage3/core-pytest.xml`、`core-pytest.log` |
| 冻结报告 Schema | 54 项通过，原指纹不变 | `artifacts/frontend-stage3/schema-check.log` |
| 最终浏览器 | 34 项通过，0 page errors | `artifacts/frontend-stage3/final-browser.json`、`browser.log` |
| P0 先行检查 | 完整 31 项，以及最终 P0 修订后的 30 项状态复验均通过 | `p0-browser.json`、`p0-browser-current.json` |
| 后端与契约只读 | 124 个文件指纹一致 | `docs/frontend-stage3-acceptance.json` |
| 桌面/手机截图 | 1440×1000 与 390×1000 | `artifacts/frontend-stage3/{home,report,history}-{desktop,mobile}.png` |

34 项浏览器检查包括两个真实服务集成检查及 32 个前端状态、安全、布局和动效检查。真实集成使用新的临时 PostgreSQL/Redis、原邮箱验证码链路和容器内私有测试 outbox；检查 API/Worker 重启、Redis 停启、缓存及任务恢复。其他极端状态由浏览器测试层拦截 HTTP/SSE 注入，不能据此宣称这些故障都由真实供应商触发。

金融数字来自本轮隔离后端生成的固定 Demo 报告；`backend-demo-report.json` 只是测试证据，不进入前端构建。没有真实邮箱投递、金融 API 或 LLM 调用。未上传验证码、令牌或私有 outbox。

## 复现浏览器回归

需要 Node 22、Docker/Compose（支持 `!override`）及 Chromium。项目根目录执行：

```sh
cd frontend
npm ci --no-audit --no-fund
npx playwright install --with-deps chromium
npm run build
npm run test:browser
```

macOS 可通过 `CHROME_BIN` 指定已安装 Chrome；也可使用 Playwright 安装的 Chromium。`DOCKER_BIN` 可指定 Docker CLI 路径。

`run-browser.cjs` 选择临时端口与唯一 Compose 项目名，使用 `--env-file /dev/null` 和随机测试签名密钥；不读取生产配置。以现有 `compose.acceptance.yaml` 加前端测试 override 启动全新临时库，在 finally 中清理本项目容器与卷。只复用后端已有的 acceptance 邮件捕获/延迟工具，没有修改后端代码。

CI 已保留原有 311 项核心测试、Schema 检查、容器验收及加密恢复步骤，只把旧界面选择器对应的浏览器调用替换为新回归入口。尚未提交或运行本轮远端 CI，不能用原 CI #8 作为新前端验收。

## 当前字段限制及降级

| 缺口 | 展示行为 |
| --- | --- |
| 没有独立账号额度查询，空历史没有可用额度响应 | 显示“暂无数据”；不推定还剩 3 次，后端决定是否允许缓存复用 |
| 历史条目没有报告 generated_at | 展示 created_at，准确标为“分析发起时间” |
| 持久失败任务只有 error_code，没有完整 retryable/等待信息 | 展示错误码，用户主动重试；可否执行仍由后端判断 |
| sources.url 可以为 null | 展示提供方和“原始链接暂无数据”；不生成网址 |

公开报价币种取 `security.currency`，交易时段标签取现有任务快照。不得把这些字段加入闭合报告对象。未知声明版本没有对应已审阅文案时暂停确认，不让用户用旧声明同意未知版本。

待提交范围见 `frontend-stage3-pending-files.md`。生产发布与新的远端 CI 均未执行。
