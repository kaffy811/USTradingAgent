"""Redis caches are optional for reads; creation limits are always fail closed."""
import json
import uuid
from datetime import datetime, timezone
from app.core.database import get_redis
from app.us_research.contracts import ResearchError

class RedisCache:
    async def get(self, key):
        redis = get_redis()
        if redis is None: return None
        try:
            value = await redis.get('us:' + key)
            return json.loads(value) if value else None
        except Exception:
            return None

    async def set(self, key, value, ttl):
        redis = get_redis()
        if redis is None: return
        try:
            await redis.set('us:' + key, json.dumps(value, default=str), ex=max(1,int(ttl)))
        except Exception:
            pass

async def require_redis():
    redis = get_redis()
    try:
        if redis is None: raise RuntimeError()
        await redis.ping()
    except Exception:
        raise ResearchError('LIMITER_UNAVAILABLE','服务暂不可用，请稍后重试。') from None
    return redis

async def request_limit(user_id, ip_hash):
    redis = await require_redis()
    bucket=int(datetime.now(timezone.utc).timestamp())//60
    script="""local a=redis.call('INCR',KEYS[1]); if a==1 then redis.call('EXPIRE',KEYS[1],120) end
local b=redis.call('INCR',KEYS[2]); if b==1 then redis.call('EXPIRE',KEYS[2],120) end
return {a,b}"""
    try:
        a,b=await redis.eval(script,2,f'us:rl:u:{user_id}:{bucket}',f'us:rl:ip:{ip_hash}:{bucket}')
    except Exception:
        raise ResearchError('LIMITER_UNAVAILABLE','服务暂不可用，请稍后重试。') from None
    if int(a)>5 or int(b)>20:
        raise ResearchError('RATE_LIMITED','请求过于频繁，请稍后重试。',429,True,60-int(datetime.now(timezone.utc).timestamp())%60)

async def massive_limit():
    from app.core.config import settings
    if settings.research_massive_daily_limit is None:
        raise ResearchError('PROVIDER_BUDGET_REQUIRED','请先配置数据套餐的实际请求上限。',503,False)
    redis=await require_redis()
    script="""local n=redis.call('INCR',KEYS[1]);if n==1 then redis.call('EXPIRE',KEYS[1],172800) end;return n"""
    try:count=int(await redis.eval(script,1,'us:massive:daily:'+datetime.now(timezone.utc).date().isoformat()))
    except Exception:raise ResearchError('LIMITER_UNAVAILABLE','数据调用限流服务暂不可用。') from None
    if count>settings.research_massive_daily_limit:raise ResearchError('PROVIDER_BUDGET_EXHAUSTED','数据接口今日额度已用完。')


async def alpaca_limit():
    """Basic plan: at most 200 admitted HTTP attempts in a rolling 60 seconds.

    Uses Redis server time and one atomic script across workers and retries.
    SEC calls use their independent existing limiter.
    """
    redis = await require_redis()
    script = """
local t=redis.call('TIME');local now=t[1]*1000000+t[2]
redis.call('ZREMRANGEBYSCORE',KEYS[1],'-inf',now-60000000)
if redis.call('ZCARD',KEYS[1])>=200 then return 0 end
redis.call('ZADD',KEYS[1],now,ARGV[1]);redis.call('EXPIRE',KEYS[1],120)
return 1
"""
    try:
        admitted = int(await redis.eval(script, 1, 'us:alpaca:window:v1', str(uuid.uuid4())))
    except Exception:
        raise ResearchError('LIMITER_UNAVAILABLE', '数据调用限流服务暂不可用。') from None
    if not admitted:
        raise ResearchError('PROVIDER_RATE_LIMITED', '数据源请求过于频繁，请稍后重试。', 429, True, 60)
