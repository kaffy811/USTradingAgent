from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

GOOGLE_MAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    google_client_id: str | None = None
    max_registered_users: int = Field(default=50, gt=0, le=10000)
    extra_allowed_emails: str = ""
    auth_refresh_ip_per_minute: int = Field(default=30, gt=0, le=10000)
    auth_refresh_user_per_minute: int = Field(default=20, gt=0, le=10000)
    database_url: str = Field(..., description="postgresql+asyncpg://...")
    redis_url: str | None = "redis://localhost:6379"
    database_connection_mode: str = "transaction_pooler"
    database_transaction_pool_strategy: str = "small_queue_pool"
    database_pool_pre_ping: bool = True
    database_pool_size: int = 2
    database_max_overflow: int = 2
    database_direct_pool_size: int = 5
    database_direct_max_overflow: int = 10
    database_pool_recycle_seconds: int = 1800
    database_pool_timeout_seconds: float = 30.0
    database_command_timeout_seconds: float = 45.0
    database_sql_echo: bool = False
    database_sql_hide_parameters: bool = True
    auth_db_lookup_timeout_seconds: float = 10.0
    auth_db_connect_timeout_seconds: float = 10.0
    auth_db_query_timeout_seconds: float = 10.0
    auth_db_cleanup_timeout_seconds: float = 3.0
    auth_user_cache_ttl_seconds: int = 60
    auth_db_timeout_threshold: int = 3
    auth_circuit_open_seconds: float = 20.0
    enable_create_all: bool = False
    secret_key: str = Field(..., min_length=16)
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30
    email_login_enabled: bool = False
    email_login_admission_mode: Literal["allowlist", "self_service"] = "allowlist"
    email_login_allowlist: str = ""
    email_login_global_send_hourly_limit: int = Field(default=60, gt=0, le=10000)
    email_provider: str = "fake"
    email_from: str = "noreply@tradingagents.ai"
    email_api_key: str | None = Field(default=None, repr=False)
    email_from_name: str = "USTradingAgents"
    email_delivery_mode: Literal['inline', 'queue'] = 'inline'
    brevo_webhook_token: str = Field(default='', repr=False)
    email_alert_webhook_url: str = Field(default='', repr=False)
    email_smtp_host: str = ""
    email_smtp_port: int = Field(default=465, gt=0, le=65535)
    email_smtp_username: str = ""
    email_smtp_password: str = Field(default='', repr=False)
    email_verification_hmac_secret: str = Field(default='', repr=False)
    trusted_proxy_ips: str = "127.0.0.1,::1"
    email_ip_send_hourly_limit: int = 20
    email_ip_fail_hourly_limit: int = 15

    research_mode: Literal['demo', 'live'] = 'demo'
    research_data_license_confirmed: bool = False
    market_data_provider: Literal['massive', 'alpaca'] = 'alpaca'
    alpaca_api_key: str = Field(default='', repr=False)
    alpaca_api_secret: str = Field(default='', repr=False)
    massive_api_key: str = ''
    sec_user_agent: str = ''
    research_llm_api_key: str = ''
    research_llm_model: str = ''
    research_input_usd_per_million: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    research_output_usd_per_million: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    research_cached_input_usd_per_million: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    research_input_reserve_usd_per_million: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    research_massive_daily_limit: int | None = Field(default=None, gt=0)
    research_retention_hours: int = Field(default=24, gt=0, le=720)
    research_prompt_version: str = 'us-v3-daily-evidence1'
    research_schema_version: str = '1.0'

settings = Settings()
