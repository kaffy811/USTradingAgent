"""One integrated generation, one targeted repair, no unvalidated publication."""
import asyncio
import copy
import json
import time
from datetime import datetime, timezone

import httpx
from jsonschema.exceptions import ValidationError as SchemaValidationError

from app.core.config import settings
from app.us_research.contracts import DISCLAIMER, DISCLAIMER_VERSION, ModelReport, ResearchError
from app.us_research.demo import DEMO_AS_OF
from app.us_research.context_builder import (build_snapshot, degradation_error, apply_placeholders,
    build_model_context, report_evidence_hash, valid_identity)
from app.us_research.adapters.common import utc
from app.us_research.adapters.common import evidence_hash
from app.us_research.prompts import SYSTEM_PROMPT, REPAIR_PROMPT
from app.us_research.report_validation import (CHAPTERS, ModelValidationError, issue, project_report,
    strict_json_loads, validate_model_output, validate_report, validation_errors)


def validate_model(payload, snapshot, *, context_scope=None):
    return validate_model_output(payload, snapshot, context_scope=context_scope)


def model_schema():
    # Provider schema retains the original structure. Titles are UI annotations,
    # not constraints, and waste repair budget. Canonical validation stays stricter.
    def compact(value):
        if isinstance(value, dict):
            return {k: compact(v) for k, v in value.items() if k != 'title'}
        if isinstance(value, list):
            return [compact(v) for v in value]
        return value
    return compact(ModelReport.model_json_schema())


class NativeModel:
    def __init__(self, repo, rid, token):
        self.repo, self.rid, self.token = repo, rid, token
        self.calls = 0
        self.repair_requested = False
        self.last_raw_output = None
        self.parse_errors = []
        self.last_context_scope = None
        self.snapshot_fingerprint = None

    async def generate(self, snapshot, repair=False):
        if repair:
            raise ResearchError('MODEL_REPAIR_CONTEXT_REQUIRED', '结构修复缺少定向上下文。', 503, False)
        if self.calls or self.repair_requested:
            raise ResearchError('MODEL_ATTEMPTS_EXHAUSTED', '模型调用次数已用完。', 503, False)
        return await self._request(snapshot)

    async def repair(self, snapshot, previous_raw, errors):
        if self.calls != 1 or self.repair_requested:
            raise ResearchError('MODEL_ATTEMPTS_EXHAUSTED', '模型调用次数已用完。', 503, False)
        if (not isinstance(previous_raw, str) or not errors or previous_raw!=self.last_raw_output
                or evidence_hash(snapshot)!=self.snapshot_fingerprint):
            raise ResearchError('MODEL_REPAIR_CONTEXT_REQUIRED', '结构修复缺少定向上下文。', 503, False)
        self.repair_requested = True
        return await self._request(snapshot, {'previous_raw_output': previous_raw, 'validation_errors': errors})

    async def _request(self, snapshot, repair_context=None):
        from app.us_research.cache import require_redis
        await require_redis()
        if not settings.research_llm_api_key or not settings.research_llm_model:
            raise ResearchError('MODEL_NOT_CONFIGURED', '模型接入尚未配置。', 503, False)
        if settings.research_llm_model=='gpt-6-luna':
            if (settings.research_input_usd_per_million!=.10
                    or settings.research_output_usd_per_million!=.50
                    or settings.research_cached_input_usd_per_million!=.01
                    or settings.research_input_reserve_usd_per_million is None
                    or settings.research_input_reserve_usd_per_million<.25):
                raise ResearchError('MODEL_RATE_REQUIRED','首发候选模型费率尚未核实。',503,False)
        repairing = repair_context is not None
        if not repairing:self.snapshot_fingerprint=evidence_hash(snapshot)
        system = SYSTEM_PROMPT + ('\n' + REPAIR_PROMPT if repairing else '')
        schema = model_schema()
        try:
            data, user, budget = build_model_context(snapshot, system, schema, repair_context=repair_context)
        except ResearchError as exc:
            if repairing and exc.code == 'INPUT_TOO_LARGE':
                raise ResearchError('REPAIR_INPUT_TOO_LARGE', '结构修复资料超过输入预算。', 503, False) from None
            raise
        except ValueError:
            raise ResearchError('REPAIR_INPUT_INVALID' if repairing else 'CONTEXT_INVALID',
                                '模型上下文未通过校验。', 503, False) from None
        self.last_context_scope = copy.deepcopy(data['context_scope'])
        await self.repo.record_context(self.rid, self.token, budget)
        call_id = await self.repo.reserve_model(self.rid, self.token,
            input_tokens=budget['input_token_bound'], output_tokens=3000, reserve_repair=not repairing)
        self.calls += 1  # Unknown network outcomes still consume an invocation.
        async with httpx.AsyncClient(timeout=15 if repairing else 70) as client:
            try:
                response = await client.post('https://api.openai.com/v1/chat/completions',
                    headers={'Authorization': f'Bearer {settings.research_llm_api_key}'},
                    json={'model': settings.research_llm_model,
                          'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
                          'max_completion_tokens': 3000, 'store': False,
                          **({'reasoning_effort':'none','service_tier':'default'} if settings.research_llm_model=='gpt-6-luna' else {}),
                          'response_format': {'type': 'json_schema', 'json_schema': {
                              'name': 'research', 'strict': True, 'schema': schema}}})
                response.raise_for_status()
                envelope = strict_json_loads(response.text)
                if not isinstance(envelope,dict):raise ValueError('Invalid response envelope')
            except (httpx.HTTPError, ValueError):
                raise ResearchError('MODEL_UNAVAILABLE', 'AI 分析暂未完成，已获取的数据仍可查看。') from None
        try:
            choice = envelope['choices'][0]
            raw = choice['message']['content']
            if not isinstance(raw, str):
                raise ValueError()
        except (KeyError, IndexError, TypeError, ValueError):
            raise ResearchError('MODEL_UNAVAILABLE', 'AI 分析暂未完成，已获取的数据仍可查看。') from None
        if settings.research_llm_model=='gpt-6-luna' and (envelope.get('model')!='gpt-6-luna' or not response.headers.get('x-request-id')):
            raise ResearchError('MODEL_USAGE_INVALID','模型回执未能关联，需核对账单。',503,False)
        usage = envelope.get('usage')
        if usage is None:
            raise ResearchError('MODEL_USAGE_INVALID','模型费用缺少用量依据，需核对账单。',503,False)
        if usage is not None:
            if (not isinstance(usage,dict) or type(usage.get('prompt_tokens')) is not int
                    or type(usage.get('completion_tokens')) is not int
                    or not 0<=usage['prompt_tokens']<=budget['input_token_bound']
                    or not 0<=usage['completion_tokens']<=3000):
                raise ResearchError('MODEL_USAGE_INVALID','模型用量超出已预留边界，需核对账单。',503,False)
            await self.repo.settle_model(self.rid, self.token, call_id, usage['prompt_tokens'], usage['completion_tokens'],
                {'provider_request_id':response.headers.get('x-request-id'), 'response_model':envelope.get('model'), 'provider_usage':copy.deepcopy(usage)})
        self.last_raw_output = raw  # Memory only; never log, store or emit this field.
        self.parse_errors = []
        try:
            payload = strict_json_loads(raw)
        except ValueError as exc:
            code = ('DUPLICATE_JSON_KEY' if str(exc) == 'Duplicate JSON key' else
                    'NON_FINITE_JSON' if str(exc) == 'Non-finite JSON constant' else 'INVALID_JSON')
            self.parse_errors = [issue(code, [], 'Return one strict JSON object without duplicate keys or non-finite values')]
            return {}
        if choice.get('finish_reason') == 'length':
            self.parse_errors = [issue('TRUNCATED_MODEL_OUTPUT', [], 'Complete the JSON within the output budget')]
        return payload


