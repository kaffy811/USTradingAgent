"""Regression checks at the HTTP, model and durable publication boundaries."""
import copy
import json
from pathlib import Path
import uuid

import pytest
from jsonschema.exceptions import ValidationError
from sqlalchemy import select

from app.models.research import ResearchReport
from app.us_research.agent import validate_model
from app.us_research.contracts import ResearchError, STAGES
from app.us_research.demo import DemoModel, DemoTools
from app.us_research.report_validation import (
    CHAPTERS, SCHEMA, public_report, strict_json_loads, validate_model_shape, validate_report,
)
from app.us_research.worker import run_job
from tests.test_integration_demo import integrated, sign_in
from tests.test_tools_agent import perform


def test_runtime_schema_is_the_frozen_canonical_schema():
    root = Path(__file__).resolve().parents[2]
    canonical = root / 'report.schema.json'
    if canonical.exists():  # Docker's backend-only build uses the packaged copy.
        assert json.loads(canonical.read_text()) == SCHEMA


@pytest.fixture
async def report():
    value, _, _ = await perform()
    return value


async def test_complete_public_report_has_exactly_sixteen_fields(report):
    validate_report(report)
    assert set(report) == set(SCHEMA['required']) and len(report) == 16
    assert set(report['security']) == {'id', 'ticker', 'name', 'exchange', 'currency'}
    assert set(report['quote']) == {'price', 'as_of', 'delay_seconds', 'price_type', 'source_id'}
    assert report['source_status']['identity'] == 'ok'


@pytest.mark.parametrize('change', [
    lambda r: r.update(is_demo=True),
    lambda r: r['quote'].update(price='100'),
    lambda r: r['quote'].update(price=True),
    lambda r: r['quote'].update(price=float('nan')),
    lambda r: r['quote'].update(as_of='2026-02-30T12:00:00Z'),
    lambda r: r['security'].update(currency='EUR'),
    lambda r: r['sources'].append(copy.deepcopy(r['sources'][0])),
    lambda r: r['sources'][0].update(url='https://example.org/data?api_key=secret'),
    lambda r: r['metrics'].append(copy.deepcopy(r['metrics'][0])),
    lambda r: r['price_bars'].reverse(),
    lambda r: r['price_bars'][0].update(high=1),
    lambda r: r['summary'].update(headline='\ud800'),
    lambda r: r['summary']['key_points'][0].update(evidence_ids=['unknown']),
    lambda r: r['sections']['fundamentals'].update(evidence_ids=[]),
    lambda r: r.update(generated_at='2020-01-01T00:00:00Z'),
    lambda r: r.update(status='partial'),
])
async def test_public_validation_rejects_invalid_reports(report, change):
    change(report)
    with pytest.raises((ValueError, ValidationError)):
        validate_report(report)


@pytest.mark.parametrize('text,valid', [('😀' * 500, True), ('😀' * 501, False), ('', False), ('e\u0301' * 251, False)])
async def test_model_decoded_unicode_limits(text, valid):
    value = await DemoModel().generate({})
    value['sections']['risks']['markdown'] = text
    if valid:
        validate_model_shape(value)
    else:
        with pytest.raises((ValueError, ValidationError)):
            validate_model_shape(value)


@pytest.mark.parametrize('value', ['{"x":NaN}', '{"x":Infinity}', '{"x":1,"x":2}'])
def test_model_json_parser_rejects_non_json_numbers_and_duplicate_keys(value):
    with pytest.raises(ValueError):
        strict_json_loads(value)


async def test_derived_metric_requires_all_underlying_evidence():
    snapshot = {'sources': [{'id': 'one'}, {'id': 'two'}], 'metrics': [
        {'metric_id': 'profit_margin', 'value': 0.1, 'status': 'ok',
         'source_id': 'one', 'evidence_ids': ['one', 'two']}]}
    model = await DemoModel().generate({})
    model['summary']['key_points'] = []
    for part in model['sections'].values():
        part.update(markdown='资料不足，无法判断。',evidence_ids=[], metric_refs=[])
    model['sections']['fundamentals']['markdown']='可依据已披露指标观察盈利结构。'
    model['sections']['fundamentals'].update(evidence_ids=['one'], metric_refs=['profit_margin'])
    with pytest.raises(ValueError, match='lacks evidence'):
        validate_model(model, snapshot)
    model['sections']['fundamentals']['evidence_ids'].append('two')
    validate_model(model, snapshot)
    snapshot['metrics'][0]['status'] = 'stale'
    with pytest.raises(ValueError):
        validate_model(model, snapshot)


