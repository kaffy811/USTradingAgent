"""Add US research without replacing app_users or stock_master.

Descends from the inspected local original Alembic head. No source data is copied.
The DDL below is frozen, not imported from evolving application model metadata.
"""
from alembic import op
revision = 'us20261130_01'
down_revision = 'j4e5f6g7h8i9'
branch_labels = None
depends_on = None

STATEMENTS = (
    """ALTER TABLE app_users ADD COLUMN accepted_disclaimer_version varchar(32)""",
    """ALTER TABLE app_users ADD COLUMN accepted_disclaimer_at timestamptz""",
    """ALTER TABLE stock_master ADD COLUMN aliases jsonb""",
    """ALTER TABLE stock_master ADD COLUMN cik varchar(10)""",
    """ALTER TABLE stock_master ADD COLUMN security_type varchar(32)""",
    """ALTER TABLE stock_master ADD COLUMN verified_at timestamptz""",
    """CREATE TABLE research_reports (
    id UUID NOT NULL, 
    security_id UUID NOT NULL, 
    admission_key TEXT NOT NULL, 
    cache_key TEXT, 
    status VARCHAR(16) NOT NULL, 
    attempt INTEGER NOT NULL, 
    lease_token UUID, 
    lease_until TIMESTAMP WITH TIME ZONE, 
    deadline_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    started_at TIMESTAMP WITH TIME ZONE, 
    finished_at TIMESTAMP WITH TIME ZONE, 
    expires_at TIMESTAMP WITH TIME ZONE, 
    retain_until TIMESTAMP WITH TIME ZONE NOT NULL, 
    data_snapshot_jsonb JSONB, 
    source_status_jsonb JSONB, 
    report_jsonb JSONB, 
    token_usage_jsonb JSONB NOT NULL, 
    upstream_attempt_count INTEGER NOT NULL, 
    error_code VARCHAR(64), 
    model_version VARCHAR(128) NOT NULL, 
    prompt_version VARCHAR(32) NOT NULL, 
    schema_version VARCHAR(16) NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_us_report_status CHECK (status IN ('queued','fetching','analyzing','validating','completed','partial','failed')), 
    CONSTRAINT ck_us_report_attempt CHECK (attempt BETWEEN 0 AND 2), 
    CONSTRAINT ck_us_report_http CHECK (upstream_attempt_count BETWEEN 0 AND 12), 
    CONSTRAINT ck_us_report_lease_pair CHECK ((lease_token IS NULL) = (lease_until IS NULL)), 
    CONSTRAINT ck_us_report_terminal CHECK ((status IN ('completed','partial','failed')) = (finished_at IS NOT NULL)), 
    CONSTRAINT ck_us_report_active_lease CHECK (status NOT IN ('fetching','analyzing','validating') OR (lease_token IS NOT NULL AND deadline_at IS NOT NULL AND attempt >= 1)), 
    CONSTRAINT ck_us_report_retention CHECK (expires_at IS NULL OR expires_at <= retain_until), 
    FOREIGN KEY(security_id) REFERENCES stock_master (id)
)""",
    """CREATE INDEX ix_us_report_cache ON research_reports (cache_key, expires_at)""",
    """CREATE INDEX ix_us_report_queue ON research_reports (status, created_at)""",
    """CREATE UNIQUE INDEX uq_us_report_admission ON research_reports (admission_key) WHERE status IN ('queued','fetching','analyzing','validating')""",
    """CREATE UNIQUE INDEX uq_us_report_evidence ON research_reports (cache_key) WHERE status IN ('queued','fetching','analyzing','validating') AND cache_key IS NOT NULL""",
    """CREATE TABLE analysis_runs (
    id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    report_id UUID NOT NULL, 
    idempotency_key UUID NOT NULL, 
    request_fingerprint VARCHAR(64) NOT NULL, 
    ticker VARCHAR(32) NOT NULL, 
    company_name VARCHAR(128) NOT NULL, 
    cache_hit BOOLEAN NOT NULL, 
    quota_state VARCHAR(16) NOT NULL, 
    quota_date DATE, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    retain_until TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT uq_us_run_idempotency UNIQUE (user_id, idempotency_key), 
    CONSTRAINT ck_us_run_quota CHECK (quota_state IN ('not_charged','reserved','settled','released')), 
    CONSTRAINT ck_us_run_quota_date CHECK ((quota_state = 'not_charged') = (quota_date IS NULL)), 
    CONSTRAINT ck_us_run_cached_quota CHECK (NOT cache_hit OR quota_state IN ('not_charged','released')), 
    FOREIGN KEY(user_id) REFERENCES app_users (id) ON DELETE CASCADE, 
    FOREIGN KEY(report_id) REFERENCES research_reports (id)
)""",
    """CREATE INDEX ix_us_run_history ON analysis_runs (user_id, created_at, id)""",
    """CREATE UNIQUE INDEX uq_us_run_payer ON analysis_runs (report_id) WHERE quota_state IN ('reserved','settled')""",
)

def upgrade():
    for statement in STATEMENTS:
        op.execute(statement)

def downgrade():
    # Refuse lossy rollback when US histories or reports exist.
    op.execute("DO $$ BEGIN IF EXISTS(SELECT 1 FROM analysis_runs) OR EXISTS(SELECT 1 FROM research_reports) THEN RAISE EXCEPTION 'US_RESEARCH_DATA_PRESENT'; END IF; END $$")
    op.drop_table('analysis_runs')
    op.drop_table('research_reports')
    for column in ('aliases','cik','security_type','verified_at'):
        op.drop_column('stock_master',column)
    for column in ('accepted_disclaimer_version','accepted_disclaimer_at'):
        op.drop_column('app_users',column)
