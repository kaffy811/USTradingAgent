# 远端 PR 与隔离 CI 交接

代码提交：`511b260`，父提交为指定 main `40bc36d`。分支：`backend/b1-alpaca-contract-20261202`。后续文档提交只记录交付状态，不改变受测源码。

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

PR 事件将触发现有 `Isolated MVP acceptance`。待检查注册后执行 `gh pr checks --watch` 并保存对应 SHA 的日志。预期矩阵包括 452 项后端、54 Schema、11 配置诊断、现有 45 项浏览器、Compose 及加密恢复；真实 PostgreSQL/Redis 用例不得跳过。任何失败均须修复并重跑，不能沿用旧 CI #28。

Schema、SSE、前端及生产边界见专项 README。PR 与 CI 链接由部署负责人纳入总记录；本次不编辑 STATUS.md，不部署生产，不开启真实模式。