async def analyze(security, tools, model, emit, persist, save_snapshot, report_id, *,
                  is_demo=False, analysis_as_of=None, deadline=None):
    total_remaining = 120 if deadline is None else min(120, max(0, (utc(deadline)-datetime.now(timezone.utc)).total_seconds()))
    end = time.monotonic() + total_remaining
    as_of = utc(analysis_as_of) if analysis_as_of is not None else DEMO_AS_OF if is_demo else datetime.now(timezone.utc)
    if not valid_identity(security):
        raise ResearchError('IDENTITY_UNAVAILABLE', '股票代码校验服务暂时不可用，请稍后重试。')
    await emit('fetching', None)
    modules = await tools.fetch(security, as_of)
    snapshot = build_snapshot(security, modules, as_of, is_demo=is_demo)
    statuses = snapshot['source_status']
    await emit('fetching', statuses)
    session = (snapshot['quote'] or {}).get('session', 'none')
    key = f'report:v1:{security["id"]}:{session}:{int(as_of.timestamp())//900}:{report_evidence_hash(snapshot)}:{"demo-v1" if is_demo else settings.research_llm_model}:{settings.research_prompt_version}:{settings.research_schema_version}'
    merged = await save_snapshot(snapshot, key)
    if merged:
        return {'merged_into': str(merged)}
    error = degradation_error(snapshot)
    if error:
        raise error
    await emit('analyzing', statuses)
    previous_raw, errors = None, None
    for attempt in range(2):
        remaining = end-time.monotonic()
        if remaining <= 0:
            raise ResearchError('MODEL_TIMEOUT', 'AI 分析暂未完成，已获取的数据仍可查看。')
        try:
            async with asyncio.timeout(min(15 if attempt else 70, remaining)):
                payload = (await model.repair(snapshot, previous_raw, errors) if attempt
                           else await model.generate(snapshot))
            await emit('validating', statuses)
            if getattr(model, 'parse_errors', []):
                raise ModelValidationError(model.parse_errors)
            output = validate_model(payload, snapshot, context_scope=getattr(model, 'last_context_scope', None))
            output = apply_placeholders(output, snapshot)
            report = project_report({**snapshot, **output, 'schema_version': settings.research_schema_version,
                'report_id': str(report_id), 'generated_at': datetime.now(timezone.utc).isoformat(),
                'status': 'partial' if snapshot['data_gaps'] else 'completed',
                'disclaimer_version': DISCLAIMER_VERSION, 'disclaimer_text': DISCLAIMER})
            validate_report(report, snapshot)
            break
        except (SchemaValidationError, ValueError) as exc:
            if attempt:
                raise ResearchError('OUTPUT_INVALID', 'AI 分析暂未完成，已获取的数据仍可查看。') from None
            errors = validation_errors(exc)
            previous_raw = getattr(model, 'last_raw_output', None)
            if previous_raw is None:  # Fixed Demo/test model returned an object, not network text.
                previous_raw = json.dumps(payload, ensure_ascii=True, allow_nan=False)
        except TimeoutError:
            raise ResearchError('MODEL_TIMEOUT', 'AI 分析暂未完成，已获取的数据仍可查看。') from None
    await persist(report)
    for chapter in CHAPTERS:
        await emit('section_ready', {'chapter': chapter, **output['sections'][chapter]})
    await emit('report_ready', {'report_id': str(report_id), 'status': report['status']})
    return report
