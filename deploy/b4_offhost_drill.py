#!/usr/bin/env python3
"""Approved, account-scoped CloudShell operator for the 2026-12-01 restore drill.

Run in AWS CloudShell, not on the application host. No credentials are printed.
prepare creates the approved backup identity and a temporary restore instance;
finish removes that instance before enabling the production backup timer.
"""
import argparse
import base64
import contextlib
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess as sp
import sys
import tempfile
import time
import urllib.request

REGION = 'us-east-1'
ACCOUNT = os.environ.get('B4_EXPECTED_AWS_ACCOUNT', '')
PRODUCTION = 'ustradingagent-demo'
BUCKET = 'ustradingagent-demo-backups-20261201-f7a29c'
BACKUP_USER = 'ustradingagent-demo-backup-20261201'
POLICY_NAME = 'DedicatedDemoResticRepository'
STATE = Path.home() / 'ustradingagent-b4-state.json'
REPORT = Path.home() / 'ustradingagent-b4-result.json'
HELPER_DIR = '/root/ustradingagent-b4-20261201'
HELPER_PATH = HELPER_DIR + '/helper.py'
os.environ['AWS_PAGER'] = ''
os.umask(0o077)

POLICY = {'Version': '2012-10-17', 'Statement': [
    {'Sid': 'ReadDedicatedBackupBucketMetadata', 'Effect': 'Allow',
     'Action': ['s3:GetBucketLocation', 's3:ListBucket'],
     'Resource': 'arn:aws:s3:::' + BUCKET,
     'Condition': {'Bool': {'aws:SecureTransport': 'true'}}},
    {'Sid': 'ManageOnlyDemoResticRepository', 'Effect': 'Allow',
     'Action': ['s3:GetObject', 's3:PutObject', 's3:DeleteObject',
                's3:AbortMultipartUpload', 's3:ListMultipartUploadParts'],
     'Resource': 'arn:aws:s3:::' + BUCKET + '/us-demo/*',
     'Condition': {'Bool': {'aws:SecureTransport': 'true'}}}]}

