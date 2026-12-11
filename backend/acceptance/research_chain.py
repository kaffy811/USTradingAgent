"""Default offline acceptance; explicitly gated, single-run isolated live probe.

Run from backend: python -m acceptance.research_chain --output /tmp/research-check.json
Uses the existing HTTP API, report validator and durable ledger. No adapters,
report schema, model calls, retries, migrations or live-mode configuration here.
"""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit


class Blocked(ValueError):
    pass


def private_write(path, data):
    """Never overwrite evidence or a previous operation's idempotency receipt."""
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def readiness_errors(plan, config, origin, now=None):
    """Only report missing field names/codes; never echo config or credentials."""
    from app.us_research.adapters.sec import validate_user_agent
    from app.us_research.contracts import ResearchError
    from app.us_research.runtime_mode import effective_mode
    errors = []
    now = now or datetime.now(timezone.utc)
    parsed = urlsplit(origin)
    if (parsed.scheme != 'http' or parsed.hostname not in {'127.0.0.1', 'localhost', '::1'}
            or parsed.username or parsed.password or parsed.path not in {'', '/'}
            or parsed.query or parsed.fragment or not parsed.port):
        errors.append('ISOLATED_LOOPBACK_ORIGIN_REQUIRED')
    if config.app_env != 'test': errors.append('ISOLATED_TEST_ENV_REQUIRED')
    db = urlsplit(config.database_url)
    redis = urlsplit(config.redis_url or '')
    if db.hostname not in {'127.0.0.1', 'localhost', 'postgres'} or not db.path.endswith('_test'):
        errors.append('DISPOSABLE_TEST_DATABASE_REQUIRED')
    if redis.hostname not in {'127.0.0.1', 'localhost', 'redis'} or redis.path != '/15':
        errors.append('ISOLATED_REDIS_15_REQUIRED')
    if effective_mode(config) != 'live': errors.append('ISOLATED_LIVE_CONFIG_NOT_READY')
    reference_limit = getattr(config, 'research_massive_daily_limit', None)
    if type(reference_limit) is not int or reference_limit <= 0:
        errors.append('REFERENCE_REQUEST_LIMIT_REQUIRED')
    try: validate_user_agent(config.sec_user_agent)
    except ResearchError: errors.append('SEC_USER_AGENT_REQUIRED')
    for field in ('credentials_verified_on_isolated_server', 'daily_stop_verified', 'reviewed_code_deployed'):
        if plan.get(field) is not True: errors.append(field.upper())
    license = plan.get('license', {})
    providers = license.get('covered_providers', [])
    required = {'alpaca', 'massive_reference'} if config.market_data_provider == 'alpaca' else {'massive'}
    if not isinstance(providers, list) or not required <= set(providers):
        errors.append('LICENSE_PROVIDER_SCOPE_REQUIRED')
    if not license.get('reference') or not license.get('reviewer'):
        errors.append('LICENSE_EVIDENCE_REQUIRED')
    for purpose in ('multi_user_display', 'model_processing', 'cache', 'backup_retention'):
        if license.get(purpose) is not True: errors.append('LICENSE_'+purpose.upper())
    try:
        expiry = datetime.fromisoformat(license['valid_until'].replace('Z', '+00:00'))
        if expiry.tzinfo is None or expiry <= now: raise ValueError()
    except (KeyError, ValueError, TypeError, AttributeError):
        errors.append('LICENSE_VALIDITY_REQUIRED')
    pricing = plan.get('pricing', {})
    if pricing.get('model') != config.research_llm_model: errors.append('MODEL_RATE_IDENTITY_MISMATCH')
    ref = urlsplit(pricing.get('reference', ''))
    if ref.scheme != 'https' or ref.hostname not in {'openai.com', 'platform.openai.com', 'developers.openai.com'}:
        errors.append('OFFICIAL_PRICING_REFERENCE_REQUIRED')
    if not pricing.get('verified_at') or not pricing.get('reviewer'): errors.append('PRICING_REVIEW_REQUIRED')
    try:
        checked = datetime.fromisoformat(pricing['verified_at'].replace('Z', '+00:00'))
        if checked.tzinfo is None or not 0 <= (now - checked).total_seconds() <= 7 * 86400: raise ValueError()
    except (KeyError, ValueError, TypeError, AttributeError): errors.append('CURRENT_PRICING_REVIEW_REQUIRED')
    try:
        rates = [Decimal(str(pricing[k])) for k in ('input_usd_per_million', 'output_usd_per_million')]
        configured = [Decimal(str(config.research_input_usd_per_million)), Decimal(str(config.research_output_usd_per_million))]
        if any(not r.is_finite() or r <= 0 for r in rates) or rates != configured: raise ValueError()
        cap = Decimal(str(plan['max_usd']))
        # Reserve for generation AND one repair. Discounted/cache rates never
        # reduce the conservative cap used for this first acceptance probe.
        if not cap.is_finite() or not 0 < cap <= Decimal('.10'): raise ValueError()
        if 2 * (10000*rates[0] + 3000*rates[1]) / 1000000 > cap:
            errors.append('TWO_CALL_RESERVATION_EXCEEDS_PROBE_CAP')
    except (KeyError, ValueError, TypeError, InvalidOperation): errors.append('VERIFIED_RATES_AND_SMALL_CAP_REQUIRED')
    if plan.get('max_runs') != 1 or plan.get('max_model_calls') != 2:
        errors.append('SINGLE_RUN_TWO_CALL_CAP_REQUIRED')
    return sorted(set(errors))


