# 验证码发送与投递排查

本轮独立分支：`auth/email-delivery-reliability-20261202`，基线 `7e99f58`。记录时间为美国东部 2026-12-01 晚间（UTC 2026-12-02）。不新增数据库迁移、不改报告 Schema、三页路由、Google/邮箱共用准入或 Demo 开关。

## 已核实的现状

生产原实现使用 Brevo SMTP implicit TLS 465，并非营销 Campaigns API。SMTP 接受不能证明用户收件箱可见。QQ 已由用户确认收到；真实 QQ 验证码登录尚未完成，不能写成邮箱全流程通过。

本轮直接读取 Brevo Transactional > Logs 与 Senders/Domains：

- 发件人已 Verified，使用 Shared IP；`mail.aastock.cloud` 显示 Authenticated、Branded。
- 最新 Outlook 记录在平台显示 2026-12-01 22:38 Sent / Delivered；学校 Google Workspace 域记录在 21:59 显示 Sent / Delivered。时间按 Brevo 页面本地时区原样记录。
- QQ 22:32 显示 Delivered / First opening，且用户确认收件。
- 历史个人 Gmail 记录 11-27 04:14 显示 Loaded by proxy；这不证明验证码在有效期内进入收件箱，更不证明真人打开。
- 当前查阅的 31 条事件中也有其他域的历史 Soft bounce；不能用它解释 Outlook 或 Gmail。
- 连接的 Outlook 邮箱按 `aastock.cloud received>=2026-11-24` 搜索未命中；未将这一结果当作所有文件夹、隔离区或指定账号的排除证明。

因此，“未配置 DKIM”“使用默认发信域名导致必然对齐失败”“Gmail/Outlook 已拒收”均尚无本轮证据。当前优先排查接收端垃圾邮件、规则/阻止列表、隔离或企业邮件网关；需实际邮件头或管理员邮件追踪才能定因。不要反复发送测试或解除 Brevo 抑制列表来绕过限制。

## 代码变更

- `EMAIL_PROVIDER=brevo` 固定调用 `POST https://api.brevo.com/v3/smtp/email`，使用私密 `EMAIL_API_KEY`；SMTP Key 不能替代 API Key。请求含验证过的 sender、主题、`textContent`、`htmlContent`、`login-otp` 标签及不含个人信息的 UUID 追踪/幂等头。
- 不伪造 SPF、DKIM、Return-Path、sender.ip 或高优先级；`X-Priority: 1` 不会获得收件箱优先权，也不解决信誉问题。不在验证码中放图片、营销链接或追踪像素。Brevo 账号级开启/点击跟踪仍需后台另行核对关闭，内容本身没有追踪。
- SMTP 同样升级为 multipart/alternative，并补 Date、Message-ID。可在 API 尚未配置时继续工作。
- 使用独立 INFO 日志处理器，API 和独立 mailer 中均可见，不依赖开启全局 HTTP/SQL debug；日志分 queued、HTTP response/status、accepted/Message-ID、receipt、failed/alert；不记录收件人、验证码、请求体、响应原文、API Key 或 webhook token。禁用 HTTP debug 日志；告警接收 URL 在 httpx INFO 日志中脱敏。
- `EMAIL_DELIVERY_MODE=queue` 使用已有 Redis Stream/AOF 和独立 mailer。队列收件人/验证码采用 Fernet 加密，派生密钥与验证码 HMAC 做域分离；600 秒到期，发送前核对挑战仍有效。完成后 ACK/XDEL，不新增明文 OTP 存储。
- Redis Stream 过期/恢复丢失消费组时自动重建；Worker 崩溃后认领 pending；每个 job 最多 3 次短暂错误重试，始终复用 UUID 与同一验证码，尊重 Retry-After，超过短重试窗口或验证码有效期则停止并告警。Brevo 幂等窗口 30 分钟，收到 duplicate_parameter 不再发送；接受状态不明时不换供应商或新幂等键重发。
- 60 秒冷却从点击开始，按钮禁用并倒计时，自动恢复；关闭弹窗或刷新保留数字截止时间，不存邮箱/验证码。429 的真实 Retry-After 可以长于 60 秒。被冷却拦截的请求不再消耗 IP 小时发送额度；现有地址、IP、全站上限不提高。
- 默认仍是 fake / inline，webhook 和外部告警默认关闭；生产必须显式配置并启动 worker 后再切 queue。Google 是独立登录兜底；Brevo SMTP 与 Brevo API 不是独立邮件供应商容灾。

