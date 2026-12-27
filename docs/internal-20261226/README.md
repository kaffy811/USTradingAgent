# 内部集成、100 人准入与发布保障

日期：2026-12-26（America/New_York）。集成分支 `ops/internal-integration-20261226`，起点 main `4ea77e4a9d580ba6d569b8e776c0040044ac69bc`。

## 当前状态与依赖顺序

本轮没有生产部署、私密配置修改、维护写库、额度修改、供应商购买或邀请用户；后续普通网页验证码请求会按正常认证流程写入缓存/队列，不绕过认证。公网实时 `/api/config` 结果见 [baseline.json](baseline.json)。用户恢复 AWS 登录后，12 月 26 日 23:28 EST 已只读实查源码及应用镜像 `021f4b5746c0`、迁移 `us_fresh_20261130_01` 与六服务健康；与 main 仅多 9 个文档/截图，业务、配置、迁移一致。生产配置 0600、Demo/准入 50/Brevo queue、Google 已配置，真实行情/模型 Key 和外部提醒为空。见 [生产核验](production-baseline.json)，首次登录阻塞已解除。

远端已收到路线图 PR #16、前端 fixture PR #18；数据/迁移与 AI 月预算业务 PR 尚未交付，前端正式 API 仍待确认契约。其他工作树仅做只读核对，不导入未提交文件。顺序为：

1. 审阅技术开发提交的数据字典、证券映射、Marketstack/SEC 契约、真实迁移与任务模型。
2. 在独立库验证空库、当前生产修订增量、重复启动及数据/费用保留；不 stamp。
3. 接 AI 月账本与报告引用/费用适配，再接前端已冻结接口；解决重叠文件后固定组合 SHA。
4. 执行全量隔离 CI、真实配置内部调用和邮箱/恢复站验收，提交候选与证据。
5. 收到明确发布指令后才部署；内部通过不等于真实数据可公开或可以邀请 100 人。

本 PR 是发布保障与准入准备，不代表三方组合已完成。

## 100 人准入候选

- 配置默认值、根 `.env.example` 和部署模板为 100；既有生产私密配置未改，需未来受控发布显式核对。
- 沿用唯一 `account_admission.lock_registration` PostgreSQL 事务锁，Google/OTP 均先锁准入再锁邮箱，计数、插入、提交保持同一事务；无新表/迁移。
- 按 `app_users` 全部行计数，包括停用账号及特批账号。特批邮箱仍可在满额时创建，这是既有明确例外；普通注册不会超过上限，特批后的总行数可以超过 100。
- 已有账号不新增名额；Google 与已验证 OTP 同一邮箱/绑定身份复用 UUID。停用账号不能登录，不能通过重新注册释放/绕过名额。
- 管理员必须走原 OTP、已验证绑定、冲突与停用检查，没有新增管理员准入例外。
- 保留 50 人历史边界测试，新增 100 人 HTTP 接近满额/满额/超额、同身份双渠道、停用计数、管理员与特批验证；真实 PG 最后名额争抢测试覆盖 50/100、同邮箱/不同邮箱，12 个并发请求。

## 可验证内部容器基座

`compose.internal.yaml` 复用既有 API、Worker、PostgreSQL 17、Redis 7 和前端镜像实现；使用独立 project/卷、数据库 `us_internal`、内部 Redis、独立签名密钥，仅 `127.0.0.1:4182` 可访问。没有生产 env_file、共享 external volume 或固定生产子网，不暴露数据库/Redis 端口。

这是安全的 Demo/迁移/恢复预备基座，**尚不是 Marketstack/SEC/LLM 真实联调完成**。供应商采集契约未提交，不能添加一个静默回退 Alpaca 的假入口。该 Compose 不接受供应商 Key、强制 Demo/授权 false、Google 与邮件发送关闭、无 mailer/scheduler；研究 Worker 仅显式 `research-jobs` profile 开启。恢复旧队列时默认不启动 Worker，避免重复任务或发信；未来正式任务 Worker 必须按真实任务契约追加隔离验收。

配置创建示例（只在独立 checkout 中运行，先确认路径不存在）：

