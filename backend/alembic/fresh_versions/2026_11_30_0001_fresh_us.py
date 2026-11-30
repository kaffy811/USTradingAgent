"""Initialize a genuinely empty, independent US database.

This lineage does not impersonate the legacy revision. Existing A-share
databases continue using alembic.ini; this config refuses unversioned tables.
Only frozen migration SQL is reused, never evolving ORM create_all metadata.
"""
from pathlib import Path
import runpy
import sqlalchemy as sa
from alembic import context, op

revision = 'us_fresh_20261130_01'
down_revision = None
branch_labels = None
depends_on = None

FOUNDATION = (
    """CREATE TABLE app_users (
        id uuid PRIMARY KEY, username varchar(32) NOT NULL UNIQUE,
        email varchar(254) NOT NULL UNIQUE, hashed_password varchar(255) NOT NULL,
        is_active boolean NOT NULL, is_admin boolean NOT NULL DEFAULT false,
        google_sub varchar(255) UNIQUE, email_login_address varchar(254) UNIQUE,
        email_verified_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    'CREATE INDEX ix_app_users_username ON app_users (username)',
    'CREATE INDEX ix_app_users_email ON app_users (email)',
    """CREATE TABLE stock_master (
        id uuid PRIMARY KEY, market varchar(8) NOT NULL, symbol varchar(32) NOT NULL,
        name varchar(128) NOT NULL, exchange varchar(32) NOT NULL,
        asset_type varchar(32) NOT NULL, status varchar(16) NOT NULL,
        source varchar(64) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT uq_stock_master_market_symbol UNIQUE (market, symbol)
    )""",
    'CREATE INDEX idx_stock_master_market_symbol ON stock_master (market, symbol)',
    'CREATE INDEX idx_stock_master_market_name ON stock_master (market, name)',
    'CREATE INDEX idx_stock_master_market_exchange ON stock_master (market, exchange)',
)


def upgrade():
    if not context.is_offline_mode():
        tables = set(sa.inspect(op.get_bind()).get_table_names(schema='public'))
        if tables - {'alembic_version'}:
            raise RuntimeError('FRESH_DATABASE_REQUIRED: use an empty independent database')
    for statement in FOUNDATION:
        op.execute(statement)
    # The Step 2 SQL is a frozen migration artifact, not application metadata.
    # Keep this referenced file immutable, just like every applied migration.
    path = Path(__file__).resolve().parents[1] / 'versions/2026_11_30_0001_us_research.py'
    for statement in runpy.run_path(str(path))['STATEMENTS']:
        op.execute(statement)


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT 1 FROM app_users) OR EXISTS(SELECT 1 FROM stock_master)
        OR EXISTS(SELECT 1 FROM research_reports) OR EXISTS(SELECT 1 FROM analysis_runs)
        THEN RAISE EXCEPTION 'US_DATA_PRESENT'; END IF; END $$""")
    for table in ('analysis_runs', 'research_reports', 'stock_master', 'app_users'):
        op.drop_table(table)