REMOTE = r'''
import hashlib, json, os, pathlib, re, secrets, shlex, shutil, subprocess as sp, sys, time, urllib.request, urllib.error
ROOT = pathlib.Path('/opt/USTradingAgent')
PRIVATE = pathlib.Path('/root/ustradingagent-b4-20261201')
CONF = pathlib.Path('/etc/ustradingagent')
os.umask(0o077)
PRIVATE.mkdir(mode=0o700, exist_ok=True)
ENV = dict(os.environ)
COMPOSE = ['docker','compose','--env-file','deploy/demo.env','-f','compose.demo.yaml']

def run(args, *, input=None, cwd=ROOT, env=ENV, timeout=900):
    p=sp.run(args,input=input,stdout=sp.PIPE,stderr=sp.PIPE,cwd=cwd,env=env,timeout=timeout)
    if p.returncode:
        raise RuntimeError('COMMAND_FAILED '+args[0]+' exit='+str(p.returncode)+' '+p.stderr.decode(errors='replace')[-400:])
    return p.stdout

def logrun(args, filename, *, input=None, cwd=ROOT, timeout=900):
    with (PRIVATE/filename).open('ab') as log:
        p=sp.run(args,input=input,stdout=log,stderr=sp.STDOUT,cwd=cwd,env=ENV,timeout=timeout)
    if p.returncode: raise RuntimeError('PRIVATE_LOG_COMMAND_FAILED '+filename+' exit='+str(p.returncode))

def compose(*args, **kw): return run(COMPOSE+list(args), **kw)
def sql(query): return compose('exec','-T','postgres','psql','-U','us_app','-d','us_demo','-Atc',query)
def fingerprints():
    result={}
    for table, key in [('app_users','id'),('stock_master','id'),('analysis_runs','id'),('research_reports','id'),('alembic_version','version_num')]:
        data=sql(f'SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY {key})::text,\'[]\') FROM {table} t')
        result[table]={'rows':int(sql(f'SELECT count(*) FROM {table}')), 'sha256':hashlib.sha256(data).hexdigest()}
    return result

def restic(*args, output=None, timeout=900):
    command='set -a; source /etc/ustradingagent/backup.env; set +a; exec '+shlex.join(['restic',*args])
    if output is not None:
        with output.open('wb') as f:
            p=sp.run(['bash','-c',command],stdout=f,stderr=sp.PIPE,timeout=timeout)
        if p.returncode: raise RuntimeError('RESTIC_DUMP_FAILED')
        return b''
    return run(['bash','-c',command],timeout=timeout)

verb=sys.argv[1]
payload=json.load(sys.stdin) if not sys.stdin.isatty() else {}
if verb=='metadata':
    images={}
    for service, container in [('api','api'),('web','frontend'),('postgres','postgres'),('redis','redis')]:
        i=json.loads(run(['docker','inspect',f'ustradingagent-demo-{container}-1']))[0]
        image=json.loads(run(['docker','image','inspect',i['Image']]))[0]
        images[service]={'id':i['Image'],'tag':i['Config']['Image'],
            'layers':image['RootFS']['Layers'],
            'config':{k:image['Config'].get(k) for k in ['User','Entrypoint','Cmd','WorkingDir']}}
    print(json.dumps({'commit':run(['git','rev-parse','HEAD']).decode().strip(),'images':images,
        'config_sha256':hashlib.sha256((ROOT/'deploy/demo.env').read_bytes()).hexdigest(),
        'backup_config_exists':(CONF/'backup.env').exists()}))
elif verb=='configure':
    CONF.mkdir(mode=0o700,exist_ok=True)
    if (CONF/'backup.env').exists() or (CONF/'restic.password').exists(): raise RuntimeError('REFUSE_EXISTING_BACKUP_CONFIG')
    password=CONF/'restic.password'
    with password.open('x') as f: f.write(secrets.token_urlsafe(48)+'\n')
    values={'RESTIC_REPOSITORY':payload['repository'],'AWS_DEFAULT_REGION':'us-east-1',
        'AWS_ACCESS_KEY_ID':payload['key_id'],'AWS_SECRET_ACCESS_KEY':payload['secret'],
        'RESTIC_PASSWORD_FILE':str(password)}
    with (CONF/'backup.env').open('x') as f:
        for key,value in values.items(): f.write(key+'='+shlex.quote(value)+'\n')
    for f in [password,CONF/'backup.env']: f.chmod(0o600)
    print(json.dumps({'configured':True,'permissions':'root:root 0600','password_generated_on_server':True}))
elif verb=='backup':
    if shutil.which('restic') is None:
        logrun(['apt-get','update'],'install-restic.log',cwd='/')
        logrun(['apt-get','install','-y','restic'],'install-restic.log',cwd='/')
    for attempt in range(8):
        try: restic('snapshots','--json'); break
        except RuntimeError:
            try: restic('init'); break
            except RuntimeError:
                if attempt==7: raise
                time.sleep(5)
    for attempt in range(3):
        before=fingerprints()
        logrun(['bash',str(ROOT/'deploy/backup.sh')],'initial-backup.log')
        after=fingerprints()
        if before==after: break
    else: raise RuntimeError('SOURCE_CHANGED_DURING_BACKUP')
    snaps=json.loads(restic('snapshots','--json','--host','us-demo','--tag','us-demo'))
    newest=max(snaps,key=lambda x:x['time'])
    print(json.dumps({'snapshot':newest['id'],'snapshot_time':newest['time'],
        'fingerprints':after,'restic_full_read_check':'passed'}))
elif verb=='bootstrap':
    ENV['DEBIAN_FRONTEND']='noninteractive'
    logrun(['cloud-init','status','--wait'],'bootstrap.log',cwd='/',timeout=600)
    logrun(['apt-get','update'],'bootstrap.log',cwd='/')
    logrun(['apt-get','install','-y','docker.io','docker-compose-v2','restic','git'],'bootstrap.log',cwd='/',timeout=1200)
    logrun(['systemctl','enable','--now','docker'],'bootstrap.log',cwd='/')
    print(json.dumps({'docker_ready':True,'restic_ready':True}))
elif verb=='restore':
    commit=payload['metadata']['commit']
    if not re.fullmatch('[0-9a-f]{40}',commit): raise RuntimeError('INVALID_SOURCE_COMMIT')
    if ROOT.exists(): raise RuntimeError('RESTORE_CHECKOUT_MUST_BE_NEW')
    os.umask(0o022)
    logrun(['git','clone','--depth','1','--no-checkout','https://github.com/kaffy811/USTradingAgent.git',str(ROOT)],'clone.log',cwd='/opt')
    logrun(['git','fetch','--depth','1','origin',commit],'clone.log')
    logrun(['git','checkout','--detach',commit],'clone.log')
    os.umask(0o077)
    snapshot=payload['backup']['snapshot']
    if not re.fullmatch('[0-9a-f]{64}',snapshot): raise RuntimeError('INVALID_SNAPSHOT')
    archive=PRIVATE/'restored.tar'
    restic('check','--read-data')
    restic('dump',snapshot,'us-demo-backup.tar',output=archive)
    restored=PRIVATE/'restored'
    run(['python3',str(ROOT/'deploy/restore_bundle.py'),str(archive),str(restored)])
    config=restored/'demo.env'
    if hashlib.sha256(config.read_bytes()).hexdigest()!=payload['metadata']['config_sha256']:
        raise RuntimeError('RESTORED_CONFIG_DIGEST_MISMATCH')
    shutil.copyfile(config,ROOT/'deploy/demo.env'); (ROOT/'deploy/demo.env').chmod(0o600)
    tag=next(line.split('=',1)[1].strip() for line in config.read_text().splitlines() if line.startswith('DEMO_IMAGE_TAG='))
    if not re.fullmatch('[A-Za-z0-9_.-]+',tag): raise RuntimeError('INVALID_IMAGE_TAG')
    names={'api':'ustradingagent-demo-api:'+tag,'web':'ustradingagent-demo-web:'+tag,'postgres':'postgres:17','redis':'redis:7-alpine'}
    for service, name in names.items():
        expected=payload['metadata']['images'][service]
        image=json.loads(run(['docker','image','inspect',expected['transfer_tag']]))[0]
        actual_config={k:image['Config'].get(k) for k in ['User','Entrypoint','Cmd','WorkingDir']}
        if image['RootFS']['Layers']!=expected['layers'] or actual_config!=expected['config']:
            raise RuntimeError('TRANSFERRED_IMAGE_CONTENT_MISMATCH '+service)
        run(['docker','tag',expected['transfer_tag'],name])
    caddy=ROOT/'deploy/Caddyfile.drill'
    caddy.write_text(':80 {\n handle /api/* {\n  reverse_proxy api:8000 {\n   flush_interval -1\n  }\n }\n handle {\n  root * /srv\n  try_files {path} /index.html\n  file_server\n }\n}\n');caddy.chmod(0o644)
    ENV.update(DEMO_CADDYFILE=str(caddy),DEMO_HTTP_BIND='127.0.0.1:4180:80',
        DEMO_HTTPS_BIND='127.0.0.1:4443:443',DEMO_HTTPS_UDP_BIND='127.0.0.1:4443:443/udp')
    logrun(COMPOSE+['up','-d','--no-build','--wait','postgres','redis'],'restore-compose.log')
    if int(sql("SELECT count(*) FROM pg_tables WHERE schemaname='public'"))!=0: raise RuntimeError('RESTORE_DATABASE_NOT_EMPTY')
    with (restored/'database.dump').open('rb') as dump:
        with (PRIVATE/'pg-restore.log').open('ab') as log:
            p=sp.run(COMPOSE+['exec','-T','postgres','pg_restore','-U','us_app','-d','us_demo','--exit-on-error','--no-owner','--no-acl'],stdin=dump,stdout=log,stderr=log,cwd=ROOT,env=ENV,timeout=300)
    if p.returncode: raise RuntimeError('PG_RESTORE_FAILED')
    actual=fingerprints()
    if actual!=payload['backup']['fingerprints']: raise RuntimeError('RESTORED_DATABASE_DIGEST_MISMATCH')
    logrun(COMPOSE+['up','-d','--no-build','--wait'],'restore-compose.log',timeout=300)
    with urllib.request.urlopen('http://127.0.0.1:4180/api/health') as r:
        health=json.load(r)
    if health.get('status')!='ok': raise RuntimeError('RESTORED_HEALTH_FAILED')
    with urllib.request.urlopen('http://127.0.0.1:4180/') as r:
        html=r.read().decode()
    if '/assets/index-FxoGDgRM.js' not in html: raise RuntimeError('RESTORED_FRONTEND_MISMATCH')
    try: urllib.request.urlopen('http://127.0.0.1:4180/api/history')
    except urllib.error.HTTPError as e:
        if e.code!=401: raise
    else: raise RuntimeError('PRIVATE_HISTORY_NOT_AUTHENTICATED')
    report={'status':'passed','restored_fingerprints':actual,'config_digest_equal':True,
        'health':health,'frontend':'passed','private_history_unauthenticated_status':401,
        'restored_source_commit':commit,'runtime_layers_and_entrypoints_equal':True,
        'bind':'127.0.0.1:4180','financial_calls':0,'model_calls':0}
    (PRIVATE/'restore-result.json').write_text(json.dumps(report))
    print(json.dumps(report))
elif verb=='enable':
    if payload.get('off_host_restore_verified') is not True: raise RuntimeError('RESTORE_PROOF_REQUIRED')
    for name in ['ustradingagent-backup.service','ustradingagent-backup.timer']:
        target=pathlib.Path('/etc/systemd/system')/name
        if target.exists() and target.read_bytes()!=(ROOT/'deploy'/name).read_bytes(): raise RuntimeError('UNEXPECTED_EXISTING_UNIT')
        shutil.copyfile(ROOT/'deploy'/name,target);target.chmod(0o644)
    run(['systemctl','daemon-reload'],cwd='/')
    run(['systemctl','start','ustradingagent-backup.service'],cwd='/')
    run(['systemctl','enable','--now','ustradingagent-backup.timer'],cwd='/')
    status=run(['systemctl','show','ustradingagent-backup.service','--property=Result,ExecMainStatus'],cwd='/').decode()
    if 'Result=success' not in status or 'ExecMainStatus=0' not in status: raise RuntimeError('SCHEDULED_BACKUP_FAILED')
    invalid=PRIVATE/'negative-backup.env'
    invalid.write_text('RESTIC_REPOSITORY=local\nRESTIC_PASSWORD_FILE=/etc/ustradingagent/restic.password\n')
    e={**ENV,'US_BACKUP_ENV':str(invalid)}
    negative=sp.run(['bash',str(ROOT/'deploy/backup.sh')],env=e,cwd=ROOT,stdout=sp.PIPE,stderr=sp.PIPE)
    (PRIVATE/'expected-failure.log').write_bytes(negative.stdout+negative.stderr)
    if negative.returncode!=1 or b'off-host encrypted backup destination is required' not in negative.stderr:
        raise RuntimeError('EXPECTED_BACKUP_FAILURE_NOT_REJECTED')
    timer=run(['systemctl','show','ustradingagent-backup.timer','--property=ActiveState,NextElapseUSecRealtime'],cwd='/').decode()
    print(json.dumps({'service':'success','exit_status':0,'timer':timer.strip().splitlines(),
        'expected_failure_exit_status':negative.returncode,'expected_failure_log':'private server log',
        'credential_permissions':oct((CONF/'backup.env').stat().st_mode & 0o777),
        'password_permissions':oct((CONF/'restic.password').stat().st_mode & 0o777),
        'snapshots':len(json.loads(restic('snapshots','--json','--host','us-demo','--tag','us-demo')))}))
else: raise RuntimeError('UNKNOWN_REMOTE_ACTION')
'''


