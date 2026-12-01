# Google 登录、50 人准入与 Alpaca 适配

基线：`2485dff6b4357270f1761b3c9a0cbb89cdbb0290`，原 CI #12 为 311 项后端及 38 项浏览器通过。本轮为独立审阅分支，默认仍是 Demo；Google Client ID 和真实行情/模型凭据均不预填。

## 数据库与准入

复用 `app_users.google_sub`、`email_login_address`、`email_verified_at`，没有新表、新列或迁移文件，也不调整原增量及 fresh 迁移谱系。用户创建时设置现有 `email_verified_at`，不另建同义 `verified_at`。

两种登录渠道按相同顺序取得 PostgreSQL 全局注册事务锁及邮箱所有权锁，再检查账号、总人数并提交。总人数包含已有、停用及管理员账号。已有账号不受名额限制；新账号在总数小于 `MAX_REGISTERED_USERS=50` 时创建，或由 `EXTRA_ALLOWED_EMAILS` 中的精确邮箱特批。特批账号也计入总数，不能以换登录渠道绕过上限。默认满额返回 HTTP 403、`detail.error_code=INVITE_LIMIT_REACHED`，提示严格为：

> 内测名额已满（上限 50 人），如需开通请联系管理员

此批准的私域自动准入策略替换旧的静态邮箱 allowlist 注册门禁；旧配置字段保留解析兼容，`EXTRA_ALLOWED_EMAILS` 是上限外特批清单。申请验证码本身不创建账号或占名额；最终准入在验证码验证后执行。Gmail 邮箱验证码也保留作为备用。

现存不同 Google subject、冲突的登录邮箱和管理员账号不能仅凭邮箱匹配自动重新绑定；停用账号不能登录。已绑定 Google subject 的老账号可继续按稳定 subject 登录，不重置身份或权限。

## Google

- `POST /api/auth/google` 接受 `{ "credential": "GIS id_token" }`；保留 `/api/v1/auth/google` 兼容入口，返回原 access/refresh Bearer Token。
- 仅从固定 Google JWKS 地址获取公钥，使用现有 `python-jose[cryptography]` 校验 RS256 签名、issuer、精确 audience、到期时间、签发时间、subject 和严格布尔 `email_verified=true`。按 Cache-Control 缓存并限制未知 kid 的刷新；不把用户 token 发送给 Google 校验接口。
- 沿用认证限流、安全错误路由和 no-store；请求格式错误不回显 token。公开 `/api/config` 只新增 Client ID 与人数上限，不公开特批邮箱或任何密钥。
- Client ID 为空时不加载 GIS。配置后在现有首页邮箱弹窗顶部渲染官方 Google 按钮；SDK 失败保留邮箱表单。关闭弹窗会取消请求，迟到的响应不能接受会话。
- 启用时在 Google Cloud 为 Web OAuth 客户端登记 `https://us.aastock.cloud` 授权 JavaScript 来源，再私密配置 `GOOGLE_CLIENT_ID`。此 GIS 流程不需要前端 Client Secret 或新增 OAuth 回调页面。

三个业务路由仍为 `/`、`/analysis/{run_id}`、`/history`。当前未配置真实 Google 客户端，离线通过不等于真实 OAuth 配置已验收。

## Alpaca

