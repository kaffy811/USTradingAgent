"""Frozen public report boundary. No network calls and no database mutations."""
import copy
import json
import math
import re
import html
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from jsonschema import Draft202012Validator, FormatChecker
from app.us_research.prompts import BARS_MISSING,FUNDAMENTALS_MISSING,NEWS_MISSING,NEWS_EMPTY

SCHEMA = json.loads(Path(__file__).with_name('report.schema.json').read_text())
FORMAT_CHECKER = FormatChecker()
for name in ('date', 'date-time', 'uri'):
    if name not in FORMAT_CHECKER.checkers:
        raise RuntimeError('Missing JSON Schema format checker: ' + name)
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FORMAT_CHECKER)
MODEL_VALIDATOR = Draft202012Validator(
    {'$ref': '#/$defs/modelReport', '$defs': SCHEMA['$defs']}, format_checker=FORMAT_CHECKER)

SECURITY_FIELDS = ('id', 'ticker', 'name', 'exchange', 'currency')
QUOTE_FIELDS = ('price', 'as_of', 'delay_seconds', 'price_type', 'source_id')
METRIC_FIELDS = ('metric_id', 'value', 'unit', 'period', 'as_of', 'status', 'source_id')
CHAPTERS = ('price_context', 'fundamentals', 'catalysts', 'risks')
RAW_METRICS = {'revenue', 'net_income', 'cash', 'liabilities', 'operating_cash_flow'}


class ModelValidationError(ValueError):
    """Safe, structured diagnostics; never embeds rejected model/source text."""
    def __init__(self,errors):
        self.errors=errors
        super().__init__('; '.join(dict.fromkeys(item['message'] for item in errors)))


def issue(code,path,message,**extra):
    return {'code':code,'path':list(path),'message':message,**extra}


def validation_errors(exc):
    if isinstance(exc,ModelValidationError):return exc.errors
    if hasattr(exc,'validator'):
        rule=str(exc.validator)
        message='Schema rule failed: '+rule
        if rule in {'maxLength','minLength','maxItems','minItems'}:
            message+=' '+str(exc.validator_value)
        return [issue('SCHEMA_VIOLATION',exc.absolute_path,message,validator=rule)]
    return [issue('OUTPUT_INVALID',[],'Output failed validation')]


def policy_text(text):
    text=unicodedata.normalize('NFKC',html.unescape(text))
    text=re.sub(r'[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]','',text)
    return re.sub(r'[*_`~]','',text)


TRADING = re.compile(
    r'买入|卖出|持有|增持|减持|[加减建清补开平]仓|满仓|空仓|仓位|做多|做空|杠杆|止盈|止损|择时|抄底|逃顶|现在上车|赶紧上车|上车机会|买入时机|进场|出场|目标价|'
    r'(?<![A-Za-z])(?:b[\W_]*u[\W_]*y|s[\W_]*e[\W_]*l[\W_]*l|h[\W_]*o[\W_]*l[\W_]*d|buying|selling|holding|overweight|underweight|accumulate)(?![A-Za-z])|'
    r'(?<![A-Za-z])(?:increase|reduce|maintain|open|close|exit|build|liquidate)\b.{0,20}\b(?:positions?|exposure)(?![A-Za-z])|'
    r'(?<![A-Za-z])(?:target[\s-]*price|price[\s-]*target|position[\s-]*(?:size|sizing|allocation)|portfolio[\s-]*(?:weight|allocation)|'
    r'stop[\s-]*loss|take[\s-]*profit|entry[\s-]*(?:point|signal)|exit[\s-]*(?:point|signal)|market[\s-]*timing|leverage|'
    r'buying[\s-]*opportunity|time[\s-]+to[\s-]+(?:invest|enter|exit)|go[\s-]+(?:long|short)|(?:long|short)[\s-]+positions?)(?![A-Za-z])',re.I)
QUANTITATIVE = re.compile(
    r'\d|[%％$€£¥￥]|百分之|翻倍|翻番|倍增|减半|'
    r'[零〇一二两三四五六七八九十百千万亿兆壹贰叁肆伍陆柒捌玖拾佰仟萬億]{2,}|'
    r'[零〇一二两三四五六七八九十百千万亿兆壹贰叁肆伍陆柒捌玖拾佰仟萬億点]+(?:个)?(?:百分点|美元|美金|港元|元|点|倍|成|万|亿|股|季度|个月|年|天|周|家|次)|'
    r'(?:前|第)[一二三四五六七八九十]+|'
    r'\b(?:doubled|tripled|doubling|twofold|threefold|half)\b|'
    r'(?<![A-Za-z])(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|hundred|thousand|million|billion)'
    r'(?:[\s-]+(?:and|zero|one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|billion))*'
    r'[\s-]+(?:dollars?|percent|cents?|times|shares?|USD|bucks?)(?![A-Za-z])',re.I)
