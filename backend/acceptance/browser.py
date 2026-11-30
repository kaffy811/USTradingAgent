"""Run only on the disposable CI services, after the real migration tests.

No authentication bypass: the browser requests a code and enters the test mail
captured in a local private outbox. No provider or model is contacted.
"""
import asyncio
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
import uuid

import httpx
from playwright.async_api import async_playwright, expect
from redis.asyncio import Redis
from sqlalchemy import func, select
from app.core.config import settings
from app.core.database import AsyncSessionLocal, async_engine
from app.models.research import ResearchReport
from app.models.stock_master import StockMaster

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / 'artifacts'
ARTIFACTS.mkdir(exist_ok=True)
assert os.environ.get('CI') == 'true' and settings.app_env == 'test'
assert settings.research_mode == 'demo' and not settings.research_data_license_confirmed
assert not settings.massive_api_key and not settings.research_llm_api_key
CONTAINER = os.environ['US_TEST_REDIS_CONTAINER']
assert re.fullmatch('[0-9a-f]{12,64}', CONTAINER)
BASE = 'http://127.0.0.1:4173'
processes, logs = [], []
evidence = {'mode': 'demo', 'real_provider_calls': 0, 'checks': []}


def start(name, command, cwd, env):
    log = open(ARTIFACTS / (name + '.log'), 'a')
    logs.append(log)
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=log,
                               stderr=subprocess.STDOUT, start_new_session=True)
    processes.append(process)
    return process


async def stop(process):
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        for _ in range(50):
            if process.poll() is not None: return
            await asyncio.sleep(.1)
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()


async def ready(url, timeout=20):
    async with httpx.AsyncClient() as client:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                response = await client.get(url, timeout=1)
                if response.status_code == 200: return
            except httpx.HTTPError: pass
            await asyncio.sleep(.3)
    raise AssertionError('Test service did not become ready: ' + url)