简化调用示例（完整实现见源码）：

```python
sender = BrevoEmailSender(settings.email_api_key, settings.email_from)
# Worker 必须为重试复用同一个 job_id；不要每次新建 UUID。
message_id = await sender.send(recipient, six_digit_code, job_id)
# 201 + message_id = 服务商接受；delivered 回执 = 对端服务器接受，均不保证收件箱可见。
```

HTML 与纯文本双模板在 `backend/app/services/email_template.py`：六位码、10 分钟有效、单次使用、不分享、非本人请求忽略，中英文含义一致。不声称通过未运行的 SpamAssassin 评分；国际收件系统没有通用“绝对放行模板”。

## 已核验 DNS（阿里云根区 aastock.cloud 下的主机记录）

这些值来自当前 Brevo 配置页；DKIM/品牌 CNAME 另经公共 DNS 核对。不要重复新增同名记录，也不要覆盖网站 A/CNAME/MX。

| 用途 | 主机记录 | 类型 | 值 |
| --- | --- | --- | --- |
| 域名所有权 | `mail` | TXT | `brevo-code:<当前账号页面提供的值>`，已存在，不在本文复制 |
| DKIM 1 | `brevo1._domainkey.mail` | CNAME | `b1.mail-aastock-cloud.dkim.brevo.com` |
| DKIM 2 | `brevo2._domainkey.mail` | CNAME | `b2.mail-aastock-cloud.dkim.brevo.com` |
| DMARC | `_dmarc.mail` | TXT | `v=DMARC1; p=none; rua=mailto:rua@dmarc.brevo.com` |
| 品牌 / SPF 对齐 | `noreply.mail` | CNAME | `noreply-mail-aastock-cloud.brand.brevosend.com` |
| 链接品牌 | `r.noreply.mail` | CNAME | `noreply-mail-aastock-cloud.r.brand.brevosend.com` |
| 图片品牌 | `img.noreply.mail` | CNAME | `noreply-mail-aastock-cloud.img.brand.brevosend.com` |

公共 DNS 的 `TXT noreply.mail.aastock.cloud` 跟随现有 CNAME 后返回 `v=spf1 include:spf.brevo.com -all`。它是 Brevo 管理的目标记录，**不要在同一 CNAME 主机再加 TXT**。SPF 验证的是实际 envelope MAIL FROM，不是只看 From。当前共享 IP 认证流程不要求在根域额外加 SPF/MX。若以后有独立 MAIL FROM/专用 IP，严格用 Brevo 当时提供的值；常见 SPF 形式 `v=spf1 include:spf.brevo.com ~all` 只能在适用主机合并进唯一 SPF，不能凭这个示例新增第二条 SPF，且须核对 DNS lookup 限制。

步骤：Brevo Settings > Senders, domains, IPs > Domains > View configuration；与解析商逐条对照；CNAME 使用仅 DNS 解析；保留现有唯一 DMARC，在有报告与所有发送源对齐证据后再逐步提高策略，不直接改 reject。保存后用 Brevo Check configuration 及公共 DNS 核对。当前页面所有认证和品牌记录均显示匹配，本轮没有改 DNS。

仍需核对一封收到的原始邮件头：`Authentication-Results` 的 spf/dkim/dmarc、DKIM `d=`、From 域、Return-Path，及 Outlook 的 SCL/隔离或组织邮件追踪。原始头和个人收件人只在私密环境检查，报告只保留 pass/fail、域名和错误分类。

## Transactional Webhooks / 自动告警

本轮新增 `POST /api/webhooks/brevo`，无 token 默认 404。私密 `BREVO_WEBHOOK_TOKEN` 至少 32 字符；用常量时间比较 Authorization Bearer，32 KiB 请求上限。只保留 Message-ID 哈希/事件/时间，24 小时去重；乱序事件独立记录，不用后到 sent 覆盖 delivered/bounce。告警失败返回 503，使平台可重试，而不是先永久去重后丢告警。Webhook 不能作为登录凭证。

