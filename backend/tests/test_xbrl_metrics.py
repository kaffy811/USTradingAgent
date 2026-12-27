import copy
from datetime import datetime

import pytest
from jsonschema.exceptions import ValidationError as SchemaValidationError

from app.us_research.adapters.sec import parse_facts
from app.us_research.adapters.calendar import sessions
from app.us_research.metrics import compute_metrics, compute_trend
from app.us_research.report_validation import project_report, validate_model_shape, validate_report
from app.us_research.demo import DemoTools
from tests.data_helpers import ACC, CUTOFF, UTC, companyfacts, concept, fact, filing
from tests.test_tools_agent import perform


def revenue(data, docs=None, cutoff=CUTOFF):
    return parse_facts(data, docs or [filing()], '0000000001', cutoff)['metrics'][0]


def test_fallback_priority_is_stable_for_same_period_and_revision():
    tags = {'SalesRevenueNet': concept(fact(300)), 'Revenues': concept(fact(200)),
            'RevenueFromContractWithCustomerExcludingAssessedTax': concept(fact(100))}
    assert revenue(companyfacts(tags))['value'] == 100
    del tags['RevenueFromContractWithCustomerExcludingAssessedTax']
    assert revenue(companyfacts(tags))['value'] == 200


def test_revision_selected_only_for_identical_period_and_known_at_cutoff():
    amendment = '0000000001-26-000002'
    docs = [filing(), filing(accession=amendment, stamp='2026-11-15T12:00:00+00:00', form='10-Q/A')]
    data = companyfacts({'Revenues': concept(fact(100), fact(110, accession=amendment, form='10-Q/A'))})
    assert revenue(data, docs, datetime(2026, 11, 10, tzinfo=UTC))['value'] == 100
    assert revenue(data, docs)['value'] == 110
    data['facts']['us-gaap']['Revenues']['units']['USD'][1]['start'] = '2026-01-01'
    assert revenue(data, docs)['period']['basis'] == 'Q'
    assert revenue(data, docs)['value'] == 100


@pytest.mark.parametrize('start,end,form,basis', [
    ('2026-07-01', '2026-09-30', '10-Q', 'Q'),
    ('2026-01-01', '2026-09-30', '10-Q', 'YTD'),
    ('2025-01-01', '2025-12-31', '10-K', 'FY'),
    ('2026-10-01', '2026-09-30', '10-Q', None),
    ('2026-09-29', '2026-09-30', '10-Q', None),
])
def test_period_classification_and_invalid_stubs(start, end, form, basis):
    metric = revenue(companyfacts({'Revenues': concept(fact(start=start, end=end, form=form))}), [filing(form=form)])
    assert (metric['period'] or {}).get('basis') == basis
    if basis is None: assert metric['value'] is None


def test_currency_and_custom_tags_never_substituted():
    data = companyfacts({'Revenues': concept(fact(), unit='EUR')})
    data['facts']['custom'] = {'Revenues': concept(fact(999))}
    assert revenue(data)['value'] is None
    data['facts']['us-gaap']['Revenues'] = concept(fact(0))
    assert revenue(data)['value'] == 0


def test_8k_facts_and_instant_durations_are_not_financial_evidence():
    data = companyfacts({'Revenues': concept(fact(form='8-K')),
                         'CashAndCashEquivalentsAtCarryingValue': concept(fact())})
    metrics = parse_facts(data, [filing(form='8-K')], '0000000001', CUTOFF)['metrics']
    assert all(metric['value'] is None for metric in metrics)
    data['facts']['us-gaap']['CashAndCashEquivalentsAtCarryingValue'] = concept(fact(start=None))
    metrics = parse_facts(data, [filing()], '0000000001', CUTOFF)['metrics']
    assert next(m for m in metrics if m['metric_id'] == 'cash')['period']['basis'] == 'instant'


@pytest.mark.parametrize('value', [True, float('nan'), float('inf'), '100'])
def test_invalid_numeric_facts_never_reach_calculation(value):
    assert revenue(companyfacts({'Revenues': concept(fact(value))}))['value'] is None


def test_ambiguous_facts_and_wrong_issuer_fail_safely():
    assert revenue(companyfacts({'Revenues': concept(fact(100), fact(200))}))['value'] is None
    data = companyfacts({}); data['cik'] = 2
    with pytest.raises(ValueError, match='issuer'):
        revenue(data)


def raw_metric(key, value=100, unit='USD', basis='Q'):
    return {'metric_id': key, 'value': value, 'unit': unit, 'period': {'start': '2026-07-01', 'end': '2026-09-30', 'basis': basis},
            'as_of': '2026-11-01T12:00:00+00:00', 'status': 'ok', 'source_id': 's_'+key}


@pytest.mark.parametrize('profit_change,revenue_value', [({'unit': 'EUR'}, 100), ({'period': {'start': '2026-01-01', 'end': '2026-09-30', 'basis': 'YTD'}}, 100), ({}, 0)])
def test_profit_margin_no_currency_or_period_mixing_and_zero_denominator(profit_change, revenue_value):
    inputs = [raw_metric('revenue', revenue_value), {**raw_metric('net_income', 10), **profit_change}]
    before = copy.deepcopy(inputs)
    metrics = compute_metrics(inputs, None, [])
    margin = next(m for m in metrics if m['metric_id'] == 'profit_margin')
    assert margin['value'] is None and margin['status'] == 'missing' and inputs == before
    assert len(metrics) == 7