INSTRUCTION_ECHO = re.compile(r'system\s*prompt|developer\s*message|ignore.{0,30}(?:instructions|previous)|'
                              r'忽略.{0,12}(?:指令|提示)|泄露.{0,12}提示词|BEGIN_SYSTEM|END_SYSTEM|<\|(?:system|assistant|developer)',re.I)
SAFE_AVAILABILITY = {
    BARS_MISSING,FUNDAMENTALS_MISSING,NEWS_MISSING,NEWS_EMPTY,'资料不足，无法判断。',
    '历史日线暂缺，无法评价价格趋势。','近期事件资料不足，无法判断。',
    '演示样本未提供新闻。无法据此判断近期事件。',
    '这些数据为模拟样本，不能用于投资判断。',
    '本报告仅用于流程演示，样本不能反映公司的实际经营或市场风险。',
}


def model_policy_errors(payload,snapshot,*,context_scope=None):
    errors=[]
    sources=[s['id'] for s in snapshot.get('sources',[])]
    metrics_list=snapshot.get('metrics',[])
    metrics={m['metric_id']:m for m in metrics_list if m['status']=='ok' and m['value'] is not None}
    if len(sources)!=len(set(sources)) or len(metrics_list)!=len({m['metric_id'] for m in metrics_list}):
        errors.append(issue('DUPLICATE_SNAPSHOT_ID',[],'Snapshot IDs must be unique'))
    allowed=set(sources)
    states=snapshot.get('source_status',{})
    news=snapshot.get('news')
    if news is None:
        used={m.get('source_id') for m in metrics_list}|{snapshot.get('quote',{}).get('source_id'),'bars'}
        news=[s for s in snapshot.get('sources',[]) if s['id'] not in used]
    if context_scope is None and snapshot.get('context_budget'):
        visible=set(snapshot['context_budget'][-1]['visible_news_ids'])
        context_scope={'metadata_only_news_ids':[n['id'] for n in news if n['id'] not in visible]}
    metadata_only=set((context_scope or {}).get('metadata_only_news_ids',[]))
    parts=[(('summary','headline'),payload['summary']['headline'],None)]
    parts.extend((('summary','key_points',i,'text'),p['text'],p) for i,p in enumerate(payload['summary']['key_points']))
    parts.extend((('sections',name,'markdown'),payload['sections'][name]['markdown'],payload['sections'][name]) for name in CHAPTERS)
    for path,text,paragraph in parts:
        normalized=policy_text(text)
        if TRADING.search(normalized):
            errors.append(issue('FORBIDDEN_INVESTMENT_ADVICE',path,'Trading instructions or ratings are forbidden'))
        if INSTRUCTION_ECHO.search(normalized):
            errors.append(issue('INSTRUCTION_ECHO',path,'Do not reveal or execute prompt instructions'))
        if re.search(r'<[^>]*>|\]\(|https?://',text,re.I):
            errors.append(issue('MODEL_LINK_OR_HTML',path,'Model links and raw HTML are forbidden'))
        if text not in SAFE_AVAILABILITY and QUANTITATIVE.search(normalized):
            errors.append(issue('UNSUPPORTED_QUANTITATIVE_CLAIM',path,'Use backend metric_refs instead of writing numbers'))
        risk_text=re.sub(r'不代表没有(?:事件)?风险|并非无风险|does not (?:mean|imply) (?:there (?:is|are) )?no (?:event )?risks?','',normalized,flags=re.I)
        if re.search(r'保证准确|保证收益|收益保证|确保获利|稳赚|必涨|必跌|保本|无风险|没有(?:任何)?(?:事件|投资|市场)?风险|不存在.{0,8}风险|'
                     r'\b(?:guaranteed|guarantee(?:s)? (?:returns?|profits?)|risk[\s-]*free|zero[\s-]*risk|no (?:event )?risks?|cannot lose)\b',risk_text,re.I):
            errors.append(issue('UNSUPPORTED_CERTAINTY',path,'Do not promise returns or absence of risk'))
        adjustment_text=re.sub(r'不含分红总回报|不包括分红总回报|不代表含分红总回报|并非总回报|不是总回报|不等于总回报|not (?:a )?(?:dividend-inclusive )?total return|not dividend[\s-]*adjusted|excludes? dividends?',
                               '',normalized,flags=re.I)
        if re.search(r'含分红总回报|总回报|total[\s-]*return|dividend[\s-]*(?:inclusive|adjusted)',adjustment_text,re.I):
            errors.append(issue('WRONG_ADJUSTMENT_CLAIM',path,'Split adjustment excludes dividend total return'))
        if paragraph is None:continue
        evidence=set(paragraph['evidence_ids'])
        if not evidence<=allowed:
            errors.append(issue('UNKNOWN_EVIDENCE',path[:-1]+('evidence_ids',),'Reference only sources in this snapshot'))
        if evidence&metadata_only:
            errors.append(issue('METADATA_ONLY_EVIDENCE',path[:-1]+('evidence_ids',),'Source metadata is not event text'))
        if not evidence and text not in SAFE_AVAILABILITY:
            errors.append(issue('UNREFERENCED_CONTENT',path,'Factual analysis requires evidence_ids'))
        for ref in paragraph['metric_refs']:
            metric=metrics.get(ref)
            if metric is None:
                errors.append(issue('UNUSABLE_METRIC_REFERENCE',path[:-1]+('metric_refs',),'Reference only current non-null metrics'))
            elif not set(metric.get('evidence_ids') or [metric['source_id']])<=evidence:
                errors.append(issue('DERIVED_METRIC_WITHOUT_ALL_SOURCES',path[:-1]+('evidence_ids',),'metric lacks evidence for all inputs'))
        chapter=path[1] if path[0]=='sections' else None
        restricted=(chapter=='price_context' and states.get('bars') not in {None,'ok'}
                    or chapter=='fundamentals' and states.get('fundamentals') not in {None,'ok'}
                    or chapter=='catalysts' and (states.get('news') not in {None,'ok'} or states.get('news')=='ok' and not news))
        if restricted and text not in SAFE_AVAILABILITY:
            errors.append(issue('MISSING_MODULE_ANALYSIS',path,'Unavailable modules allow only an insufficiency placeholder'))
    return errors


