# Step 3 隔离验收记录（已收口）

日期：2026-11-30。只使用固定演示数据，没有访问生产数据库、发送真实邮件、调用金融供应商或模型。真实数据版本保持关闭。

最终代码提交：`ffea386fc8a9b619659582d0ad01eaa0d7ac00b6`。[完整隔离工作流 #3](https://github.com/kaffy811/USTradingAgent/actions/runs/46361584824) 成功，总耗时 3m25s。已下载并核对附件 SHA256：`f2cf79662a0d70c3ef1ec7541b1d8c7aabe4041698ac7e4fd3c6285ee0e48f65`；pytest.xml 为 32 tests、0 failures、0 errors、0 skipped，browser_acceptance.json 和 deployment_acceptance.json 的 status 均为 passed。三页截图已目视检查。

## 已取得的证据

| 项目 | 结果 | 证据及范围 |
| --- | --- | --- |
| 源码正常目录 | 通过 | backend/、frontend/、docs/、deliverables/ 已提交；GitHub Actions 从仓库 checkout 并安装、构建；原 Step 2 ZIP 原样保留 |
| 原认证兼容 | 通过接口及浏览器测试 | 原验证码签名与一次性消费、Bearer、me、私有报告与历史；浏览器输入测试邮件捕获的验证码，未绕过认证 |
| 真实 PostgreSQL 17 | 通过 | 原 app_users、stock_master 夹具保留行、主键及字段类型；真实 Alembic 增量迁移；20 用户同股票只有 1 任务、20 条私有查询及 1 份额度预留 |
| 真实 Redis 7 | 通过 | 用户 5 次/分钟、IP 20 次/分钟的并发 Lua；验证码竞争只成功 1 次；事件仅从指定 cursor 后回放并检查 TTL |
| 留存与失败任务恢复 | 通过真实 PostgreSQL | 到期正文/快照写 SQL NULL，历史继续显示过期；30 天历史删除和孤儿报告清理；当日费用预留仍生效；首次租约失效可接管，第 2 次恢复不误判首次排队超时，旧 token 拒写；未知模型结果明确失败并保留费用预留、释放用户额度 |
| 最新后端回归 | 32 passed，0 skipped | [最终代码工作流](https://github.com/kaffy811/USTradingAgent/actions/runs/46361584824)，代码提交 ffea386；含真实 PostgreSQL、Redis |
| 本地回归 | 28 passed，4 skipped | 当前环境禁止本地 socket 和 Docker；4 个真实服务用例由 CI 执行，本地不冒充数据库验收 |
| 前端生产构建 | 通过 | npm ci 后 Vite 构建；本地再次构建 40 modules |
| Python 语法 | 90 文件通过 | 使用 AST 解析，不产生部署副作用 |
| Chromium 三页与恢复 | 通过 | 邮箱登录、搜索、结构化报告、历史、免责声明、刷新恢复、断网 SSE 重连、API 和 Worker 真实进程重启；接管后 attempt=2；无页面脚本错误 |
| Redis 停机与重启 | 通过 | 停机时新建分析返回 503，报告和历史继续读；清空演示缓存与事件后仍命中 PostgreSQL 同一报告；新任务可完成且只生成 1 份报告 |
| Compose 部署 | 通过 | 前后端镜像构建；新隔离库迁移；Caddy 代理 /api、SPA 深层路由、JS 静态资源、401 鉴权；API/Worker/Redis/前端容器重启后正常，原账号和证券行仍保留 |

首轮 [30 项真实服务验收](https://github.com/kaffy811/USTradingAgent/actions/runs/46360029490) 全部通过。第二轮增加清理、恢复及浏览器测试后，后端 32 项全过，但浏览器在网络与服务中断后停在获取阶段。修复离线时主动中断 SSE、恢复网络读取状态、无心跳连接超时重连后，第三轮浏览器与容器验收通过。不是简单放宽等待时间或删除失败断言。

## 本轮实现修复

* Worker 每 10 秒检查过期租约，不再等待所有执行槽空闲；重新排队的已启动任务沿用原执行 deadline。
* Worker 每 60 秒执行有界清理，移除到期数据正文，保留有效私有历史及当日费用日志；清理不修改旧账号和证券主数据。
* Redis 启动时不可达仍保留连接客户端，后续可恢复；请求执行失败时创建分析继续返回 503，不绕过限流。
* 前端断网会终止旧 SSE，重连后重新读持久任务；静默连接超过 35 秒无数据会重新连接，重试耗尽后轮询。
* 增加只用于 CI 的邮件捕获、Worker 延迟及服务重启测试脚本，不添加产品后门或真实数据入口。

## 仍不属于已通过的范围

以下为 Step 3 收口时的边界；正式公网部署的后续结果见文末 Step 4 记录。

1. **真实供应商及模型费用验收未执行**。需要数据展示/模型处理/缓存/留存许可、实际套餐限额、凭据及实际模型费率后再联调。演示数据结论不能替代授权延迟、真实财报修订、供应商额度或实际账单的验收。
2. **正式服务器部署、DNS/HTTPS、备份恢复及真实邮箱投递未执行**。本轮仅在临时服务上验收，未开放公网正式站点。
3. **现有生产数据库的完整脱敏副本迁移未执行**。当前真实 PostgreSQL 测试按已核实模型构造原表夹具，证明增量迁移在该结构上保留数据；仍需目标库实际 revision、结构及备份核对，不能把测试 stamp 用到未知现有库。
4. **旧 A 股生产前端恢复作为独立事项**：重建清单 31/65 匹配，不能宣称旧站源码完整恢复；按本轮确认，这不阻塞独立美股三页 MVP。

## 复验入口

GitHub Actions：`Isolated MVP acceptance` → `Run workflow`。工作流仅 `workflow_dispatch`，token 为 `contents: read`，不注入真实供应商密钥。临时 PostgreSQL、Redis 不连接生产数据；登录测试仍走原邮箱挑战和验证。

工作流附件 `isolated-acceptance-evidence` 保留 7 天，包括 pytest.xml、浏览器截图、恢复 JSON 和容器部署日志。验证码捕获文件在临时私有目录，不上传；不保存登录 token。

本地具备 Docker 时，可执行 `docker compose -f compose.test.yaml up --build --abort-on-container-exit --exit-code-from tests`。该文件只针对全新临时库。`compose.acceptance.yaml` 另外检查构建镜像、Caddy 的同域代理和 SPA 路由；其 fixture 服务仅用于初始化隔离测试数据，不能用于正式数据库。

非投资建议（Not Financial Advice）。

## Step 4：部署准备与新的独立数据库边界

用户确认 Step 3 按隔离验收通过收口；用户本次核对附件，没有独立重新执行整套测试。旧站恢复不阻塞美股演示站。

美股新站采用全新独立库，不复制 A 股生产数据。新增 `alembic.fresh.ini` 及独立 revision `us_fresh_20261130_01`：从空库真实执行迁移，仅创建账号、证券主数据、报告、私有查询四张业务表；禁止套用测试夹具中的 stamp。旧库继续使用原 Alembic 链，只有选择沿用旧数据时才要求生产脱敏副本验收。

本轮新增公开演示站部署配置、真实邮件启动检查、Caddy HTTPS、私有环境模板、pg_dump/restic 备份与安全解包工具。[Step 4 准备验收工作流 #5](https://github.com/kaffy811/USTradingAgent/actions/runs/46444471979) 已成功，代码提交 `54ff2a36b1e4c500f78666b6995b87592b4afb4f`，总耗时 4m15s。下载附件已核对 SHA256：`e9503d52c8d0f6d82b63313fd34feacd7a278811f2c2603cb4078fb5469eaefa`。

| 本轮检查 | 已核对结果 |
| --- | --- |
| 后端回归 | pytest.xml：35 tests、0 failures、0 errors、0 skipped |
| 全新独立库 | 真实空库执行 fresh Alembic upgrade；重复 upgrade 无变更；只有四张业务表及版本表；原验证码与 Bearer 登录可用，未使用 stamp |
| 独立库浏览器 | 三页、刷新/断线、API/Worker/Redis 重启恢复；browser_acceptance.json 为 passed |
| 发布镜像与启动检查 | 实际 runtime 镜像从空数据卷迁移并启动；关闭真实数据，内部数据库地址不受外部 DATABASE_URL 覆盖；demo_deployment.json 为 passed |
| 加密恢复机制 | 实际 backup.sh 生成 pg_dump、restic 加密及读取全部数据检查，dump 后安全解包，pg_restore 到第二个空库；账号夹具行与配置保留 |
| 演示服务重启 | 实际演示 Compose 的 API、Worker、Redis、前端重启后，本机 HTTP 代理与读取正常 |
| 恢复解包本地检查 | 普通包成功；既有目录拒绝覆盖；非法成员拒绝，无越界文件写入 |

第四轮先通过 35 项后端与浏览器，实际演示部署因继承的 CI DATABASE_URL 覆盖环境文件而失败；已修复为演示 Compose 内部地址，随后第五轮全部通过。没有把失败的部署检查改成跳过。

上述恢复是在同一临时 CI 主机上的加密仓库与第二个数据库中演练，**不是已完成异机恢复**。`demo_deployment.json` 明确记录 `off_host_restore_verified=false`、`public_https_verified=false`。真实邮件未发送。

以上为隔离准备工作流的结果，当时尚未创建服务器或开放公网演示站。后续实际部署结果如下；异机恢复尚未通过，**Step 4 尚不能完整收口**。

操作说明见 [demo-deployment.md](demo-deployment.md)。Step 5 保持关闭，授权和实际费率就绪后才进行真实数据小范围验收。

## Step 4：公网演示站功能验收（2026-11-30）

站点：[https://us.aastock.cloud](https://us.aastock.cloud)。AWS Lightsail 独立实例运行 Ubuntu 24.04 LTS、Docker 29.10.1、Compose 5.8.1；发布代码固定为 `54ff2a36b1e4c500f78666b6995b87592b4afb4f`，不复用 A 股数据库。本次是在真实服务器和用户浏览器中执行的功能验收，没有重跑上述 35 项 CI，也不把这些手工检查计入测试数量。结构化记录见 [live-demo-acceptance-20261130.json](live-demo-acceptance-20261130.json)。

| 实际检查 | 结果与范围 |
| --- | --- |
| 独立空库迁移 | 执行前 public 业务表计数为 0；真实 fresh upgrade 后 revision 为 `us_fresh_20261130_01`；四张业务表及版本表，无 stamp、无 A 股数据复制 |
| 发布镜像与配置 | 服务器构建 API runtime 与前端镜像；私密环境文件 root:root、0600；demo preflight 通过；真实行情和模型密钥为空 |
| Brevo SMTP | 465 隐式 TLS 及真实认证成功；发件人使用已验证域；新实例出口 IP 已授权，原有授权条目保留 |
| 真实邮箱登录 | 从公网首页请求一次发往已配置联系邮箱的验证码；用户在浏览器完成登录，随后真实账号可访问报告和私有历史；未读取 Redis 验证摘要、伪造 token 或绕过验证 |
| DNS 与 HTTPS | 公网 A 记录指向独立实例静态 IPv4；TLS 信任链及域名校验通过；Let's Encrypt 证书到期时间 2027-02-28 18:24:58 UTC；首页 200，HTTP 自动跳转 HTTPS |
| 三页与声明 | 首页搜索、AAPL 结构化报告、来源与全局及报告免责声明、历史链接均正常；固定模拟数据标识清晰可见 |
| 缓存 | 再次搜索 AAPL 显示“已复用有效缓存，不占用新生成额度”，报告生成时间与首份报告一致 |
| 容器重启与任务恢复 | 暂停 Worker 后从公网提交 NVDA，页面显示排队；重启 PostgreSQL、Redis、API、前端并启动单 Worker；账号、报告、查询行数保留，排队任务自动完成，浏览器恢复结果 |
| 刷新与持久历史 | 重启后刷新 NVDA 深层报告链接仍保持登录且显示完成；历史中保留两次 AAPL 查询（含缓存复用）及 NVDA 查询 |
| 内部端口 | API、Worker、PostgreSQL、Redis 均未发布宿主端口；新 HTTPS 防火墙规则仅 TCP 443、IPv4 |

**仍待完成：真正异机备份与异机恢复演练。** 本次只证明同一服务器容器重启后的持久数据与任务恢复，没有执行操作系统重启，也没有把此前 CI 的同主机加密仓库恢复改称异机恢复。尚未开通新的备份存储或安装每日备份定时器。Step 5 真实数据授权、实际模型费用及供应商联调仍未进行。
