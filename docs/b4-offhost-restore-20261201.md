# 2026-12-01 实际异机恢复与每日备份

加密上传、独立 Lightsail 空库恢复、完整数据摘要比较和生产每日备份服务均已实际通过。操作记录见 [机器结果](b4-offhost-restore-20261201.json)。未把 CI 隔离恢复作为本次证据。

| 验证项 | 实际结果 |
| --- | --- |
| 独立存储 | us-east-1 私有 S3 桶 `ustradingagent-demo-backups-20261201-f7a29c`；禁用 ACL，阻止公共访问，SSE-S3；另有 restic 客户端加密 |
| 备份身份 | 专用 IAM 用户，内联策略与 [已审阅策略](../deploy/s3-backup-policy-20261201.json) 一致；只管理该桶 `us-demo/*` 对象，不使用管理员凭据做定时备份 |
| 私密配置 | `/etc/ustradingagent/backup.env` 与 `restic.password` 均 root:root、0600；凭据和密码未进入代码、聊天或证据 |
| 实际恢复快照 | `15f7e2e89a097279e9e08aa2b67bc1d2a06c1e5cc84af395a7bd5d2c0e27a8ba` |
| 实际恢复目标 | 独立实例 `us-restore-drill-20261201-149385`，Ubuntu 24.04，1 GB 临时实例；没有覆盖源数据库 |
| 恢复源码 | `a12c6810ec8ef7df3500077988323f6c8602047f`，与运行镜像的文件层、入口及启动配置核对一致 |
| 数据比较 | app_users 1、stock_master 2、analysis_runs 4、research_reports 3、alembic_version 1；每张表全部列的规范 JSON SHA256 与备份前后基线相等，包含账号、额度、费用、历史和报告记录 |
| 配置比较 | 还原的私密演示配置摘要与源配置相等 |
| 实际服务 | 恢复后完整 Compose 启动；本机 HTTP 健康检查 ok，暗黑前端资源符合发布版本，未登录历史 API 返回 401 |
| 加密完整性 | 源机上传后与恢复机下载时均执行 `restic check --read-data` |
| 临时资源清理 | 三次尝试的临时实例均已确认删除；保留专用 S3 仓库与备份 IAM 用户供定时任务使用 |
| 定时器 | 每日 07:00 UTC 加最多 5 分钟随机延迟；已启用且 active；首次运行 service Result=success、ExecMainStatus=0 |
| 失败日志 | 无效本机备份目的地被脚本拒绝，exit=1；原始日志仅留服务器私有目录 |
| 系统重启 | [实际重启证据](b4-production-reboot-20261201.json)：boot ID 改变，数据摘要相等，容器与 HTTPS 自动恢复，timer active/enabled，仍为 Demo |
| 留存 | 未自动删除 restic 快照；桶生命周期只清理超过 1 天的未完成分段上传，避免直接到期删除破坏仓库 |

第一轮因跨 Docker 存储实现的镜像 ID 表示差异而失败并清理；第二轮因短期 SSH 证书认证失败而清理。成功轮改为传输专用镜像标签并比较文件层及启动配置，临时机使用已有区域 SSH 密钥。始终使用 AWS 返回的主机公钥严格校验，没有关闭主机或 TLS 证书检查。没有调用真实金融数据或模型。

## 仍需完成的人工收口

1. 管理员将生产服务器 `/etc/ustradingagent/restic.password` 中的恢复密码私密保存到独立密码管理器，并确认可以取回。当前只确认服务器保存，不能声称已独立托管；源机彻底丢失而没有该密码，将无法解密 S3 备份。不要把密码发到聊天、提交 Git 或放进同一备份。
2. 公网新版登录后的报告及历史需通过正常邮箱验证码复验。本次恢复主机只绑定 loopback，并未执行恢复主机上的真实邮箱浏览器登录；此前 CI 的 38 项浏览器回归和公网首页响应式检查是独立证据。

因此，B4 的技术恢复与定时备份检查已通过，但完整阶段 4 不预先标记收口。B5 的许可、真实密钥、费率和受限供应商调用仍按 [阶段 5 准备记录](stage5-readiness-20261201.md) 推进。

## 操作脚本

`deploy/b4_offhost_drill.py` 为这次已批准演练的一次性 CloudShell 工具，不能作为无人值守通用部署脚本。`prepare --approved` 需要设置预期账户 `B4_EXPECTED_AWS_ACCOUNT`，现存状态默认拒绝覆盖；失败重试须先确认前次临时实例已删除。`finish --approved` 只接受已通过的异机恢复结果，先删除临时实例，再启用每日备份。脚本不会输出密钥。源脚本及嵌入的远端 helper 均已做语法检查，并以实际恢复验证行为。