async def docker(action):
    child = await asyncio.create_subprocess_exec('docker', action, CONTAINER,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    _, err = await child.communicate()
    assert child.returncode == 0, err.decode()


async def run():
    with tempfile.TemporaryDirectory(prefix='us-acceptance-') as private:
        outbox = Path(private) / 'outbox.json'
        env = {**os.environ, 'US_ACCEPTANCE_OUTBOX': str(outbox),
               'EMAIL_LOGIN_ENABLED': 'true', 'EMAIL_LOGIN_ADMISSION_MODE': 'self_service'}
        api_command = [sys.executable, '-m', 'uvicorn', 'acceptance.web_app:app',
                       '--host', '127.0.0.1', '--port', '8000', '--no-access-log']
        worker_command = [sys.executable, '-m', 'acceptance.worker']
        api = start('api', api_command, ROOT / 'backend', env)
        worker = start('worker', worker_command, ROOT / 'backend', env)
        start('frontend', ['npm', 'run', 'preview', '--', '--host', '127.0.0.1',
                          '--port', '4173', '--strictPort'], ROOT / 'frontend', env)
        await ready(BASE + '/api/health')
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch()
            context = await browser.new_context(viewport={'width': 1280, 'height': 900})
            page = await context.new_page()
            errors, stream_urls = [], []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda req: stream_urls.append(req.url) if '/events?' in req.url else None)
            await page.goto(BASE)
            await expect(page.get_by_role('heading', name='从一只股票开始研究')).to_be_visible()
            await expect(page.get_by_text('演示数据 · 固定模拟样本，不代表当前行情或真实财务表现')).to_be_visible()
            await page.screenshot(path=str(ARTIFACTS / 'browser_home.png'), full_page=True)
            await page.get_by_role('textbox', name='美股代码', exact=True).fill('AAPL')
            await page.get_by_role('button', name='开始研究', exact=True).click()
            await expect(page.get_by_role('dialog', name='邮箱登录')).to_be_visible()
            email = 'browser_' + uuid.uuid4().hex + '@example.org'
            await page.get_by_role('textbox', name='邮箱', exact=True).fill(email)
            await page.get_by_role('button', name='获取验证码', exact=True).click()
            for _ in range(100):
                if outbox.exists(): break
                await asyncio.sleep(.1)
            captured = json.loads(outbox.read_text())
            assert captured['email'] == email
            await page.get_by_role('textbox', name='验证码', exact=True).fill(captured['code'])
            await page.get_by_role('button', name='验证并登录', exact=True).click()
            await expect(page.get_by_role('dialog', name='邮箱登录')).not_to_be_visible()
            await page.get_by_role('checkbox').check()
            await page.get_by_role('button', name='开始研究', exact=True).click()
            await page.wait_for_url('**/analysis/*')
            first_url = page.url
            await expect(page.get_by_text('进行中：获取行情、财报和新闻', exact=True)).to_be_visible(timeout=15000)
            # Interrupt both services and the browser network while a durable
            # task owns its first lease. The next worker must wait for fencing.
            await context.set_offline(True)
            await stop(worker)
            await stop(api)
            api = start('api', api_command, ROOT / 'backend', env)
            worker = start('worker', worker_command, ROOT / 'backend', env)
            await ready(BASE + '/api/health')
            await asyncio.sleep(2)
            await context.set_offline(False)
            await expect(page.get_by_role('heading', name='演示报告：固定样本用于验证研究流程', exact=True)).to_be_visible(timeout=90000)
            assert len(stream_urls) >= 2, 'SSE did not reconnect after network interruption'
            await page.reload()
            await expect(page.get_by_role('heading', name='财务表现', exact=True)).to_be_visible()
            await expect(page.locator('footer')).to_contain_text('Not Financial Advice')
            await expect(page.get_by_text('Not Financial Advice', exact=True)).to_be_visible()
            await page.screenshot(path=str(ARTIFACTS / 'browser_report.png'), full_page=True)
            evidence['checks'].append('email login, search, report, offline SSE reconnect, API and worker restart')
            # Browser reload recovers the saved result without a fresh request.
            headers = {'Authorization': 'Bearer ' + await page.evaluate("localStorage.getItem('ta_token')")}
            first = (await context.request.get(BASE + '/api/analysis/runs/' + first_url.rsplit('/', 1)[1], headers=headers))
            first_state = await first.json()
            assert first_state['status'] == 'completed' and first_state['is_demo']
            async with AsyncSessionLocal() as db:
                report = await db.get(ResearchReport, uuid.UUID(first_state['report_id']))
                assert report.attempt == 2
            await page.get_by_role('link', name='历史', exact=True).click()
            await expect(page.get_by_role('heading', name='研究历史')).to_be_visible()
            await expect(page.get_by_role('link', name='AAPL Apple Inc.', exact=True)).to_be_visible()
            await page.screenshot(path=str(ARTIFACTS / 'browser_history.png'), full_page=True)
            await page.get_by_role('link', name='AAPL Apple Inc.', exact=True).click()
            await expect(page.get_by_role('heading', name='演示报告：固定样本用于验证研究流程', exact=True)).to_be_visible()
            evidence['checks'].append('history and saved report after browser reload')

            # Redis alone goes down. New analysis fails closed, while saved
            # results/history stay readable. Both long-lived clients reconnect.
            await docker('stop')
            blocked = await context.request.post(BASE + '/api/analysis/runs', headers={**headers,
                'Idempotency-Key': str(uuid.uuid4())}, data={'ticker': 'NVDA', 'disclaimer_version': '2026_11_v1'})
            assert blocked.status == 503 and (await blocked.json())['error']['code'] == 'LIMITER_UNAVAILABLE'
            assert (await context.request.get(BASE + '/api/history', headers=headers)).status == 200
            assert (await context.request.get(BASE + '/api/analysis/runs/' + first_state['run_id'], headers=headers)).status == 200
            await docker('start')
            redis = Redis.from_url(settings.redis_url, decode_responses=True)
            for _ in range(50):
                try:
                    if await redis.ping(): break
                except Exception: pass
                await asyncio.sleep(.2)
            # Simulate lost cache and event streams in this disposable DB only.
            keys = [key async for key in redis.scan_iter('us:*')]
            if keys: await redis.delete(*keys)
            await redis.aclose()
            cached = await context.request.post(BASE + '/api/analysis/runs', headers={**headers,
                'Idempotency-Key': str(uuid.uuid4())}, data={'ticker': 'AAPL', 'disclaimer_version': '2026_11_v1'})
            cached_state = await cached.json()
            assert cached.status == 200 and cached_state['cache_hit']
            assert cached_state['report_id'] == first_state['report_id']
            await page.reload()
            await expect(page.get_by_role('heading', name='演示报告：固定样本用于验证研究流程', exact=True)).to_be_visible()
            # A new job proves the worker's existing Redis client also recovers.
            created = await context.request.post(BASE + '/api/analysis/runs', headers={**headers,
                'Idempotency-Key': str(uuid.uuid4())}, data={'ticker': 'NVDA', 'disclaimer_version': '2026_11_v1'})
            assert created.status == 202
            new_run = (await created.json())['run_id']
            await page.goto(BASE + '/analysis/' + new_run)
            await expect(page.get_by_role('heading', name='演示报告：固定样本用于验证研究流程', exact=True)).to_be_visible(timeout=20000)
            async with AsyncSessionLocal() as db:
                assert await db.scalar(select(func.count()).select_from(ResearchReport).join(StockMaster)
                    .where(StockMaster.symbol == 'NVDA')) == 1
            evidence['checks'].append('Redis stop/start, creation fails closed, reads survive, PostgreSQL cache hit after Redis loss, new job completes')
            assert not errors, errors
            await context.close()
            await browser.close()
        evidence['status'] = 'passed'


async def main():
    try:
        await run()
    except BaseException as error:
        evidence.update(status='failed', error_type=type(error).__name__)
        raise
    finally:
        async with AsyncSessionLocal() as db:
            rows=(await db.execute(select(ResearchReport.id,ResearchReport.status,ResearchReport.attempt,
                ResearchReport.error_code,ResearchReport.created_at,ResearchReport.started_at,
                ResearchReport.deadline_at,ResearchReport.lease_until))).all()
            evidence['durable_tasks']=[dict(zip(('id','status','attempt','error','created','started','deadline','lease'),
                (str(value) if value is not None else None for value in row))) for row in rows]
        for process in reversed(processes): await stop(process)
        for log in logs: log.close()
        await async_engine.dispose()
        (ARTIFACTS / 'browser_acceptance.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')


asyncio.run(main())
