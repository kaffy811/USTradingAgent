# B1 发布负责人正式验收

日期：2026-12-02，America/New_York。**B1 已正式解除；生产固定版本发布已启动，结果仍待 AWS 重新登录后核实。** B1 解除依据为合并、必要隔离 CI、实现与契约一致，不代表实际供应商、邮箱收件或 B4/B5 自动完成。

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

后台进程启动后 AWS 控制台会话到期，当前无法读取私密发布结果；**不得把“进程已启动”写成“生产已成功更新”**。UTC 17:45:10 独立公网检查 health=ok、mode=demo、real_data_enabled=false、Google 已配置，但这不证明实际镜像 SHA。需要重新登录后核对 root 发布记录、镜像、数据计数及公网报告/历史。

本轮应用回滚目标为 `7f207e457c6d1f4f8709848901e01865a76ba328`，使用保留的 API/web 镜像及本次发布保存的 `demo.env.before`；保留 PostgreSQL/Redis 卷，不导入旧数据库，不执行 down --volumes。更早的 `7e99f58` 材料作为旧版本记录保留，不与本轮直接前版本混淆。

## Massive 与剩余门禁

Massive 只作为未来 live Alpaca 的结构化参考依赖。所需接口是 `GET https://api.massive.com/v3/reference/tickers`，精确 ticker、market=stocks、active=true，必要时再查 inactive；各次尝试仍受原总预算及单独 Massive 日限额控制。价格/日线/新闻继续由 Alpaca 提供，财报继续由 SEC 提供。

技术方向获批不等于账户 entitlement、实际套餐费用或本产品展示/缓存用途许可已经核验；这些仍待核对。Demo 不新增供应商凭据，不开通付费服务，不切换真实模式。官方接口依据：[Massive All Tickers](https://massive.com/docs/rest/stocks/tickers/all-tickers)、[Alpaca Assets FAQ](https://docs.alpaca.markets/us/docs/broker-api-faq)；文档不替代账户合同。

B1 正式解除，B4/B5 与实际邮箱收件、恢复站、其他负责人待提交验收仍独立保留。机器结果见 [release-acceptance.json](release-acceptance.json)。