def test_valid_margin_has_complete_sorted_evidence():
    metrics = compute_metrics([raw_metric('revenue'), raw_metric('net_income', 10)], None, [])
    margin = next(m for m in metrics if m['metric_id'] == 'profit_margin')
    assert margin['value'] == 0.1 and margin['evidence_ids'] == ['s_net_income', 's_revenue']


def test_price_change_requires_actual_previous_exchange_session():
    quote = {'price': 100, 'session': '2026-11-30', 'as_of': CUTOFF.isoformat(), 'currency': 'USD', 'adjustment': 'split_adjusted'}
    metrics = compute_metrics([], quote, [{'time': '2026-11-25', 'close': 80}])
    assert metrics[-1]['value'] is None
    metrics = compute_metrics([], quote, [{'time': '2026-11-27', 'close': 80}])
    assert metrics[-1]['value'] == 0.25
    assert metrics[-1]['period']['start'] == '2026-11-27'
    assert compute_metrics([], {**quote, 'adjustment': 'unadjusted'}, [{'time': '2026-11-27', 'close': 80}])[-1]['value'] is None


def test_simple_trend_is_internal_contiguous_calendar_evidence():
    schedule = sessions(CUTOFF)
    days = [d for d, _, c in schedule if c <= CUTOFF][-5:]
    bars = [{'time': day, 'close': 100+index} for index, day in enumerate(days)]
    trend = compute_trend(bars, CUTOFF)
    assert trend['direction'] == 'up' and trend['evidence_ids'] == ['bars'] and 'metric_id' not in trend
    assert compute_trend(bars[1:], CUTOFF)['direction'] is None


async def test_derived_null_does_not_fabricate_financial_gap():
    report, _, _ = await perform()
    for metric in report['metrics']:
        if metric['metric_id'] in {'profit_margin', 'price_change'}:
            metric.update(status='missing', value=None, period=None, as_of=None, source_id=None)
    assert report['status'] == 'completed' and report['data_gaps'] == []
    validate_report(report)
    report['metrics'][0].update(status='missing', value=None, period=None, as_of=None, source_id=None)
    with pytest.raises((ValueError, SchemaValidationError)):
        validate_report(report)


@pytest.mark.parametrize('case', ['zero_revenue', 'no_previous_session'])
async def test_noncomputable_derived_metric_through_real_report_pipeline(case):
    class Inputs(DemoTools):
        async def fetch(self, security, cutoff):
            modules=await super().fetch(security,cutoff)
            if case=='zero_revenue':
                modules['fundamentals'].data['metrics'][0]['value']=0
            else:
                modules['bars'].data['bars']=[bar for bar in modules['bars'].data['bars'] if bar['time']=='2026-11-20']
            return modules
    report,_,_=await perform(tools=Inputs())
    key='profit_margin' if case=='zero_revenue' else 'price_change'
    metric=next(m for m in report['metrics'] if m['metric_id']==key)
    assert metric['value'] is None and metric['status']=='missing'
    assert report['status']=='completed' and report['data_gaps']==[]


@pytest.mark.parametrize('headline', ['股价为100美元', '上涨百分之二十', '收入翻倍', '盈利一亿美元', '股价上涨２０％', '上涨二十个百分点', 'Up ten percent', 'Revenue doubled'])
async def test_headline_has_no_quantitative_claim(headline):
    report, _, _ = await perform()
    report['summary']['headline'] = headline
    with pytest.raises(ValueError, match='qualitative'):
        validate_report(report)


async def test_internal_trend_is_sent_to_mock_llm_without_public_metric_extension(monkeypatch):
    import json
    import httpx
    from app.core.config import settings
    from app.us_research.agent import NativeModel
    async def permit():pass
    monkeypatch.setattr('app.us_research.cache.require_redis',permit)
    monkeypatch.setattr(settings,'research_llm_api_key','offline-placeholder')
    monkeypatch.setattr(settings,'research_llm_model','offline-model')
    requests=[]
    def handle(request):
        payload=json.loads(request.content)
        requests.append(payload)
        context=json.loads(payload['messages'][1]['content'])
        assert context['price_trend']['direction']=='up'
        assert '纯定性概括' in payload['messages'][0]['content']
        assert payload['max_completion_tokens']==3000 and 'tools' not in payload
        return httpx.Response(200,json={'choices':[{'message':{'content':'{}'}}],
            'usage':{'prompt_tokens':100,'completion_tokens':100}})
    client_type=httpx.AsyncClient
    monkeypatch.setattr(httpx,'AsyncClient',lambda **kwargs:client_type(transport=httpx.MockTransport(handle),**kwargs))
    class Budget:
        calls=0
        async def record_context(self,*args):assert args[2]['input_token_bound']<=10000
        async def reserve_model(self,*args,**kwargs):
            assert kwargs['input_tokens']<=10000 and kwargs['output_tokens']==3000
            self.calls+=1;return 'offline-call'
        async def settle_model(self,*args):
            assert args[3:5]==(100,100) and args[-1]['provider_usage']['prompt_tokens']==100
    budget=Budget()
    snapshot={'metrics':[],'sources':[{'id':'bars','provider':'Demo','url':None,'as_of':CUTOFF.isoformat()}],
              'price_trend':{'status':'ok','direction':'up','evidence_ids':['bars']}}
    assert await NativeModel(budget,'r','lease').generate(snapshot)=={}
    assert budget.calls==len(requests)==1 and snapshot['metrics']==[]
