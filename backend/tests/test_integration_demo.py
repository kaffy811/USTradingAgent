import hashlib
import hmac
import time
import uuid
from datetime import datetime,timedelta,timezone
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event,select
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.core.config import settings
from app.core.database import Base,get_db
from app.core import database,runtime_reliability
from app.models.user import User
from app.models.research import ResearchReport
from app.services import email_login
from app.services.email_sender import FakeEmailSender
from app.us_research.repository import Repository,now
from app.us_research.worker import run_job
from app.us_research.contracts import ResearchError

class IsolatedRedis:
    """Test-only deterministic Redis substitute; never a production fallback."""
    def __init__(self):self.values={};self.deadlines={}
    async def ping(self):return True
    async def get(self,key):
        if self.deadlines.get(key,float('inf'))<=time.monotonic():self.values.pop(key,None)
        return self.values.get(key)
    async def set(self,key,value,nx=False,ex=None,**kw):
        if nx and await self.get(key) is not None:return None
        self.values[key]=str(value)
        if ex:self.deadlines[key]=time.monotonic()+ex
        return True
    async def ttl(self,key):return max(1,int(self.deadlines.get(key,time.monotonic()+60)-time.monotonic()))
    async def eval(self,script,n,*args):
        keys,args=args[:n],args[n:]
        if 'mismatch' in script:
            value=await self.get(keys[0])
            if not value:return 0
            challenge,digest,attempts=value.split(':')
            if challenge!=args[0]:return 0
            if hmac.compare_digest(digest,args[1]):self.values.pop(keys[0]);return 1
            if int(attempts)>=4:self.values.pop(keys[0],None)
            else:self.values[keys[0]]=f'{challenge}:{digest}:{int(attempts)+1}'
            return 0
        counts=[]
        for key in keys:
            count=int(await self.get(key) or 0)+1;await self.set(key,count,ex=int(args[0]) if len(keys)==1 and args else 120);counts.append(count)
        return [counts[0],60] if n==1 else counts
    async def incr(self,key):
        value=int(await self.get(key) or 0)+1;await self.set(key,value);return value
    async def xadd(self,*a,**kw):return '1-0'
    async def expire(self,*a):return True
    async def xread(self,*a,**kw):return []

@pytest_asyncio.fixture
async def integrated(monkeypatch,tmp_path):
    engine=create_async_engine('sqlite+aiosqlite:///'+str(tmp_path/'isolated.db'))
    @event.listens_for(engine.sync_engine,'connect')
    def functions(connection,record):
        connection.create_function('pg_advisory_xact_lock',1,lambda n:0)
        cursor=connection.cursor();cursor.execute('PRAGMA foreign_keys=ON');cursor.close()
    sessions=async_sessionmaker(engine,expire_on_commit=False)
    async with engine.begin() as conn:await conn.run_sync(Base.metadata.create_all)
    redis=IsolatedRedis();sender=FakeEmailSender();repo=Repository(sessions)
    monkeypatch.setattr(database,'_redis_client',redis)
    monkeypatch.setattr(runtime_reliability,'AsyncSessionLocal',sessions)
    runtime_reliability.auth_principal_cache._items.clear()
    monkeypatch.setattr(email_login,'get_email_sender',lambda:sender)
    monkeypatch.setattr(settings,'email_login_enabled',True)
    monkeypatch.setattr(settings,'email_login_admission_mode','self_service')
    monkeypatch.setattr(settings,'email_verification_hmac_secret','isolated-email-hmac-secret-only-123456789')
    monkeypatch.setattr(settings,'research_mode','demo')
    from app.main import app
    from app.us_research import routes
    monkeypatch.setattr(routes,'repo',repo)
    async def test_db():
        async with sessions() as db:yield db
    app.dependency_overrides[get_db]=test_db
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        yield client,repo,sender,sessions
    app.dependency_overrides.clear();await engine.dispose()

async def sign_in(client,sender,email='learner@example.org'):
    r=await client.post('/api/v1/auth/email/challenge',json={'email':email});assert r.status_code==202,r.text
    code=sender.last_code(email);assert code
    r=await client.post('/api/v1/auth/email/verify',json={'email':email,'challenge_id':r.json()['challenge_id'],'code':code})
    assert r.status_code==200,r.text
    return {'Authorization':'Bearer '+r.json()['access_token']}

@pytest.mark.asyncio
async def test_real_email_bearer_contract_search_report_history(integrated):
    client,repo,sender,sessions=integrated
    assert (await client.get('/api/history')).status_code==401
    headers=await sign_in(client,sender)
    me=await client.get('/api/v1/auth/me',headers=headers)
    assert me.status_code==200 and me.json()['email_verified'] is True
    headers['Idempotency-Key']=str(uuid.uuid4())
    body={'ticker':' aapl ','disclaimer_version':'2026_11_v1'}
    r=await client.post('/api/analysis/runs',headers=headers,json=body);assert r.status_code==202,r.text
    run=r.json()
    replay=await client.post('/api/analysis/runs',headers=headers,json=body);assert replay.json()['run_id']==run['run_id']
    job=await repo.claim();await run_job(job,repo)
    r=await client.get('/api/analysis/runs/'+run['run_id'],headers=headers);assert r.json()['status']=='completed',r.text
    report=r.json()['report'];assert r.json()['is_demo'] and report['quote']['price']==100
    history=(await client.get('/api/history',headers=headers)).json();assert history['items'][0]['run_id']==run['run_id']
    event=(await client.get('/api/analysis/runs/'+run['run_id']+'/events',headers=headers)).text
    assert 'event: report_ready' in event
    headers['Idempotency-Key']=str(uuid.uuid4())
    cached=await client.post('/api/analysis/runs',headers=headers,json=body)
    assert cached.status_code==200 and cached.json()['cache_hit']
    assert cached.json()['report_id']==run['report_id']
    assert cached.json()['quota_remaining']==2