在 Brevo 创建 type=transactional 的 webhook，URL 为 `https://us.aastock.cloud/api/webhooks/brevo`，创建请求（不是收到的回调）的事件名使用 `hardBounce`、`softBounce`、`blocked`、`spam`、`delivered`、`deferred`、`sent`、`invalid`、`error`。Brevo 回调里 hard/soft 通常为 `hard_bounce` / `soft_bounce`，sent 对应 `request`；代码兼容两种 bounce 命名。认证配置是官方支持的 `auth: {"type":"bearer","token":"<私密 token>"}`，不要把 token 放 URL，不伪造不存在的签名头。

```json
{
  "url": "https://us.aastock.cloud/api/webhooks/brevo",
  "type": "transactional",
  "events": ["sent", "delivered", "deferred", "hardBounce", "softBounce", "blocked", "spam", "invalid", "error"],
  "auth": {"type": "bearer", "token": "<通过私密配置提供>"}
}
```

`EMAIL_ALERT_WEBHOOK_URL` 配置管理员控制的 HTTPS 告警接收器。仅发送 service/event/匿名 reference，不发送邮箱或拒信原文；未配置时只有 error 级日志，不将它宣称为外部通知已接通。监控 mailer 容器存活、pending 最老年龄、queued→accepted 延迟和各域 delivered/失败比例；由于避免储存收件人，分域统计应在 Brevo 平台按域查看。对 hard bounce/blocked/spam 不自动重发、不自动清除抑制；soft bounce/deferred 先等 Brevo 原投递重试，不新发验证码制造重复邮件。

启用步骤：

1. 先合并并核对 main 完整隔离 CI；私密环境配置真实 API Key、已验证 From、webhook token 和告警接收器，权限 0600，不提交 Git。
2. 首次先以 Brevo / inline 做一次授权验收邮件，核对 HTTP201、Message-ID、真实回执、原始头与用户收件；无敏感信息截图。
3. 确认 Redis AOF 与备份有效，启动 `docker compose --profile email-queue up -d mailer`，检查 worker 稳定，再设置 `EMAIL_DELIVERY_MODE=queue` 并重建 API/worker 配置。默认 Compose 不会启动 profile 服务；切 queue 必须显式带 profile。不要用 BackgroundTasks 代替持久队列。
4. 创建已认证 webhook，使用平台测试回调核对 204、重复去重、告警接收成功；401/503 要告警，不能静默忽略。
5. 对受控 QQ、个人 Gmail、Outlook 各一次完整“请求→收件→验证码登录”验收，记录请求/接受/Delivered/用户看到时间及分类。企业 Workspace 另列，不能冒充个人 Gmail。任何一项未通过保持阻塞。

回滚：先将 API 切回旧 SMTP / inline 并重启，停止 mailer；保留 Redis/PostgreSQL 卷及原 SMTP 凭据。不从备份覆盖在线数据库。失败后不自动切第二供应商；独立供应商仅在管理员配置、域名认证和明确未接受语义下另行接入。

## 官方依据

- https://developers.brevo.com/reference/send-transac-email
- https://developers.brevo.com/docs/heterogenous-versions-batch-emails
- https://developers.brevo.com/docs/transactional-webhooks
- https://developers.brevo.com/docs/secured-webhooks
- https://help.brevo.com/hc/en-us/articles/12163873383186-Authenticate-your-domain-with-Brevo-Brevo-code-DKIM-DMARC
- https://help.brevo.com/hc/en-us/articles/35337929909778-Set-up-your-domain-in-Brevo
- https://support.google.com/mail/answer/81126

## 验证状态

前端构建通过；原基线本地 362 passed / 8 个真实服务检查 skipped；新增发送器/模板/关闭默认/SMTP/告警检查本地 14 passed / 9 个真实 Redis 检查 skipped。首轮 CI #16 后端 389 项与 54 项 Schema 通过，浏览器在新增测试的登录前置条件失败，已修正；当前包含 23 项新增后端及 3 项新增浏览器检查，完整预期 393 后端 / 45 浏览器。新全量检查与隔离 CI 结果随后填入发布记录，不将本地 skipped 当作通过。生产仍运行 `7e99f58` / SMTP / Demo；API Key、外部告警实际连接与三类邮箱收件验收尚未完成。
