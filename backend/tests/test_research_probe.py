"""The acceptance entry point must fail closed without real readiness evidence."""
import json
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

from acceptance.research_chain import live_probe, private_write, readiness_errors
from app.core.config import settings


def ready():
    now = datetime.now(timezone.utc)
    config = SimpleNamespace(app_env='test', database_url='postgresql+asyncpg://offline:offline@127.0.0.1/us_probe_test',
        redis_url='redis://127.0.0.1/15', research_mode='live', research_data_license_confirmed=True,
        market_data_provider='alpaca', alpaca_api_key='synthetic', alpaca_api_secret='synthetic', massive_api_key='synthetic-reference',
        research_llm_api_key='synthetic', research_llm_model='synthetic-priced-model',
        sec_user_agent='Offline Acceptance contact@example.org',
        research_massive_daily_limit=100,
        research_input_usd_per_million=1.25, research_output_usd_per_million=5.0)
    plan = dict(credentials_verified_on_isolated_server=True, daily_stop_verified=True, reviewed_code_deployed=True,
        license=dict(reference='synthetic-license-record', reviewer='synthetic-reviewer', covered_providers=['alpaca', 'massive_reference'], multi_user_display=True,
                     model_processing=True, cache=True, backup_retention=True, valid_until=(now+timedelta(days=1)).isoformat()),
        pricing=dict(model='synthetic-priced-model', input_usd_per_million='1.25', output_usd_per_million='5.0',
                     reference='https://openai.com/api/pricing/', verified_at=now.isoformat(), reviewer='synthetic-reviewer'),
        max_usd='0.06', max_runs=1, max_model_calls=2)
    return plan, config


def test_ready_probe_budget_is_for_two_calls_not_only_generation():
    plan, config = ready()
    assert not readiness_errors(plan, config, 'http://127.0.0.1:8000')
    plan['max_usd'] = '0.03'
    assert 'TWO_CALL_RESERVATION_EXCEEDS_PROBE_CAP' in readiness_errors(plan, config, 'http://127.0.0.1:8000')


@pytest.mark.parametrize('missing', ['multi_user_display', 'model_processing', 'cache', 'backup_retention'])
def test_each_license_purpose_is_mandatory(missing):
    plan, config = ready(); plan['license'][missing] = False
    assert 'LICENSE_'+missing.upper() in readiness_errors(plan, config, 'http://localhost:8000')


@pytest.mark.parametrize('field,value,code', [
    ('app_env', 'production', 'ISOLATED_TEST_ENV_REQUIRED'),
    ('database_url', 'postgresql+asyncpg://test@127.0.0.1/production', 'DISPOSABLE_TEST_DATABASE_REQUIRED'),
    ('redis_url', 'redis://127.0.0.1/0', 'ISOLATED_REDIS_15_REQUIRED'),
    ('research_mode', 'demo', 'ISOLATED_LIVE_CONFIG_NOT_READY'),
    ('massive_api_key', '', 'ISOLATED_LIVE_CONFIG_NOT_READY'),
    ('research_massive_daily_limit', None, 'REFERENCE_REQUEST_LIMIT_REQUIRED'),
    ('research_input_usd_per_million', None, 'VERIFIED_RATES_AND_SMALL_CAP_REQUIRED'),
    ('research_output_usd_per_million', 999, 'VERIFIED_RATES_AND_SMALL_CAP_REQUIRED'),
    ('sec_user_agent', '', 'SEC_USER_AGENT_REQUIRED'),
])
def test_production_or_mismatched_config_never_qualifies(field, value, code):
    plan, config = ready(); setattr(config, field, value)
    assert code in readiness_errors(plan, config, 'http://127.0.0.1:8000')


@pytest.mark.parametrize('origin', ['https://us.aastock.cloud', 'http://127.0.0.1:8000?token=secret',
                                  'http://user:secret@localhost:8000', 'http://example.org:8000'])
def test_public_or_credential_origins_are_never_used(origin):
    plan, config = ready()
    assert 'ISOLATED_LOOPBACK_ORIGIN_REQUIRED' in readiness_errors(plan, config, origin)


def test_stale_license_and_stale_pricing_are_not_readiness():
    plan, config = ready()
    plan['license']['valid_until'] = '2020-01-01T00:00:00Z'
    plan['pricing']['verified_at'] = '2020-01-01T00:00:00Z'
    errors = readiness_errors(plan, config, 'http://127.0.0.1:8000')
    assert {'LICENSE_VALIDITY_REQUIRED', 'CURRENT_PRICING_REVIEW_REQUIRED'} <= set(errors)


def test_alpaca_license_alone_does_not_cover_reference_metadata():
    plan, config = ready()
    plan['license']['covered_providers'] = ['alpaca']
    assert 'LICENSE_PROVIDER_SCOPE_REQUIRED' in readiness_errors(plan, config, 'http://127.0.0.1:8000')


def test_private_state_is_exclusive_and_owner_only(tmp_path):
    path = tmp_path/'receipt.json'
    private_write(path, {'idempotency_key': 'synthetic'})
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError): private_write(path, {'idempotency_key': 'replacement'})
    assert json.loads(path.read_text())['idempotency_key'] == 'synthetic'


async def test_missing_readiness_sends_no_http_and_creates_no_task(tmp_path, monkeypatch):
    monkeypatch.delenv('US_ACCEPTANCE_BEARER_TOKEN', raising=False)
    args = SimpleNamespace(origin='http://127.0.0.1:8000', execute_live=False, ticker='AAPL', state_file=tmp_path/'receipt.json')
    result = await live_probe(args, {})
    assert result['status'] == 'blocked' and result['real_calls_executed'] is False
    assert 'EXECUTE_LIVE_NOT_REQUESTED' in result['blockers']
    assert not args.state_file.exists()


async def test_uncertain_post_is_not_retried_and_receipt_survives(tmp_path, monkeypatch):
    plan, config = ready()
    for key, value in vars(config).items(): monkeypatch.setattr(settings, key, value)
    monkeypatch.setenv('US_ACCEPTANCE_BEARER_TOKEN', 'synthetic-token-never-output')
    posts = []
    async def handle(request):
        if request.method == 'GET': return httpx.Response(200, json={'mode': 'live'})
        assert request.url.path == '/api/analysis/runs'
        posts.append(request.headers['Idempotency-Key'])
        raise httpx.ReadTimeout('synthetic unknown outcome', request=request)
    original = httpx.AsyncClient
    def client(**kwargs):
        kwargs['transport'] = httpx.MockTransport(handle)
        return original(**kwargs)
    monkeypatch.setattr(httpx, 'AsyncClient', client)
    async def permit(): pass
    monkeypatch.setattr('app.core.database.connect_redis', permit)
    monkeypatch.setattr('app.core.database.close_redis', permit)
    args = SimpleNamespace(origin='http://127.0.0.1:8000', execute_live=True, ticker='AAPL', state_file=tmp_path/'receipt.json')
    with pytest.raises(httpx.ReadTimeout): await live_probe(args, plan)
    assert len(posts) == 1 and json.loads(args.state_file.read_text())['idempotency_key'] == posts[0]
    with pytest.raises(FileExistsError): await live_probe(args, plan)
    assert len(posts) == 1 and 'synthetic-token' not in args.state_file.read_text()
