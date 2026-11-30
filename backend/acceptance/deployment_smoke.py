"""Disposable Compose smoke test, including built images and Caddy routing."""
import asyncio
import json
import os
from pathlib import Path
import re
import httpx

assert os.environ.get('CI') == 'true'
ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / 'artifacts'
COMMAND = ['docker', 'compose', '-f', 'compose.acceptance.yaml']
evidence = {'mode': 'demo', 'checks': []}


async def compose(*args):
    process = await asyncio.create_subprocess_exec(*COMMAND, *args, cwd=ROOT,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    output, _ = await process.communicate()
    with open(ARTIFACTS / 'deployment.log', 'ab') as log: log.write(output)
    assert process.returncode == 0, 'Compose acceptance command failed: ' + ' '.join(args)
    return output.decode()


async def probe():
    async with httpx.AsyncClient(base_url='http://127.0.0.1:4180') as client:
        for _ in range(100):
            try:
                response = await client.get('/api/health', timeout=1)
                if response.status_code == 200: break
            except httpx.HTTPError: pass
            await asyncio.sleep(.3)
        else: raise AssertionError('Caddy to API health probe failed')
        config = (await client.get('/api/config')).json()
        assert config['mode'] == 'demo' and config['real_data_enabled'] is False
        page = await client.get('/analysis/00000000-0000-0000-0000-000000000000')
        assert page.status_code == 200
        script = re.search(r'<script[^>]+src="([^"]+)"', page.text)
        assert script and (await client.get(script[1])).status_code == 200
        assert (await client.get('/api/history')).status_code == 401


async def main():
    try:
        await compose('up', '--build', '-d', '--wait', '--wait-timeout', '120')
        await probe()
        evidence['checks'].append('image builds, fixture migration, Caddy API proxy, SPA deep link, JS asset, Bearer protection')
        await compose('restart', 'api', 'worker', 'redis', 'frontend')
        await probe()
        preserved = await compose('exec', '-T', 'postgres', 'psql', '-U', 'us_test', '-d', 'deployment_test', '-Atc',
            "SELECT (SELECT username FROM app_users WHERE id='00000000-0000-0000-0000-000000000001') || '|' || (SELECT symbol FROM stock_master WHERE id='00000000-0000-0000-0000-000000000002')")
        assert 'existing|600519' in preserved
        services = await compose('ps')
        for name in ('api', 'worker', 'frontend', 'postgres', 'redis'): assert name in services
        evidence['checks'].append('container restarts and preserved original user/stock rows')
        evidence['status'] = 'passed'
    except BaseException as error:
        evidence.update(status='failed', error_type=type(error).__name__)
        raise
    finally:
        try: await compose('logs', '--no-color')
        finally:
            await compose('down', '--volumes')
            (ARTIFACTS / 'deployment_acceptance.json').write_text(json.dumps(evidence, indent=2))


asyncio.run(main())
