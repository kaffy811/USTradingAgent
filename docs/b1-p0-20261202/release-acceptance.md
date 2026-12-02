# B1 发布负责人正式验收

日期：2026-12-02，America/New_York。**B1 已正式解除；生产固定 `d4b3c47` 已发布，恢复 AWS 会话后已独立核实。** B1 解除依据为合并、必要隔离 CI、实现与契约一致，不代表实际供应商、邮箱收件或 B4/B5 自动完成。

## 接收、来源与冲突

交付 ZIP SHA256：`d1e618223aaa3ade63361f4f297e5885749b2aac384f60d19851e6116ff80ce0`。包内 manifest 所列 15 个文件的字节数和摘要均通过，与交付目录逐一一致；bundle 校验及导入通过。bundle SHA256：`1a162106bd530feb9f28970af864b8154d0845afd49ba0725e0dee64e527a5b9`。

以真实 clone 的共享对象库导入独立审阅 worktree，没有 git init，也没有修改技术、前端或 AI 的工作区。原始基线 `40bc36ddcf403034b3a23d0205d3b24728f3220d`，三项原始提交依序为 `511b2607aade1d4916b6bd7f301369c16d7d6070`、`600cee71e09f828b61dee427b6997274d9b0a8eb`、`499ab5cb864d329d028f7b81fc6ef9b603d0f9d1`，最终 tree `26bc8440431b67361146eb1e389f2242e9e1f0c5` 全部吻合。

原 30 个候选文件已审阅，合入 main `20b44b9` 的纯文档更新无冲突；发布负责人另外增加 1 个真实服务计时测试，最终 31 文件与 GitHub 完整分页候选一致。前端、迁移、Compose、CI 工作流和冻结报告 Schema 未改，凭据模式扫描通过。报告 Schema SHA256 仍为 `b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6`，API_CONTRACT 第 5 节逐字一致。

前端候选没有重叠路径；AI 候选与 `backend/app/us_research/repository.py`、`backend/app/us_research/worker.py` 重叠，后续需重新对齐和回归，没有混入本次。新建的审阅分支保留原交付提交链，不覆盖其他人的未提交内容。

## 实现与已确认产品决定

| 决定 | 审阅与验收结果 |
| --- | --- |
| 停用后新请求立即拒绝 | 受保护与可选身份入口均 force_db；熔断不使用旧 principal 放行。旧 Token、刷新、重连与回放保留原错误机制，受停用检查约束 |
| 既有 SSE 最迟 30 秒停止并关闭 | 至多 10 秒重验，数据库/报告/Redis/发送等待有界；超时或不能验证直接关闭，无新增事件。真实服务计时见下表 |
| 其他用户共用任务继续 | 专项同时创建两用户共享报告，停用第一用户后第二用户任务继续完成 |
| 管理员正常 OTP | 已绑定、已验证且 active 的管理员经普通验证码请求/消费登录；错误/重放 OTP、缺验证绑定、冲突、停用均拒绝；不授予新注册特批 |
| 仅活跃 CS | Alpaca 可用性 + 原 Massive 结构化类型 + SEC 精确代码/交易所/CIK；AAPL/NVDA/BRK.B/NTRS 名称变体通过，ETF/ADR/PFD 等仍拒绝；旧名称缓存与任务不能绕过新证明 |
| 契约兼容 | REST/认证/SSE 的 Required/nullable/错误体/ID/回放/终态例外已记录为补充决策；原事件、公开报告、声明和三页范围保持 |

## PR 与实际隔离检查

