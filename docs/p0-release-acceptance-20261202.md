# P0 发布与生产验收续接

核对时间：UTC 2026-12-02 15:20 起，美东同日 10:20。状态：**部分完成，真实邮箱登录、个人 Gmail 和独立恢复站仍待验。** 本记录不把上一轮回执当作当前查询结果。后续仅文档提交的 main SHA 以 Git 历史和 PR 为准。

## 版本差异与部署决策

实时 GitHub 查询：main=`40bc36ddcf403034b3a23d0205d3b24728f3220d`，无打开 PR；CI #28 对该 SHA 仍为 success。实际 SSH：生产 Git HEAD=`7f207e457c6d1f4f8709848901e01865a76ba328`，tracked working tree 干净，API/worker/mailer/web 镜像标签 `7f207e4`。

在真实 clone/worktree fetch 后比较两版，差异精确为：

| 路径 | 性质 |
| --- | --- |
| `.github/workflows/isolated-acceptance.yml` | 增加 11 项私密配置诊断测试 |
| `deploy/brevo_api_network.py` | 私密配置脚本的 IPv4/TLS 校验模块 |
| `deploy/tests/test_brevo_api_network.py` | 配置诊断与隐私回归 |
| `STATUS.md` | 当前摘要 |
| `docs/email-delivery-release-20261202.json` | 发布证据 |
| `docs/email-delivery-reliability-20261202.md` | 排查与运维记录 |

`git diff 7f207e4 40bc36d -- backend frontend compose.demo.yaml report.schema.json` 为空。没有发现这两个已发布提交之间漏部署的业务修复。服务器私密配置目录中的诊断模块 SHA256 为 `47c0e68d73a2303abe215debf714d7de249547a96d85a322854577f2f8a0b650`，与 main 文件一致。因此本轮没有业务重建或重启的必要。

这是发布负责人的源码比较结论；**技术开发的新独立确认尚未收到**，不冒充共同签字。B1、普通股识别和 AI 费用候选仍须各自专项交付，不因本次版本无业务差异而关闭。

## 沿用且已重查的验证