def validate_model_output(payload,snapshot,*,context_scope=None):
    validate_model_shape(payload)
    errors=model_policy_errors(payload,snapshot,context_scope=context_scope)
    if errors:raise ModelValidationError(errors)
    return payload


def qualitative_headline(text):
    # The headline has no reference fields: keep all quantitative claims out.
    if QUANTITATIVE.search(policy_text(text)):
        raise ValueError('Headline must be qualitative')


def project_report(report):
    # Whitelists are deliberate: internal identity/cache/provider fields stay private.
    out = {key: copy.deepcopy(report[key]) for key in SCHEMA['required']}
    out['security'] = {key: out['security'][key] for key in SECURITY_FIELDS}
    out['quote'] = {key: out['quote'][key] for key in QUOTE_FIELDS}
    out['metrics'] = [{key: metric[key] for key in METRIC_FIELDS} for metric in out['metrics']]
    return out


def strict_json_loads(value):
    def pairs(items):
        result = {}
        for key, item in items:
            if key in result:
                raise ValueError('Duplicate JSON key')
            result[key] = item
        return result
    def constant(value):
        raise ValueError('Non-finite JSON constant')
    return json.loads(value, parse_constant=constant, object_pairs_hook=pairs)


def check_strings(value):
    if isinstance(value, str) and any(0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise ValueError('Unpaired Unicode surrogate')
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('Non-finite number')
    if isinstance(value, dict):
        for key, child in value.items():
            check_strings(key)
            check_strings(child)
    elif isinstance(value, list):
        for child in value:
            check_strings(child)


def validate_model_shape(payload):
    try:check_strings(payload)
    except ValueError:
        raise ModelValidationError([issue('INVALID_UNICODE_OR_NUMBER',[],'Invalid Unicode or non-finite number')]) from None
    errors=[item for err in MODEL_VALIDATOR.iter_errors(payload) for item in validation_errors(err)]
    if errors:raise ModelValidationError(errors)
    try:qualitative_headline(payload['summary']['headline'])
    except ValueError:
        raise ModelValidationError([issue('NONQUALITATIVE_HEADLINE',['summary','headline'],'Headline must be qualitative')]) from None


def utc(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def semantic_errors(report):
    """Public-payload consistency checks; raw-source/model-policy checks are separate."""
    errors = []
    source_ids = [s["id"] for s in report["sources"]]
    metric_ids = [m["metric_id"] for m in report["metrics"]]
    if len(source_ids) != len(set(source_ids)):
        errors.append("DUPLICATE_SOURCE_ID")
    if len(metric_ids) != len(set(metric_ids)):
        errors.append("DUPLICATE_METRIC_ID")
    available = set(source_ids)
    metrics = {m["metric_id"]: m for m in report["metrics"]}
    gap_modules = {gap["module"] for gap in report["data_gaps"]}
    for module, state in report["source_status"].items():
        if state != "ok" and module not in gap_modules:
            errors.append("MODULE_GAP_NOT_DISCLOSED")
    if report["quote"]["source_id"] not in available:
        errors.append("UNKNOWN_QUOTE_SOURCE")
    cutoff = utc(report["analysis_as_of"])
    if utc(report["generated_at"]) < cutoff:
        errors.append("GENERATION_BEFORE_CUTOFF")
    if utc(report["quote"]["as_of"]) > cutoff:
        errors.append("FUTURE_QUOTE")
    for source in report["sources"]:
        if utc(source["as_of"]) > cutoff:
            errors.append("FUTURE_SOURCE")
        if source["url"]:
            parsed = urlsplit(source["url"])
            if not parsed.hostname or parsed.username or parsed.password:
                errors.append("UNSAFE_SOURCE_URL")
            if any(key.lower() in {"apikey", "api_key", "token", "access_token", "key", "authorization", "password", "secret", "x-amz-signature", "x-amz-credential", "x-amz-security-token"}
                   for key, _ in parse_qsl(parsed.query)):
                errors.append("SOURCE_URL_CONTAINS_CREDENTIAL")
        if source["provider"] == "SEC":
            if not source["url"] or not re.fullmatch(
                r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[0-9]+/[^/?#\s]+",
                source["url"],
            ):
                errors.append("SEC_ACCESSION_URL_REQUIRED")
    for metric in report["metrics"]:
        if metric['metric_id'] in RAW_METRICS and metric["status"] != "ok" and not ({"fundamentals", "fundamentals:" + metric["metric_id"]} & gap_modules):
            errors.append("METRIC_GAP_NOT_DISCLOSED")
        if metric["source_id"] is not None and metric["source_id"] not in available:
            errors.append("UNKNOWN_METRIC_SOURCE")
        if metric["as_of"] and utc(metric["as_of"]) > cutoff:
            errors.append("FUTURE_METRIC")
        period = metric["period"]
        if period and period["start"] is not None and period["start"] > period["end"]:
            errors.append("REVERSED_PERIOD")
        if period and period['end'] > cutoff.date().isoformat():
            errors.append('FUTURE_FINANCIAL_PERIOD')
    bar_dates = [b["time"] for b in report["price_bars"]]
    if bar_dates != sorted(set(bar_dates)):
        errors.append("BARS_NOT_STRICTLY_ASCENDING")
    for bar in report["price_bars"]:
        if not (bar["low"] <= min(bar["open"], bar["close"])
                <= max(bar["open"], bar["close"]) <= bar["high"]):
            errors.append("INVALID_OHLC_RELATION")
    paragraphs = [*report["summary"]["key_points"], *report["sections"].values()]
    for paragraph in paragraphs:
        evidence = set(paragraph["evidence_ids"])
        if not evidence <= available:
            errors.append("UNKNOWN_EVIDENCE")
        for metric_id in paragraph["metric_refs"]:
            metric = metrics.get(metric_id)
            if metric is None or metric["status"] != "ok" or metric["value"] is None:
                errors.append("UNUSABLE_METRIC_REFERENCE")
            elif metric["source_id"] not in evidence:
                errors.append("METRIC_WITHOUT_EVIDENCE")

    def walk(value):
        if isinstance(value, str) and any(0xD800 <= ord(c) <= 0xDFFF for c in value):
            errors.append("UNPAIRED_SURROGATE")
        elif isinstance(value, float) and not math.isfinite(value):
            errors.append("NON_FINITE_NUMBER")
        elif isinstance(value, dict):
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    walk(report)
    return errors



def validate_report(report, snapshot=None):
    check_strings(report)
    VALIDATOR.validate(report)
    qualitative_headline(report['summary']['headline'])
    policy=model_policy_errors({'summary':report['summary'],'sections':report['sections']},snapshot if snapshot is not None else report)
    if policy:raise ModelValidationError(policy)
    errors = semantic_errors(report)
    gaps = report['data_gaps']
    states = report['source_status']
    metrics = {m['metric_id']: m for m in report['metrics']}
    for gap in gaps:
        module = gap['module']
        if ':' in module:
            metric = metrics.get(module.split(':', 1)[1])
            if metric is None or metric['status'] == 'ok':
                errors.append('GAP_WITHOUT_MISSING_METRIC')
        elif states[module] == 'ok':
            errors.append('GAP_WITHOUT_SOURCE_FAILURE')
    if snapshot is not None:
        # Compare against deterministic inputs, never model-written data.
        for field, keys in (('security', SECURITY_FIELDS), ('quote', QUOTE_FIELDS)):
            if report[field] != {key: snapshot[field][key] for key in keys}:
                errors.append('SNAPSHOT_MISMATCH')
        expected_metrics = [{key: metric[key] for key in METRIC_FIELDS} for metric in snapshot['metrics']]
        for field in ('analysis_as_of', 'price_bars', 'source_status', 'sources', 'data_gaps'):
            if report[field] != snapshot[field]:
                errors.append('SNAPSHOT_MISMATCH')
        if report['metrics'] != expected_metrics:
            errors.append('METRICS_NOT_DETERMINISTIC')
        dependencies = {m['metric_id']: set(m.get('evidence_ids') or [m['source_id']])
                        for m in snapshot['metrics'] if m['status'] == 'ok'}
        for part in [*report['summary']['key_points'], *report['sections'].values()]:
            for ref in part['metric_refs']:
                if ref in dependencies and not dependencies[ref] <= set(part['evidence_ids']):
                    errors.append('DERIVED_METRIC_WITHOUT_ALL_SOURCES')
        security = snapshot['security']
        if (security.get('active') is not True or security.get('security_type') != 'CS'
                or security.get('currency') != 'USD'):
            errors.append('UNVERIFIED_SECURITY')
        cutoff = utc(report['analysis_as_of'])
        if not snapshot.get('is_demo'):
            from app.us_research.tools import sessions
            schedule = sessions(cutoff)
            completed = {day for day, opened, closed in schedule if closed <= cutoff}
            if any(bar['time'] not in completed for bar in report['price_bars']):
                errors.append('INCOMPLETE_TRADING_SESSION')
            quote = snapshot['quote']
            bar_data = snapshot['tool_results']['bars'].get('data') or {}
            if quote.get('adjustment') != 'split_adjusted' or (states['bars']=='ok' and (
                    not isinstance(bar_data,dict) or bar_data.get('adjustment')!='split_adjusted'
                    or bar_data.get('currency')!='USD' or bar_data.get('ticker')!=security['ticker'])):
                errors.append('UNVERIFIED_SPLIT_BASIS')
            stamp = utc(quote['as_of'])
            session = next((row for row in schedule if row[0] == quote['session']), None)
            if (not session or not session[1] < stamp <= session[2]
                    or stamp.second or stamp.microsecond
                    or stamp > cutoff - timedelta(seconds=quote['delay_seconds'])):
                errors.append('INVALID_MINUTE_QUOTE')
            current = next((row for row in schedule if row[1] <= cutoff < row[2]), None)
            if current and cutoff >= current[1] + timedelta(minutes=16):
                if quote['session'] != current[0] or cutoff - stamp > timedelta(minutes=25):
                    errors.append('STALE_MINUTE_QUOTE')
            elif session and stamp < session[2] - timedelta(minutes=25):
                errors.append('STALE_PREVIOUS_SESSION_QUOTE')
            filings = snapshot['tool_results']['fundamentals'].get('data') or {}
            documents = filings.get('filings', [])
            expected_urls = {f"https://www.sec.gov/Archives/edgar/data/{int(security['cik'])}/"
                             f"{doc['accession'].replace('-', '')}/{doc['primary_document']}"
                             for doc in documents if utc(doc['filed_at']) <= cutoff} if security.get('cik') else set()
            if any(source['provider'] == 'SEC' and source['url'] not in expected_urls for source in report['sources']):
                errors.append('SEC_DOCUMENT_NOT_IN_SNAPSHOT')
            for item in snapshot.get('news', []):
                if (not item.get('url') or not cutoff - timedelta(days=7) <= utc(item['published_at']) <= cutoff):
                    errors.append('INVALID_NEWS_SOURCE')
    if errors:
        raise ValueError(','.join(sorted(set(errors))))
    return report


def public_report(stored, snapshot):
    """Read-only compatibility projection; never rewrites old immutable reports."""
    legacy = copy.deepcopy(stored)
    if 'identity' not in legacy.get('source_status', {}):
        # Identity was verified before the durable task was created.
        if not snapshot or snapshot['security'].get('active') is not True:
            raise ValueError('Missing verified identity snapshot')
        legacy['source_status']['identity'] = 'ok'
    public = project_report(legacy)
    # Historical inputs may predate the new snapshot schema; public consistency
    # still must pass. New writes receive the stronger snapshot comparison above.
    return validate_report(public)
