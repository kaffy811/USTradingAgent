# B1 与 Alpaca 接入 P0 交付

发布负责人已接收本交付：PR #7 合并及 main CI #30 通过，B1 正式解除；生产固定 `d4b3c47` 已发布，源码、镜像、配置、健康、备份与公网既有报告复验均已核实。新建研究受每日额度限制，真实邮箱及恢复站流程仍待验。以下是原交付窗口的本地历史记录，当前结论见 [发布验收](release-acceptance.md) 和 [机器记录](release-acceptance.json)。

日期：2026-12-02，America/New_York。负责人：后端接口契约与 Alpaca 接入。

## 结论及交付状态

1. main `40bc36d` 与生产 `7f207e4` 的文件树差异已经精确核对：没有业务应用、前端、Compose、迁移、报告 Schema 或原契约差异。单为对齐这两个基线，**不需要重建应用镜像、重启应用或执行迁移**。可以由部署负责人单独对齐仓库文档和 Brevo 私密配置诊断工具。
2. main 的 B1 在本轮开始时仍未解除，不能把历史全绿 CI 当作契约已完成。本分支补齐根 API_CONTRACT.md 的兼容字段定义及检查项；保持认证原错误体、SSE 原线协议、原声明和冻结 Report。**分支完成不代表已合并或生产 B1 已解除**。
3. Alpaca 的名称分类确有缺陷，修改前五个普通股目标案例全部误拒。本轮按用户明确选择复用已授权 Massive 的结构化类型；Alpaca 继续提供行情。没有另建数据适配器或第二套报告 Schema，也没有真实数据、交易或模型调用。
4. 本地后端回归 **461 passed / 17 skipped / 0 failures / 0 errors**，共 478 项；原 393 项保留，本轮新增 85 项，包括在既有参数用例中新增的缺少 Massive 凭据情形。17 项依赖真实 PostgreSQL/Redis，不能算作通过。冻结 Schema **54 项通过**。远端 PR、隔离 CI 和发布状态以 evidence.json 为准。
5. 代码已提交；实际 push 因 GitHub DNS 失败，**尚未创建远端 PR、尚未执行完整隔离 CI**。可导入提交包及 [REMOTE_HANDOFF.md](REMOTE_HANDOFF.md) 提供独立 worktree 的远端执行步骤和现成 PR 正文；本任务仍有远端验收门禁，不能报告全部完成。

## 分支、指引与基线证据

- 独立 worktree：`backend-b1-worktree-20261202`；分支：`backend/b1-alpaca-contract-20261202`。没有切换其他窗口的工作分支。
- 按用户提供的项目指引及本轮边界执行。该工作树内未发现额外 AGENTS.md；没有把其他窗口未提交源码混入本分支。
- 当前 Mac 不能访问用户的云端路径 `/workspaces/USTradingAgent/kaffy811/USTradingAgent`，本机 GitHub DNS 亦不可用。用户从可访问远端的云端仓库提供 main 完整提交和树指纹：

```text
40bc36ddcf403034b3a23d0205d3b24728f3220d 6706285971dda6429de2aef9758d4d864ffa4fa0
```