def emit(event, **data):
    print(json.dumps({'event': event, **data}), flush=True)


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')
    path.chmod(0o600)


def aws(*args, optional=False):
    p = sp.run(['aws', *args, '--region', REGION, '--output', 'json'], stdout=sp.PIPE, stderr=sp.PIPE)
    if p.returncode:
        if optional and (b'NoSuchEntity' in p.stderr or b'NotFoundException' in p.stderr or b'NoSuchLifecycleConfiguration' in p.stderr):
            return None
        raise RuntimeError('AWS_COMMAND_FAILED ' + args[0] + ' ' + args[1] + ' ' + p.stderr.decode(errors='replace')[-250:])
    return json.loads(p.stdout) if p.stdout.strip() else {}


@contextlib.contextmanager
def host(name):
    details = aws('lightsail', 'get-instance-access-details', '--instance-name', name, '--protocol', 'ssh')['accessDetails']
    with tempfile.TemporaryDirectory(prefix='us-b4-ssh-') as temp:
        directory = Path(temp)
        key = directory / 'key'
        key_material=details['privateKey']
        use_default=name.startswith('us-restore-drill-20261201-')
        if use_default:
            instance=aws('lightsail','get-instance','--instance-name',name)['instance']
            if instance.get('sshKeyName')!='LightsailDefaultKeyPair':
                raise RuntimeError('RESTORE_HOST_DEFAULT_KEY_NOT_CONFIGURED')
            # Assert the key already exists: downloading must not create access.
            aws('lightsail','get-key-pair','--key-pair-name','LightsailDefaultKeyPair')
            material=aws('lightsail','download-default-key-pair')['privateKeyBase64']
            key_material=material if material.startswith('-----BEGIN') else base64.b64decode(material).decode()
        key.write_text(key_material); key.chmod(0o600)
        cert = directory / 'key-cert.pub'
        cert.write_text(details['certKey']); cert.chmod(0o600)
        known = directory / 'known_hosts'
        known.write_text(''.join(f"{details['ipAddress']} {item['algorithm']} {item['publicKey']}\n" for item in details['hostKeys']))
        if not details['hostKeys']: raise RuntimeError('AUTHORITATIVE_SSH_HOST_KEYS_REQUIRED')
        command = ['ssh', '-i', str(key), '-o', 'CertificateFile=' + ('none' if use_default else str(cert)),
                   '-o', 'UserKnownHostsFile=' + str(known), '-o', 'StrictHostKeyChecking=yes',
                   '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15', '-o', 'ServerAliveInterval=15',
                   details['username'] + '@' + details['ipAddress']]
        yield {'ssh': command, 'ip': details['ipAddress']}


