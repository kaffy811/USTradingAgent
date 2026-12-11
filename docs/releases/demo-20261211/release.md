# Demo 合并发布验收：2026-12-11

本次已发布固定业务 **021f4b5746c0be07753794011ff9be1e6cba5355**，美国东部 09:21:46 完成。生产源码与 API/Worker/Mailer/web 镜像标签 `021f4b5746c0` 一致。行情和模型保持 Demo，未采购服务、配置真实供应商或接入外部提醒。

## 来源、审阅与顺序

根目录为交付目录，不重新 git init。使用真实仓库的独立 release worktree，未覆盖其他负责人的未提交文件；服务器确认无其他构建/发布操作，并用发布锁防止并发。

| 项目 | 核对结果 |
| --- | --- |
| 起始 main / 生产 | main `94e8e08fcc117e048de85b9f83cd4aa33f040dad`；生产 `d4b3c470647b195afc815fa5d594da1744288cb3` |
| 产品审核 | [原文](../../pm-release-review-20261211.md)，从交付目录按文件范围导入；SHA256 `b50e0ba062988c36437f53171530fbfcbf221c4f7cb11a9ba0aff6053d5c7113` |
| AI PR #11 | 头 `eb33e0c177745a29c320f83aba84ae79c4dea803`；17 文件，费用预留快照、Decimal 结算、幂等/冲突及质量门禁；先合并为 `a41e8d8a8d23b54951ae25b7c378ca81475dadd9` |
| 前端 PR #12 | 头 `a6dbd224095ee1c83fd526d7cd3d7685e016ee70`；与 CI #33 受测版本仅交接文档差异；12 文件，Stage 3.6 呈现更新；后合并为 `bb72e91316db317a8b342a2be944b5a56f87ee27` |
| 最终缓存修复 PR #15 | 仅两个 Caddyfile 及现有部署验收脚本；合并为 `021f4b5746c0be07753794011ff9be1e6cba5355`，修复旧 HTML 可能继续引用旧资源 |
| 兼容性 | B1 停用/查库/SSE/管理员 OTP、邮件队列、准入、Schema、迁移链保持；没有新增迁移或改写公开契约 |

