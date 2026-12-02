"""Minimal integration routes for the Step 2 demo acceptance path."""
import asyncio
import hashlib
import hmac
import json
import re
import time
import uuid
from datetime import datetime,timezone
from time import monotonic
from fastapi import APIRouter,Depends,Header,Query,Request,Response,HTTPException
from fastapi.responses import JSONResponse,StreamingResponse
from pydantic import BaseModel,ConfigDict
import httpx
from app.core.config import settings
from app.dependencies import get_current_user
from app.us_research.cache import RedisCache,request_limit
from app.us_research.contracts import DISCLAIMER_VERSION,ResearchError,STAGES
from app.us_research.demo import DemoTools
from app.us_research.repository import Repository,DONE
from app.us_research.tools import HttpBudget,LiveTools,normalize_ticker
from app.services.auth_rate_limit import client_ip
from app.us_research.runtime_mode import effective_mode
from app.core.runtime_reliability import load_auth_principal

# At most 10s between fresh account checks; bound each dependency wait to 5s.
# No cached/stale principal may authorize a push after its check expires.
STREAM_AUTH_INTERVAL=10
STREAM_IO_TIMEOUT=5

class RevocableEventStream(StreamingResponse):
    async def stream_response(self,send):
        async def bounded_send(message):
            async with asyncio.timeout(STREAM_IO_TIMEOUT):
                await send(message)
        try:
            await super().stream_response(bounded_send)
        except TimeoutError:
            # A stalled receiver must not hold a revoked connection open.
            try:await bounded_send({'type':'http.response.body','body':b'','more_body':False})
            except TimeoutError:pass

router=APIRouter();repo=Repository()
class CreateRun(BaseModel):
    model_config=ConfigDict(extra='forbid')
    ticker:str
    disclaimer_version:str

@router.get('/api/config')
async def config():
    mode=effective_mode()
    return {'mode':mode,'disclaimer_version':DISCLAIMER_VERSION,'real_data_enabled':mode=='live',
            'google_client_id':(settings.google_client_id or '').strip() or None,
            'max_registered_users':settings.max_registered_users}

@router.post('/api/analysis/runs')
async def create_run(body:CreateRun,request:Request,user=Depends(get_current_user),idempotency_key:uuid.UUID=Header()):
    if body.disclaimer_version!=DISCLAIMER_VERSION: raise ResearchError('DISCLAIMER_REQUIRED','请阅读并确认最新声明。',409,False)
    ip=hmac.new(settings.secret_key.encode(),client_ip(request).encode(),hashlib.sha256).hexdigest()
    await request_limit(user.id,ip)
    ticker=normalize_ticker(body.ticker)
    fingerprint=hashlib.sha256(f'{ticker}:{body.disclaimer_version}'.encode()).hexdigest()
    run_id=await repo.replay(user.id,idempotency_key,fingerprint)
    if not run_id:
        if (settings.research_mode=='live' and settings.research_data_license_confirmed
                and settings.market_data_provider=='alpaca'
                and (not settings.massive_api_key or settings.research_massive_daily_limit is None)):
            raise ResearchError('IDENTITY_UNAVAILABLE','股票代码校验服务暂时不可用，请稍后重试。')
        mode=effective_mode()
        ticker=await repo.aliases(ticker)
        async with httpx.AsyncClient() as client:
            from app.us_research.worker import sec_limit
            http=HttpBudget(client,sec_limiter=sec_limit)
            tools=DemoTools() if mode=='demo' else LiveTools(http,RedisCache())
            security=await repo.security(await tools.resolve_security(ticker),mode=mode)
            candidate=await repo.cache_candidate(security,mode=mode)
            proof=await tools.refresh_evidence(security,datetime.now(timezone.utc)) if candidate else None
            run_id=await repo.create(user.id,idempotency_key,fingerprint,security,http.attempts,
                mode=mode,cache_proof=proof,cache_report_id=candidate)
    data=await repo.read_run(user.id,run_id)
    return JSONResponse({k:v for k,v in data.items() if k not in {'snapshot','report'}},status_code=200 if data['status'] in DONE else 202)

