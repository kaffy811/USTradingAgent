# 17 项跳过测试及原因

以下名称与原因直接取自本轮 478 项全量 JUnit，461 通过、17 跳过，0 失败/错误。没有把跳过计为通过。

| 序号 | 测试名称 | 原始跳过原因 |
| --- | --- | --- |
| 1 | `tests.test_email_delivery.test_real_outbox_encrypted_stream_reclaim_and_invalidated_code` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 2 | `tests.test_email_delivery.test_real_retries_reuse_uuid_and_permanent_failure_only_alerts` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 3 | `tests.test_email_delivery.test_real_webhook_auth_replay_and_no_private_payload[hard_bounce]` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 4 | `tests.test_email_delivery.test_real_webhook_auth_replay_and_no_private_payload[soft_bounce]` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 5 | `tests.test_email_delivery.test_real_webhook_auth_replay_and_no_private_payload[blocked]` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 6 | `tests.test_email_delivery.test_real_webhook_auth_replay_and_no_private_payload[spam]` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 7 | `tests.test_email_delivery.test_real_webhook_auth_replay_and_no_private_payload[delivered]` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 8 | `tests.test_email_delivery.test_real_cooldown_rejections_do_not_spend_ip_send_budget` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 9 | `tests.test_email_delivery.test_real_stream_group_recreated_after_expiry_or_restore` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 10 | `tests.test_fresh_database.test_empty_postgres_migrates_without_stamp_and_email_login_works` | US_FRESH_DATABASE_URL not configured; empty database acceptance NOT run |
| 11 | `tests.test_google_auth_and_cap.test_real_pg_cross_channel_last_slot_is_atomic[False]` | Real PostgreSQL registration race requires disposable US_TEST_DATABASE_URL |
| 12 | `tests.test_google_auth_and_cap.test_real_pg_cross_channel_last_slot_is_atomic[True]` | Real PostgreSQL registration race requires disposable US_TEST_DATABASE_URL |
| 13 | `tests.test_postgres_migration.test_additive_migration_preserves_existing_users_stocks_and_ids` | US_TEST_DATABASE_URL not configured; real PostgreSQL migration NOT validated |
| 14 | `tests.test_redis_real.test_real_lua_user_and_ip_limits_are_atomic` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 15 | `tests.test_redis_real.test_real_stream_replays_only_events_after_cursor` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 16 | `tests.test_redis_real.test_real_email_code_is_consumed_once_under_race` | US_TEST_REDIS_URL not configured; real Redis NOT validated |
| 17 | `tests.test_redis_real.test_real_sec_lua_enforces_global_rolling_window` | US_TEST_REDIS_URL not configured; real Redis NOT validated |

## 隔离 CI 接续

本机 Docker socket 无权限，临时 loopback 服务端口绑定也被拒绝，没有可用隔离 PostgreSQL。技术开发2须在现有隔离 CI 中提供 US_TEST_DATABASE_URL、US_FRESH_DATABASE_URL、US_TEST_REDIS_URL，并要求以上 17 项实际通过；不能用 SQLite 或模拟 Redis 替代并发锁、迁移、Lua、队列重领与流回放验收。

## 真实供应商另行待验

真实 Google、Alpaca、Massive、SEC 响应、Massive 账户 entitlement/用途授权/实际费用不是这 17 个 skipped 用例。当前供应商测试均使用离线 MockTransport，不代表真实链路已验；本轮真实供应商、交易、模型调用为 0。受限联调和任何新增采购继续单独记录待验，不开通付费服务。
