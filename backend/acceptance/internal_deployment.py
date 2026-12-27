"""CI-only internal sandbox: actual migrations/restarts, no live calls or mail."""
import asyncio
import json
import os
from pathlib import Path
import secrets
import httpx

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / 'artifacts'
ENV = ROOT / 'deploy/internal.env'
PROJECT = 'us-internal-ci-' + secrets.token_hex(6)
COMMAND = ['docker', 'compose', '--env-file', str(ENV), '-p', PROJECT, '-f', 'compose.internal.yaml']
RESULT = {'project': PROJECT, 'status': 'running', 'live_collection_verified': False,
          'real_email_verified': False, 'recovery_browser_verified': False}


async def compose(*args):
    p = await asyncio.create_subprocess_exec(*COMMAND, *args, cwd=ROOT,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    out, err = await p.communicate()
    # Keep raw output private: resolved Compose/config/database errors can contain secrets.
    assert p.returncode == 0, 'INTERNAL_COMPOSE_FAILED:' + args[0]
    return out


async def probe():
    async with httpx.AsyncClient(base_url='http://127.0.0.1:4182', trust_env=False) as c:
        response = await c.get('/api/config')
        assert response.status_code == 200
        value = response.json()
        assert value['mode'] == 'demo' and not value['real_data_enabled']
        assert value['max_registered_users'] == 100 and value['google_client_id'] is None
        assert (await c.get('/api/history')).status_code == 401
        login = await c.post('/api/v1/auth/email/challenge', json={'email':'no-send@example.org'})
        assert login.status_code == 404
        assert (await c.get('/history')).status_code == 200


async def main():
    assert os.environ.get('CI') == 'true', 'CI_ONLY_DISPOSABLE_SANDBOX'
    assert not ENV.exists(), 'REFUSE_EXISTING_PRIVATE_CONFIG'
    ARTIFACTS.mkdir(exist_ok=True)
    # Exclusive mode + 0600 from creation, never briefly world-readable.
    with open(ENV, 'x', opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        for name in ['INTERNAL_POSTGRES_PASSWORD', 'INTERNAL_SECRET_KEY', 'INTERNAL_EMAIL_HMAC_SECRET']:
            f.write(name+'='+secrets.token_hex(32)+'\n')
        f.write('INTERNAL_IMAGE_TAG=isolated-ci\n')
    try:
        resolved = json.loads(await compose('config', '--format', 'json'))
        services = resolved['services']
        for service in services.values():
            for volume in service.get('volumes', []):
                if volume.get('type') == 'volume':
                    assert resolved['volumes'][volume['source']]['name'].startswith(PROJECT+'_')
            assert not service.get('env_file')
        assert set(services).isdisjoint({'mailer', 'scheduler'})
        assert services['frontend']['ports'][0]['host_ip'] == '127.0.0.1'
        for name in ['api', 'migrate', 'worker']:
            if name not in services: continue  # profiles may be omitted from config.
            env = services[name]['environment']
            assert env['RESEARCH_MODE'] == 'demo' and env['EMAIL_LOGIN_ENABLED'] == 'false'
            assert all(not env[k] for k in ['MASSIVE_API_KEY','ALPACA_API_KEY','ALPACA_API_SECRET','RESEARCH_LLM_API_KEY','EMAIL_API_KEY'])
        await compose('up', '--build', '-d', '--wait', '--wait-timeout', '120')
        await probe()
        before = await compose('exec', '-T', 'postgres', 'psql', '-U', 'us_internal', '-d', 'us_internal', '-Atc', 'SELECT version_num FROM alembic_version')
        await compose('run', '--rm', 'migrate')  # repeat real upgrade, no stamp or fixture.
        after = await compose('exec', '-T', 'postgres', 'psql', '-U', 'us_internal', '-d', 'us_internal', '-Atc', 'SELECT version_num FROM alembic_version')
        assert before == after and before.strip()
        await compose('exec', '-T', 'redis', 'redis-cli', 'SET', 'internal:persistence-probe', 'preserved')
        await compose('exec', '-T', 'redis', 'redis-cli', 'SAVE')
        await compose('restart', 'api', 'redis', 'frontend')
        await compose('up', '-d', '--wait', '--wait-timeout', '120')
        await probe()
        assert b'preserved' in await compose('exec', '-T', 'redis', 'redis-cli', 'GET', 'internal:persistence-probe')
        RESULT.update(status='passed', fresh_migration=True, repeat_start_idempotent=True,
                      independent_persistent_volumes=True, redis_restart_persists=True,
                      loopback_only=True, public_mode_demo=True, mail_disabled=True)
    except BaseException as e:
        RESULT.update(status='failed', error_type=type(e).__name__)
        raise
    finally:
        try:
            # Only this randomly named CI project is disposable; never production.
            await compose('down', '--volumes')
        finally:
            ENV.unlink()
            (ARTIFACTS / 'internal_deployment.json').write_text(json.dumps(RESULT, indent=2)+'\n')


if __name__ == '__main__':
    asyncio.run(main())
