"""Real migration acceptance. Deliberately skipped without a disposable PG URL."""
import asyncio
import os
from pathlib import Path
import pytest
from sqlalchemy import MetaData,Table,Column,String,Boolean,DateTime,UniqueConstraint,text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.engine import make_url
from alembic import command
from alembic.config import Config
from app.core.config import settings

@pytest.mark.postgres
def test_additive_migration_preserves_existing_users_stocks_and_ids(monkeypatch):
    url=os.environ.get('US_TEST_DATABASE_URL')
    if not url:pytest.skip('US_TEST_DATABASE_URL not configured; real PostgreSQL migration NOT validated')
    parsed=make_url(url)
    assert parsed.host in {'127.0.0.1','localhost','postgres'} and parsed.database.endswith('_test'), 'A dedicated local disposable *_test database is required'
    monkeypatch.setattr(settings,'database_url',url)
    metadata=MetaData()
    Table('app_users',metadata,Column('id',UUID,primary_key=True),Column('username',String(32),nullable=False,unique=True),
          Column('email',String(254),nullable=False,unique=True),Column('hashed_password',String(255),nullable=False),
          Column('is_active',Boolean,nullable=False),Column('is_admin',Boolean,nullable=False),
          Column('email_verified_at',DateTime(timezone=True)),Column('google_sub',String(255)),Column('email_login_address',String(254)),
          Column('created_at',DateTime(timezone=True)),Column('updated_at',DateTime(timezone=True)))
    Table('stock_master',metadata,Column('id',UUID,primary_key=True),Column('market',String(8),nullable=False),
          Column('symbol',String(32),nullable=False),Column('name',String(128),nullable=False),Column('exchange',String(32)),
          Column('asset_type',String(32)),Column('status',String(16)),Column('source',String(64)),
          Column('created_at',DateTime(timezone=True)),Column('updated_at',DateTime(timezone=True)),
          UniqueConstraint('market','symbol',name='uq_stock_master_market_symbol'))
    async def prepare():
        engine=create_async_engine(url)
        async with engine.begin() as conn:
            # Never drop an existing database. The Compose test service supplies an empty one.
            assert not (await conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'"))).all(), 'Test database must be empty'
            await conn.run_sync(metadata.create_all)
            await conn.execute(text("INSERT INTO app_users(id,username,email,hashed_password,is_active,is_admin) VALUES('00000000-0000-0000-0000-000000000001','existing','existing@example.org','existing-hash',true,false)"))
            await conn.execute(text("INSERT INTO stock_master(id,market,symbol,name,source) VALUES('00000000-0000-0000-0000-000000000002','CN','600519','Original stock','original')"))
        await engine.dispose()
    asyncio.run(prepare())
    cfg=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'))
    cfg.set_main_option('script_location',str(Path(__file__).resolve().parents[1]/'alembic'))
    # Fixture tables intentionally model the existing foundation; stamping happens
    # ONLY inside this fresh test DB. Never stamp a real existing environment.
    command.stamp(cfg,'j4e5f6g7h8i9');command.upgrade(cfg,'head')
    async def verify():
        engine=create_async_engine(url)
        async with engine.connect() as conn:
            assert await conn.scalar(text("SELECT username FROM app_users WHERE id='00000000-0000-0000-0000-000000000001'"))=='existing'
            assert await conn.scalar(text("SELECT symbol FROM stock_master WHERE id='00000000-0000-0000-0000-000000000002'"))=='600519'
            assert await conn.scalar(text("SELECT data_type FROM information_schema.columns WHERE table_name='stock_master' AND column_name='symbol'"))=='character varying'
            assert await conn.scalar(text("SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name IN ('analysis_runs','research_reports')"))==2
        await engine.dispose()
    asyncio.run(verify())
    async def concurrent_admission():
        import uuid
        from sqlalchemy import select,func
        from sqlalchemy.ext.asyncio import async_sessionmaker
        from app.models.user import User
        from app.models.research import AnalysisRun,ResearchReport
        from app.us_research.repository import Repository
        from app.us_research.demo import DemoTools
        from datetime import datetime,timezone
        engine=create_async_engine(url);sessions=async_sessionmaker(engine,expire_on_commit=False);repo=Repository(sessions)
        users=[uuid.uuid4() for _ in range(20)]
        async with sessions() as db,db.begin():
            for uid in users:db.add(User(id=uid,username='test_'+uid.hex[:20],email=uid.hex+'@example.org',hashed_password='unused',email_verified_at=datetime.now(timezone.utc),is_active=True,is_admin=False))
        security=await repo.security(await DemoTools().resolve_security('AAPL'))
        runs=await asyncio.gather(*(repo.create(uid,uuid.uuid4(),'fingerprint',security) for uid in users))
        async with sessions() as db:
            assert await db.scalar(select(func.count()).select_from(ResearchReport))==1
            assert await db.scalar(select(func.count()).select_from(AnalysisRun))==20
            assert await db.scalar(select(func.count()).select_from(AnalysisRun).where(AnalysisRun.quota_state=='reserved'))==1
        from tests.lifecycle_cases import exercise_lifecycle,exercise_unknown_outcome
        await exercise_lifecycle(repo,users[0],security,monkeypatch)
        await exercise_unknown_outcome(repo,users[0],security)
        await engine.dispose()
    monkeypatch.setattr(settings,'research_mode','demo')
    asyncio.run(concurrent_admission())