@pytest.mark.asyncio
async def test_private_reports_and_old_disclaimer(integrated):
    client,repo,sender,sessions=integrated;headers=await sign_in(client,sender)
    headers['Idempotency-Key']=str(uuid.uuid4())
    r=await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'old'})
    assert r.status_code==409
    r=await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'});run=r.json()
    stranger=await sign_in(client,sender,'other@example.org')
    assert (await client.get('/api/analysis/runs/'+run['run_id'],headers=stranger)).status_code==404
    assert (await client.get('/api/reports/'+run['report_id'],headers=stranger)).status_code==404
    assert (await client.get('/api/analysis/runs/'+run['run_id']+'/events',headers=stranger)).status_code==404

@pytest.mark.asyncio
async def test_stale_lease_cannot_overwrite(integrated):
    client,repo,sender,sessions=integrated;headers=await sign_in(client,sender);headers['Idempotency-Key']=str(uuid.uuid4())
    await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'})
    job=await repo.claim()
    async with sessions() as db,db.begin():
        report=await db.get(ResearchReport,job['id']);report.lease_token=uuid.uuid4()
    with pytest.raises(ResearchError) as err:await repo.finish(job['id'],job['token'],error='OLD_WORKER')
    assert err.value.code=='LEASE_LOST'

@pytest.mark.asyncio
async def test_limiter_unavailable_blocks_new_analysis(integrated,monkeypatch):
    client,repo,sender,sessions=integrated;headers=await sign_in(client,sender);headers['Idempotency-Key']=str(uuid.uuid4())
    monkeypatch.setattr(database,'_redis_client',None)
    r=await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'})
    assert r.status_code==503 and r.json()['error']['code']=='LIMITER_UNAVAILABLE'
    assert (await client.get('/api/history',headers=headers)).status_code==200

@pytest.mark.asyncio
async def test_persistent_budget_counts_unknown_outcomes(integrated,monkeypatch):
    client,repo,sender,sessions=integrated;headers=await sign_in(client,sender);headers['Idempotency-Key']=str(uuid.uuid4())
    await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'})
    job=await repo.claim()
    monkeypatch.setattr(settings,'research_input_usd_per_million',100)
    monkeypatch.setattr(settings,'research_output_usd_per_million',0)
    await repo.reserve_model(job['id'],job['token']) # reserve $1; simulate missing provider outcome
    await repo.reserve_model(job['id'],job['token']) # reserve $1 again
    with pytest.raises(ResearchError) as err:await repo.reserve_model(job['id'],job['token'])
    assert err.value.code=='MODEL_ATTEMPTS_EXHAUSTED'
    async with sessions() as db,db.begin():
        row=await db.get(ResearchReport,job['id']);row.lease_until=now()-timedelta(seconds=1)
    await repo.recover()
    async with sessions() as db:
        row=await db.get(ResearchReport,job['id'])
        assert row.status=='failed' and row.error_code=='CALL_OUTCOME_UNKNOWN'
        assert len(row.token_usage_jsonb['calls'])==2

@pytest.mark.asyncio
async def test_failure_releases_original_day_quota(integrated):
    client,repo,sender,sessions=integrated;headers=await sign_in(client,sender);headers['Idempotency-Key']=str(uuid.uuid4())
    r=await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'})
    assert r.json()['quota_remaining']==2
    job=await repo.claim();await repo.finish(job['id'],job['token'],error='UPSTREAM_TIMEOUT')
    state=(await client.get('/api/analysis/runs/'+r.json()['run_id'],headers=headers)).json()
    assert state['status']=='failed' and state['quota_remaining']==3

@pytest.mark.asyncio
async def test_cleanup_and_recovered_task_lifecycle(integrated,monkeypatch):
    from tests.lifecycle_cases import exercise_lifecycle,exercise_unknown_outcome
    from app.us_research.demo import DemoTools
    client,repo,sender,sessions=integrated
    headers=await sign_in(client,sender)
    headers['Idempotency-Key']=str(uuid.uuid4())
    r=await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'})
    async with sessions() as db:
        from app.models.research import AnalysisRun
        user_id=(await db.get(AnalysisRun,uuid.UUID(r.json()['run_id']))).user_id
    security=await repo.security(await DemoTools().resolve_security('AAPL'))
    await exercise_lifecycle(repo,user_id,security,monkeypatch)
    await exercise_unknown_outcome(repo,user_id,security)