async def test_duplicate_model_reference_repairs_only_once():
    class Duplicate(DemoModel):
        async def generate(self, snapshot, repair=False):
            result = await super().generate(snapshot, repair)
            result['sections']['fundamentals']['metric_refs'] *= 2
            return result
    model = Duplicate()
    with pytest.raises(ResearchError, match='OUTPUT_INVALID'):
        await perform(model=model)
    assert model.calls == 2


async def test_stale_bars_are_removed_before_computation():
    class StaleBars(DemoTools):
        async def fetch(self, security, cutoff):
            modules = await super().fetch(security, cutoff)
            modules['bars'].status = 'stale'
            modules['bars'].reason_code = 'STALE_BARS'
            return modules
    class AvailableEvidenceModel(DemoModel):
        async def generate(self, snapshot, repair=False):
            value = await super().generate(snapshot, repair)
            value['sections']['price_context']['evidence_ids'] = ['quote']
            return value
    value, _, _ = await perform(tools=StaleBars(), model=AvailableEvidenceModel())
    assert value['status'] == 'partial' and value['price_bars'] == []
    change=next(m for m in value['metrics'] if m['metric_id']=='price_change')
    assert change['value'] is None and change['status']=='missing'


async def test_full_validation_failure_never_publishes_or_settles(integrated, monkeypatch):
    client, repo, sender, sessions = integrated
    headers = await sign_in(client, sender)
    headers['Idempotency-Key'] = str(uuid.uuid4())
    run = (await client.post('/api/analysis/runs', headers=headers,
        json={'ticker': 'AAPL', 'disclaimer_version': '2026_11_v1'})).json()
    original = DemoTools.fetch
    async def malformed(self, security, cutoff):
        modules = await original(self, security, cutoff)
        modules['quote'].data['price'] = True  # Never coerce bool into a price.
        return modules
    monkeypatch.setattr(DemoTools, 'fetch', malformed)
    emitted = []
    async def publish(rid, event, data): emitted.append(event)
    monkeypatch.setattr('app.us_research.worker.publish', publish)
    await run_job(await repo.claim(), repo)
    state = await repo.read_run(uuid.UUID((await client.get('/api/v1/auth/me', headers=headers)).json()['id']), uuid.UUID(run['run_id']))
    assert state['status'] == 'failed' and state['report'] is None
    assert state['quota_remaining'] == 3
    assert not {'section_ready', 'report_ready'} & set(emitted)


async def test_http_report_legacy_projection_and_immutable_storage(integrated):
    client, repo, sender, sessions = integrated
    headers = await sign_in(client, sender)
    headers['Idempotency-Key'] = str(uuid.uuid4())
    run = (await client.post('/api/analysis/runs', headers=headers,
        json={'ticker': 'AAPL', 'disclaimer_version': '2026_11_v1'})).json()
    await run_job(await repo.claim(), repo)
    async with sessions() as db, db.begin():
        row = await db.get(ResearchReport, uuid.UUID(run['report_id']))
        legacy = copy.deepcopy(row.report_jsonb)
        legacy.update(is_demo=True, cache_valid_until=row.data_snapshot_jsonb['cache_valid_until'])
        legacy['security'] = row.data_snapshot_jsonb['security']
        legacy['quote'] = row.data_snapshot_jsonb['quote']
        legacy['metrics'] = row.data_snapshot_jsonb['metrics']
        legacy['source_status'].pop('identity')
        row.report_jsonb = legacy
    response = await client.get('/api/reports/' + run['report_id'], headers=headers)
    assert response.status_code == 200
    validate_report(response.json())
    state = (await client.get('/api/analysis/runs/' + run['run_id'], headers=headers)).json()
    assert state['is_demo'] and state['snapshot']['quote']['session_label']
    assert state['report'] == response.json()
    async with sessions() as db:
        row = await db.get(ResearchReport, uuid.UUID(run['report_id']))
        assert row.report_jsonb == legacy  # Projection does not rewrite old content.