- 本地 Git 对象 `5d1eb7df52dfdbbc2e82f435a6eb2d3941c85b8c^{tree}` 与该树指纹完全相同。这提供逐文件版本差异的内容级证明，不冒称本机成功 fetch 远端。
- 收口时共享对象库中已存在 main 原始提交，直接核实其完整 SHA、tree 和父提交均一致；本独立分支已快进到 `40bc36d`，没有制造提交或引入 PR #5 审阅分支的重复历史。再次 fetch 仍因 GitHub DNS 不可用失败，无需用户再提供原始提交。
- 本地已读取 PR #3 合并提交 `7e99f58`、PR #4 合并提交 `7f207e4` 的历史及发布证据，及 PR #5 对应审阅树。原 main CI #28（393 后端、45 浏览器、54 Schema、11 配置诊断）属于部署交接记录，本轮未重新下载其附件，更不把它算作新修复的 CI。
- 既有 [生产应用 CI #22](https://github.com/kaffy811/USTradingAgent/actions/runs/46814272954) 的受测 SHA 为 `7f207e4`；[main CI #28](https://github.com/kaffy811/USTradingAgent/actions/runs/46825686150) 对应本轮指定 main。生产实际固定提交及收件证据引用原部署记录；本轮未访问、重启或部署生产。

## 版本差异表：7f207e4 → 40bc36d

差异通过 main 的真实树 SHA 比较，不根据提交标题猜测。逐文件 blob 指纹见 [version-diff.json](version-diff.json)。完整只读差异可用 `git diff 7f207e4 40bc36d` 复现。

| 类别 | 文件 | 差异 | 部署影响 |
| --- | --- | --- | --- |
| 后端业务 / 前端 | backend/app、frontend | 无 | 不需要更新运行镜像 |
| 运行配置 | Compose、Caddy、空凭据模板 | 无 | 不要求改变生产环境值 |
| 数据库迁移 | 两条迁移链、迁移配置 | 无 | 不执行迁移，不 stamp |
| 冻结报告 / 原接口文档 | report.schema.json、打包副本、API_CONTRACT.md | 无 | 新 main 本身尚未解除 B1 |
| CI | .github/workflows/isolated-acceptance.yml | 增加私密 Brevo 配置诊断检查 | 仅 CI，不重建应用 |
| 运维配置诊断 | deploy/brevo_api_network.py | 新增经 IPv4 连接且保留 TLS 校验的私密设置探测及脱敏分类 | 部署负责人核对私密配置工具是否已同步；不是线上 API 业务变化 |
| 诊断测试 | deploy/tests/test_brevo_api_network.py | 新增 11 项配置诊断 | 不改变业务或表结构 |
| 文档 | STATUS.md | 部署交接摘要更新 | 本分支不编辑摘要，由部署负责人汇总 |
| 文档 | docs/email-delivery-release-20261202.json | 发布、收件和备份证据 | 不代表应用镜像必须随文档 SHA 改标签 |
| 文档 | docs/email-delivery-reliability-20261202.md | 真实启用及 Outlook 垃圾箱确认等记录 | 不把 Delivered 等同于收件箱可见 |

上述是**既有 main 与生产的差异**。本分支新身份修复尚未进入任一基线；其未来发布仍需独立审阅、CI 和部署负责人安排，不能与“仅文档更新无需重建”混淆。

## 契约完成清单

根契约新增修订 `b1-compat-20261202`，第 1–4 节保留原 PRD 抽取，第 5 节逐字保留；第 7 节明确标为“补充决策”并作为兼容实现定义，不冒充原 PRD 原文。

| 项目 | 处理结果 / 保持的实际行为 | 定向证据 |
| --- | --- | --- |
| REST 请求 | ticker/disclaimer_version/UUID Header Required；非 null；额外 Body 字段拒绝；分页界限和请求解析错误明确 | test_create_required_nonnullable_and_extra_request_rules、history query 检查 |
| REST 响应 | POST 固定 13 键；GET run 再含 snapshot/report；history 去除正文及 module_status；Required/nullable、200/202/409/410 均列明 | test_run_envelope_pending_completed_and_private_report_projection |
| 错误体 | 保留研究 error+request_id、认证 detail 对象、Bearer detail 字符串及账户查询 detail 分支；包含 PR #4 的邮件发送失败 | test_auth_and_research_keep_distinct_compatible_error_envelopes |
| 模块与 snapshot | queued 可为 {}；取数后五模块字符串状态；snapshot 为显式可扩展条件对象；不冒充严格 Report | 根契约 7.2 / 7.5；run 定向检查 |
| 用户权限 | 他人 run/report/SSE 同 404；历史私有；共享报告须有本人 run 关联 | test_history_fields_cursor_and_user_bound_report_access |
| SSE 帧与 ID | Redis 事件有 ID/sequence；snapshot、compact 终态和注释心跳无 ID；query 为恢复游标，不自行加入 Last-Event-ID 语义 | test_sse_id_exceptions_query_replay_and_at_least_once_terminal |
| SSE 回放与终态 | snapshot 先于回放；Redis 过期仍读持久状态；可能重复终态；failed 的错误码保留在 module_status 内 | SSE 过期与 failed 结构检查；既有四章顺序/持久化后发布测试 |
| Google / 邮箱共用准入 | 相同事务锁、总人数、特批及旧账号规则；第 51 人默认 403/detail/INVITE_LIMIT_REACHED | 保留原 first_50、shared_cap、override 及真实 PG 并发用例 |
| 禁用账号 | 新请求强制查库；SSE 最迟 30 秒停止并关闭，旧 Token／重连／回放不能绕过；不失败共用任务 | test_b1_product_decisions.py，含缓存、熔断、回放、批次、空闲、超时及慢接收端 |
| 私密邮件回执 | 既有服务端入口独立 token、32 KiB 上限、204 无正文、错误 detail 字符串；与登录权限分离 | 根契约 7.8；保留原邮件回执测试 |
| 报告 Schema / 声明 | 16 根字段、security 五字段、七个 metric_id、1.0/2026_11_v1 均保持 | 54 项 Schema、既有 report_contract 与 Alpaca 全链路投影检查 |

没有新增 stage_update、ping、task_failed 等事件；没有给旧无 ID 帧增加 ID；没有统一替换旧认证错误体。按用户新确认的产品规则，停用后连接更早关闭，管理员可用已验证绑定执行 OTP；这是已授权行为修正，事件类型与报告 Schema 不变。

## 证券识别覆盖结果

原代码把公司名当证券类型，要求 Common Stock 等后缀，并排除包含 Trust 等词的名字。原成功夹具都带后缀，不能证明真实名称变体可接受。新增目标测试在原代码上先得到五个 UNSUPPORTED_SECURITY，修改后全部作为正常断言通过；没有 xfail 或移除原有排除范围。

| 案例 | 类型证据 / 匹配规则 | 修复后离线结果 |
| --- | --- | --- |
| AAPL / Apple Inc. | Massive CS，XNAS，CIK 0000320193；SEC 同证券 | 通过 |
| NVDA / NVIDIA Corporation | CS，XNAS，CIK 0001045810；SEC 同证券 | 通过 |
| BRK.B / Class B 名称无 Common Stock | CS，XNYS，CIK 0001067983；精确股类代码 | 通过 |
| BRK-B | 仅原已审阅别名映射 BRK.B，再执行同一元数据核验 | 通过 |
| NTRS / Northern Trust Corporation | CS，XNAS，CIK 0000073124；不因 Trust 误拒 | 通过 |
| SPY | ETF，即使展示名故意写 Common Stock | 422 / UNSUPPORTED_SECURITY |
| TSM | ADRC，即使展示名写 Common Stock | 同上 |
| NTRSO | PFD，不能因与 NTRS 同 CIK 共享类型 | 同上 |
| ADRP、权利、权证 | 明确非 CS 类型 | 同上 |
| 参考类型缺失、空值、数字、bool | 不能证明普通股 | 503 / IDENTITY_UNAVAILABLE |
| 同 CIK 的 BRK.A 被返回给 BRK.B | 精确代码不一致，不按 CIK 合并股类 | 503 / IDENTITY_UNAVAILABLE |
| 交易所或 CIK 冲突、参考源失败 | 不回退名称判断 | 503 / IDENTITY_UNAVAILABLE |
| 旧 identity:v1、陈旧参考缓存、错误缓存形状 | 不得绕过新鲜类型证明，不抛未捕获异常 | 拒绝或重新核验 |
| 旧排队、旧完成缓存、旧合并键 | 不允许新真实分析借用旧名称判定 | 新缓存候选隔离；旧任务先失败；历史只读仍可用 |

所有证券测试为**供应商格式的离线夹具与 MockTransport**，没有导出或调用真实 Alpaca/Massive 数据。因此“通过”证明代码正确处理这些结构化证据，不冒称当前真实供应商返回、套餐权限或实际行情已联调。

### 实施与成本边界

- 直接复用现有 MassiveAdapter 的 type=CS / us / stocks / active / USD 规则，没有新建另一套分类器。Alpaca 名称只用作展示且要求非空。
- 三源核对：Alpaca 资产可用性、Massive 证券类型、SEC 精确 CIK/代码/交易所。每个缓存未命中新身份通常三次请求；Massive 参考请求不读取 Alpaca 的限流桶。
- 全部请求仍在原 12 次尝试、25 秒取数预算内；Massive 沿用实际日套餐上限，Alpaca 沿用 200 次/分钟，SEC 限速独立。具体套餐的每分钟权限需在实际受限联调时核对，不能从个人免费计划推断展示授权。
- 新缓存带 security_type_source=massive，内部任务合并增加类型策略隔离。旧任务缺证明时在模型初始化/数据请求前失败；失败释放用户预留，不代表供应商成本退款。
- 新启用 live Alpaca 还必须配置 Massive 参考数据 Key 和实际日上限。显式 live 且已确认许可时，缺参考 Key 或日上限的新分析返回 IDENTITY_UNAVAILABLE；生产显式 Demo 无需这些凭据；本轮没有更改生产环境或开启真实模式。用户已明确选择复用已授权 Massive，本轮没有重复要求授权，也没有读取实际 Key。
- 不改写旧报告、不新增迁移；旧历史仍按原权限、保留期和冻结 Schema 读取。参考类型来源保留内部，不把 Massive 混成报价来源或添加到公开 report.security。

## 测试、保护核对与限制

- 定向身份/生命周期/上下文回归 163 项通过；定向 B1 16 项通过。最终全量以 [backend-regression.xml](backend-regression.xml) 和 evidence.json 为准，避免把定向结果与全量重复相加。
- 全量本地 478 项：461 通过、17 真实服务用例跳过，0 失败/错误/xfail。与原 393 项相比新增 85 项；未削减原测试矩阵。
- Schema 54 项通过，SHA-256 仍为 `b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6`；根契约第 5 节逐字一致。
- main 新增的 11 项私密 Brevo 配置诊断在本分支全部通过；日志见 configuration-diagnostics.log。
- 前端、ORM/迁移及发布配置未改；SSE 路由仅按已确认决定增加停用重验及有界等待，帧、ID、回放、终态载荷保持。STATUS.md 的专项摘要未编辑；记录中的上游 STATUS 差异只是版本比较证据。
- 本机使用已有 Python 3.12 测试环境和已安装 exchange-calendars 4.13.4；依赖来自两个既有虚拟环境的只读模块路径，没有改动生产安装。
- GitHub/Docker/浏览器连接受限，不能把本地 17 skipped 当作新隔离 CI 通过，也不能复用旧 main CI #28 作为本分支结果。没有运行本轮公网验收或生产部署。
- Docker API 返回 socket permission denied；本机无 PostgreSQL 服务程序，尝试分配临时 loopback 服务端口也返回 Operation not permitted。因此未连接其他窗口的服务或已有数据库替代隔离 CI。

在标准隔离环境复现：

```sh
cd backend
python -m pytest -q -p no:cacheprovider
cd ..
python verify_report_schema.py
```

完整仓库 CI 仍需执行真实 PostgreSQL/Redis、45 项既有浏览器、54 Schema、11 配置诊断、Compose 和加密恢复。不要改成 SQLite 验证 advisory lock 或把模拟回调当真实邮件收件。

## 产品决定已收到并实施，无需再确认

| 决定 | 实现及兼容性 |
| --- | --- |
| 停用账号与 SSE | 数据库停用提交后，新请求强制查库立即拒绝；熔断不得用旧缓存放行。SSE 每至多 10 秒重新查库，依赖与发送等待各限 5 秒，最迟 30 秒停止推送并关闭；复用原 HTTP 错误，流内直接关闭，不新增事件，不取消其他用户共用任务 |
| 管理员邮箱备用 | 支持已验证 email_login_address 绑定的 active 管理员，正常消费一次性 OTP；缺绑定/未验证、冲突、停用均保留原错误。管理员身份不授予新注册名额特批，既有账号登录沿用原规则 |
| 证券类型范围 | 本版不扩展，继续当前活跃 CS；ETF/ADR/优先股继续排除，不预建未来兼容设计 |

本轮没有剩余产品确认请求。Massive 实际套餐权限和费用由部署负责人核对，详细调用、缓存、失败行为及采购边界见 [MASSIVE_HANDOFF.md](MASSIVE_HANDOFF.md)。17 项跳过测试的逐项名称和原因见 [SKIPPED_TESTS.md](SKIPPED_TESTS.md)，不能用它们替代真实集成验收。

B1 正式解除条件：本分支 PR 合并、必要隔离测试通过、最终实现与契约一致。当前仅本地通过，不预先勾掉该门禁。

## 给部署负责人的汇总

现有 main → 生产只需核对文档与私密配置诊断工具，不需要应用重建。本分支则是独立的未发布后端修复：先合入并跑对应 SHA 的隔离 CI，再由部署负责人按既有 Demo 发布流程决定更新；保持真实模式关闭。用户指定由技术开发2核对更新 bundle、提交清单及 REMOTE_HANDOFF.md，创建 PR 并完成 CI。将本专项链接和 CI 证据纳入总状态即可，不批量覆盖其他窗口成果。

## 外部技术依据

- [Alpaca 官方 FAQ](https://docs.alpaca.markets/us/docs/broker-api-faq)：Assets 不提供股票与 ETF 的完整分类。
- [Alpaca Assets 接口](https://docs.alpaca.markets/us/reference/get-v2-assets-1)：class/交易所/可用性字段不替代证券类型。
- [Massive 参考元数据](https://massive.com/docs/rest/stocks/tickers/ticker-overview)：type、CIK、主交易所和证券标识；本轮复用既有列表参考接口及类型验证实现。

这些文档用于技术核对，不代替实际凭据、套餐和使用许可的受限环境验收。
