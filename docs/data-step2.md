# 降级、上下文、缓存与模式 Step 2

本轮在本地完成，未部署、未启用真实生产模式，未提交或推送 Git。旧 CI 记录不作为本次代码通过 CI 的证据。

## 实现

- `context_builder.py` 在模型调用前检查证券身份、正常时段报价/延迟/拆股口径、有效财务和新闻。报价不可用，或财务与新闻均无有效内容，直接阻断。其他模块缺失进入 partial，空新闻仍为 ok，不虚构故障。
- `collect_modules` 独立收集任务结果，各模块默认 8 秒，总取数预算最多 25 秒并服从 HTTP 剩余预算。取消挂起模块，保留已完成快照；未知异常不暴露原始堆栈。
- `build_model_context` 按完整消息与 Schema 的 UTF-8 字节数加协议余量 1024 估算输入上界，最多 10,000。分级裁剪新闻摘要、标题及较旧正文；保留全部来源/指标元数据、身份、报价、财务、内部趋势和缺失说明。原始日线不送模型。
- 被裁掉正文的新闻来源仍保留元数据，并以 context_scope 明示不能据元数据推断事件。原始快照不被裁剪修改，裁剪记录保存在任务 JSONB，不写成 data_gaps。核心元数据不能放进预算则在模型费用预留前返回 INPUT_TOO_LARGE。输出上限保持 3,000。
- 完成缓存复用前，在数据库事务外重新查询 SEC submissions 和新闻；新 accession、8-K 索引、新闻集合或内容变化使签名不同。数据库事务内只核对证明、证券、模式、时效和报价，不等待网络，也不改写历史报告。
- 探针失败不能证明“无新披露”。后续生成对失败模块强制重新检查；不能仅凭索引证明原先失败的财务/日线已经恢复，因此保守不复用相应降级报告。
- `runtime_mode.py` 统一配置、身份、任务和 Worker。演示、未授权或缺少行情/LLM 密钥或模型名称时，新任务整条链路使用明确标识的固定 Demo。排队任务模式冻结；已创建 Live 任务的配置失效时明确失败，禁止中途换 Demo。Demo 不覆盖已验证的真实证券主数据。

## 契约与范围

公开报告仍为原 16 根字段和七种 metric_id；Schema 与默认配置未改变，指纹为 `b7c69fd0e9cec18b3e99218941561431a36ab321f4742fa90feaa685fb2e1fb6`。

保持邮箱认证、额度、幂等、租约、数据库迁移及现有 SSE 帧。仅增加内部快照元数据，不擅自冻结尚待决定的 REST/SSE 协议。完整 Prompt 和定向单次结构修复属于下一步。

## 本地验证

227 项：221 passed、6 skipped、0 failures、0 errors；54 项契约检查通过。新增 `test_context_builder.py` 中 80 个用例覆盖降级组合、空新闻/服务错误、源/总超时、PIT 与口径门禁、超长文本和精确预算边界、引用完整性、缓存证据刷新/历史不可变、缺密钥及排队模式变化。

HTTP 默认禁止外部网络，使用 MockTransport 测试真实适配器路径，使用 ASGITransport 测试私有接口。金融/模型外部请求为 0。六个真实 PostgreSQL/Redis 用例仍需隔离 CI；未执行新远端 CI、容器构建或浏览器验收。

复验：

```sh
cd backend
python -m pytest -q -p no:cacheprovider
cd ..
python verify_report_schema.py
```

机器结果见 [data-step2-acceptance.json](data-step2-acceptance.json)。
