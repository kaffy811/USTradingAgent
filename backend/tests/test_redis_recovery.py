import pytest
from app.core import database
from app.us_research.cache import require_redis
from app.us_research.contracts import ResearchError


@pytest.mark.asyncio
async def test_startup_outage_can_recover_without_restarting_api(monkeypatch):
    class Client:
        available = False
        async def ping(self):
            if not self.available: raise ConnectionError('isolated outage')
            return True
    client = Client()
    monkeypatch.setattr(database, '_redis_client', None)
    monkeypatch.setattr(database, 'from_url', lambda *a, **kw: client)
    await database.connect_redis()
    with pytest.raises(ResearchError) as unavailable:
        await require_redis()
    assert unavailable.value.code == 'LIMITER_UNAVAILABLE'
    client.available = True
    assert await require_redis() is client