[PR #7](https://github.com/kaffy811/USTradingAgent/pull/7) 合并 SHA：`d4b3c470647b195afc815fa5d594da1744288cb3`。合并 tree 与最终受审候选 `b47750e3ecde3466cb5bd3d6ed4ee4eeeb437d8c` 完全一致。

| 检查 | 受测 SHA | 结果 | 真实 PostgreSQL/Redis 撤销到关闭 |
| --- | --- | --- | --- |
| [PR CI #29](https://github.com/kaffy811/USTradingAgent/actions/runs/46933210717) | `b47750e` | 479 后端，0 失败/错误/跳过；45 浏览器、54 Schema、11 配置诊断、容器及隔离加密恢复通过 | 10.060 秒 |
| [main CI #30](https://github.com/kaffy811/USTradingAgent/actions/runs/46933837922) | `d4b3c47` | 同上，479 全部执行，无 skipped/xfail | 10.129 秒 |

原本地 17 项是 13 项 Redis 与 4 项 PostgreSQL 依赖缺失；本轮逐项按 JUnit 的 classname/name 匹配，均在上述两轮执行通过，见 [逐项表](SKIPPED_TESTS.md)。另外增加的第 479 项使用独立随机 PostgreSQL schema、专用 Redis DB 15、真实单调时钟及原生产 response sender；没有 SQLite、模拟 Redis 或缩短超时。管理员 OTP 使用合成发送器，不能据此声称真实邮箱收件。该测试也实际验证旧 Token/回放拒绝及共享任务继续完成。

两轮原始附件均已下载核验 GitHub SHA256 并解析结果：

- CI #29：`46f671d8d2ad76693a13315ad01b370fd3acdbcb04198f7c64b4a2e5dfefb6c3`。
- CI #30：`a2ca5982a792cc6921bd5dcce5af086628993c93ed3f0def5dbd60b8d1701d66`。

## 生产发布状态与回滚

发布前 SSH 核对：生产 `7f207e4`，tracked tree 干净，6 个常驻服务运行，API/PostgreSQL/Redis 健康，0 在途分析；用户/证券/报告/任务计数 2/3/6/7。Google、Brevo queue 已配置，外部提醒为空；行情与模型 Key 为空，Demo。旧 `7f207e4` API/web 镜像已保留。

因本次包含实际认证与 SSE 修复，已在 main CI 成功后启动固定 `d4b3c47` 的后台发布。脚本再次核对 main CI 的受测 SHA 和 success，使用既有备份服务，只改镜像标签，保留其他私密配置；配置 0600，保留旧镜像和数据库卷，失败自动回退旧源码/镜像/配置。发布脚本与记录在服务器 root 私密目录，不上传原始配置或日志。

后台进程在 SSH 会话断开后继续执行，私密原子结果为 `status=passed / phase=complete`，UTC 17:42:37 开始、17:43:59 完成。恢复 AWS 登录后，UTC 17:58:32 再次独立核实：

| 项目 | 实际结果 |
| --- | --- |
| 源码 | Git HEAD `d4b3c470647b195afc815fa5d594da1744288cb3`，tracked tree 干净 |
| 应用镜像 | API、Worker、Mailer 为 `ustradingagent-demo-api:d4b3c47`；frontend 为 `ustradingagent-demo-web:d4b3c47` |
| 服务 | 6 个常驻服务 running；API/PostgreSQL/Redis healthy；迁移 exit 0 |
| 数据 | 发布前后用户/证券/报告/任务 2/3/6/7，active jobs 0，数据保留 |
| 配置 | 0600；与发布前副本逐项比较，只有 DEMO_IMAGE_TAG 改变；Demo、无真实行情/模型 Key、Google/Brevo queue 保留、无外部提醒接收器 |
| 备份 | 既有服务创建加密快照 `f8fe9120`，UTC 17:42:37；17:42:39 success / exit 0 |
| 每日定时 | UTC 17:55:42 核对 timer active/enabled，下一次 UTC 12 月 3 日 07:03:35；最近自动每日快照 `e5470833` 的原成功证据保持，发布备份不冒充定时执行 |

原始日志及配置仍只留服务器 root 私密目录。此次读取发布结果，没有重新启动同一发布。当前 main 在应用发布后仅合入 PR #8 的验收文档（`359c83797b78a09a32376119c429b96dfd198401`，本轮文档 PR 的来源基线）；应用差异为空，无需再次重建。

公网 Chrome 实际复验：Google 既有账号正常登录、邮箱验证码备用表单保留；历史页读取本人既有记录，打开 AAPL 固定 Demo 报告，四章、来源及演示标识完整，直接刷新后仍正常，再次进入历史可读。历史行是可点击的整行链接，末列“—”仅表示未命中缓存。当前账号每日额度已为 0，首页请求新建研究得到预期额度拦截；没有重置额度或绕过权限，故**不将本轮标为完整新生成、运行中 SSE 断线恢复或真实邮箱验证码登录通过**。新建研究及 SSE 旧证据仅作为历史记录；B1 停用/旧 Token/回放/共享任务的当前验收依据是 main CI #30 的真实 PostgreSQL/Redis 专项。

没有禁用生产真实账号，没有注入 Token，没有读取或保存验证码、用户邮箱或报告 run_id。Gmail 收件与实际登录未验；Outlook 既有“垃圾邮箱收到”事实保留，实际 OTP 登录未验；独立恢复站邮箱/报告/历史继续阻塞，不重建基础设施。CI #30 已通过隔离加密恢复，但不替代恢复站浏览器业务验收。

本轮应用回滚目标为 `7f207e457c6d1f4f8709848901e01865a76ba328`。已核实 API/web 的 `7f207e4` 镜像及 `/root/ustradingagent-b1-release-20261202/d4b3c47/demo.env.before` 存在，配置副本保持 0600。需要回滚时，固定 checkout 上述旧 SHA，恢复该私密配置到 `deploy/demo.env`（0600），以 `--profile email-queue` 执行 `docker compose --env-file deploy/demo.env -f compose.demo.yaml --profile email-queue up -d --no-build --wait`，再核对镜像/健康/Google/邮箱及 Demo。保留 PostgreSQL/Redis 卷，不导入旧数据库，不执行 down --volumes；本轮未实际触发回滚。更早的 `7e99f58` 材料作为旧版本记录保留，不与本轮直接前版本混淆。

## Massive 与剩余门禁

Massive 只作为未来 live Alpaca 的结构化参考依赖。所需接口是 `GET https://api.massive.com/v3/reference/tickers`，精确 ticker、market=stocks、active=true，必要时再查 inactive；各次尝试仍受原总预算及单独 Massive 日限额控制。价格/日线/新闻继续由 Alpaca 提供，财报继续由 SEC 提供。

技术方向获批不等于账户 entitlement、实际套餐费用或本产品展示/缓存用途许可已经核验；这些仍待核对。Demo 不新增供应商凭据，不开通付费服务，不切换真实模式。官方接口依据：[Massive All Tickers](https://massive.com/docs/rest/stocks/tickers/all-tickers)、[Alpaca Assets FAQ](https://docs.alpaca.markets/us/docs/broker-api-faq)；文档不替代账户合同。

B1 正式解除，B4/B5 与实际邮箱收件、恢复站、其他负责人待提交验收仍独立保留。机器结果见 [release-acceptance.json](release-acceptance.json)。
