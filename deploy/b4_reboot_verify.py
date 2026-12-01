#!/usr/bin/env python3
"""One-off, approved Stage 4 OS restart verification in AWS CloudShell."""
import datetime as dt
import json
from pathlib import Path
import shlex
import sys
import time
import urllib.error
import urllib.request
import b4_offhost_drill as b

REPORT=Path.home()/'ustradingagent-b4-reboot-result.json'

def inspect_host(host):
    # Reuse only read-only helper definitions, before its action dispatch.
    source=b.REMOTE.split('verb=sys.argv[1]')[0]+r'''
containers=json.loads(run(['docker','inspect',*[f'ustradingagent-demo-{s}-1' for s in ['api','worker','frontend','postgres','redis','migrate']]]))
flags=json.loads(compose('exec','-T','api','python','-c',"import json; from app.core.config import settings as s; print(json.dumps({'mode':s.research_mode,'licensed':s.research_data_license_confirmed,'financial_key_present':bool(s.massive_api_key),'model_key_present':bool(s.research_llm_api_key)}))"))
print(json.dumps({'boot_id':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
 'fingerprints':fingerprints(),'commit':run(['git','rev-parse','HEAD']).decode().strip(),
 'containers':{c['Name'].rsplit('-',2)[-2]:{'state':c['State']['Status'],'health':c['State'].get('Health',{}).get('Status'),'exit_code':c['State']['ExitCode']} for c in containers},
 'timer':run(['systemctl','show','ustradingagent-backup.timer','--property=ActiveState,UnitFileState,NextElapseUSecRealtime'],cwd='/').decode().strip().splitlines(),
 'runtime':flags}))
'''
    return json.loads(b.ssh(host,'sudo python3 -',data=source.encode(),timeout=45))

def main():
    existing=sys.argv[1:]==['--approved','--verify-existing-restart']
    if not existing and sys.argv[1:]!=['--approved']: raise RuntimeError('APPROVAL_REQUIRED')
    state=json.loads(b.STATE.read_text())
    if not(state.get('off_host_restore_verified') and state.get('daily_backup_enabled') and state.get('temporary_instance_deleted')):
        raise RuntimeError('VERIFIED_BACKUP_AND_RESTORE_REQUIRED')
    started=dt.datetime.now(dt.timezone.utc).isoformat()
    with b.host(b.PRODUCTION) as prod:
        if existing:
            boots=json.loads(b.ssh(prod,'sudo journalctl --list-boots --output=json --no-pager',timeout=25))
            if len(boots)<2 or boots[-1]['index']!=0 or boots[-2]['index']!=-1:
                raise RuntimeError('PREVIOUS_AND_CURRENT_BOOT_REQUIRED')
            request=json.loads((Path.home()/'ustradingagent-b4-reboot.log').read_text().splitlines()[0])
            if request.get('event')!='production_os_restart_requested': raise RuntimeError('RESTART_REQUEST_RECORD_REQUIRED')
            backup={'snapshot':request['backup_snapshot']}
            before={'boot_id':boots[-2]['boot_id'],'fingerprints':state['backup']['fingerprints'],
                    'commit':state['metadata']['commit']}
            if boots[-1]['first_entry']/1000000 < dt.datetime.fromisoformat(state['finished_at']).timestamp():
                raise RuntimeError('RESTART_MUST_POSTDATE_RESTORE')
        else:
            backup=b.helper(prod,'backup')
            before=inspect_host(prod)
            if before['fingerprints']!=backup['fingerprints']: raise RuntimeError('SOURCE_CHANGED_BEFORE_REBOOT')
            b.save(Path.home()/'ustradingagent-b4-pre-reboot.json',{'before':before,'backup':backup,'started_at':started})
            b.ssh(prod,'sudo sh -c '+shlex.quote('nohup sh -c "sleep 3; systemctl reboot" >/root/ustradingagent-b4-20261201/reboot.log 2>&1 </dev/null &'))
            b.emit('production_os_restart_requested',backup_snapshot=backup['snapshot'])
    for attempt in range(100):
        time.sleep(3)
        try:
            with b.host(b.PRODUCTION) as prod: after=inspect_host(prod)
            if after['boot_id'].replace('-','')==before['boot_id'].replace('-',''): continue
            for service in ['api','postgres','redis']:
                if after['containers'][service]['health']!='healthy': raise RuntimeError('CONTAINERS_STARTING')
            if after['containers']['frontend']['state']!='running': raise RuntimeError('FRONTEND_STARTING')
            if after['containers']['worker']['state']!='running': raise RuntimeError('WORKER_STARTING')
            if after['containers']['migrate']['exit_code']!=0: raise RuntimeError('MIGRATION_FAILED')
            if after['fingerprints']!=before['fingerprints']: raise RuntimeError('DATA_CHANGED_AFTER_RESTART')
            if after['commit']!=before['commit']: raise RuntimeError('SOURCE_CHANGED_AFTER_RESTART')
            if after['runtime']!={'mode':'demo','licensed':False,'financial_key_present':False,'model_key_present':False}:
                raise RuntimeError('DEMO_GUARDS_CHANGED')
            if 'ActiveState=active' not in after['timer'] or 'UnitFileState=enabled' not in after['timer']:
                raise RuntimeError('BACKUP_TIMER_NOT_RECOVERED')
            with urllib.request.urlopen('https://us.aastock.cloud/api/health',timeout=15) as response: health=json.load(response)
            if health!={'status':'ok'}: raise RuntimeError('PUBLIC_HEALTH_FAILED')
            with urllib.request.urlopen('https://us.aastock.cloud/',timeout=15) as response: html=response.read().decode()
            if '/assets/index-FxoGDgRM.js' not in html: raise RuntimeError('PUBLIC_FRONTEND_CHANGED')
            try: urllib.request.urlopen('https://us.aastock.cloud/api/history',timeout=15)
            except urllib.error.HTTPError as error:
                if error.code!=401: raise
            else: raise RuntimeError('AUTHENTICATION_NOT_ENFORCED')
            break
        except Exception:
            if attempt==99: raise
    result={'status':'passed','started_at':started,'finished_at':dt.datetime.now(dt.timezone.utc).isoformat(),
            'pre_restart_snapshot':backup['snapshot'],'before_boot_id':before['boot_id'],
            'after':after,'fingerprints_equal':True,'public_https_health':health,
            'public_frontend':'passed','private_history_unauthenticated_status':401,
            'authenticated_browser_flow':'pending_normal_email_login','certificate_validation':'normal'}
    if existing:
        result.update(boot_history=boots,verification='after existing recorded restart',
                      fingerprint_baseline_snapshot=state['backup']['snapshot'])
    b.save(REPORT,result)
    b.emit('production_os_restart_verified',data_equal=True,https_health=health,timer_active=True)

if __name__=='__main__':
    try: main()
    except Exception as error:
        b.emit('reboot_verification_failed',error_type=type(error).__name__,message=str(error))
        raise SystemExit(1)