PR：[AI #11](https://github.com/kaffy811/USTradingAgent/pull/11)、[前端 #12](https://github.com/kaffy811/USTradingAgent/pull/12)、[缓存 #15](https://github.com/kaffy811/USTradingAgent/pull/15)、[发布证据 #14](https://github.com/kaffy811/USTradingAgent/pull/14)。发布证据 PR 只有文档/截图，不需要重新部署应用。

## 完整隔离 CI

| 检查 | 最终实际结果 |
| --- | --- |
| [main CI #38](https://github.com/kaffy811/USTradingAgent/actions/runs/48799023642) | exact SHA `021f4b5`，全部必要步骤成功 |
| 后端 | 572 passed；0 failed/errors/skipped |
| 浏览器 | 53 passed，原 45 项保留 |
| Schema / 配置诊断 | 54 / 11 passed |
| 必要服务 | 原 17 项 PostgreSQL/Redis 检查逐项执行；两项真实 PG 预算并发测试执行通过 |
| B1 | 真实服务停用后既有 SSE 关闭 10.109 秒，小于 30 秒 |
| 容器 / 恢复 | 实际镜像构建、重启、加密备份及第二空库恢复通过 |
| 缓存 | 启动后与重启后的实际 Caddy：三条文档路径重新校验；指纹资源 immutable；API no-store |
| 附件 | ID `16529452666`，SHA256 `64a153df6249dfc1a0e7c0e714a2e2669b5455f060e2372cec6a340dd93711a3`，下载摘要匹配 |

初次组合 [CI #35](https://github.com/kaffy811/USTradingAgent/actions/runs/48794541801) 在 `bb72e91` 同样 572/0 skipped/53/54/11 全绿。缓存修复后没有引用该旧结果代替最终 CI #38。原 PR #31、#33 附件逐项核对，最终组合另行执行。

## 部署与公网结果

先将 `bb72e91` 构建部署，完成 Google 正常登录、真实新生成 BRK.B（Demo 固定样本）、排队到完成、报告/历史/刷新和手机复验。随后发现浏览器可复用旧首页缓存，PR #15 修复后，再部署固定 `021f4b5`。缓存修复未改变前后端业务源码；最终公网再次验证实际资源、响应头、已登录会话、报告、历史与刷新。

- 六个常驻服务运行；API/PostgreSQL/Redis 健康，迁移退出 0。Google 配置保留，Brevo 事务队列保留，50 人准入不变；真实行情/模型 Key 为空、外部提醒为空。
- 最终发布前后用户/证券/报告/运行数 3/3/9/10，已结算额度行 9、活动任务 0；PostgreSQL 和 Redis 卷身份相同。私密配置 0600，逐项比较仅镜像标签变化。
- 新生成沿正常账号、声明及额度操作，页面额度 **2→1**，没有改额度或数据库绕过限制。实际公网捕获 **queued→completed**；排队阶段高光 CSS 为 `stage-flow`。没有宣称亲见其他未捕获阶段。最终报告四章、来源、Demo 标识显示，阶段面板移除，内容动画 none/transition 0s，两次终态完整截图完全一致。
- 1440 桌面：新版极光、数据流与资源加载正常；390 手机：首页、报告、历史无横向溢出，章节单列，极光静态，网格/光束隐藏；登录弹窗可用，Google 正常登录通过。公网 360 本轮未执行，当前隔离浏览器 CI 含 360 检查。
- 最终版本报告、历史直接刷新仍登录且内容完整；新历史行打开同一报告。未额外执行公网 SSE 主动断线注入；现有未受影响证据及本次隔离恢复检查分别引用，不能记作新执行。

| 公网静态资源 | SHA256 |
| --- | --- |
| `/assets/index-BrkvOErx.js`（376331 bytes） | `4ea06d03dc3788a00a0312eadcbfb9e3d5aafa749f4ad19aa06bf0336295d7fc` |
| `/assets/index-4KYVSVm7.css`（27104 bytes） | `b8c258d8befb0552a145dd078034a02452e41dbac2746d11ed947a8332d0c694` |

两个文件公网字节均与实际运行 web 容器 `/srv` 一致。旧版 JS/CSS 名称为 `index-D-af_R8P.js` / `index-V1nC13hy.css`，确认不是只拉取源码。最终缓存修复保留上述新业务 bundle，文档 `Cache-Control: no-cache, must-revalidate`；指纹文件 `public, max-age=31536000, immutable`；API `no-store`。发布前已打开的旧标签页可刷新一次，之后文档重新校验。

## 截图

图片不包含邮箱、验证码、密钥、报告 URL 或用户标识。排队与报告截图摄于 `bb72e91`；最终 `021f4b5` 的业务 bundle 相同。首页截图摄于最终部署后。

![最终桌面首页 1440px](screenshots/production-home-desktop.jpg)

![最终手机首页 390px](screenshots/production-home-mobile390.jpg)

![公网真实排队阶段](screenshots/production-progress-desktop.jpg)

![公网完成报告](screenshots/production-report-desktop.jpg)

更新前对照：[原首页截图](screenshots/before-home-desktop.jpg)。各图片字节摘要见 [release.json](release.json)。

## 备份与回滚

- 既有每日任务在美国东部 12 月 11 日 02:03:41 触发，journal 确认保存快照 **2e955204** 并成功结束。未重建异机基础设施。
- 初次业务发布前有效加密备份 **88785cbd**；最终发布前 **76ab56ab**（09:21:18 EST），服务 result=success / exit=0。
- 现有 timer enabled/active，下一次记录为 12 月 12 日 02:01:23 EST。CI #38 隔离加密恢复通过，不冒充独立恢复站浏览器验收。
- 已实查保留 `d4b3c47` 与 `bb72e91316db` 的 API/web 镜像和两份 0600 私密配置。

若需整版回滚到本次发布前的 `d4b3c47`，由唯一发布人持发布锁、确认无活动研究后，在服务器恢复固定源码与对应配置并复用旧镜像：

```sh
cd /opt/USTradingAgent
sudo git checkout --detach d4b3c470647b195afc815fa5d594da1744288cb3
sudo install -m 600 /root/ustradingagent-release-20261211/bb72e91316db/demo.env.before deploy/demo.env
sudo docker compose --env-file deploy/demo.env -f compose.demo.yaml --profile email-queue up -d --no-build --wait
```

只退缓存修复则固定 `bb72e91316db317a8b342a2be944b5a56f87ee27`，配置使用 `/root/ustradingagent-release-20261211/021f4b5746c0/demo.env.before`，其镜像标签为 `bb72e91316db`。回滚后核对 HEAD、镜像标签、六服务/HTTPS、Demo、卷身份与报告/历史。**不使用 down --volumes，不删除卷，不导入旧数据库，不重置额度。** 本轮仅验证回滚材料与部署失败自动回退保护，未为了验收而主动回滚健康生产。

## 未完成与失败记录

| 状态 | 项目 |
| --- | --- |
| 已修复 | 旧 HTML 缓存导致旧资源被复用；PR #15、最终 CI 与公网验证均通过 |
| 未发现失败 | 本轮实际执行的新生成、报告、历史、刷新及手机布局；不代表未执行项通过 |
| 受阻 | 个人 Gmail 地址未提供，本次未请求新码；发送回执、实际收件、OTP 登录均不补填通过；学校 Workspace 不替代个人 Gmail |
| 待确认 | Outlook 历史邮件确认在垃圾箱，历史发送/Delivered 已记录；最近一次用户登录方式尚未明确，不写成 Outlook OTP 登录成功或正常收件箱送达 |
| 受阻 | 现有独立恢复实例已删除，未筛选实例列表仅见生产；无可复用恢复站，不新建付费设施。真实邮箱/报告/历史/刷新未验 |
| 保持关闭 | 实际数据许可、正式模型费率、真实报告质量与账单对账未完成；真实行情/模型关闭，外部提醒依用户决定只留日志 |

B1 保持解除；B4 浏览器收口和 B5 不随本次 Demo 发布解除。运维脚本仅在服务器私密执行；凭据、原始操作日志、验证码和个人账户信息不进入提交。