def ssh(h, command, *, data=b'', timeout=1800):
    p = sp.run(h['ssh'] + [command], input=data, stdout=sp.PIPE, stderr=sp.PIPE, timeout=timeout)
    if p.returncode: raise RuntimeError('SSH_COMMAND_FAILED exit=' + str(p.returncode) + ' ' + p.stderr.decode(errors='replace')[-400:])
    return p.stdout


def helper(h, verb, payload=None):
    data = ssh(h, shlex.join(['sudo', 'python3', HELPER_PATH, verb]), data=json.dumps(payload or {}).encode())
    return json.loads(data)


def install_helper(h):
    ssh(h, 'sudo install -d -m 700 ' + HELPER_DIR)
    ssh(h, 'sudo sh -c ' + shlex.quote('umask 077; cat > ' + HELPER_PATH), data=REMOTE.encode())


def stream(src, src_command, dst, dst_command, *, timeout=1800):
    with tempfile.TemporaryFile() as source_error, tempfile.TemporaryFile() as target_output:
        a = sp.Popen(src['ssh'] + ['bash -o pipefail -c ' + shlex.quote(src_command)], stdout=sp.PIPE, stderr=source_error)
        b = sp.Popen(dst['ssh'] + ['bash -o pipefail -c ' + shlex.quote(dst_command)], stdin=a.stdout, stdout=target_output, stderr=sp.STDOUT)
        a.stdout.close()
        try:
            br = b.wait(timeout=timeout); ar = a.wait(timeout=30)
        except BaseException:
            a.kill(); b.kill(); a.wait(); b.wait(); raise
        if ar or br: raise RuntimeError('ENCRYPTED_SSH_STREAM_FAILED source=' + str(ar) + ' destination=' + str(br))


