import asyncio
import json
import time
import uuid
from contextlib import suppress
from datetime import datetime,timezone
import httpx
from sqlalchemy import text
from app.core.config import settings
from app.core.database import async_engine,connect_redis,close_redis
from app.us_research.agent import NativeModel,analyze
from app.us_research.cache import RedisCache,require_redis
from app.us_research.contracts import STAGES,ResearchError
from app.us_research.demo import DemoModel,DemoTools
from app.us_research.repository import Repository
from app.us_research.tools import HttpBudget,LiveTools
from app.us_research.runtime_mode import effective_mode

async def publish(rid,event,data):
    # A lost event never invalidates a durable successful result.
    try:
        redis=await require_redis(); sequence=await redis.incr(f'us:seq:{rid}')
        payload={'sequence':sequence,'stage':event,'message':STAGES.get(event,''),
                 'module_status':data if event in STAGES else None,'report_id':str(rid)}
        if event not in STAGES: payload.update(data or {})
        await redis.xadd(f'us:events:{rid}',{'event':event,'data':json.dumps(payload,ensure_ascii=False)},maxlen=200)
        await redis.expire(f'us:events:{rid}',3600);await redis.expire(f'us:seq:{rid}',3600)
    except Exception:
        pass

SEC_WINDOW_SCRIPT="""
local clock=redis.call('TIME')
local now=tonumber(clock[1])*1000000+tonumber(clock[2])
redis.call('ZREMRANGEBYSCORE',KEYS[1],'-inf',now-1000000)
if redis.call('ZCARD',KEYS[1])<5 then
  redis.call('ZADD',KEYS[1],now,ARGV[1])
  redis.call('PEXPIRE',KEYS[1],2000)
  return 0
end
local oldest=redis.call('ZRANGE',KEYS[1],0,0,'WITHSCORES')
return math.max(1,tonumber(oldest[2])+1000000-now)
"""

async def sec_limit(redis=None, *, sleep=asyncio.sleep):
    redis=redis if redis is not None else await require_redis()
    # Atomic rolling window using Redis server time, shared by all workers/retries.
    while True:
        try:
            wait_us=int(await redis.eval(SEC_WINDOW_SCRIPT,1,'us:sec:window:v2',str(uuid.uuid4())))
        except Exception:
            raise ResearchError('SEC_LIMITER_UNAVAILABLE','财报限速服务暂不可用。') from None
        if wait_us==0:return
        await sleep(wait_us/1000000)

async def run_job(job,repo):
    rid,token=job['id'],job['token']; stop=asyncio.Event()
    async def emit(stage,data):
        if stage in STAGES: await repo.stage(rid,token,stage)
        await publish(rid,stage,data)
    async def heartbeat():
        while not stop.is_set():
            try: await asyncio.wait_for(stop.wait(),timeout=10)
            except TimeoutError: await repo.renew(rid,token)
    async def process():
        try:
            async with asyncio.timeout(max(0,(job['deadline']-datetime.now(timezone.utc)).total_seconds())):
                async with httpx.AsyncClient(follow_redirects=False) as client:
                    demo=job['mode']=='demo'
                    if not demo and effective_mode()!='live':
                        raise ResearchError('LIVE_MODE_UNAVAILABLE','真实模式配置已不可用，请重新创建分析。',503,False)
                    if not demo and job.get('model_version') != settings.research_llm_model:
                        raise ResearchError('LIVE_MODEL_CHANGED','模型配置已变更，请重新创建分析。',503,False)
                    if not demo and job['security'].get('market_data_provider','massive') != settings.market_data_provider:
                        raise ResearchError('LIVE_DATA_PROVIDER_CHANGED','行情数据源已变更，请重新创建分析。',503,False)
                    if (not demo and job['security'].get('market_data_provider')=='alpaca'
                            and job['security'].get('security_type_source')!='massive'):
                        raise ResearchError('IDENTITY_UNAVAILABLE','股票代码校验服务暂时不可用，请稍后重试。')
                    http=HttpBudget(client,sec_limiter=sec_limit,charge=lambda:repo.charge_http(rid,token))
                    http.attempts=job['attempts']
                    tools=DemoTools() if demo else LiveTools(http,RedisCache())
                    if not demo:tools.probe_failures=job.get('probe_failures',{})
                    model=DemoModel() if demo else NativeModel(repo,rid,token)
                    await analyze(job['security'],tools,model,emit,
                        lambda report:repo.finish(rid,token,report=report),
                        lambda snapshot,key:repo.snapshot(rid,token,snapshot,key),rid,is_demo=demo,
                        analysis_as_of=job['analysis_as_of'],deadline=job['deadline'])
        finally: stop.set()
    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(heartbeat());group.create_task(process())
    except ExceptionGroup as group:
        def code(exc):
            if isinstance(exc,BaseExceptionGroup): return code(exc.exceptions[0])
            return exc.code if isinstance(exc,ResearchError) else 'TASK_TIMEOUT' if isinstance(exc,TimeoutError) else 'ANALYSIS_FAILED'
        try: await repo.finish(rid,token,error=code(group))
        except ResearchError: return # an old lease must not emit a false terminal event
        await publish(rid,'failed',{'error_code':code(group)})

async def run():
    if settings.database_connection_mode!='direct':
        raise RuntimeError('The single-worker session lock requires direct PostgreSQL connections')
    await connect_redis();repo=Repository()
    # One worker service, exactly two slots. Session lock prevents duplicate services.
    async with async_engine.connect() as owner:
        if not await owner.scalar(text('SELECT pg_try_advisory_lock(813017002)')):
            raise RuntimeError('Another US worker already owns the two execution slots')
        await owner.commit()
        active=set();last_recovery=0;last_cleanup=0
        try:
            while True:
                # Detect loss of the connection that owns the singleton lock.
                # Exit and cancel this process's slots instead of silently running
                # after another worker has acquired that lock.
                await owner.execute(text('SELECT 1'))
                await owner.commit()
                active={t for t in active if not t.done()}
                if time.monotonic()-last_recovery>10:
                    await repo.recover();last_recovery=time.monotonic()
                if time.monotonic()-last_cleanup>60:
                    expired=await repo.cleanup();last_cleanup=time.monotonic()
                    # Streams contain only progress/reference metadata. Remove
                    # them with expired content as well; their TTL is a fallback.
                    if expired:
                        with suppress(Exception):
                            redis=await require_redis()
                            await redis.delete(*(key for rid in expired for key in (f'us:events:{rid}',f'us:seq:{rid}')))
                if len(active)<2:
                    job=await repo.claim()
                    if job: active.add(asyncio.create_task(run_job(job,repo)));continue
                await asyncio.sleep(.5)
        finally:
            for task in active: task.cancel()
            await asyncio.gather(*active,return_exceptions=True)
            await owner.execute(text('SELECT pg_advisory_unlock(813017002)'))
            await close_redis()

if __name__=='__main__': asyncio.run(run())
