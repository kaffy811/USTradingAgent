# 远端 PR 与隔离 CI 交接

接收负责人：技术开发2。分支：`backend/b1-alpaca-contract-20261202`，基线为 main `40bc36d`。本次 bundle 已更新，包含 `511b260` 原修复、`600cee7` 原交接记录，以及本轮已确认产品决定的源码/测试/文档提交。精确完整提交和 tree 见交付目录 COMMIT_LIST.md 与 manifest.json；不要继续使用旧摘要的 bundle。

本窗口的实际 push 失败，原因为 `Could not resolve host: github.com`。因此当前没有远端 PR，也没有本轮隔离 CI；不能以“无需代码修改”结案。17 项真实服务检查仍需执行。

交付目录内的 Git bundle 携带本分支增量及可校验原始提交；已有 `40bc36d` 的云端仓库可导入，无需复制工作目录或密钥。先把 bundle 文件放到可访问远端的机器，再执行下列命令。请在实际 bundle 路径替换示例占位符。

```sh
cd /workspaces/USTradingAgent/kaffy811/USTradingAgent
git fetch origin main
git bundle verify /actual/path/backend-b1-20261202.bundle
git fetch /actual/path/backend-b1-20261202.bundle backend/b1-alpaca-contract-20261202:refs/heads/backend/b1-alpaca-contract-20261202
git worktree add ../backend-b1-review-20261202 backend/b1-alpaca-contract-20261202
cd ../backend-b1-review-20261202
git push --set-upstream origin backend/b1-alpaca-contract-20261202
gh pr create --draft --base main --head backend/b1-alpaca-contract-20261202 --title 'fix(backend): verify Alpaca identity and complete B1 contract' --body-file docs/b1-p0-20261202/pr-description.md
```

如果已有相同分支，先核对提交，再复用该分支；不要强制覆盖。若 origin/main 已有后续业务提交，应在本独立 worktree 评估并合入基线，解决冲突后重新运行相关检查。不能改其他窗口的分支或工作目录。

PR 事件将触发现有 `Isolated MVP acceptance`。待检查注册后执行 `gh pr checks --watch` 并保存对应 SHA 的日志。预期矩阵包括 478 项后端、54 Schema、11 配置诊断、现有 45 项浏览器、Compose 及加密恢复；真实 PostgreSQL/Redis 用例不得跳过。任何失败均须修复并重跑，不能沿用旧 CI #28。

Schema、SSE、前端及生产边界见专项 README。PR 与 CI 链接由部署负责人纳入总记录；本次不编辑 STATUS.md，不部署生产，不开启真实模式。

## 本轮已确认决定及解除条件

停用后新请求立即拒绝，已连接 SSE 最迟 30 秒内停止并关闭；管理员支持复用已验证绑定的正常 OTP；当前仅活跃 CS，不扩展 ETF/ADR/PFD。没有剩余产品确认。详细兼容性见 API_CONTRACT.md 第 7 节。

请阅读 MASSIVE_HANDOFF.md 的凭据、订阅、参考调用、缓存和失败策略；不采购、不启用付费服务、不切换行情供应商、不部署生产。17 项跳过的名字和原因见 SKIPPED_TESTS.md。真实供应商 entitlement/响应/费用单独待验，不混入离线测试结论。

最终回执需含 PR URL、合并 SHA、隔离 CI URL、测试通过且无必要集成跳过的结果。合并、必要隔离测试通过、实现契约一致后才正式解除 B1；专项结果由部署负责人汇总，不直接改 STATUS.md。
