"""Build the actual demo stack on an empty volume and drill encrypted recovery.

CI uses local HTTP instead of requesting a real certificate, and an isolated
local restic repository instead of claiming an off-host cloud restore happened.
"""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time
import httpx

assert os.environ.get('CI') == 'true'
ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT/'artifacts'
ENV_FILE = ROOT/'deploy/demo.env'
assert not ENV_FILE.exists(), 'Refuse to replace an existing deployment configuration'
COMMAND = ['docker','compose','--env-file',str(ENV_FILE),'-f','compose.demo.yaml']
evidence = {'mode':'demo','off_host_restore_verified':False,'public_https_verified':False,'checks':[]}
config = dict(os.environ)
config.update(DEMO_CADDYFILE=str(ROOT/'frontend/Caddyfile'),
    DEMO_HTTP_BIND='127.0.0.1:4181:80', DEMO_HTTPS_BIND='127.0.0.1:4443:443',
    DEMO_HTTPS_UDP_BIND='127.0.0.1:4443:443/udp')


async def command(*args, data=None, env=None):
    child = await asyncio.create_subprocess_exec(*args, cwd=ROOT, env=env or config,
        stdin=asyncio.subprocess.PIPE if data is not None else None,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    output, error = await child.communicate(data)
    with open(ARTIFACTS/'demo_deployment.log','ab') as log: log.write(error)
    assert child.returncode == 0, 'Isolated deployment command failed: ' + args[0]
    return output


async def compose(*args, data=None):
    return await command(*COMMAND,*args,data=data)


async def probe():
    async with httpx.AsyncClient(base_url='http://127.0.0.1:4181') as client:
        for _ in range(100):
            try:
                response=await client.get('/api/health',timeout=1)
                if response.status_code==200: break
            except httpx.HTTPError: pass
            await asyncio.sleep(.3)
        else: raise AssertionError('Actual demo image did not become ready')
        config_response=await client.get('/api/config')
        mode=config_response.json()
        assert mode['mode']=='demo' and mode['real_data_enabled'] is False
        assert config_response.headers.get('cache-control')=='no-store'
        documents={}
        for path in ['/', '/history', '/analysis/00000000-0000-4000-8000-000000000000']:
            response=await client.get(path)
            assert response.status_code==200
            policy=response.headers.get('cache-control','')
            assert 'no-cache' in policy and 'must-revalidate' in policy
            documents[path]=policy
            if path=='/': home=response.text
        assets=sorted(set(re.findall(r'(?:src|href)=["\'](/assets/[^"\']+\.(?:js|css))["\']',home)))
        assert any(path.endswith('.js') for path in assets) and any(path.endswith('.css') for path in assets)
        policies={}
        for path in assets:
            response=await client.get(path)
            assert response.status_code==200
            policy=response.headers.get('cache-control','')
            assert 'immutable' in policy and 'max-age=31536000' in policy
            policies[path]=policy
        evidence['cache_control']={'documents':documents,'fingerprinted_assets':policies,'api':'no-store'}
        assert (await client.get('/api/history')).status_code==401


async def main():
    key=secrets.token_hex(32)
    ENV_FILE.write_text('\n'.join([
        'POSTGRES_PASSWORD='+key,
        'SECRET_KEY='+secrets.token_hex(32),
        'EMAIL_VERIFICATION_HMAC_SECRET='+secrets.token_hex(32),
        'EMAIL_PROVIDER=resend','EMAIL_API_KEY=isolated-no-email-sent',
        'EMAIL_FROM=noreply@mail.us.aastock.cloud','ACME_EMAIL=ci@example.org',
        'DEMO_IMAGE_TAG=isolated-ci','RESEARCH_MODE=demo'])+'\n')
    ENV_FILE.chmod(0o600)
    try:
        await compose('up','--build','-d','--wait','--wait-timeout','120')
        await probe()
        tables=(await compose('exec','-T','postgres','psql','-U','us_app','-d','us_demo','-Atc',
            "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")).decode().split()
        assert tables==['alembic_version','analysis_runs','app_users','research_reports','stock_master']
        revision=(await compose('exec','-T','postgres','psql','-U','us_app','-d','us_demo','-Atc',
            'SELECT version_num FROM alembic_version')).decode().strip()
        assert revision=='us_fresh_20261130_01'
        evidence['checks'].append('production runtime image, empty-volume migration without stamp, exactly four tables, public-demo startup guard')
        # A fixture row is added AFTER empty migration solely for backup proof.
        await compose('exec','-T','postgres','psql','-U','us_app','-d','us_demo','-v','ON_ERROR_STOP=1','-c',
            "INSERT INTO app_users(id,username,email,hashed_password,is_active,is_admin) VALUES('00000000-0000-0000-0000-000000000004','restore_sentinel','restore@example.org','test-only-no-login',true,false)")
        with tempfile.TemporaryDirectory(prefix='us-restore-drill-') as private:
            private=Path(private)
            password=private/'restic.password';password.write_text(secrets.token_hex(32));password.chmod(0o600)
            backup_env=private/'backup.env'
            backup_env.write_text('RESTIC_REPOSITORY='+str(private/'encrypted-repository')+'\nRESTIC_PASSWORD_FILE='+str(password)+'\n')
            backup_env.chmod(0o600)
            env={**config,'RESTIC_REPOSITORY':str(private/'encrypted-repository'),
                'RESTIC_PASSWORD_FILE':str(password),'US_BACKUP_ENV':str(backup_env),'US_BACKUP_LOCAL_DRILL':'1'}
            await command('restic','init',env=env)
            # Run the actual scheduled backup script, not a reimplementation.
            await command('bash',str(ROOT/'deploy/backup.sh'),env=env)
            bundle=private/'bundle.tar'
            bundle.write_bytes(await command('restic','dump','latest','us-demo-backup.tar',env=env))
            spec=importlib.util.spec_from_file_location('restore_bundle',ROOT/'deploy/restore_bundle.py')
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            restored=private/'restored';module.extract(bundle,restored)
            assert (restored/'demo.env').read_bytes()==ENV_FILE.read_bytes()
            assert restored.stat().st_mode & 0o077 == 0
            # Restore to a second NEW database. Never clean/overwrite the source.
            await compose('exec','-T','postgres','createdb','-U','us_app','us_restore_test')
            await compose('exec','-T','postgres','pg_restore','-U','us_app','-d','us_restore_test',
                '--exit-on-error','--no-owner','--no-acl',data=(restored/'database.dump').read_bytes())
            user=(await compose('exec','-T','postgres','psql','-U','us_app','-d','us_restore_test','-Atc',
                "SELECT username FROM app_users WHERE id='00000000-0000-0000-0000-000000000004'")).decode().strip()
            assert user=='restore_sentinel'
        evidence['checks'].append('actual pg_dump backup script, restic encryption/check/dump, safe extraction, pg_restore into second empty database with preserved row and config')
        await compose('restart','api','worker','redis','frontend')
        await probe()
        evidence['checks'].append('actual demo service restart and Caddy HTTP proxy')
        evidence['status']='passed'
    except BaseException as error:
        evidence.update(status='failed',error_type=type(error).__name__)
        raise
    finally:
        try:
            logs=await compose('logs','--no-color')
            with open(ARTIFACTS/'demo_deployment.log','ab') as log: log.write(logs)
        finally:
            try: await compose('down','--volumes')
            finally:
                ENV_FILE.unlink(missing_ok=True)
                (ARTIFACTS/'demo_deployment.json').write_text(json.dumps(evidence,indent=2))


asyncio.run(main())
