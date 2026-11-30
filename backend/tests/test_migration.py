import io
from pathlib import Path
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

def configuration():
    cfg=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'))
    cfg.set_main_option('script_location',str(Path(__file__).resolve().parents[1]/'alembic'))
    return cfg

def test_migration_preserves_original_lineage_and_only_adds_us_schema():
    cfg=configuration();scripts=ScriptDirectory.from_config(cfg)
    assert scripts.get_heads()==['us20261130_01']
    assert scripts.get_revision('us20261130_01').down_revision=='j4e5f6g7h8i9'
    cfg.output_buffer=io.StringIO()
    command.upgrade(cfg,'j4e5f6g7h8i9:us20261130_01',sql=True)
    sql=cfg.output_buffer.getvalue()
    assert 'REFERENCES app_users (id)' in sql and 'REFERENCES stock_master (id)' in sql
    assert 'CREATE TABLE stock_master' not in sql and 'CREATE TABLE app_users' not in sql
    assert 'DROP TABLE' not in sql and 'ALTER COLUMN' not in sql
    assert 'ALTER TABLE stock_master ADD COLUMN aliases jsonb' in sql
