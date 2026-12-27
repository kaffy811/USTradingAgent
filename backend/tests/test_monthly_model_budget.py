"""Monthly project liability and immutable usage association; no paid HTTP."""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
import copy
import pytest
from sqlalchemy import select
from app.core.config import settings
from app.models.research import ResearchReport
from app.us_research.contracts import ResearchError
from app.us_research.model_budget import month_key, month_committed, actual_cost, validate_usage_link
from app.us_research.repository import now, Repository
from tests.test_research_costs import job_for, journal
from tests.test_integration_demo import integrated


def receipt_call(**overrides):
    c=dict(id='call',day='2026-12-01',billing_month='2026-12',state='settled',
           reserved_micro_usd=10000,actual_micro_usd=150,input_tokens=100,output_tokens=100,
           input_token_limit=10000,output_token_limit=3000,model='synthetic',
           input_usd_per_million='0.1',output_usd_per_million='0.5',
           cached_input_usd_per_million='0.01',provider_request_id='req_test',
           provider_usage={'prompt_tokens':100,'completion_tokens':100})
    c['actual_micro_usd']=60
    return dict(c,**overrides)


def test_utc_month_and_unknown_liability_carry_forward():
    at=datetime.fromisoformat('2027-01-01T00:00:00+00:00')
    assert month_key(at)=='2027-01'
    old=receipt_call()
    unknown=receipt_call(state='reserved',reserved_micro_usd=500)
    held=receipt_call(repair_hold_micro_usd=20)
    assert month_committed([old,unknown,held],at)==520
    with pytest.raises(ValueError): month_key(at.replace(tzinfo=None))


def test_cached_usage_and_write_uncertainty():
    c=receipt_call()
    usage={'prompt_tokens':100,'completion_tokens':100,'prompt_tokens_details':{'cached_tokens':50}}
    assert actual_cost(c,100,100,usage)==56
    usage['prompt_tokens_details']['cache_write_tokens']=1
    with pytest.raises(ValueError): actual_cost(c,100,100,usage)


@pytest.mark.parametrize('mutation',['missing','duplicate','unknown','wrong_model','receipt','amount','tokens'])
def test_readback_rejects_usage_counterexamples(mutation):
    calls=[receipt_call()]
    if mutation=='missing':calls=[]
    elif mutation=='duplicate':calls*=2
    elif mutation=='unknown':calls[0]['state']='reserved'
    elif mutation=='wrong_model':calls[0]['model']='foreign'
    elif mutation=='receipt':calls[0]['provider_request_id']=None
    elif mutation=='amount':calls[0]['actual_micro_usd']=0
    elif mutation=='tokens':calls[0]['provider_usage']['prompt_tokens']=999
    with pytest.raises(ValueError):validate_usage_link(SimpleNamespace(model_version='synthetic',status='completed',token_usage_jsonb={'calls':calls}))


def test_valid_usage_link_and_demo_exemption():
    validate_usage_link(SimpleNamespace(model_version='synthetic',status='completed',token_usage_jsonb={'calls':[receipt_call()]}))
    validate_usage_link(SimpleNamespace(model_version='demo-v1',status='completed',token_usage_jsonb={}))


async def seed(integrated, job, calls):
    async with integrated[3]() as db,db.begin():
        row=await db.get(ResearchReport,job['id']);row.token_usage_jsonb={'calls':calls}


async def test_monthly_limit_includes_old_reports_and_survives_repository_restart(integrated,monkeypatch):
    monkeypatch.setattr(settings,'research_input_usd_per_million',1)
    monkeypatch.setattr(settings,'research_output_usd_per_million',1)
    old,headers=await job_for(integrated)
    day=now().date().replace(day=1).isoformat()
    await seed(integrated,old,[receipt_call(day=day,billing_month=now().strftime('%Y-%m'),actual_micro_usd=50_000_000)])
    job=old
    async with integrated[3]() as db,db.begin():
        row=await db.get(ResearchReport,job['id']);row.created_at=now()-timedelta(days=40)
    restarted=Repository(integrated[3])
    with pytest.raises(ResearchError,match='DAILY_BUDGET_REACHED'):
        await restarted.reserve_model(job['id'],job['token'])
    assert len(await journal(integrated,job))==1


async def test_repair_is_pre_reserved_transferred_and_unused_hold_released(integrated,monkeypatch):
    monkeypatch.setattr(settings,'research_input_usd_per_million',1)
    monkeypatch.setattr(settings,'research_output_usd_per_million',1)
    job,_=await job_for(integrated);repo=integrated[1]
    call=await repo.reserve_model(job['id'],job['token'],input_tokens=100,output_tokens=3000,reserve_repair=True)
    first,=await journal(integrated,job)
    assert first['reserved_micro_usd']==3100 and first['repair_hold_micro_usd']==13000
    await repo.settle_model(job['id'],job['token'],call,100,100)
    await repo.reserve_model(job['id'],job['token'])
    first,second=await journal(integrated,job)
    assert first['repair_hold_micro_usd']==0 and second['reserved_micro_usd']==13000
    await repo.finish(job['id'],job['token'],error='CALL_OUTCOME_UNKNOWN')
    frozen=await journal(integrated,job)
    with pytest.raises(ResearchError,match='LEASE_LOST'):
        await repo.settle_model(job['id'],job['token'],second['id'],1,1)
    assert await journal(integrated,job)==frozen