```sh
python3 - <<'PY'
import os, secrets
from pathlib import Path
p = Path('deploy/internal.env')
with open(p, 'x', opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
    for name in ['INTERNAL_POSTGRES_PASSWORD','INTERNAL_SECRET_KEY','INTERNAL_EMAIL_HMAC_SECRET']:
        f.write(name+'='+secrets.token_hex(32)+'\n')
    # 将下面占位符改为已经审阅的固定 SHA；不要使用 moving main。
    f.write('INTERNAL_IMAGE_TAG=replace_with_reviewed_candidate_sha\n')
PY

docker compose --env-file deploy/internal.env -f compose.internal.yaml up -d --build --wait
```

远端访问仅使用授权 SSH 隧道到 loopback；不新增公网 DNS、端口、安全组或生产 Origin。Key 文件 0600，不上传 `docker compose config` 输出（含解析后的秘密）。手动持久环境不使用 `down --volumes`；CI 清理只允许随机 `us-internal-ci-*` 项目。

CI 新增 `backend/acceptance/internal_deployment.py`：真实构建、空库 fresh upgrade、再次 upgrade 保持版本、Redis 写入后重启保留、API/前端恢复、Demo/100 配置、无邮件发送、loopback 与卷隔离检查。此检查不替代未来新增迁移的增量验证、实际备份恢复或浏览器登录。

## 私密配置分组与接入门禁

| 分组 | 当前落地 | 待交付与验证 |
| --- | --- | --- |
| Marketstack | 公网无新增凭据；内部基座不加载任何供应商 Key | 数据负责人提交正式变量名/私密路径、请求预留账本、内部请求硬上限、套餐扣量起点；缺失时明确失败，不能换供应商或开始全池回填 |
| SEC | 复用原 SEC 适配器；没有伪造联系信息 | 私密 User-Agent 路径、限流/退避、事实版本与时点契约；无 LLM Key 仍可单独采集 |
| LLM | 公网 Key 为空，基座不加载 LLM Key | AI 提交模型/费率/token 上限/月度硬预算、持久预留/结算及跨月规则；真实调用单独授权与记账 |
| 邮箱/准入 | 候选 100，原生产上限不自动修改；基座默认禁发送 | 授权测试邮箱、Brevo 私密配置、仅测试收件人的可执行隔离，再开启实际邮箱验收 |
| 公网 | 固定 Demo，展示授权 false | 书面用途许可与独立发布批准；内部采集路径应与展示授权解耦，但不虚假置 true |

## 邮箱与 B1 验收清单

真实邮箱须逐个单独记录“网页请求、入队、供应商接受、实际收到、主箱/垃圾箱、OTP 登录、自己报告/历史、他人资源拒绝”。本次已于 12 月 26 日 23:34 EST 在网页对既有授权 Outlook 测试账号请求一次验证码；页面请求确认且 60 秒冷却显示，服务端只输出脱敏计数，确认单一入队任务关联 Brevo HTTP201。实际收到、主箱/垃圾箱、OTP 登录及登录后历史/报告仍待用户完成。没有向其他账号发信。

个人 Gmail 地址待确认；Outlook 沿用用户此前明确确认的授权测试账号，不向其他收件人测试。Outlook 历史状态为垃圾箱收到，不能覆盖成主箱。Google 登录、服务商 Delivered 和用户说已登录，都不能单独证明 OTP 登录成功。验证码仅在用户/已授权邮箱到网站的流程中使用，不进入聊天、日志、截图或证据。

错误/过期/重放、60 秒重发限制、停用账号、Google/OTP 绑定、管理员已验证绑定/冲突/准入均保留自动化检查；实际邮箱登录和自动化检查各有证据列，不互相替代。停用后 REST/旧 Token/重连/回放仍查库拒绝，既有 SSE <=30 秒关闭，共享任务不取消、报告归属不越权。

## 恢复与回滚门禁

AWS 登录已恢复，当前容器 SHA、迁移、timer/service 与加密快照已实查。最近每日备份 `82ec1453` 于 12 月 26 日 02:04:23 EST 保存，02:04:26 成功退出；timer active/enabled，下一次记录为 12 月 27 日 02:00:37 EST。未手动重复备份。未筛选 Lightsail 清单仅见生产，主机 Compose 也只见生产，独立恢复入口仍受阻，不新建付费实例。旧 d4b3c47、bb72e91316db 的 API/web 镜像及对应两份 0600 私密配置均存在；没有执行回滚。