async def test_worker_sse_order_matches_committed_report(integrated, monkeypatch):
    from app.core import database
    client, repo, sender, sessions = integrated
    headers = await sign_in(client, sender)
    headers['Idempotency-Key'] = str(uuid.uuid4())
    run = (await client.post('/api/analysis/runs', headers=headers,
        json={'ticker': 'AAPL', 'disclaimer_version': '2026_11_v1'})).json()
    entries = []
    async def xadd(key, fields, **kw):
        if fields['event'] in {'section_ready', 'report_ready'}:
            async with sessions() as db:
                stored = await db.get(ResearchReport, uuid.UUID(run['report_id']))
                assert stored.status == 'completed' and stored.report_jsonb is not None
                validate_report(stored.report_jsonb)
        eid = f'{len(entries) + 1}-0'
        entries.append((eid, fields))
        return eid
    async def xread(streams, **kw):
        cursor = next(iter(streams.values()))
        values = [entry for entry in entries if int(entry[0].split('-')[0]) > int(cursor.split('-')[0])]
        return [(next(iter(streams)), values)] if values else []
    monkeypatch.setattr(database._redis_client, 'xadd', xadd)
    monkeypatch.setattr(database._redis_client, 'xread', xread)
    await run_job(await repo.claim(), repo)
    response = await client.get('/api/analysis/runs/' + run['run_id'] + '/events', headers=headers)
    assert response.headers['content-type'].startswith('text/event-stream')
    assert response.headers['cache-control'] == 'no-store'
    frames = [frame for frame in response.text.split('\n\n') if frame.startswith('id: ')]
    decoded = []
    for frame in frames:
        lines = dict(line.split(': ', 1) for line in frame.splitlines())
        payload = json.loads(lines['data'])
        assert set(('id', 'event', 'data')) <= lines.keys()
        assert payload['report_id'] == run['report_id']
        if lines['event'] in STAGES:
            assert payload['message'] == STAGES[lines['event']]
        decoded.append((lines, payload))
    assert [p['sequence'] for _, p in decoded] == list(range(1, len(decoded) + 1))
    assert [p['chapter'] for line, p in decoded if line['event'] == 'section_ready'] == list(CHAPTERS)
    replay = await client.get('/api/analysis/runs/' + run['run_id'] + '/events?after_event_id=' + decoded[0][0]['id'], headers=headers)
    assert '\nid: ' + decoded[0][0]['id'] + '\n' not in replay.text


async def test_transport_and_cache_expiry_do_not_change_evidence_key():
    from app.us_research.agent import analyze
    security = await DemoTools().resolve_security('AAPL')
    security['id'] = str(uuid.uuid4())
    keys = []
    async def save(snapshot, key): keys.append(key)
    async def ignore(*args): pass
    for _ in range(2):
        await analyze(security, DemoTools(), DemoModel(), ignore, ignore, save, uuid.uuid4(), is_demo=True)
    assert keys[0] == keys[1]


@pytest.mark.parametrize('ticker,code,message', [
    ('', 'TICKER_REQUIRED', '请输入美股代码，例如 AAPL 或 NVDA。'),
    ('0700.HK', 'UNSUPPORTED_MARKET', '首版仅支持美国交易所挂牌股票，请输入美股代码。'),
    ('A' * 129, 'INVALID_TICKER_FORMAT', '代码格式不正确。请输入 AAPL、NVDA 或 BRK.B 这类代码。'),
])
async def test_frozen_ticker_error_messages_at_http_boundary(integrated, ticker, code, message):
    client, repo, sender, sessions = integrated
    headers = await sign_in(client, sender)
    headers['Idempotency-Key'] = str(uuid.uuid4())
    response = await client.post('/api/analysis/runs', headers=headers,
        json={'ticker': ticker, 'disclaimer_version': '2026_11_v1'})
    assert response.status_code == 422
    assert response.json()['error']['code'] == code
    assert response.json()['error']['message'] == message