async def live_probe(args, plan):
    from app.core.config import settings
    from app.us_research.tools import normalize_ticker
    errors = readiness_errors(plan, settings, args.origin)
    if not args.execute_live: errors.append('EXECUTE_LIVE_NOT_REQUESTED')
    token = os.environ.get('US_ACCEPTANCE_BEARER_TOKEN', '')
    if not token: errors.append('ISOLATED_TEST_USER_TOKEN_REQUIRED')
    if errors: return {'status': 'blocked', 'blockers': sorted(set(errors)), 'real_calls_executed': False}
    ticker = normalize_ticker(args.ticker)
    if not args.state_file: raise Blocked('PRIVATE_STATE_FILE_REQUIRED')
    # Persist BEFORE the POST: even a timeout or crash must not trigger an
    # automatic new paid task. Inspect/replay this same key manually instead.
    state = {'origin': args.origin, 'ticker': ticker, 'idempotency_key': str(uuid.uuid4()),
             'status': 'post_not_yet_confirmed', 'created_at': datetime.now(timezone.utc).isoformat()}
    private_write(args.state_file, state)
    from app.core import database
    try:
        await database.connect_redis()
        return await asyncio.wait_for(_execute_probe(args, plan, token, state), timeout=215)
    finally:
        await database.close_redis()
        await database.async_engine.dispose()


async def _execute_probe(args, plan, token, state):
    import httpx
    from app.core.config import settings
    from app.main import app
    from app.us_research.contracts import DISCLAIMER_VERSION
    from app.us_research.report_validation import validate_report
    ticker = state['ticker']
    origin = args.origin.rstrip('/')
    # Invoke the existing API app IN THIS VERIFIED TEST PROCESS. Even a local
    # SSH tunnel mistakenly aimed at production cannot receive this POST.
    # Only the shared server adapters/model worker may make supplier requests.
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), timeout=12, follow_redirects=False, trust_env=False,
                                 headers={'Authorization': 'Bearer '+token}) as client:
        config = await client.get(origin+'/api/config'); config.raise_for_status()
        if config.json().get('mode') != 'live': raise Blocked('SERVER_IS_DEMO_NO_POST_SENT')
        response = await client.post(origin+'/api/analysis/runs', headers={'Idempotency-Key': state['idempotency_key']},
                                     json={'ticker': ticker, 'disclaimer_version': DISCLAIMER_VERSION})
        response.raise_for_status()
        run = response.json()
        # No automatic POST retry, even for timeout/429/5xx.
        deadline = time.monotonic()+190
        while time.monotonic() < deadline:
            response = await client.get(origin+'/api/analysis/runs/'+str(uuid.UUID(run['run_id'])))
            response.raise_for_status(); result = response.json()
            if result.get('is_demo') is not False: raise Blocked('DEMO_RESULT_IS_NOT_LIVE_ACCEPTANCE')
            if result['status'] in {'completed', 'partial', 'failed'}: break
            if result.get('report') is not None: raise Blocked('UNVALIDATED_REPORT_EXPOSED')
            await asyncio.sleep(1)
        else: raise Blocked('POLL_TIMEOUT_INSPECT_SAME_IDEMPOTENCY_KEY')
    # Read the SAME isolated server database, never create tables or run a job
    # ourselves. Match the snapshot to prevent validating against another DB.
    from app.core.database import AsyncSessionLocal, async_engine
    from app.models.research import ResearchReport
    from app.us_research.adapters.common import evidence_hash
    try:
        async with AsyncSessionLocal() as db:
            row = await db.get(ResearchReport, uuid.UUID(result['report_id']))
            if row is None or evidence_hash(row.data_snapshot_jsonb) != evidence_hash(result['snapshot']):
                raise Blocked('SERVER_DATABASE_SNAPSHOT_MISMATCH')
            calls = row.token_usage_jsonb['calls']
            if len(calls) > 2: raise Blocked('MODEL_CALL_CAP_EXCEEDED')
            cap = Decimal(str(plan['max_usd'])) * 1000000
            charged = sum(c['reserved_micro_usd'] if c['state'] == 'reserved' else c['actual_micro_usd'] for c in calls)
            if charged > cap: raise Blocked('COST_CAP_EXCEEDED_INSPECT_INVOICE')
            for c in calls:
                if c.get('model') != settings.research_llm_model: raise Blocked('JOURNAL_MODEL_MISMATCH')
                for key in ('input_usd_per_million', 'output_usd_per_million'):
                    if Decimal(c.get(key, 'NaN')) != Decimal(str(plan['pricing'][key])):
                        raise Blocked('JOURNAL_RATE_MISMATCH')
            if result['status'] != 'failed': validate_report(result['report'], row.data_snapshot_jsonb)
            elif result.get('report') is not None: raise Blocked('FAILED_REPORT_EXPOSED')
            return {'status': 'live_flow_checked_pending_invoice_and_human_review',
                    'run_id': result['run_id'], 'report_id': result['report_id'], 'terminal_state': result['status'],
                    'cache_hit': result['cache_hit'], 'model_calls': len(calls), 'journal': calls,
                    'charged_or_reserved_micro_usd': charged, 'snapshot_hash': evidence_hash(row.data_snapshot_jsonb),
                    'invoice_reconciled': False, 'human_factual_review_passed': False,
                    'live_model_evaluated': bool(calls), 'production_mode_changed': False}
    finally: await async_engine.dispose()


