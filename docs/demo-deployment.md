# Step 4：独立美股演示站部署

当前状态：部署代码准备与隔离验收，不代表公网已上线。用户确认服务器、DNS 管理入口和发信服务尚未准备。Step 5 真实行情与模型保持关闭。

## 资源与费用清单

| 项目 | 方案 | 开通前核对 |
| --- | --- | --- |
| 服务器 | AWS Lightsail，美国东部 us-east-1，Linux 4GB / 2 vCPU / 80GB，带 IPv4，当前 $24/月 | 使用全新独立实例；确认费用后创建，不复用 A 股数据库 |
| 域名 | 现有 aastock.cloud 的 us 子域名 | 只增加 us 的 A 记录，不迁移根域名、不改旧站记录 |
| HTTPS | Caddy 自动证书与续期 | DNS 指向静态 IP，开放 80/443，持久化 Caddy /data |
| 邮件 | Resend Free，验证 mail.us.aastock.cloud | 当前 3,000 封/月、100 封/日；关闭付费超额选项；域名验证后生成仅发信凭据 |
| 异机备份 | 私有 Cloudflare R2 Standard + restic 客户端加密 | 当前免费额度含 10 GB-month；仍需开通 R2 订阅并核对账单；仅备份专用 bucket，另存恢复密码 |

