"""CI-only delay lets the browser interrupt a genuinely executing demo task."""
import asyncio
import os
from app.core.config import settings
from app.us_research.demo import DemoTools
from app.us_research.worker import run

assert os.environ.get('CI') == 'true' and settings.app_env == 'test'
assert settings.research_mode == 'demo'
original_fetch = DemoTools.fetch


async def delayed_fetch(self, security, now):
    await asyncio.sleep(8)
    return await original_fetch(self, security, now)


DemoTools.fetch = delayed_fetch
asyncio.run(run())
