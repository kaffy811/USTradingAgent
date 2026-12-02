# Google / Alpaca 私测版发布与运维验收

本记录按实际查询结果更新，不把历史 CI 或恢复说明当作本次公网验收。

## Git 与合并

- 使用 `git clone --no-checkout` 取得完整仓库历史，再 checkout 审阅分支；没有执行 `git init`。
- 核对时 main 为 `2485dff6b4357270f1761b3c9a0cbb89cdbb0290`，私测分支为 `893db935ff9593fbd42aaf6dda5b8c364b4cc635`。
- 全部 37 个候选路径与清单一致，36 份文件摘要全部吻合，验收 JSON 自身按原规则不计算递归摘要。没有迁移、SEC 财报适配器或报告 Schema 变更，密钥模式扫描通过。
- CI #13 已重新通过 GitHub API 核实为 success，其受测提交为 `0d015b0`；与审阅分支头部的差异仅四份文档。
- [PR #3](https://github.com/kaffy811/USTradingAgent/pull/3) 在新一轮 [CI #14](https://github.com/kaffy811/USTradingAgent/actions/runs/46795527955) 成功后合并，合并 SHA 为 `7e99f58940c5fbfadae311084a637831e00d037b`。合并提交的 Git tree 与审阅头部一致。
- [main CI #15](https://github.com/kaffy811/USTradingAgent/actions/runs/46796338889) 受测 SHA 为上述合并提交；已实际核实 success，370 项后端、42 项浏览器、54 项 Schema、容器与隔离加密恢复均通过，0 失败/错误/跳过。
- 原 checkout 内出现其他窗口的前端未提交改动后，发布记录工作移入独立 `ops/private-beta-release-20261202` worktree；未覆盖、提交或部署这些未提交改动。

## 已核实的 CI 证据

CI #14：370 项后端，0 失败、错误或跳过；42 项浏览器检查全部成功，真实金融供应商调用为 0；Schema、构建、容器部署和隔离加密恢复步骤全部成功。已下载原始附件并核对 GitHub 摘要：

```text
deabe905763a008e668d014beb24ff76383f55d7ce4f438457032fae48b13ddc
```

隔离 CI 使用模拟 Google、行情与模型，不能替代真实 Google 配置及真实邮箱投递验收。

## 生产基线与备份

发布前实际 SSH 核对：生产为 `a12c6810ec8ef7df3500077988323f6c8602047f`，Git 干净，镜像标签 `a12c681`；API、PostgreSQL、Redis 健康，Worker 与前端运行。公网健康接口正常，模式 Demo，真实行情与模型关闭；邮箱提供商为 SMTP，Google Client ID 未配置。

- 原最新 S3 加密快照为 `c0f93262`，时间 `2026-12-01T18:29:26.304745477Z`，检查时约 8 小时，未超过一天。
- 原备份服务有 `2026-12-01T18:25:58.712526Z` 成功退出记录。定时器 active/enabled，检查时下一次为 `2026-12-02T07:03:03Z`。
- 为本次发布另执行一次现有加密备份服务，`2026-12-02T02:35:09Z` 退出成功，Result=success / ExecMainStatus=0。
- 已在服务器 root 私有目录保存原环境配置副本及原镜像 ID；配置副本权限 0600。没有复制到本地、Git 或证据附件，也未输出配置值。
- 保留旧 API/前端镜像，不清理数据库卷，不运行 `down --volumes` 或数据库重建。

### 发布后备份复验

服务重启后再次运行现有备份服务，`2026-12-02T03:28:53Z` 成功；S3 最新快照 `49de48e3`，时间 `2026-12-02T03:28:51.609476051Z`。每日 timer active/enabled，当时下一次 `2026-12-02T07:03:13Z`。没有重复建设异机基础设施。私密机器记录在服务器 `/root/ustradingagent-release-20261202/post-restart-result.json`，不含凭据的摘要才进入发布文档。

main CI #15 证据附件摘要：`e0b5f3169a2331d19b88f62380be46f6f9b55d1b69cbb015142ba90fe9252feb`。

## 恢复流程边界

实际 Lightsail 实例列表只有现有生产实例；上轮临时恢复实例已删除。本轮没有重新创建桶、备份身份、恢复主机或其他付费基础设施。

上轮异机空库恢复及摘要核对继续作为历史证据；恢复站真实邮箱浏览器流程尚未完成，需要可复用恢复环境入口。没有将生产邮箱流程、CI 假邮件流程或同机导入等同于异机真实邮箱验收。

## 配置与公网验收

已私密配置用户提供的 Google Web Client ID，并在 Google Console 核对正式 Origin `https://us.aastock.cloud` 已登记。未使用 Client Secret。生产已于 `2026-12-02T02:49:26.282758Z` 部署固定 SHA `7e99f58`，镜像同标签，配置文件 0600，迁移退出 0。真实行情、模型 Key 均空，授权标记 false，仍为 Demo。

实际公网验收：真实 Google 登录成功；AAPL 搜索、免责声明、报告、历史、刷新原任务通过。对 BRK.B 执行受控 API/Worker 中断，页面显示连接中断提示，服务恢复后同一 URL 自动完成报告，历史无重复。

仅对本轮新建的操作员测试账号临时停用：真实 Google 凭证被拒绝，提示“账户已停用，请联系管理员。”；恢复 active 后同一账号正常登录并读取原历史。没有改动既有用户。旧账号的实际 Google/邮箱浏览器登录没有独立完成，仍为待验；不能以新账号或离线测试替代。

全部 Compose 服务执行 restart（并非系统重启），API/PostgreSQL/Redis 健康，Worker/前端运行；重启前后用户/证券/任务/报告计数 2/3/6/5 不变，HTTPS 健康正常。无遗留验收辅助进程。桌面公网流程已验；本轮未成功取得额外手工手机尺寸验收，390 像素回归证据来自 CI。

邮箱请求返回 202，QQ 用户确认收件；真实 QQ 验证码登录尚未完成。Brevo 日志显示 Outlook 与学校邮箱 Delivered，个人收件箱可见性仍待核实，见 [投递排查](email-delivery-reliability-20261202.md)。

## 回滚

应用未新增数据库迁移。回滚使用服务器已经保存的旧 SHA、旧镜像和私密环境副本，保留当前数据库及 Redis 卷。执行前核对私有回滚记录，不在终端打印环境文件：

```sh
cd /opt/USTradingAgent
sudo git checkout --detach a12c6810ec8ef7df3500077988323f6c8602047f
sudo install -m 600 /root/ustradingagent-release-20261202/demo.env.before deploy/demo.env
sudo docker compose --env-file deploy/demo.env -f compose.demo.yaml up -d --no-build --wait
```

回滚后复验健康、Demo 标记、邮箱登录、报告与历史。上述应用回滚不恢复旧数据库快照，避免丢失发布后新增账号和历史；灾难恢复另按既有加密恢复流程执行。

## 其他专项 PR

初次及 PR #3 合并后的远端查询均未发现另外三位的打开 PR。等待他们提交编号或链接；后续逐个审阅、逐个合并、逐个验收，不批量直接修改 main，也不把未提交工作区内容混入发布。