官方资料：[Lightsail 套餐](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-bundles.html)、[Caddy HTTPS](https://caddyserver.com/docs/automatic-https)、[Resend 价格](https://resend.com/pricing)、[R2 价格](https://developers.cloudflare.com/r2/pricing/)、[R2 开通](https://developers.cloudflare.com/r2/get-started/)。不把免费额度解释为无限免费，不在本轮擅自创建付费资源。域名沿用现有域名，不需要购买新域名。

## 两种数据库路径

| 场景 | 命令/配置 | 边界 |
| --- | --- | --- |
| 新美股独立空库 | `alembic -c alembic.fresh.ini upgrade head` | 独立 revision us_fresh_20261130_01；只有 app_users、stock_master、research_reports、analysis_runs 和版本表；不使用 stamp，不初始化旧 A 股模块 |
| 沿用已核实旧数据 | `alembic -c alembic.ini upgrade head` | 旧迁移链保留；需要实际 revision、结构、备份和脱敏副本验收后执行 |

本演示站选择第一条。两个迁移谱系不能混用。新库初始化文件使用冻结 SQL，不调用 ORM create_all。遇到未知既有表立即拒绝接管；对已正确初始化的独立库重复 upgrade 是无变更操作。

## 首次部署

1. 用户确认 Lightsail 费用并完成 AWS 账户/支付准备；创建独立 Linux 服务器并绑定静态 IPv4。仅开放 80/443；SSH 22 限定管理员来源。选择当前受支持的 Ubuntu LTS。
2. 通过 [Docker 官方 Ubuntu 安装说明](https://docs.docker.com/engine/install/ubuntu/)安装 Docker Engine 和 Compose 插件。安装 restic、git、python3、flock。备份和系统服务以 root 运行；应用容器使用非 root UID。
3. 克隆仓库到 `/opt/USTradingAgent`，checkout 已通过验收的代码提交。不要复制 A 股生产数据库或凭据。
4. 在服务器创建私有配置。下面只生成新秘密到文件，不输出值；其余真实服务字段由管理员在服务器编辑：

```sh
cd /opt/USTradingAgent
python3 - <<'PYKEYS'
from pathlib import Path
import secrets
path = Path('deploy/demo.env')
if path.exists(): raise SystemExit('Configuration already exists; refusing overwrite')
text = Path('deploy/demo.env.example').read_text()
for placeholder in ('replace_database_password', 'replace_independent_64_hex_signing_key', 'replace_different_64_hex_email_key'):
    text = text.replace(placeholder, secrets.token_hex(32))
with path.open('x') as out: out.write(text)
path.chmod(0o600)
PYKEYS
```

5. 管理员在 `deploy/demo.env` 填真实 Resend key、已验证发件地址和 ACME 联系邮箱；用密码管理器保存副本，不把密钥发到聊天或提交到 Git。`DEMO_IMAGE_TAG` 填本次源码提交 SHA。
6. 在现有 DNS 提供商增加 `us.aastock.cloud A <静态IPv4>`，不要添加无效 AAAA。Resend 的 SPF、DKIM 等记录逐项按其控制台给定值添加到新发信子域；不要覆盖现有根域 MX/SPF。确认 Resend 域名状态为 verified。
7. 确认 Docker 子网 172.30.88.0/24 与该独立主机上其他网络不冲突。前端代理固定 172.30.88.10，API 仅信任该内部代理；API、PostgreSQL、Redis 都不发布主机端口。
8. 启动：

```sh
docker compose --env-file deploy/demo.env -f compose.demo.yaml up --build -d --wait
```

Compose 在数据库健康后执行真实空库迁移，再启动 API、Worker 和前端。`demo_preflight` 检查独立签名密钥、真实邮件、关闭 create_all、固定 demo 模式及缺少真实供应商 key；配置不符时拒绝启动。仓库中的假邮件测试配置不能直接作为公网配置。

9. 从另一台设备打开 `https://us.aastock.cloud`：请求验证码，确认实际收到邮件并登录；搜索 AAPL，核对固定演示提示和免责声明；生成报告，查看历史；断线/刷新后恢复。重启 API、Worker、Redis 后再次核对。
10. HTTPS 必须通过正常证书验证，不跳过证书校验。检查 Worker 没有重复实例；保留 Alembic revision、部署提交、外部浏览器结果及邮件投递证据，隐藏邮箱、验证码、token 和密钥。

## 异机备份

在 R2 创建专用私有 bucket，生成仅对此 bucket 的 S3 访问凭据；没有公开读权限。将 `deploy/backup.env.example` 的内容保存到 `/etc/ustradingagent/backup.env`，权限 600；独立生成 `/etc/ustradingagent/restic.password`，另存密码管理器。不要把恢复密码放进同一备份。

初始化仓库只做一次：

```sh
set -a
source /etc/ustradingagent/backup.env
set +a
restic init
bash /opt/USTradingAgent/deploy/backup.sh
```

脚本先用 pg_dump 生成一致性逻辑备份，再把数据库、签名/邮件配置和格式清单打包，经 restic 加密后传到异机仓库，并执行完整性检查。配置文件包含秘密，只存在私有临时目录和加密仓库，不打印、不上传 CI 附件。PostgreSQL 每日额度和费用记录随数据库保存；Redis 的验证码和进度事件不作为唯一恢复依据。

完成一次真实异机恢复后，安装仓库中的 systemd service/timer；路径默认为 `/opt/USTradingAgent`。每天 07:00 UTC 执行，结果由 journalctl 检查。失败必须处理，定时器存在不等于备份成功。

```sh
sudo cp deploy/ustradingagent-backup.service deploy/ustradingagent-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ustradingagent-backup.timer
```

初期不自动删除远端快照。完成实际恢复后，按专用 host/tag 定期保留最近 7 个日备份及 4 个周备份；管理员先审阅 `restic forget --dry-run --host us-demo --tag us-demo --keep-daily 7 --keep-weekly 4`，再执行同范围 forget/prune。进入真实数据阶段前，要重新核对供应商许可是否允许备份及对应删除期限，不能把 demo 备份策略直接沿用到真实数据。

## 恢复到新的独立服务器

使用已验证的源码提交和新的空数据库，不能清空或覆盖运行中的源库。

1. 在私有目录执行 `restic snapshots --host us-demo --tag us-demo`，选定并记录快照 ID。
2. `restic dump <快照ID> us-demo-backup.tar > /root/us-demo.backup.tar`。
3. `python3 deploy/restore_bundle.py /root/us-demo.backup.tar /root/us-demo-restored`。目标必须不存在；只接受清单中的三个普通文件，拒绝路径穿越、链接和覆盖。
4. 在新 checkout 中恢复 `deploy/demo.env`，权限 600。先启动数据库和 Redis：

```sh
docker compose --env-file deploy/demo.env -f compose.demo.yaml up -d --wait postgres redis
```

5. 检查新库 public 下没有任何表，再导入。发现表时停止，不使用 --clean，不覆盖数据：

```sh
docker compose --env-file deploy/demo.env -f compose.demo.yaml exec -T postgres psql -U us_app -d us_demo -Atc "SELECT count(*) FROM pg_tables WHERE schemaname='public'"
docker compose --env-file deploy/demo.env -f compose.demo.yaml exec -T postgres pg_restore -U us_app -d us_demo --exit-on-error --no-owner --no-acl < /root/us-demo-restored/database.dump
```

6. 启动完整服务，迁移会按恢复的独立 revision 正常检查升级。核对账号和历史行、报告过期状态及每日额度，然后从外部设备完成登录、报告和历史流程。DNS 切换前可只用 CI 所用的本机 HTTP 配置和 SSH 隧道演练，不能绕过 HTTPS 警告。
7. 记录异机存储位置、快照 ID、还原耗时、行数及浏览器结果。仅检查 restic check 或同主机导入不等于异机恢复验收通过。

## 阶段完成条件

Step 3 按此前证据通过收口。Step 4 只有在真实服务器、DNS/HTTPS、邮件投递、外部三页使用及异机恢复都实际通过后才能收口。Step 5 单独核对数据授权、凭据、实际费率、限定测试额度、来源/延迟/降级与预算停用；本部署文件不开放真实模式。
