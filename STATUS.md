# STATUS.md

更新时间：2026-12-26（美国东部）。
项目：USTradingAgent。
仓库：[kaffy811/USTradingAgent](https://github.com/kaffy811/USTradingAgent)。
演示站：https://us.aastock.cloud 。

本文件记录已知进度与交接项；每次交接更新日期、完成项、证据和下一步。勾选代表已有证据，不能把计划、代码存在或文档提交当作运行验收通过。

## 当前内部集成准备（美国东部 2026-12-26）

本轮只准备内部验收与候选，不部署生产、不邀请用户、不采购服务、不打开真实模式。远端 main 重新核实为 `4ea77e4`；当前收到路线图 PR #16、前端 fixture PR #18；尚无数据/迁移与 AI 业务 PR，前端正式 API 待契约。独立分支 `ops/internal-integration-20261226`，不覆盖其他人的工作树。

- **实现完成**：候选默认/示例准入 100，保留共用事务锁、全部用户行计数、特批例外与管理员 OTP；新增 100 人边界和 50/100 真实 PG 争抢测试。生产私密配置未修改。
- **环境准备**：新增独立 Compose 基座，loopback 入口、独立持久 PG/Redis 卷与密钥、默认禁邮件/后台任务/真实计费；沿用现有迁移，无 fixture/stamp。现阶段只支持 Demo/恢复预备，不能称 Marketstack/SEC/LLM 真实接入已完成。
- **本地验证**：定向 44 passed / 4 skipped；完整 553 passed / 22 skipped，逐项原因见 local-tests.json，均是必需真实 PostgreSQL/Redis/空库验收，本地无服务，必须在新云端 CI 执行；Docker daemon 当前权限不可用。[候选 CI #39](https://github.com/kaffy811/USTradingAgent/actions/runs/52052619053) 实际 575 后端零跳过、53 浏览器、54 Schema、11 配置诊断及容器/加密恢复全绿，本地 22 项跳过逐项在云端通过；候选 CI 不等于缺失的三方业务组合 CI。
- **候选交付**：[PR #17](https://github.com/kaffy811/USTradingAgent/pull/17)，固定受测业务 `7cb05f91daeb8238c5fd27d0117e3471ee6c9100`；后续仅文档补证。独立基座真实构建、迁移/重启/Redis 持久化通过，B1 SSE 撤销 10.1 秒。PR 保持 Draft，未合并、未部署。
- **PR 接收**：前端 Draft #18 已登记，CI #43 的 success 和受测后仅 STATUS/专项文档差异已核对；本轮未下载其 fixture 附件，不冒充完成专项正式验收。正式 API 待数据契约，暂不接入；与 #17 重叠 STATUS.md，未来合并保留当前摘要与专项证据，见 pr-intake.json。
- **待交付**：先数据/迁移，再 AI 月预算/报告，最后前端契约；新增任务续跑、幂等、退避、预警去重与预算跨重启按其正式契约验收，不自行增加 SSE 类型。
- **生产只读核验已完成**：用户恢复 AWS 登录后，12 月 26 日 23:28 EST 实查源码/应用镜像 `021f4b5746c0`，tracked tree 干净，6 服务正常，迁移 `us_fresh_20261130_01`；与 main 只有 9 个文档/截图差异，没有漏部署业务、配置或迁移。运行 Demo/准入 50/Brevo queue，Google 已配置、真实行情/模型 Key 与外部提醒为空，配置 0600。
- **备份与回滚材料已复核**：最近自动加密快照 `82ec1453`（12 月 26 日 02:04:23 EST），service success/exit 0，timer active/enabled；旧 d4b3c47 与 bb72e91316db 的 API/web 镜像、两份 0600 回滚配置存在。只读核对，没有手动重复备份或执行回滚。
- **仍受阻**：Gmail/Outlook 实际 OTP、独立恢复站真实浏览器流程未验；Outlook 历史垃圾箱状态保留。未筛选 Lightsail 清单及主机 Compose 均只见生产，无可复用恢复站，未新建基础设施。真实配置路径与测试输入待提供。
- **本次 Outlook 请求**：12 月 26 日 23:34 EST 在实际网页请求一次，60 秒冷却显示；服务端确认单一入队任务关联 Brevo HTTP201。实际收到/位置/OTP 登录仍待用户完成，未读取验证码或发布收件人。历史垃圾箱状态保留。
- **生产部署/配置变化**：无；当前实查见 [生产基线](docs/internal-20261226/production-baseline.json)，首次会话过期时点记录见 baseline.json。本轮不自动将上限改到生产或切换模式。

证据与执行方式：[内部集成保障](docs/internal-20261226/README.md)。B1 保持解除；本轮内部真实联调、恢复站、真实公开数据许可都没有被标记通过。2027-01-23 授权检查节点保持，新增外发邮件需明确授权。

## 历史 Demo 发布（美国东部 2026-12-11）

**已部署并验收固定业务 `021f4b5746c0be07753794011ff9be1e6cba5355`，09:21:46 EST 完成。** AI PR #11 先合并为 `a41e8d8`，前端 PR #12 后合并为 `bb72e91`；公网发现旧 HTML 缓存后，以 PR #15 修复并合入 `021f4b5`。本摘要与发布证据为后续纯文档提交，生产保持该业务 SHA，不为文档重复部署。

| 分类 | 当前事实与证据 |
| --- | --- |
| 已开发、已合并 | AI 费用快照、Decimal 结算与质量门禁，Stage 3.6 极光与实际阶段视觉已合并；B1、邮件队列、50 人准入和报告 Schema 保留，无新迁移 |
| 已通过：最终隔离 CI | [main CI #38](https://github.com/kaffy811/USTradingAgent/actions/runs/48799023642)，实际 572 后端、0 跳过、53 浏览器、54 Schema、11 配置诊断，容器重启及隔离加密恢复通过；原 17 项 PostgreSQL/Redis 检查逐项执行，真实预算并发测试通过，B1 SSE 撤销 10.109 秒 |
| 已部署 | 源码与 API/Worker/Mailer/web 镜像标签 `021f4b5746c0` 一致；6 服务运行、API/PostgreSQL/Redis 健康、迁移退出 0；Google 与邮箱备用保留，Demo，真实供应商 Key 为空、外部提醒为空、配置 0600 |
| 已通过：数据保留 | 最终发布前后用户/证券/报告/运行数为 3/3/9/10，已结算额度记录 9，活动任务 0；PostgreSQL/Redis 卷相同，私密配置仅镜像标签变化，无额度重置或旧库导入 |
| 已通过：公网业务 | 本次先在 `bb72e91` 正常 Google 登录并新生成 BRK.B，额度 2→1；亲见 queued→completed、实际阶段高光，完成后阶段面板移除，内容动效停止，两次终态截图一致。报告四章、来源、历史新增和刷新通过；最终 `021f4b5` 再验报告/历史/刷新通过，应用业务源码未变 |
| 已通过：公网界面 | 桌面 1440 与手机 390 三页无横向溢出；手机静态极光、重装饰隐藏，登录弹窗与 Google 登录通过。最终公网 JS/CSS 哈希与镜像一致，HTML 强制重新校验、指纹资源 immutable、API no-store；截图见发布记录。公网 360 与新增 SSE 主动断线本轮未执行，分别引用当前隔离 CI 与未受影响旧证据 |
| 已通过：备份与回滚材料 | 最近每日快照 `2e955204`，12 月 11 日 02:03:41 EST 定时触发并成功；发布前加密快照 `88785cbd`、`76ab56ab` 成功，timer enabled/active。旧 `d4b3c47` 与 `bb72e91316db` API/web 镜像、两份 0600 私密配置均在；保留卷，不导入旧库 |
| 失败后已修复 | 浏览器可能复用旧首页并加载旧静态资源；PR #15 增加 HTML 重新校验和真实 Caddy 响应头检查。最终 CI 与公网响应头验证通过，当前没有未解决的已执行 Demo 流程失败 |
| 未验收、受阻 | Gmail 实际收件与 OTP 登录、Outlook 实际 OTP 登录、独立恢复站真实浏览器闭环仍未完成。Outlook 历史收件为垃圾箱，不能写成正常收件箱送达；恢复站无可复用入口，不新建基础设施。上述项不阻塞本次已批准 Demo 更新 |
| 继续关闭 | 真实行情、真实模型、付费服务与外部提醒；B4 浏览器收口和 B5 真实联调未解除 |

发布依据：[产品批准文件](docs/pm-release-review-20261211.md)。完整记录、截图与回滚步骤：[Demo 发布验收](docs/releases/demo-20261211/release.md)、[机器摘要](docs/releases/demo-20261211/release.json)。下方旧日期段落为历史，不能覆盖本摘要。

## 历史运行补验（美国东部 2026-12-10）

B1 保持解除；本轮没有契约开发、应用修改、部署、额度重置或数据库维护写入。正常业务请求创建的研究与历史记录属于本轮授权验收操作。

| 分类 | 项目 | 本轮实际结果 |
| --- | --- | --- |
| 已通过 | 公网正常新生成 | 既有验收账号经正常 Google 登录、确认原声明，发起 NVDA；亲见排队后完成，四章、来源及 Demo 标识显示 |
| 已通过 | 报告、历史、刷新 | 新报告直接刷新正常；历史新增 NVDA 完成记录，整行打开同一报告后再次刷新正常 |
| 已通过 | 额度与模式 | 没有修改额度或数据库绕过限制；新生成后页面剩余每日额度 2 次。UTC 2026-12-11 02:39 公网 health=ok、mode=demo、real_data_enabled=false、Google 已配置 |
| 已通过（引用） | B1 与既有 CI | 本轮运行记录已通过 PR #10 合入 `5415222`，与固定应用 `d4b3c47` 只有文档差异；已有 main CI #30 实时重查 success，沿用 479 后端零跳过、45 浏览器、54 Schema、11 配置诊断及容器/隔离恢复，不重新跑完整回归 |
| 已通过 | 当前生产与备份 | 用户恢复 AWS 登录后，UTC 2026-12-11 03:00 再次 SSH 核实源码和 API/Worker/Mailer/web 镜像为 `d4b3c47`，tracked tree 干净，6 服务运行且 API/PostgreSQL/Redis 健康；配置 0600，Demo，行情/LLM Key 为空、外部提醒为空。最新每日加密快照 `ff26ac04`（UTC 12 月 10 日 07:00:51），服务 07:00:53 success/exit 0，timer active/enabled，下一次 UTC 12 月 11 日 07:04:23 |
| 已通过 | 本次 Outlook 供应商投递回执 | UTC 03:02:21 通过本站普通表单请求一次，60 秒冷却显示正常；单一队列任务关联 Brevo HTTP201（0.403 秒）、认证 request 回执（5.594 秒）及 Delivered（11.124 秒）。这不代表实际收到或登录成功 |
| 失败 | 已执行的产品流程 | 本轮已执行的新生成/报告/历史/刷新没有发现失败；不能据此断言未执行的邮箱或恢复站流程通过 |
| 受阻 | 独立恢复站浏览器闭环 | AWS 恢复登录后重查未筛选的 Lightsail 实例列表，仅见生产 `ustradingagent-demo`；没有可复用独立恢复站地址。未新建付费资源，不能用生产站或旧 CI 恢复测试代替 |
| 受阻 | 个人 Gmail 实际验证码登录 | 尚待用户明确本轮个人 Gmail 地址；已连接 Gmail 为学校 Workspace，不替代个人 Gmail。未请求新码，收件与登录均未验 |
| 受阻 | Outlook 收件与认证方式确认 | 新码已请求且有本次 Delivered，随后已见登录状态，并完成当前账号 AAPL 历史报告读取/刷新。尚待用户确认使用的是本次 Outlook 验证码还是 Google，以及邮件实际收件位置；不先标为 OTP 登录成功。原邮箱连接不匹配，自动审批拒绝其网页访问后未重试 |

专项证据：[本轮运行补验](docs/p0-runtime-acceptance-20261210.md)、[机器记录](docs/p0-runtime-acceptance-20261210.json)。未发现应用缺陷，未执行相关代码修改或新回归。行情与模型保持 Demo，没有开通付费服务或接入外部提醒。

## B1 已完成验收（美国东部 2026-12-02，历史发布时点）

- **B1 正式解除。** 技术交付 `499ab5c` 的 bundle、15 份摘要、3 个提交和最终 tree 已核对；独立审阅 worktree 合入当前 main 文档更新无冲突，PR #7 合并为 `d4b3c470647b195afc815fa5d594da1744288cb3`，合并 tree 与通过审阅的候选一致。
- [PR CI #29](https://github.com/kaffy811/USTradingAgent/actions/runs/46933210717) 与 [main CI #30](https://github.com/kaffy811/USTradingAgent/actions/runs/46933837922) 均实际核验全绿：**479 后端、0 skipped/failed/errors；45 浏览器、54 Schema、11 配置诊断及容器/隔离加密恢复**。原本地 17 项 PostgreSQL/Redis 跳过逐项均实际通过；另外补入 1 项真实服务计时验收，SSE 撤销分别 10.060 / 10.129 秒，均小于 30 秒。
- 第 7 节 REST/认证/SSE 兼容定义与实现一致：新请求强制查库，旧 Token/重连/回放不能绕过停用；既有 SSE 有界重验并关闭，不取消其他用户共用任务；管理员基于已验证绑定正常 OTP 登录，不新增特批；仍仅支持活跃 CS。报告 Schema、事件类型、前端和迁移未改变。
- **生产已更新并核实为 `d4b3c470647b195afc815fa5d594da1744288cb3`。** 后台发布于 UTC 17:43:59 完成；恢复 AWS 会话后，UTC 17:58:32 独立确认 Git HEAD、API/Worker/Mailer 与 web 镜像均为固定 `d4b3c47`。6 个常驻服务运行，API/PostgreSQL/Redis 健康，迁移退出 0；配置 0600，逐项比较仅镜像标签改变，行情与模型继续 Demo。发布前后用户/证券/报告/任务计数保持 2/3/6/7，没有丢失数据。
- 发布后公网 Google 既有账号登录、历史报告读取、四章显示、刷新及历史往返通过，邮箱备用入口保留。当前账号每日额度为 0，新建研究正确被拦截；未重置额度，**本轮不声称新生成或新 SSE 断线恢复通过**，B1 撤销时限以本轮真实服务 CI 为证。Gmail/Outlook 真实验证码登录、恢复站浏览器流程仍未完成。
- 发布前沿用既有备份服务产生加密快照 `f8fe9120`（UTC 17:42:37），服务 17:42:39 成功、exit 0；每日 timer active/enabled，17:55:42 核对下一次 UTC 12 月 3 日 07:03:35。最近自动每日备份 `e5470833` 的原成功证据保持。已核实直接回滚 `7f207e4` 的 API/web 镜像及本次 0600 私密配置副本；保留 PostgreSQL/Redis 卷，不导入旧数据库。隔离恢复通过 CI #30；独立恢复站业务流程仍阻塞，不重复建基础设施。
- Massive 参考元数据只属于未来 live Alpaca，所需接口和限流已记录；实际套餐费用、entitlement、产品用途/缓存许可仍待核对。当前 Demo 不新增生产凭据，不开通付费服务。外部提醒继续仅错误日志。
- 前端候选与 B1 无路径重叠；AI 候选重叠 `repository.py` / `worker.py`，后续必须重新对齐，未混入本次。Gmail、真实邮箱浏览器登录、独立恢复站等 P0 项保持原状态；B1 解除不等于 B4/B5 或其他负责人的验收完成。

证据：[B1 发布验收](docs/b1-p0-20261202/release-acceptance.md)、[机器结果](docs/b1-p0-20261202/release-acceptance.json)、[17 项逐项记录](docs/b1-p0-20261202/SKIPPED_TESTS.md)。下方 P0 核对为历史时点记录，以本段为当前 B1 状态。

## P0 历史核对（美国东部 2026-12-02 10:20）

- 核对时远端 main 为 `40bc36ddcf403034b3a23d0205d3b24728f3220d`，生产 Git/镜像为 `7f207e457c6d1f4f8709848901e01865a76ba328`。两版只有 6 个运维诊断、测试和记录文件差异；backend、frontend、Compose 与报告 Schema 完全一致。未发现已在此 main 中、却漏部署到生产的业务修复；技术开发独立确认仍待交付，不能据此关闭未提交的专项缺陷。此后仅验收记录提交以 Git 历史为准。
- [main CI #28](https://github.com/kaffy811/USTradingAgent/actions/runs/46825686150) 已实时重查 success：393 后端零跳过、45 浏览器、54 Schema、11 配置诊断及容器/隔离加密恢复。代码未变，沿用已核验附件和原公网证据，不把引用写成新跑测试。
- 生产六个常驻服务运行正常，API/PostgreSQL/Redis 健康，HTTPS 正常，配置 0600。Google、Brevo API、加密持久队列与认证回执运行；队列/pending 均为 0。行情与模型 Key 为空，继续 Demo；外部提醒按用户决定仅保留错误日志。
- Google 登录→搜索→报告→刷新→历史、SSE 中断恢复、测试账号停用/恢复及服务重启继续引用未受影响的发布证据。真实邮箱验证码登录尚未完成。Outlook 上轮 HTTP201、Delivered、用户在垃圾邮箱看到已分别确认，不能记成正常收件箱送达；本轮 UTC 15:28:54 已请求一次新码，HTTP201、Sent、Delivered 真实回执均确认；用户收件与验证码输入仍待完成。个人 Gmail 需明确验收地址，已连接的学校 Workspace 不替代个人 Gmail。
- Chrome 连接本轮已恢复，未读取扩展版本，也不声称已执行升级。当前 Lightsail 未筛选实例清单只见生产机；无可复用独立恢复站，恢复站真实邮箱/报告/历史仍阻塞，没有重建基础设施，B4 保留未关闭。
- 每日任务已自动生成新加密备份 `e5470833`（UTC 07:02:12），服务 07:02:14 成功、exit 0，timer active/enabled，核对时下一次 UTC 12 月 3 日 07:04:13。未重复手动备份。`7e99f58` 的 API/web 镜像与三份 0600 私密回滚配置均已确认存在；应用回滚保留 PostgreSQL/Redis 卷，不导入旧数据库。
- 初次查询无打开 PR。已登记三位本地部分交付：技术 B1/普通股识别审计尚未修复；前端 Stage 3.6 缺新版浏览器/截图/录屏与 PR；AI 16 文件补丁尚未提交、10 项服务检查跳过且无新隔离 CI。均未标为可合并或验收完成；不覆盖他们的工作区。

本轮证据：[P0 专项记录](docs/p0-release-acceptance-20261202.md)、[机器摘要](docs/p0-release-acceptance-20261202.json)。历史证据：[邮件发布](docs/email-delivery-release-20261202.json)、[私测发布](docs/private-beta-release-20261202.md)、[邮件排查](docs/email-delivery-reliability-20261202.md)。下方较早条目保留为阶段历史，以本段为当前状态。

## 当前状态

| 项目 | 当前记录 |
| --- | --- |
| MVP 栈 | Vue 3 / FastAPI / PostgreSQL / Redis / 单机 Docker Compose / Caddy |
| 契约来源 | 原版 PRD v1.0，见 [API_CONTRACT.md](API_CONTRACT.md) |
| 契约状态 | B1 已解除并保留，最新组合 CI #38 真实服务回归通过；报告 Schema 保持冻结 |
| 报告 Schema | [report.schema.json](report.schema.json)，16 个根字段 Required；对象禁止额外字段；运行时已接入完整校验，见 [后端核对记录](docs/backend-contract-audit-20261130.md) |
| Schema 指纹 | b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6；用户批准的派生 null 规则补充，见文末 Step 1 |
| 版本基线 | 本轮沿用 PRD v1.0 / 声明 2026_11_v1；v1.0.1 审阅文案不混入本轮报告契约 |
| 演示发布提交 | 12 月 26 日 23:28 EST 再次实查 `021f4b5746c0be07753794011ff9be1e6cba5355`，main 仅多文档/截图；本轮没有部署，运行 Demo/准入 50 |
| 公网演示 | 2026-12-11 正常新生成 BRK.B、报告/历史/刷新与桌面/手机 390 通过，额度 2→1。真实邮箱 OTP、恢复站浏览器仍待验；本轮未新增公网 SSE 主动断线测试 |
| 真实行情 / LLM | 均关闭 |
| Step 4 | 异机技术恢复、每日备份及历史系统重启通过；恢复密码独立保存已确认；独立恢复站真实邮箱与三页浏览器复验未完成 |
| 历史后端适配 | `c9f18823b0c93034808617b74127091beb6e7996`；本轮使用真实 Git worktree，应用已推进到 021f4b5 |
| 上轮后端隔离 CI | [#6](https://github.com/kaffy811/USTradingAgent/actions/runs/46555671535) 全绿；70 项测试、0 失败/错误/跳过；不作为本轮 AI 改动验收 |
| AI 收口验收 | 历史 Step 1/2/3 已完成；本次 PR #11 费用与质量门禁合并并部署，最终 CI #38：572 后端零跳过、54 Schema；实际模型质量/费率/账单未验 |
| AI 代码基线 | 历史 PR #1 后持续演进；最新 PR #11 的 eb33e0c 经审阅合为 a41e8d8，已进入生产 021f4b5 |
| Prompt 版本 | us-v2-policy1；新缓存键隔离旧 Prompt，公开 Schema 与声明版本不变 |
| 前端 Stage 3.5 / 3.6 | Stage 3.5 为历史基线；Stage 3.6 经 PR #12 合并并部署，最新组合 CI #38 的 53 项浏览器检查通过，Google 登录后的公网三页通过；邮箱 OTP 待验 |
| Google / 50 人准入 / Alpaca | 私测及 B1 已合并并在最新 CI #38 保留；生产 Google 已配置，Google 与邮箱共用准入；Alpaca 仅适配器存在，真实行情/LLM 继续关闭 |

初始勾选依据：[docs/verification.md](docs/verification.md)、[公网验收记录](docs/live-demo-acceptance-20261130.json) 及本轮文档检查。详细运行事实以证据文件为准，不以此表替代。

## 阶段进度

### 阶段 1：需求与契约

- [x] 原版 PRD v1.0 已保存，首版只做按需研究三页闭环。
- [x] 技术栈与独立部署边界已明确。
- [x] 原 PRD 交互、错误码、报告示例及声明已抽取至根目录 API_CONTRACT.md。
- [x] API_CONTRACT.md 第 6.6 节的 B1 兼容协议补充已完成并合并；见第 7 节和本轮验收。
- [x] 本轮版本基线为 PRD v1.0 / 声明 2026_11_v1。
- [x] 报告字段、空值、枚举、price_bars、Unicode 计数和严格 Schema 已补齐并通过 51 项离线契约检查。
- [x] 新报告契约集成到 API/Worker；HTTP/SSE 回归、前端字段兼容及完整隔离 CI 均已通过。
- [x] 冻结本 MVP 范围请求/响应 Required、Optional、nullable、枚举及长度的兼容定义，明确保留的异常分支。
- [ ] 前端、后端与 AI 实现逐项核对已冻结契约。
- [x] 契约与状态文档在同一次 GitHub 提交中保存；真实 SHA 见本文件提交历史。

### 阶段 2：演示后端与 Agent

- [x] 数据工具、确定性指标、结构化报告及持久任务已实现。
- [x] 邮箱认证、幂等、限流、缓存复用与私有历史已实现。
- [x] SSE、断线恢复及持久任务恢复已有隔离验收记录。
- [x] Step 4 准备 CI 为 35 passed、0 skipped。
- [x] 冻结报告、Ticker 错误及 REST/认证/SSE 兼容定义已完成 B1 验收；实际供应商与真实质量另按 B5 验收。
- [x] 按 PRD v1.0 离线复验标题、摘要与四章内容边界；见本轮 Step 3 记录。
- [ ] 核对声明版本变更与再次确认流程。
- [x] 真实模型客户端、Validator、提示词和定向单次修复通过 MockTransport 验证；实际供应商调用未执行。

### 阶段 3：前端体验优化

- [x] 首页、报告、历史最小三页闭环已有运行记录。
- [x] 公网演示数据标识、报告与全局声明已有验收记录。
- [x] 首页与报告页桌面/手机布局确认。
- [x] 响应式界面、指标层级、来源、时间与缺失状态优化。
- [x] 登录、API 封装、鉴权、状态机、缓存及 SSE 恢复逻辑保持可用。
- [x] 前端不编写虚假行情、财务或分析数据；后端缺失字段列清单并降级展示。
- [x] 空状态、加载、失败、partial、额度耗尽、断线及过期状态验收。
- [x] 依据采用的 PRD 同步声明与免责声明版本。
- [x] 前端构建通过，三页浏览器回归通过并留证据。
- [x] P1：基础体验完成后再加入轻量动效。
- [x] Stage 3.6 已合并部署并完成公网桌面/手机、实际阶段高光及终态停止验收，见 2026-12-11 发布记录。

### 阶段 4：公网演示部署与恢复

- [x] 独立 Lightsail 实例、静态 IPv4、Docker / Compose 已准备。
- [x] 固定已验收源码，镜像与演示配置已部署。
- [x] 独立空库 fresh 迁移通过；没有 stamp 或复制 A 股生产数据。
- [x] DNS 与 Caddy HTTPS 已验收。
- [x] Brevo 事务邮件 API、加密队列、发送及投递回执已验收；历史 SMTP 证据保留。
- [ ] Gmail / Outlook 实际验证码登录尚未完整验收，不能以 Delivered 或 Google 登录代替。
- [x] 搜索、报告、历史、缓存、刷新及容器重启恢复已验收。
- [x] 真实行情和模型保持关闭；内部服务没有发布宿主端口。
- [x] 专用私有 S3 桶、限桶身份、root 私密凭据及 restic 加密上传/完整读取通过；临时恢复实例均已删除。
- [x] 完成独立 Lightsail 空库恢复；账号、历史、额度/费用和报告的全部列摘要一致；服务与前端启动通过。
- [x] 管理员确认恢复密码已独立保存，依据 2026-12-01 用户回复；未读取密码或声称已测试密码管理器取回。
- [ ] 独立恢复站真实邮箱、报告、历史和刷新浏览器流程未执行；公网 Google 登录后的报告/历史/刷新已完成。
- [x] 异机恢复成功后启用每日备份定时器；service 成功和无效目的地拒绝日志通过。
- [x] 操作系统实际重启后，数据、容器、HTTPS、Demo 状态和备份 timer 自动恢复。
- [ ] Step 4 完整收口。

### 阶段 5：真实数据与模型验证

- [x] 真实适配器、日历、降级、预算、模型客户端与内容门禁已完成离线验证；不替代以下真实环境验收。
- [ ] 取得符合多用户展示、模型处理、缓存及留存用途的数据许可。
- [ ] 按采用 PRD 确认第三方 LLM 数据提交与备份留存要求。
- [ ] 配置实际模型费率、日预算、预留及结算规则。
- [ ] 真实供应商凭据通过服务器私密配置填写，未进入 Git 或聊天。
- [ ] SEC 来源、财务期间/单位、行情时效与调整口径验收。
- [ ] 降级、反幻觉、引用、Schema、预算停用和并发复验。
- [ ] 完成受限真实调用及费用对账，保留脱敏证据。
- [ ] 满足许可与验收条件后，单独批准真实模式上线。

## 当前阻塞与下一步

| 编号 | 阻塞 | 解除条件 | 下一步 |
| --- | --- | --- | --- |
| B1（已解除） | REST/认证/SSE 兼容定义及批准产品决定已实现 | PR #7 合并；最终 CI #38 全绿，原 17 项真实服务检查均执行 | 生产 021f4b5 已核实保留 B1；B4/B5 不随此解除 |
| B2（已解除） | 报告 Schema 运行时已适配并完成隔离验收 | 70 项 CI 测试无失败/跳过，51 项 Schema 检查和浏览器/容器/加密恢复通过 | 当前生产 021f4b5 已保留完整 B1 兼容定义 |
| B3（已解除） | 本轮使用真实 Git clone/worktree，保留原提交链 | GitHub main 与 PR/CI 实际状态已核对；未重新 git init | 后续工作继续隔离分支和逐个 PR 审阅 |
| B4（技术验收通过，浏览器收口待完成） | 独立 S3 恢复、每日备份、系统重启已通过；管理员已确认恢复密码独立保存 | 新版登录后浏览器复验完成 | 见 [异机恢复记录](docs/b4-offhost-restore-20261201.md) |
| B5 | 真实数据/模型尚未联调 | 数据许可、凭据、费率与受限调用验收完成 | 按 Step 5 逐项推进 |

历史根目录仍不作为仓库；本轮真实 clone/worktree 已解除 B3。不得预填虚假 SHA，也不以重新 git init 创建无关历史的方式冒充原仓库提交。

## 每次交接必填

- 当前任务：
- 负责角色 / 接手人：
- 开始时间 / 更新时间：
- 采用 PRD 版本：
- 采用 API 契约提交 SHA：
- 代码分支 / 起始提交：
- 本次修改文件：
- 已完成行为：
- 未完成 / 已知缺口：
- 检查命令及结果：
- 证据文件 / 工作流：
- API / Schema / 声明版本影响：
- 数据库迁移及恢复要求：
- 下一步最小可执行动作：
- 当前阻塞及需要的输入：

## 交接检查项

### 契约与范围

- [ ] 已核对当前 PRD 与 API_CONTRACT.md 来源版本。
- [ ] 未把“未定义”悄悄实现为新协议；新增决策有明确依据。
- [ ] 字段名、Required/Optional、nullable、枚举、错误码、提示文案和事件名已对齐。
- [ ] 前后端字段缺口已列出；没有用 Mock 或前端补算掩盖缺失。
- [ ] 没有加入交易、持仓、持续监控或其他首版范围外功能。
- [ ] 声明版本、提示词版本和 Schema 变更已记录。

### 验证与证据

- [ ] 完成适合本次改动的必要检查，不复用旧测试冒充本轮结果。
- [ ] 记录 passed / failed / skipped 及原因。
- [ ] 涉及交互时核对登录、三页、异常、刷新、断线和历史恢复。
- [ ] 涉及后端时核对用户隔离、幂等、缓存及成本控制。
- [ ] 涉及数据/AI 时核对来源、时间、单位、期间、引用及越界输出。
- [ ] 证据脱敏，没有密钥、验证码、令牌或私人账户信息。
- [ ] 未通过项保留未勾选，不把演示通过写成真实数据验收通过。

### Git 与发布

- [ ] 提交前检查 `git status --short` 与两文件 diff。
- [ ] 只暂存本次授权文件；不使用 `git add .`。
- [ ] 没有提交 .env、私钥、邮箱凭据、数据库内容或备份。
- [ ] Git commit 成功，记录真实 SHA。
- [ ] 文档提交与业务部署分开记录。
- [ ] 需要发布时，固定提交、迁移路径、备份恢复及回滚条件已具备。

在真正的 Git checkout 中提交本次文档：

```sh
git diff --check
git add -- API_CONTRACT.md STATUS.md
git diff --cached --check
git diff --cached --stat
git commit -m "docs: extract MVP API contract and add project status"
git rev-parse HEAD
```

若存在他人已暂存的修改，先核对并隔离提交范围；不要把无关变更一起提交，也不要覆盖或撤销他人的工作。

## 本轮记录

| 日期 | 修改 | 检查 | 提交 |
| --- | --- | --- | --- |
| 2026-11-30 | 新建 API_CONTRACT.md 与 STATUS.md；按原版 v1.0 抽取并保留缺口；仅提交这两份根目录文档 | JSON 解析、原例逐字对照、声明/错误文案及来源指纹检查；环境缺少 jsonschema，未执行标准元模式校验；未重跑业务测试 | 本文件所在 GitHub 提交；真实 SHA 以仓库提交记录为准 |

| 2026-11-30 | 补齐报告 Schema，增加 report.schema.json / verify_report_schema.py，更新契约与交接状态 | jsonschema 4.26.0 Draft 2020-12 元模式、date/date-time/uri 格式断言及 51 项正反例全部通过；机器 Schema 与文档镜像一致；未重跑业务测试或部署 | 本文件所在 GitHub 提交，真实 SHA 以提交记录为准 |

上述为最初补齐 Schema 时的状态。后续运行时适配及完整隔离 CI 已完成，见最新后端记录；公网尚未部署本轮业务修改，不能据此开启真实行情/模型。

## 下一轮记录模板

| 日期 | 任务 | 改动文件 | 验证及证据 | 未通过 / 阻塞 | 提交 SHA |
| --- | --- | --- | --- | --- | --- |
| YYYY-MM-DD | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |

## 后端契约适配记录（2026-11-30）

- 采用文档：当前 API_CONTRACT.md / report-20261130-01；远端起始提交 `14d8b9d`，本地无 Git 元数据，未伪造本地提交。
- 已完成：公开报告 16 字段投影、identity 状态、内部缓存元数据隔离、完整报告发布/持久化/读取校验；旧报告只读投影，不重写历史内容。
- 模型校验：唯一引用、有效指标与完整派生来源、Unicode 码点及 surrogate、非有限数、重复 JSON 键；最多一次结构修复。
- SSE：保留未冻结的现有线协议，验证事件帧、阶段文案、固定章节顺序、提交后发布和游标回放；不擅自新增 stage_update/ping/task_failed 约定。
- 数据库：不修改表、主键、外键或迁移链；app_users / stock_master 原有数据边界保持；本轮真实数据库验证以隔离 CI 为准，不操作生产库。
- 本地：65 passed / 5 skipped / 0 failed；跳过的 5 项依赖真实 PostgreSQL/Redis。51 项 Schema 检查与前端构建通过。Docker socket 被拒绝，CLI 无法解析 GitHub，使用已登录 GitHub 网页交付。
- 本轮 CI：[工作流 #6](https://github.com/kaffy811/USTradingAgent/actions/runs/46555671535) 全绿；下载 JUnit 确认 70 tests / 0 failures / 0 errors / 0 skipped，浏览器、容器及加密恢复 JSON 均 passed，真实供应商调用为 0。
- CI 恢复到第二个隔离空库，不等于生产异机恢复。机器结果见 [backend-contract-acceptance-20261130.json](docs/backend-contract-acceptance-20261130.json)。
- 尚未完成：REST/SSE 第 6.6 节剩余产品决策及生产异机恢复；公网未部署本轮业务修改，真实行情及 LLM 仍关闭。
- 详细核对：[docs/backend-contract-audit-20261130.md](docs/backend-contract-audit-20261130.md)。

## AI 数据与计算 Step 1（本地完成，未部署）

- 用户确认按数据与计算、降级与上下文、Prompt 与单次修复顺序实施，本轮仅完成第一步。
- 新增 Massive/SEC 适配器、真实交易日历、标准标签字典、确定性指标与内部定性趋势；保留 tools.py/agent.py 原入口。
- 明确特殊别名经权威主数据确认；核验证券、USD 与拆股调整；15 分钟延迟、25 分钟阈值、上一交易时段与最多 120 根日线。
- SEC 应用名加联系邮箱；Redis TIME 原子滚动窗口最多五次/秒；PIT 修订选择、期间/币种隔离、8-K 仅索引及 20-F/6-K 限制。
- analysis_as_of 在领取任务时写现有 JSONB，接管沿用截止时间和 deadline；拒绝变更截止时间的快照。不修改数据库 DDL。
- 七种公开 metric_id 与 16 个根字段不变。按用户明确决定，completed 允许两个派生指标 missing/null，原始财务指标仍要求 ok；不得伪造 fundamentals gap。机器 Schema、打包副本及 API_CONTRACT 镜像已同步。
- Demo 固定截止调整至 2026-11-20T21:15:00Z，使当天日线及 15 分钟延迟收盘报价同时满足时间语义；旧持久报告不重写。
- headline 纯定性约束已接入；完整 Prompt、防注入与定向单次修复仍按后续阶段推进。
- 本轮本地 pytest：141 passed / 6 skipped / 0 failed / 0 errors；跳过的五项原数据库/Redis测试及新增 Redis 限速实测需隔离服务。Schema 检查 54 项通过。
- 所有外部 httpx 请求在测试中默认拒绝，真实适配器与模型请求使用 MockTransport；真实金融/LLM 外部调用 0。
- 真实开关默认关闭；未部署、未运行新的远端 CI。Docker socket 不可用，本地无 Git 元数据，未伪造提交 SHA。
- 证据：[data-step1-acceptance.json](docs/data-step1-acceptance.json)；说明：[data-step1.md](docs/data-step1.md)。既有 CI #6 仍是上一轮证据，不能视为本次改动已通过 CI。
- 下一步：先在真正 Git checkout 运行更新后的隔离 CI，再经用户确认推进降级矩阵与上下文裁剪。本轮不擅自冻结 REST/SSE 剩余协议。

## AI 降级、上下文与运行模式 Step 2（本地完成，未部署）

- 新增 context_builder.py：统一身份/报价/财务/新闻门禁，规范模块状态与 data_gaps；无新闻空列表保持 ok，服务失败另记原因；保留已完成模块。
- LiveTools 各模块默认 8 秒、取数总预算最多 25 秒且不超过 HTTP 剩余预算；挂起或失败的单源独立降级并取消，不抹掉其他模块结果。
- 输入预算按完整 messages/schema UTF-8 字节加 1024 协议余量保守估算，最多 10,000；按优先级裁剪摘要、标题、旧新闻正文，保留全部指标/来源元数据及内部趋势，不发送日线全文。核心元数据仍超限时在费用预留前阻断；输出上限仍 3,000。
- 上下文裁剪记录与可见新闻 ID 保存在原任务 JSONB；裁剪不是源故障，不伪造 data_gaps。
- 完成缓存命中前，事务外刷新 SEC 索引及新闻签名；事务内核对签名、证券、模式、证明时效和报价新鲜度。变化/失败不能命中旧完成报告；历史 report_jsonb 不重写。
- 元数据刷新失败后的新任务对对应模块强制重新检查，不能把旧缓存当作“无新披露”；原来失败的模块不凭轻量检查推定恢复。
- runtime_mode.py 统一 /api/config、身份、任务、Worker、模型模式。演示或缺少任一行情/LLM密钥/模型名称时，新任务整条链路 Demo；未授权也不选 Live。任务模式冻结；Live 任务执行前配置丢失则明确失败，不改贴 Demo 标签。
- Demo 可复用证券 ID，但不会覆盖已验证的真实证券元数据。
- 本地 221 passed / 6 skipped / 0 failures / 0 errors；新增 80 个上下文/缓存/模式用例；54 项契约检查通过；Schema 指纹保持 Step 1 的 b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6。
- 真实开关默认关闭；金融/模型外部 HTTP 为 0；未部署、未运行新的远端 CI/容器/浏览器验收。六项跳过依赖隔离 PostgreSQL/Redis，不能算通过。
- 账号、鉴权、ORM/迁移、SSE 事件协议保持原实现；未擅自冻结 API_CONTRACT 6.6 的剩余协议。
- 证据：[data-step2-acceptance.json](docs/data-step2-acceptance.json)；说明：[data-step2.md](docs/data-step2.md)。完整 Prompt 与定向单次修复待用户确认后进入 Step 3。

## AI Prompt、内容门禁与定向修复 Step 3（本地完成，未部署）

- 当前任务 / 负责角色：AI Scientist 三步模块收口；按用户本轮授权实施。
- 更新时间：2026-11-30（America/New_York）；采用 PRD v1.0、现有 API_CONTRACT.md、schema_version 1.0、声明 2026_11_v1。
- 起始状态：本地 Step 2 的 221 passed / 6 skipped 快照；既有契约提交 c9f1882 来自项目交接记录。本地无 Git 元数据，未重新核验远端 SHA、未提交或推送。
- 本轮修改：backend/app/core/config.py；backend/app/us_research/{prompts,agent,report_validation,context_builder,demo,worker}.py；backend/tests/{test_model_policy,test_report_contract,test_massive_adapter}.py；本文件及下列 Step 3 交接文档。三步累计候选文件见 [ai-scientist-pending-files.md](docs/ai-scientist-pending-files.md)。
- System Prompt 固定角色、只读证据、外部注入隔离、零工具/零计算、禁止交易建议及收益保证；区分拆股/总回报、无新闻/无风险、Q/YTD/FY/instant 与币种、8-K 索引/事件内容。原始 SEC 正文不进入首版结构化上下文。
- 门禁保留 16 根字段、additionalProperties=false、唯一引用、派生完整证据、Unicode 码点、重复键、非有限数及快照一致性。补齐中英文投资指令、混合语言与常见字符伪装、中文金额/百分比标题、无引用事实、缺失模块及元数据来源越界检查。
- 主生成最多一次，验证失败最多一次定向修复；原始输出与完整安全错误列表只在修复上下文内存中传递，不写日志、报告、任务快照或 SSE。修复仍失败为 OUTPUT_INVALID；网络未知结果、预算不足不盲重试。
- 修复同时受剩余任务 deadline、15 秒超时、输入 10,000 和输出 3,000 限制。完整原文不能容纳时在第二次 HTTP 前失败，绝不截断原文或引用元数据。输入按解码后消息和 Schema 的 UTF-8 字节加 1024 协议余量估算，避免重复计算传输转义。
- 完整报告校验在修复循环内完成，落库成功后才发布章节。Worker 传入冻结的 deadline；Demo 使用同一模块占位规则。Prompt 版本升至 us-v2-policy1，旧缓存不能按新默认版本复用。
- 检查：backend 下 python -m pytest -q -p no:cacheprovider；根目录 python verify_report_schema.py。结果 305 passed / 6 skipped / 0 failures / 0 errors；新增 test_model_policy.py 的 84 个用例全部通过；54 项契约检查通过。实际环境、命令及范围见 [data-step3.md](docs/data-step3.md)。
- 证据：[data-step3-acceptance.json](docs/data-step3-acceptance.json)。六项跳过仍依赖独立 PostgreSQL/Redis；未执行新的远端 CI、容器构建、浏览器验收、真实供应商调用或费用对账。不得引用旧 CI #6 为本轮通过证据。
- 版本/数据库：公开 Schema 指纹仍为 b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6；无 DDL、ORM、迁移、REST/SSE 协议或免责声明变更；历史持久报告不重写。真实行情/LLM 默认关闭。
- 阶段 2：AI 实现及离线验证已收口；声明再次确认流程与其他未勾选事项仍保留。阶段 5：仅完成真实路径的离线覆盖，许可、私密凭据、费率、受限真实调用与上线审批仍待完成。
- 下一步：在真正 Git checkout 审阅候选清单与 diff，运行现有 isolated-acceptance 工作流，验证六项真实服务测试和部署兼容；完成后再单独处理提交/发布。当前阻塞仍为 B1/B3/B4/B5，不以本地通过替代生产验收。


## AI 核心远程基线与隔离 CI（2026-11-30）

- 已按用户授权将清单中的 44 个文件通过 [PR #1](https://github.com/kaffy811/USTradingAgent/pull/1) 合入 `main`。代码基线为 [`69bc5c996a34a7577800706cc714ea099ed2d9ad`](https://github.com/kaffy811/USTradingAgent/commit/69bc5c996a34a7577800706cc714ea099ed2d9ad)。下载源码验证：44 个候选文件与本地已测源码逐字节一致，无清单外变更；合并后的文件树与已验证分支一致。
- [PR 隔离 CI #7](https://github.com/kaffy811/USTradingAgent/actions/runs/46572727276) 与 [main 隔离 CI #8](https://github.com/kaffy811/USTradingAgent/actions/runs/46573445354) 均成功。main JUnit：**311 passed，0 failures / errors / skipped**；6 项真实 PostgreSQL/Redis 用例均已执行通过，54 项 Schema 检查通过。
- 浏览器恢复、Compose 构建与迁移、Demo 部署及真实加密备份恢复验收均通过。恢复目标为 CI 隔离第二数据库，不替代阶段 4 的生产异机恢复验收。
- [main 验收附件](https://github.com/kaffy811/USTradingAgent/actions/runs/46573445354/artifacts/15450834106) 已下载核验；SHA-256：`719d778656e9ef1eda9fd0e6248380d2882f2661fb06cb1c3b92c5b6de788168`，与 GitHub digest 一致。机器可读汇总见 [data-step3-acceptance.json](docs/data-step3-acceptance.json)。
- 未上传 `.env` 或密钥文件；真实行情、真实 LLM 仍默认关闭，外部金融/模型调用为 0。本轮未修改数据库 DDL、前端或生产部署。
- 本节与验收 JSON 为 CI 成功后的纯证据文档更新，使用 `[skip ci]` 提交；上述 CI 验证对象是代码基线 `69bc5c9`，不把后续文档提交描述为另一次运行验收。
- 阶段 2 的 AI 与数据模块已完成离线及隔离服务验收；阶段 5 的真实供应商许可、费率、受限调用及对账仍待完成。前端可从上述代码基线开始改造，须继续保持接口及核心回归通过。
- 前述 Step 1/2/3 的本地测试、跳过与“CI 待执行”描述保留为历史记录，以本节和验收 JSON 的最新远程证据为准。GitHub 网页交付已完成，本地缺少 Git 元数据和 CLI DNS 的开发环境问题仍需后续修复。


## 前端阶段 3 收口（2026-12-01，America/New_York）

- 用户已明确批准审计方案及 P0 → 构建/浏览器回归 → P1 的实施顺序。本轮只改前端、前端测试、CI 浏览器调用与本验收记录；没有修改任何后端业务/测试代码、API_CONTRACT.md、报告 Schema 或 SSE 帧协议。
- 保留三个路由与原 auth Pinia Store、邮箱/Bearer/refresh 链路。登录与首次声明只在首页弹层；trim/ASCII 大写、8 字符及正则预检，BRK.B/BRK-B 保留原样交后端。重复传输保留幂等键，修改 Ticker/声明请求内容更新键；用户主动重试创建新键。
- 声明采用 PRD v1.0 / 2026_11_v1 原文。409 / DISCLAIMER_REQUIRED 重新读取现有配置，明确确认后续发原研究；未知声明版本禁止冒用旧文案同意。三页页脚与报告顶部完整原文均通过浏览器核对。
- 桌面图表/指标并排、390px 手机单列；报告摘要带引用标签，四章固定顺序，时间标记纽约时区。财务期间、币种/单位、披露时间及来源保留；派生 null 显示 —。日线/字段/来源缺失按后端状态与 data_gaps 降级，不编写金融样本或计算涨跌幅/估值。
- useAnalysisRun 监听 runId，清理旧 SSE、请求与轮询，图表组件负责实例销毁。保留实际阶段事件、snapshot、section_ready、report_ready、failed、expired、注释心跳与 Redis 游标；1/2/5 秒三次重连后每 5 秒轮询，终态停止。瞬态错误保留已有证据；授权失效/撤销清除受保护内容。不会因刷新/断线自动创建研究。
- Markdown 在解析阶段禁用原始 HTML，再用 DOMPurify allowlist 净化；HTTP/HTTPS 外链经 URL 检查并加 noopener noreferrer，拒绝相对链接、危险协议和内嵌凭据。
- 历史列名为“分析发起时间”，不冒充 generated_at；支持游标分页、局部失败重读、空状态与记录过期。首页额度只展示服务端响应；空历史不推定剩余 3 次，额度为零仍由服务端决定缓存复用。
- P0 先完成真实服务与浏览器回归，再添加仅限搜索聚焦/分析中状态的 P1 边框及阶段微动效、导航玻璃质感。支持 prefers-reduced-motion；正文没有动画。
- 验证：npm run build 通过（55 modules）；本轮真实隔离 PostgreSQL/Redis 中 311 passed / 0 failed / 0 skipped；54 项 Schema 检查通过，指纹未变；最终 34 项浏览器检查全通过、0 page errors，覆盖 1440px/390px、真实验证码、API/Worker 重启、Redis 停启、缓存和任务恢复，以及全部 UI 故障注入与减少动态效果。P0 前置证据和最终证据分别保留。
- 证据：[汇总](docs/frontend-stage3-acceptance.json)、[详细说明与复现](docs/frontend-stage3.md)、[待提交清单](docs/frontend-stage3-pending-files.md)；截图与 JUnit 位于 artifacts/frontend-stage3/。测试金融内容取隔离后端 Demo 输出，仅供测试，不打包到 src/；验证码/令牌/私有 outbox 不进入附件。
- CI 工作流已切换到新的前端浏览器脚本，保留后端测试、Schema、容器与加密恢复步骤。尚未提交/推送，也未运行新的远端 CI；不能把本地结果写成 GitHub 已变绿。既有 CI #8 仍只对应原代码基线。
- 保护核对：124 个后端及冻结契约文件 SHA-256 全部一致；无数据库 DDL/迁移变更，无生产部署，真实行情/LLM 仍关闭。B1 的 REST/SSE 待定项保持原状。
- 下一步：在真实 Git checkout 审阅明确清单，提交前端及测试改动并运行更新后的隔离 CI；公网部署另行处理。本地无 Git 元数据，未伪造提交 SHA。

## 前端 Stage 3.5 续接（2026-12-01）

- 续接已有深色终端改动：报告页头延迟报价及后端 price_change、日线十字准星 OHLCV、紧凑财务矩阵、双列章节、深色骨架和弹层；三个路由及认证/SSE 逻辑保持原样。
- 本轮修正 OHLCV 明细的两位小数舍入，按后端原始数值显示；补充浏览器证据的 Stage 3.5 范围及真实服务集成请求标记。没有修改后端、报告 Schema 或 API 契约。
- 本轮构建通过；8 组主题文字对比度均达到 4.5:1；OHLCV 服务端渲染核对通过，包含五个原始字段、小数精度、零成交量和缺失日线降级。两个浏览器脚本语法检查通过。
- 浏览器实际启动失败、预览端口监听被拒、Docker socket 访问被拒，因此本轮完整浏览器与真实服务回归未执行通过。新增 4 项终端浏览器检查已接入默认回归入口；预期完整检查为原 34 项加 4 项，不能把旧 34 项通过记录算成本轮通过。
- 当前 Python 缺少 jsonschema，本轮未重跑 54 项 Schema 检查；根目录 Schema、打包副本、API_CONTRACT.md 与基线指纹核对一致。
- 本地仍无 Git 元数据，GitHub DNS 解析失败，浏览器连接运行时不可用；未提交、未推送、未运行本轮远端 CI、未升级公网。此前记录的 PR #2 状态本轮未能核实。
- 证据与复现：[frontend-stage35.md](docs/frontend-stage35.md)、[frontend-stage35-acceptance.json](docs/frontend-stage35-acceptance.json)。下一步是在有 Docker 和浏览器的环境执行完整回归，再核对真实远端提交与 CI，全部通过后继续演示部署及 B4 异机恢复。

## Stage 3.5 远端交付与部署续接（2026-12-01）

- [PR #2](https://github.com/kaffy811/USTradingAgent/pull/2) 已合并，代码提交 `fa75a30f3708ef76762f0e4169b7af56e3d9755b`；main 的 203 个源码文件与通过 PR 验收的版本逐字节一致。
- 修复旧 CI #9：Ubuntu 26.04 不受锁定的 Playwright 1.58.2 支持，工作流已固定为 Ubuntu 24.04。
- [PR CI #10](https://github.com/kaffy811/USTradingAgent/actions/runs/46701752991) 成功。JUnit：311 tests、0 failures/errors/skipped；浏览器：38 passed、0 failed、0 page errors；54 项 Schema、容器部署及隔离加密恢复通过。
- 已下载验收附件，SHA256 `f8fb284ab0e36d83c6148d5abef451056a94886cd13d6cd4d5f08223e191da2a` 与 GitHub 摘要一致；桌面与手机报告截图目视检查通过。
- [main CI #11](https://github.com/kaffy811/USTradingAgent/actions/runs/46703166105) 全绿：311 项后端、38 项浏览器、54 项 Schema、容器及隔离加密恢复通过；已核对附件摘要 `d32688ab1df7aadbcf9cb7c9323d0439baa4c7022fda403f5b8952edc3b5ee7c`，详见 [机器记录](docs/frontend-stage35-release-20261201.json)。
- 公网 `https://us.aastock.cloud` 已更新为暗黑版本；服务器固定 `a12c681`，真实 fresh 迁移通过，API/PostgreSQL/Redis 健康，单 Worker 和前端运行。HTTPS `/api/health` 返回 ok；静态 JS/CSS 与验收构建一致。桌面首页、390×844 手机首页及登录弹窗目视和溢出检查通过。既有邮箱登录过期，公网报告/历史本轮复验等待重新登录。根域名 A 股站不属于本次部署目标。
- B4 保留：已创建 us-east-1 专用私有桶 `ustradingagent-demo-backups-20261201-f7a29c`，禁用 ACL，阻止全部公共访问，SSE-S3。服务器没有备份配置或 timer；桶作用域策略已准备。创建持久备份 IAM 权限及凭据前等待明确确认；需第二台机器实际恢复后才启用每日备份。
- B5 保留：真实调用为 0；数据库预算逻辑限制每 UTC 日最多 30 次模型调用及 2,000,000 微美元。现有 Compose 与 demo_preflight 固定 Demo，须在许可、密钥、实际费率就绪后准备真实部署并完成受限联调。

### 本轮部署细节

- 更新前保存 root 私有数据库逻辑快照和原配置，权限 0600；保留原镜像供回退。
- 首轮检出源码继承了保存私有快照时的 umask 077，导致非 root 容器无法读取 config.py。已仅修正 Git 跟踪源码和源码目录的读取权限后重建；私有配置与数据库快照仍为 root/0600。未改变业务代码或数据库迁移。
- 后续更新源码时先设置 umask 022；私有快照步骤在单独的 umask 077 子进程执行，避免权限串用。
- 最终 Compose 启动及 fresh 迁移通过，前端固定到最终重建镜像；数据库仍有 1 个账号、3 条查询、2 份报告。运行模式 demo，数据许可 false，真实金融及模型密钥均不存在。

## B4 实际异机恢复与每日备份（2026-12-01）

- 用户已批准专用限桶备份身份与密钥、最多 $1 的临时演练资源及删除清理。私密值没有写入 Git、聊天或证据。
- 专用 S3 仓库已加密上传并完成读取；在第二台独立 Lightsail 实例从 S3 解密恢复到全新空库，五张表全部列 SHA256 与基线一致，配置摘要与四个镜像内容一致。恢复后的完整服务、暗黑前端及鉴权门禁通过。
- 三次尝试的临时实例均已确认删除；生产备份 service 实跑成功，每日 07:00 UTC 加 0 至 5 分钟随机延迟的 timer 已启用。无效本机目的地明确拒绝并保留私有失败日志；未自动删除 restic 快照。
- 实际系统重启后 API/PostgreSQL/Redis 健康，Worker/前端运行，迁移退出 0，HTTPS 健康正常；数据摘要相等，timer active/enabled，运行模式仍为 Demo，真实密钥为空。
- [恢复说明](docs/b4-offhost-restore-20261201.md)、[恢复机器结果](docs/b4-offhost-restore-20261201.json)、[系统重启结果](docs/b4-production-reboot-20261201.json)。
- B4 不预先标记完整解除：管理员已确认恢复密码独立保存，公网新版报告/历史仍需正常邮箱登录复验；恢复主机真实邮箱浏览器流程未执行。
- B5 保持关闭，已准备 [具体输入与上线顺序](docs/stage5-readiness-20261201.md)。现有 Demo Compose 不是可直接启用真实模式的部署配置。

## Google 登录、50 人准入与 Alpaca（2026-12-01）

- 恢复 `POST /api/auth/google` 及 v1 兼容入口：Google 官方 JWKS、RS256 验签、精确 aud、issuer、exp、iat、subject 及 email_verified 校验，复用原 Bearer 会话及安全错误处理。
- 复用 `app_users.google_sub`、`email_login_address`、`email_verified_at`；两渠道通过同一 PostgreSQL 注册事务锁执行人数检查和插入。前 50 人自动注册，第 51 人 403 / INVITE_LIMIT_REACHED，已有用户继续登录，特批邮箱可超额准入。没有新增迁移文件。
- 现有首页弹窗顶部按公开 Client ID 渲染 Google 官方按钮；保留邮箱备用、SDK 降级和关闭弹窗取消，业务页面仍只有三个。
- 默认行情源配置改为 Alpaca，保留 Massive 显式选择。新增延迟分钟线、最多 120 根拆股调整日线、新闻、资产范围及 SEC CIK 核验；SEC 财报适配器实现未改。
- 供应商认证 Header、缓存、报告复用与任务合并隔离，排队任务冻结数据源；新增 Alpaca 200 次/分钟滚动限流，模型 30 次/$2 每 UTC 日预算保持。
- Google 和 Alpaca 测试全部使用合成凭据/数据及 MockTransport；原测试矩阵保留。精确结果及待提交文件见 [验收记录](docs/google-alpaca-acceptance-20261201.json)、[文件清单](docs/google-alpaca-pending-files.md)。
- 审阅分支 `google-alpaca-private-beta-20261201` 的测试提交为 `0d015b0f20bbbf34396f575eaf63e91028737a6a`。[CI #13](https://github.com/kaffy811/USTradingAgent/actions/runs/46756331045) 用时 5 分 14 秒，370 项后端 0 失败/错误/跳过，42 项浏览器全部通过；54 项 Schema、前端构建、容器部署与隔离加密恢复均通过。证据包摘要 `1b3c0ee91a8fa4b07ff4e936349b5b487e77e11e0321d63bcb931c6259624226` 已与下载文件核对。
- CI 之后仅补齐本节、交接说明、清单及验收 JSON 四份文档；没有继续修改已测试的应用、测试、迁移或部署源码。main 仍为 `2485dff`，本轮功能尚未合并或部署。
- 当前阶段仅开发与隔离验收，未启用真实 Google 配置、真实数据或模型；后续仍需实际 Client ID/授权来源、供应商凭据、数据用途许可与受限联调。