@router.get('/api/analysis/runs/{run_id}')
async def get_run(run_id:uuid.UUID,user=Depends(get_current_user)):
    return await repo.read_run(user.id,run_id)

@router.get('/api/reports/{report_id}')
async def get_report(report_id:uuid.UUID,user=Depends(get_current_user)):
    from sqlalchemy import select
    from app.models.research import AnalysisRun
    async with repo.sessions() as db:
        rid=await db.scalar(select(AnalysisRun.id).where(AnalysisRun.report_id==report_id,AnalysisRun.user_id==user.id,AnalysisRun.retain_until>datetime.now(timezone.utc)).limit(1))
    if not rid: raise ResearchError('NOT_FOUND','记录不存在或无权访问。',404,False)
    data=await repo.read_run(user.id,rid)
    if data['expired']: raise ResearchError('REPORT_EXPIRED','记录已过期。',410,False)
    if not data['report']: raise ResearchError('REPORT_NOT_READY','报告尚未完成。',409,True)
    return data['report']

@router.get('/api/history')
async def history(cursor:str|None=None,limit:int=Query(20,ge=1,le=50),user=Depends(get_current_user)):
    return await repo.history(user.id,cursor,limit)

@router.get('/api/analysis/runs/{run_id}/events')
async def events(run_id:uuid.UUID,request:Request,after_event_id:str='0-0',user=Depends(get_current_user)):
    if not re.fullmatch(r'\d+-\d+',after_event_id): raise ResearchError('INVALID_EVENT_ID','事件游标无效。',422,False)
    current=await repo.read_run(user.id,run_id)
    async def stream():
        from app.core.database import get_redis
        last=after_event_id;rid=current['report_id'];heartbeat=time.monotonic()
        next_check=0
        async def authorize():
            nonlocal next_check
            started=monotonic()
            if started<next_check:return
            if user.token_exp is not None and time.time()>=user.token_exp:
                raise HTTPException(401,'Invalid or expired token')
            async with asyncio.timeout(STREAM_IO_TIMEOUT):
                await load_auth_principal(str(user.id),token_exp=user.token_exp,force_db=True)
            next_check=started+STREAM_AUTH_INTERVAL
        async def frames():
            nonlocal last,rid,heartbeat
            await authorize()
            # Snapshot always permits recovery even when the Redis stream has expired.
            yield 'event: snapshot\ndata: '+json.dumps({k:v for k,v in current.items() if k not in {'snapshot','report'}},ensure_ascii=False)+'\n\n'
            while not await request.is_disconnected():
                await authorize()
                async with asyncio.timeout(STREAM_IO_TIMEOUT):
                    state=await repo.read_run(user.id,run_id)
                if state['report_id']!=rid: rid=state['report_id'];last='0-0'
                redis=get_redis()
                try:
                    async with asyncio.timeout(STREAM_IO_TIMEOUT):
                        messages=await redis.xread({f'us:events:{rid}':last},count=30,block=1000) if redis else []
                except Exception: messages=[]
                await authorize()
                for _,entries in messages:
                    for eid,entry in entries:
                        await authorize()
                        last=eid
                        yield f'id: {eid}\nevent: {entry["event"]}\ndata: {entry["data"]}\n\n'
                if state['status'] in DONE:
                    await authorize()
                    event='failed' if state['status']=='failed' else 'expired' if state['expired'] else 'report_ready'
                    yield f'event: {event}\ndata: '+json.dumps({'report_id':rid,'status':state['status']})+'\n\n';return
                if time.monotonic()-heartbeat>=15:
                    await authorize()
                    yield ': heartbeat\n\n'
                    heartbeat=time.monotonic()
                if not messages:await asyncio.sleep(.5)
        # A revoked/unverifiable connection closes without a new SSE event or
        # modifying/cancelling the shared research job. New requests get the
        # existing HTTP authentication error before headers are sent.
        try:
            async for frame in frames():
                yield frame
        except (HTTPException,TimeoutError):
            return
    return RevocableEventStream(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})