def mock_probe(output):
    backend = Path(__file__).resolve().parents[1]
    xml = output.with_suffix('.pytest.xml')
    if xml.exists(): raise Blocked('OUTPUT_ALREADY_EXISTS')
    env = {**os.environ, 'RESEARCH_MODE': 'demo', 'RESEARCH_DATA_LICENSE_CONFIRMED': 'false',
           'ALPACA_API_KEY': '', 'ALPACA_API_SECRET': '', 'MASSIVE_API_KEY': '', 'RESEARCH_LLM_API_KEY': '',
           'APP_ENV': 'test', 'PYTHONDONTWRITEBYTECODE': '1'}
    env.update(DATABASE_URL='postgresql+asyncpg://offline:offline@127.0.0.1:65432/us_offline_test',
               SECRET_KEY='offline-acceptance-only-not-a-server-secret',
               US_TEST_DATABASE_URL='', US_FRESH_DATABASE_URL='', US_TEST_REDIS_URL='')
    process = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
        'tests/test_research_acceptance.py', 'tests/test_research_costs.py', 'tests/test_research_probe.py',
        '--junitxml='+str(xml)], cwd=backend, env=env, capture_output=True, text=True)
    if not xml.exists(): return {'status': 'mock_runner_failed', 'exit_code': process.returncode, 'real_model_calls': 0}
    suites = list(ET.parse(xml).getroot().iter('testsuite'))
    counts = {key: sum(int(s.attrib[key]) for s in suites) for key in ('tests', 'failures', 'errors', 'skipped')}
    return {'status': 'mock_passed_not_live_acceptance' if process.returncode == 0 else 'mock_failed',
            'pytest': counts, 'junit_path': str(xml), 'real_model_calls': 0, 'real_financial_calls': 0,
            'actual_vendor_pricing_verified': False, 'invoice_reconciled': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['mock', 'live'], default='mock')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--readiness', type=Path)
    parser.add_argument('--origin', default='http://127.0.0.1:8000')
    parser.add_argument('--ticker', default='AAPL')
    parser.add_argument('--state-file', type=Path)
    parser.add_argument('--execute-live', action='store_true')
    args = parser.parse_args()
    if args.output.exists(): parser.error('Output already exists; preserve the previous evidence')
    try:
        if args.mode == 'mock': result = mock_probe(args.output.resolve())
        else:
            plan = json.loads(args.readiness.read_text()) if args.readiness else {}
            result = asyncio.run(live_probe(args, plan))
    except Blocked as exc: result = {'status': 'blocked', 'blockers': [str(exc)]}
    except Exception:
        # Never dump HTTP/auth/config/DB exceptions or raw rejected text.
        result = {'status': 'blocked', 'blockers': ['PROBE_ERROR_INSPECT_PRIVATE_STATE_DO_NOT_RESUBMIT']}
    result['mode'] = args.mode
    result['verified_at'] = datetime.now(timezone.utc).isoformat()
    result['production_mode_changed'] = False
    private_write(args.output, result)
    print(json.dumps({'status': result['status'], 'output': str(args.output)}))
    return 0 if result['status'] == 'mock_passed_not_live_acceptance' else 2


if __name__ == '__main__': sys.exit(main())