async def test_unknown_call_cannot_be_repeated(integrated,monkeypatch):
    monkeypatch.setattr(settings,'research_input_usd_per_million',1)
    monkeypatch.setattr(settings,'research_output_usd_per_million',1)
    job,_=await job_for(integrated);repo=integrated[1]
    await repo.reserve_model(job['id'],job['token'])
    with pytest.raises(ResearchError,match='CALL_OUTCOME_UNKNOWN'):
        await repo.reserve_model(job['id'],job['token'])
    assert len(await journal(integrated,job))==1


async def test_cleanup_preserves_orphan_cost_metadata(integrated,monkeypatch):
    job,_=await job_for(integrated)
    monkeypatch.setattr(settings,'research_input_usd_per_million',1)
    monkeypatch.setattr(settings,'research_output_usd_per_million',1)
    repo=integrated[1];await repo.reserve_model(job['id'],job['token'])
    await repo.finish(job['id'],job['token'],error='CALL_OUTCOME_UNKNOWN')
    async with integrated[3]() as db,db.begin():
        from app.models.research import AnalysisRun
        from sqlalchemy import delete
        await db.execute(delete(AnalysisRun).where(AnalysisRun.report_id==job['id']))
        row=await db.get(ResearchReport,job['id']);row.created_at=now()-timedelta(days=40);row.retain_until=now()-timedelta(days=35)
    await repo.cleanup()
    assert len(await journal(integrated,job))==1


async def test_native_candidate_request_and_raw_usage(monkeypatch):
    import httpx
    from tests.test_model_policy import offline_model, evidence
    from app.us_research.demo import DemoModel
    security,modules,snapshot=await evidence()
    payload=await DemoModel().generate(snapshot)
    import json
    response=httpx.Response(200,headers={'x-request-id':'req_test'},json={
        'model':'gpt-6-luna','choices':[{'message':{'content':json.dumps(payload)},'finish_reason':'stop'}],
        'usage':{'prompt_tokens':100,'completion_tokens':100,'prompt_tokens_details':{'cached_tokens':20}}})
    model,requests,ledger=offline_model(monkeypatch,[response])
    monkeypatch.setattr(settings,'research_llm_model','gpt-6-luna')
    monkeypatch.setattr(settings,'research_input_usd_per_million',.1)
    monkeypatch.setattr(settings,'research_output_usd_per_million',.5)
    monkeypatch.setattr(settings,'research_cached_input_usd_per_million',.01)
    monkeypatch.setattr(settings,'research_input_reserve_usd_per_million',.25)
    await model.generate(snapshot)
    assert requests[0]['store'] is False and requests[0]['service_tier']=='default'
    assert requests[0]['reasoning_effort']=='none' and 'tools' not in requests[0]
    assert ledger.calls[0]['reserve_repair'] is True
    assert ledger.settled[0][-1]['provider_usage']==response.json()['usage']


async def test_successful_readback_checks_link_before_report_or_evidence(integrated,monkeypatch):
    from app.us_research.worker import run_job
    from app.models.research import AnalysisRun
    job,headers=await job_for(integrated);repo=integrated[1]
    await run_job(job,repo)
    async with integrated[3]() as db,db.begin():
        row=await db.get(ResearchReport,job['id'])
        assert row.status in ('completed','partial')
        row.model_version='synthetic'
        row.token_usage_jsonb={'calls':[receipt_call()]}
        run=await db.scalar(select(AnalysisRun).where(AnalysisRun.report_id==row.id))
        uid,rid=run.user_id,run.id
    assert (await repo.read_run(uid,rid))['report'] is not None
    async with integrated[3]() as db,db.begin():
        row=await db.get(ResearchReport,job['id']);c=receipt_call();c['provider_usage']['prompt_tokens']=999
        row.token_usage_jsonb={'calls':[c]}
    with pytest.raises(ResearchError,match='REPORT_INVALID'):await repo.read_run(uid,rid)


async def test_missing_usage_does_not_trigger_repair(monkeypatch):
    import httpx
    from tests.test_model_policy import offline_model, evidence, run_model
    security,modules,snapshot=await evidence()
    response=httpx.Response(200,json={'choices':[{'message':{'content':'invalid json'}}]})
    model,requests,ledger=offline_model(monkeypatch,[response])
    with pytest.raises(ResearchError,match='MODEL_USAGE_INVALID'):
        await run_model(model,security,modules)
    assert len(requests)==len(ledger.calls)==1 and not ledger.settled


async def test_terminal_record_rejects_all_worker_writes(integrated,monkeypatch):
    job,_=await job_for(integrated);repo=integrated[1]
    monkeypatch.setattr(settings,'research_input_usd_per_million',1)
    monkeypatch.setattr(settings,'research_output_usd_per_million',1)
    await repo.finish(job['id'],job['token'],error='OUTPUT_INVALID')
    operations=[lambda:repo.stage(job['id'],job['token'],'analyzing'),
                lambda:repo.record_context(job['id'],job['token'],{}),
                lambda:repo.reserve_model(job['id'],job['token']),
                lambda:repo.snapshot(job['id'],job['token'],{},'invalid'),
                lambda:repo.finish(job['id'],job['token'],error='different')]
    for operation in operations:
        with pytest.raises(ResearchError,match='LEASE_LOST'): await operation()
    async with integrated[3]() as db:
        row=await db.get(ResearchReport,job['id'])
        assert row.status=='failed' and row.error_code=='OUTPUT_INVALID'
