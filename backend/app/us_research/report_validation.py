"""Frozen public report boundary. No network calls and no database mutations."""
import copy
import json
import math
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from jsonschema import Draft202012Validator, FormatChecker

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
    check_strings(payload)
    MODEL_VALIDATOR.validate(payload)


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
        if metric["status"] != "ok" and not ({"fundamentals", "fundamentals:" + metric["metric_id"]} & gap_modules):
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