- 默认选择 `MARKET_DATA_PROVIDER=alpaca`；`massive` 仍可显式选择。`effective_mode` 必须同时满足 live、数据授权、所选供应商完整凭据及模型配置，否则维持 Demo。
- Basic 适配使用历史 `feed=sip`，所有行情截止时间不晚于分析时间减 15 分钟；一分钟线还须已完整结束且处于正常交易时段。无权限时明确失败，不偷偷切换 IEX 或供应商。
- `GET https://data.alpaca.markets/v2/stocks/{symbol}/bars`：一分钟线与日线均请求 `adjustment=split`，内部口径为 `split_adjusted`。日线只保留截止时刻已收盘的会话，排序、去重和 OHLCV 校验后最多输出 120 根。
- `GET https://data.alpaca.markets/v1beta1/news`：七天窗口，截止减 15 分钟，保留原始来源、标题、摘要、发布时间与链接；过滤未来发布/更新、错误 ticker、危险 URL 和重复项。更新时刻只用于内部防止未来信息进入缓存，不扩展公开报告 Schema。
- `GET https://paper-api.alpaca.markets/v2/assets/{symbol}`：必须是 active、tradable 的美国股票。此资产主机使用匹配的 paper 账号 API key/secret；不会发送订单。`us_equity` 本身含 ETF，因此另要求名称明确声明 Common Stock / Ordinary Shares / Common Shares，排除 ETF、基金、trust、ADR、优先股、权证及 units。名称不明确或被保守排除的证券返回不支持，可能包含部分合法普通股；不把未知证券伪装为普通股。
- 从 SEC 官方 `company_tickers_exchange.json` 按精确证券代码及交易所补充 CIK；只复用已审阅的 BRK-B / BRK.B 别名，不以 CIK 合并不同股类。财报继续使用原 SEC EDGAR 适配器，未修改其实现。
- APCA key/secret 仅通过两个 Alpaca 主机的认证 Header 发送；SEC 仅收到原 SEC User-Agent。共用原 HTTP 请求预算、超时及有限重试，并以 Redis 原子滚动窗口将 Alpaca 请求限制在 200 次/分钟。
- 供应商缓存命名空间、持久报告复用及任务合并均隔离。排队任务冻结供应商，换源后旧任务明确失败；旧报告历史保持原来源。SEC 财报缓存不变。

免费 API 套餐不自动证明多用户展示、模型处理、缓存和备份留存用途已获许可，原授权门禁仍保留。模型每 UTC 日最多 30 次及 $2 的预算逻辑没有调整。

## 验证与发布边界

- 审阅分支 `google-alpaca-private-beta-20261201` 的提交 `0d015b0f20bbbf34396f575eaf63e91028737a6a` 已通过 [CI #13](https://github.com/kaffy811/USTradingAgent/actions/runs/46756331045)：370 项后端（原 311 项及新增 59 项）0 失败/错误/跳过，42 项浏览器（原 38 项及新增 4 项）全绿，54 项 Schema、前端构建、容器部署与隔离加密恢复均通过。总时长 5 分 14 秒。
- [证据包](https://github.com/kaffy811/USTradingAgent/actions/runs/46756331045/artifacts/15544249460) 已下载，其 SHA256 `1b3c0ee91a8fa4b07ff4e936349b5b487e77e11e0321d63bcb931c6259624226` 与 GitHub 发布摘要一致。本机后端为 362 passed / 8 skipped；这 8 项已在云端真实服务环境全部通过。
- 新 Google 用例覆盖真实 RSA 签名的合成 token、错误签名/audience/issuer/过期/未验证邮箱、1 至 50 人、51 人、特批、跨渠道复用及冲突；Google HTTP 全部使用 MockTransport。
- 新 Alpaca 用例使用供应商格式的合成数据与 MockTransport，包括完整 SEC/Alpaca 报告链路和换源保护。
- 新 PostgreSQL 并发用例在专用测试数据库中的随机独立 schema 验证最后一个名额、同邮箱双渠道并发，不清空既有表。
- 浏览器保留原 38 项并增加 4 项 Google 检查；Google SDK 与 credential 为隔离测试替身，不需要真实 Google 账号。
- 当前本机 Docker socket 权限不足，真实 PostgreSQL/Redis 与浏览器服务重启回归交由原只读、无生产凭据的隔离 CI。实际结果及逐文件摘要见 [验收记录](google-alpaca-acceptance-20261201.json)，文件清单见 [待提交清单](google-alpaca-pending-files.md)。
- CI 后仅补齐 STATUS、本文、文件清单和验收 JSON，应用、测试、迁移及部署源码保持受测版本。main 保持 `2485dff`，未合并、未部署，也未执行真实 Google、金融或模型联调。

官方接口依据：[Google 服务端验签](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)、[GIS Web 设置](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid)、[Alpaca Basic 与认证](https://docs.alpaca.markets/us/v1.1/docs/about-market-data-api)、[资产接口](https://docs.alpaca.markets/us/reference/get-v2-assets-symbol_or_asset_id)、[历史行情](https://docs.alpaca.markets/us/docs/historical-stock-data-1)、[新闻接口](https://docs.alpaca.markets/us/reference/news-3)。