实际备份解密到私密路径后，导入独立 PostgreSQL；使用独立 Redis/签名密钥，默认停止全部任务与邮件。只输出成功状态、快照短 ID 和配置来源方式，不输出配置值或秘密文件。既有加密 CI drill 只算隔离恢复，不算恢复站真实浏览器流程。

恢复站需正常登录、自己的历史/报告、四章、刷新、必要 SSE 恢复，且有额度才生成。没有执行的项目保持未验。恢复后若开启任务，必须先确认真实计费和邮件隔离已生效。

候选需固定业务/镜像 SHA、配置变更、迁移兼容性、发布前实际备份与旧镜像/0600 私密配置对应关系。新增迁移未交付，当前不能宣布增量迁移兼容或给出万能“换旧镜像”保证。生产 PostgreSQL/Redis 卷绝不删除，不导入旧库覆盖生产。

## 授权检查点

2027-01-23 前检查现有书面授权是否覆盖实际用途；没有明确答复时记录阻塞并提交产品决策。沿用既有工单，不新增供应商沟通邮件；不自行采购、切换供应商，不把 BYOK、衍生数据或图表当作许可替代品。

## 完成状态

| 层次 | 本轮状态 |
| --- | --- |
| 实现完成 | 100 人候选和隔离容器基座已实现；三方业务实现待 PR |
| 本地验证 | 定向 44 passed / 4 skipped；4 项为必需真实 PostgreSQL 竞态，必须在 CI 实际执行。完整本地 553 passed / 22 skipped（575 collected）；逐项原因见 [local-tests.json](local-tests.json)，均须在新 CI 实际通过 |
| 完整 CI | [候选 CI #39](https://github.com/kaffy811/USTradingAgent/actions/runs/52052619053) 已核对 575 后端零跳过、53 浏览器、54 Schema、11 配置诊断、容器/加密恢复；三方业务组合仍待 PR |
| 内部真实联调 | 未执行，待实际配置和三方契约 |
| 生产部署 | 本轮无部署；运行 SHA/迁移/配置/每日备份及回滚材料已实查，见 production-baseline.json |
| 对外真实开放 | 未满足，继续 Demo；无邀请用户 |


## 候选 CI 证据与交接

[PR #17](https://github.com/kaffy811/USTradingAgent/pull/17)，受测业务 `7cb05f91daeb8238c5fd27d0117e3471ee6c9100`。后续补交契约注释与证据的提交仅修改文档，应用树不变；不因文档再次运行未改变的回归。

完整 [CI #39](https://github.com/kaffy811/USTradingAgent/actions/runs/52052619053) 与附件下载摘要匹配。见 [机器记录](ci-verified.json)、[本地跳过逐项原因](local-tests.json)、[真实邮箱与恢复站门禁](runtime-gates.json)。本地 22 个服务跳过全部匹配到 CI 成功 testcase，真实 PG 50/100 名额竞态、同邮箱双渠道、B1 撤销、Redis Lua/流、邮箱队列与费用竞态均实际执行。

这是本保障候选的完整隔离 CI；不是尚未交付的 Marketstack 数据/迁移、LLM 月账本与新前端最终组合 CI。真实生产备份元数据/回滚材料已另行只读实查；没有真实供应商调用、真实邮箱 OTP、从实际生产备份恢复后的独立站浏览器或本轮生产部署证据，不将其补填为通过。


## 后续 PR 接收

前端 Draft #18（9b1e15f）已登记；现场重查 CI #43 success，受测 6ea8405 后只改 STATUS.md 与专项文档，已检查源码范围及正式入口变化。本轮没有重新下载该 fixture 附件，因此只记为收到交付与来源检查，不记为完成正式 P0 验收。正式 API、服务端持久化和多用户仍待数据契约，不将 fixture 当真实服务。与 #17 的已知重叠为 STATUS.md，后续由发布负责人保留当前摘要及各专项证据。详见 [PR 接收清单](pr-intake.json)。