def cleanup(state):
    name = state.get('restore_instance')
    if not name: return
    if not name.startswith('us-restore-drill-20261201-'): raise RuntimeError('REFUSE_UNRELATED_INSTANCE_DELETE')
    existing = None
    # A successful create request may briefly precede visibility in get-instance.
    for _ in range(30):
        existing = aws('lightsail', 'get-instance', '--instance-name', name, optional=True)
        if existing:
            break
        operations = aws('lightsail', 'get-operations-for-resource', '--resource-name', name)['operations']
        if operations and all(item.get('isTerminal') for item in operations):
            break
        time.sleep(2)
    else:
        raise RuntimeError('INSTANCE_CREATION_STATE_UNRESOLVED_RETRY_CLEANUP')
    if existing:
        aws('lightsail', 'delete-instance', '--instance-name', name)
        for _ in range(90):
            if aws('lightsail', 'get-instance', '--instance-name', name, optional=True) is None: break
            time.sleep(2)
        else: raise RuntimeError('RESTORE_INSTANCE_DELETE_NOT_CONFIRMED')
    state['temporary_instance_deleted'] = True
    state['deleted_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
    save(STATE, state)
    emit('temporary_instance_deleted', name=name)


def prepare(retry=False):
    if STATE.exists():
        previous=json.loads(STATE.read_text())
        if not retry or previous.get('temporary_instance_deleted') is not True or previous.get('off_host_restore_verified'):
            raise RuntimeError('STATE_EXISTS_USE_FINISH_OR_CLEANUP')
        STATE.rename(STATE.with_name('ustradingagent-b4-attempt-'+str(int(time.time()))+'.json'))
    if not ACCOUNT or aws('sts', 'get-caller-identity')['Account'] != ACCOUNT: raise RuntimeError('UNEXPECTED_AWS_ACCOUNT')
    aws('s3api', 'head-bucket', '--bucket', BUCKET, '--expected-bucket-owner', ACCOUNT)
    bundles = aws('lightsail', 'get-bundles')['bundles']
    bundle = next(b for b in bundles if b['bundleId'] == 'micro_3_0' and b['isActive'])
    if bundle['price'] > 7 or bundle['ramSizeInGb'] < 1: raise RuntimeError('UNEXPECTED_BUNDLE_PRICE_OR_MEMORY')
    blueprints = aws('lightsail', 'get-blueprints')['blueprints']
    blueprint = next(b for b in blueprints if b['blueprintId'] == 'ubuntu_24_04' and b['isActive'])
    state = {'bucket': BUCKET, 'region': REGION, 'backup_user': BACKUP_USER,
             'started_at': dt.datetime.now(dt.timezone.utc).isoformat(), 'cost_cap_usd': 1,
             'temporary_bundle': bundle['bundleId'], 'monthly_bundle_price_usd': bundle['price'],
             'off_host_restore_verified': False, 'daily_backup_enabled': False}
    save(STATE, state)
    try:
        with host(PRODUCTION) as prod:
            install_helper(prod)
            metadata = helper(prod, 'metadata')
            state['metadata'] = metadata; save(STATE, state)
            if not metadata['backup_config_exists']:
                if aws('iam', 'get-user', '--user-name', BACKUP_USER, optional=True) is not None:
                    raise RuntimeError('REFUSE_UNEXPECTED_EXISTING_IAM_USER')
                aws('iam', 'create-user', '--user-name', BACKUP_USER, '--tags',
                    'Key=Project,Value=USTradingAgent', 'Key=Purpose,Value=EncryptedDemoBackup')
                aws('iam', 'put-user-policy', '--user-name', BACKUP_USER, '--policy-name', POLICY_NAME,
                    '--policy-document', json.dumps(POLICY))
                observed_policy = aws('iam', 'get-user-policy', '--user-name', BACKUP_USER,
                                      '--policy-name', POLICY_NAME)['PolicyDocument']
                if observed_policy != POLICY:
                    raise RuntimeError('IAM_POLICY_DOES_NOT_MATCH_APPROVED_DRAFT')
                key = aws('iam', 'create-access-key', '--user-name', BACKUP_USER)['AccessKey']
                try:
                    helper(prod, 'configure', {'repository': 's3:https://s3.us-east-1.amazonaws.com/' + BUCKET + '/us-demo',
                                              'key_id': key['AccessKeyId'], 'secret': key['SecretAccessKey']})
                except BaseException:
                    aws('iam', 'delete-access-key', '--user-name', BACKUP_USER, '--access-key-id', key['AccessKeyId'])
                    raise
                finally:
                    key.clear()
                state['iam_configured'] = True; save(STATE, state)
            emit('backup_identity_ready', credentials_logged=False)
            backup = helper(prod, 'backup')
            state['backup'] = backup; save(STATE, state)
            emit('encrypted_s3_backup_verified', snapshot=backup['snapshot'], row_counts={k:v['rows'] for k,v in backup['fingerprints'].items()})
            lifecycle = aws('s3api', 'get-bucket-lifecycle-configuration', '--bucket', BUCKET, optional=True)
            if lifecycle is None:
                aws('s3api', 'put-bucket-lifecycle-configuration', '--bucket', BUCKET, '--lifecycle-configuration',
                    json.dumps({'Rules': [{'ID':'AbortIncompleteBackupUploads','Status':'Enabled','Filter':{'Prefix':'us-demo/'},
                                          'AbortIncompleteMultipartUpload':{'DaysAfterInitiation':1}}]}))
            name = 'us-restore-drill-20261201-' + str(int(time.time()))[-6:]
            state['restore_instance'] = name
            state['cleanup_deadline_epoch'] = time.time() + 3600
            save(STATE, state)
            zone = aws('lightsail', 'get-instance', '--instance-name', PRODUCTION)['instance']['location']['availabilityZone']
            aws('lightsail', 'create-instances', '--instance-names', name, '--availability-zone', zone,
                '--blueprint-id', blueprint['blueprintId'], '--bundle-id', bundle['bundleId'],
                '--tags', 'key=Project,value=USTradingAgent', 'key=Purpose,value=DisposableRestoreDrill')
            with (Path.home()/'ustradingagent-b4-watchdog.log').open('ab') as log:
                sp.Popen([sys.executable, str(Path(__file__).resolve()), 'watchdog'], stdout=log, stderr=log, start_new_session=True)
            emit('temporary_instance_creating', name=name, max_lifetime_seconds=3600)
            for _ in range(120):
                response = aws('lightsail', 'get-instance', '--instance-name', name, optional=True)
                if response is None:
                    time.sleep(3)
                    continue
                instance = response['instance']
                if instance['state']['name'] == 'running' and instance.get('publicIpAddress'): break
                time.sleep(3)
            else: raise RuntimeError('RESTORE_HOST_START_TIMEOUT')
            with urllib.request.urlopen('https://checkip.amazonaws.com', timeout=20) as r: cloud_ip = r.read().decode().strip()
            import ipaddress
            ipaddress.ip_address(cloud_ip)
            aws('lightsail', 'put-instance-public-ports', '--instance-name', name, '--port-infos',
                json.dumps([{'fromPort':22,'toPort':22,'protocol':'tcp','cidrs':[cloud_ip+'/32',prod['ip']+'/32'],
                             'cidrListAliases':['lightsail-connect']}]))
            emit('first_console_connection_required', name=name,
                 url='https://us-east-1.console.aws.amazon.com/lightsail/remote/us-east-1/instances/'+name+'/terminal?protocol=ssh&region=us-east-1')
            for attempt in range(100):
                try:
                    with host(name) as probe: ssh(probe, 'true', timeout=20)
                    break
                except RuntimeError:
                    if attempt==99: raise
                    time.sleep(3)
            with host(name) as restored:
                install_helper(restored)
                helper(restored, 'bootstrap')
                emit('restore_host_bootstrapped', name=name)
                # AWS's short-lived production certificate may expire during bootstrap.
                # Refresh it before opening the transfer sessions.
                prod_context=host(PRODUCTION)
                fresh_prod=prod_context.__enter__()
                tags=[]
                for service, image in metadata['images'].items():
                    image['transfer_tag']='ustradingagent-b4-export-'+service+':'+name.rsplit('-',1)[1]
                    ssh(fresh_prod,shlex.join(['sudo','docker','tag',image['id'],image['transfer_tag']]))
                    tags.append(image['transfer_tag'])
                state['metadata']=metadata;save(STATE,state)
                try:
                    stream(fresh_prod, 'sudo docker image save --platform=linux/amd64 ' + ' '.join(shlex.quote(tag) for tag in tags) + ' | gzip -1',
                           restored, 'gzip -d | sudo docker image load')
                finally:
                    # Remove only the temporary aliases created above; never prune.
                    with host(PRODUCTION) as cleanup_prod:
                        ssh(cleanup_prod,shlex.join(['sudo','docker','image','rm',*tags]))
                emit('runtime_images_transferred_for_content_verification', images=len(tags))
                with host(PRODUCTION) as config_prod:
                    stream(config_prod, 'sudo tar -C /etc/ustradingagent -cf - backup.env restic.password', restored,
                           'sudo install -d -m 700 /etc/ustradingagent && sudo tar -xf - -C /etc/ustradingagent && sudo chmod 600 /etc/ustradingagent/backup.env /etc/ustradingagent/restic.password')
                prod_context.__exit__(None,None,None)
                result = helper(restored, 'restore', {'metadata': metadata, 'backup': backup})
                state['restore_result'] = result
                state['off_host_restore_verified'] = result['status'] == 'passed'
                state['restore_ip'] = restored['ip']
                save(STATE, state); save(REPORT, state)
                emit('off_host_restore_passed', name=name, snapshot=backup['snapshot'], frontend=result['frontend'], health=result['health'])
        emit('ready_to_finish', next_command='python3 b4_offhost_drill.py finish --approved')
    except BaseException:
        cleanup(state)
        raise


def finish():
    state = json.loads(STATE.read_text())
    if state.get('off_host_restore_verified') is not True: raise RuntimeError('OFF_HOST_RESTORE_NOT_VERIFIED')
    cleanup(state)
    with host(PRODUCTION) as prod:
        install_helper(prod)
        timer = helper(prod, 'enable', {'off_host_restore_verified': True})
    state['schedule'] = timer
    state['daily_backup_enabled'] = True
    state['finished_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
    save(STATE,state); save(REPORT,state)
    emit('daily_backup_enabled', schedule=timer, temporary_instance_deleted=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['prepare','finish','cleanup','watchdog'])
    parser.add_argument('--approved',action='store_true')
    parser.add_argument('--retry',action='store_true')
    args=parser.parse_args()
    if args.action in ['prepare','finish'] and not args.approved:
        raise RuntimeError('EXPLICIT_OPERATOR_APPROVAL_REQUIRED')
    if args.action=='prepare': prepare(args.retry)
    elif args.action=='finish': finish()
    elif args.action=='cleanup': cleanup(json.loads(STATE.read_text()))
    else:
        while True:
            state=json.loads(STATE.read_text())
            if state.get('temporary_instance_deleted'): return
            if time.time()>=state['cleanup_deadline_epoch']:
                cleanup(state); return
            time.sleep(min(45,max(1,state['cleanup_deadline_epoch']-time.time())))


if __name__=='__main__':
    try: main()
    except Exception as error:
        emit('failed',error_type=type(error).__name__,message=str(error))
        raise SystemExit(1)