[main CI #28](https://github.com/kaffy811/USTradingAgent/actions/runs/46825686150) 当前状态重查 success：393 后端，0 失败/错误/跳过；45 浏览器，54 Schema，11 配置诊断，容器和隔离加密恢复通过。上一轮已下载、解析并核对附件 SHA256：`0c5236a81d852b5cc245afb36d77e00ea9a62ea47f936798f0886053c4d68004`。本轮引用未受影响的检查，没有将其计为新跑测试，也没有将 CI 恢复当作真实恢复站浏览器验收。

原公网固定应用证据继续有效：Google 现有用户登录、AAPL 搜索、完整报告、刷新同一报告、历史打开原报告；60 秒禁用/刷新保留/自动恢复；SSE 中断恢复、测试账号停用与恢复、容器重启。详见原发布记录。本轮新的邮箱身份登录另记如下。

生产当前：六个常驻服务运行，API/PostgreSQL/Redis 健康，公网 health=ok；环境文件 0600。Google 已配置，Brevo API/queue 与认证回执已配置，Redis AOF=yes，pending/stream length 均 0。真实金融与模型 Key 均为空，模式 Demo；外部告警 URL 为空，按用户决定只保留错误日志。

## 邮件四段验收

| 邮箱类型与证据时间 | 请求/服务商接受 | Delivered | 用户实际看到 | 验证码登录 |
| --- | --- | --- | --- | --- |
| 个人 Gmail，本轮 | 尚未请求，缺明确验收地址 | 未测 | 未确认 | 未测 |
| Outlook，上轮真实 queue 样本 | 公网请求成功，Brevo HTTP 201 | 认证真实回调已见 | 用户确认在垃圾邮箱 | 尚未完成 |
| Outlook，本轮 UTC 15:28:54 | 公网请求成功，Brevo HTTP 201 | 认证真实回调已见 | 等待用户确认；不沿用上轮位置作为本次结果 | 待用户在网站输入 |

上轮 Outlook 样本 queued→accepted 0.498 秒、queued→Delivered 回调 7.835 秒；这是一个样本的服务端时间，不是 Inbox 可见延迟或全球 SLA。保留 Junk 状态，不能将“收到了”写成正常收件箱送达。Gmail 当前连接的是学校 Google Workspace，不能冒充个人 `@gmail.com`。

只记录受控地址类别与结果，不把实际邮箱、验证码、token、原始邮件正文/头或账号 ID 放入证据。用户输入验证码后，才核对登录身份和该身份的报告/历史；不得读取旧码、注入 token 或绕过验证码来完成验收。

本轮 Outlook 样本 queued→accepted 0.396 秒、queued→Delivered 回调 26.485 秒；只有 1 个新接受记录，匿名 Message-ID 关联 Sent/Delivered，原始日志未打印。用户实际看到位置及验证码登录仍待验证。

Chrome 本轮实际连接可用，SSH 断开后已正常重连。未读取扩展版本，不宣称完成过升级；若连接再次明确要求升级，再由用户处理扩展操作。Outlook 登录弹窗保留供后续输入。

## 最近每日备份与回滚材料

本轮只读核对现有每日任务，没有手动重复备份或搭建基础设施：

| 项目 | 实际结果 |
| --- | --- |
| 最近加密快照 | `e5470833`，UTC 2026-12-02 07:02:12.406433639 |
| 服务 | UTC 07:02:14 退出，Result=success / ExecMainStatus=0 |
| 定时器 | active / enabled；核对时下一次 UTC 2026-12-03 07:04:13 |
| 应用旧镜像 | `ustradingagent-demo-api:7e99f58` 与 `ustradingagent-demo-web:7e99f58` 均存在 |
| 当前镜像 | API/web `7f207e4` 均存在 |
| 私密配置副本 | `demo.env.before`、`demo.env.before-api-activation`、`demo.env.before-queue` 均存在、0600；未读取或输出内容 |

回滚要先核对队列未决任务，避免接受状态不明时重发。配置级可恢复私密 `demo.env.before-queue` 到 Brevo inline；需要 SMTP 时使用 `demo.env.before-api-activation`。应用级使用固定 `7e99f58940c5fbfadae311084a637831e00d037b`、保留的 API/web 镜像及 `/root/ustradingagent-email-release/demo.env.before`；恢复配置后使用 Compose `up -d --no-build --wait`，停止 mailer 前处理未决发送，复验 HTTPS、Demo、登录、报告和历史。**保留 PostgreSQL/Redis 卷，不为应用回滚导入旧数据库，不运行 down --volumes。** 本轮只核对材料，没有执行生产回滚。

## 独立恢复站

当前 Lightsail 未筛选的实例列表只显示 `ustradingagent-demo`。没有可复用恢复站入口，原临时恢复站已删除。独立恢复站真实邮箱→报告→历史保持 blocked；既有异机技术演练和 CI 隔离恢复继续保留为历史证据。没有把生产流程、同机流程或假邮件替代独立恢复站，也没有重建桶、身份或实例，B4 不完全关闭。

## 三位交付接收台账

这些材料已读取，但当前不满足合并验收；未改动其文件或工作区。

| 负责人 | 已找到的材料 | 未满足的门禁 |
| --- | --- | --- |
| 技术开发 | 共享目录 `docs/b1-alpaca-audit-20261201/`：只读审计、契约补充草案及诊断 | 未更新远端基线/建修复分支/PR；15 诊断通过与 5 个 strict xfail 不能视为修复；本轮版本差异独立确认待交付 |
| 前端 | 独立 worktree 的 Stage 3.6 候选 `c8ff4e168110eca27ee86f414bba9c629b8338e9` | 基线仍是 `7e99f58`；未有 PR、新浏览器截图/录屏或隔离 CI；不得覆盖已合并的邮件冷却改动 |
| AI Scientist | 共享目录 16 文件补丁、18 场景、费用账本候选及本地结果 | 未提交/推送/建 PR，旧基线；421 passed / 10 skipped，不是完整隔离 CI；尚不能部署 |

收到更新后逐个核对候选与当前 main，独立 PR 审阅、适当回归、合并后再固定 SHA 部署；真实行情与模型继续关闭。没有 PR 时不把未提交验收项标为完成。

## 当前阻塞与下一步

1. 提供个人 Gmail 验收地址，完成一次真实发送、回执、用户收件及验证码登录；Workspace 不替代。
2. Outlook 在网站获取新码并输入验证，保留 Junk 分类，之后验证该身份报告/历史和刷新。
3. 提供可复用独立恢复站入口后完成真实邮箱流程；本轮不新建基础设施。
4. 技术开发独立版本确认与三位可审阅 PR/专项证据仍待交付。B1/B4/B5 不虚假关闭。

机器摘要见 [p0-release-acceptance-20261202.json](p0-release-acceptance-20261202.json)。
