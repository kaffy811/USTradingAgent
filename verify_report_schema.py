#!/usr/bin/env python3
"""Offline contract regression checks. Requires jsonschema[format]==4.26.0.
Run from any directory: python3 verify_report_schema.py
This checks a public schema and synthetic fixtures, not live services or SEC facts.
"""
import copy
import hashlib
import json
import math
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent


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
            if any(key.lower() in {"apikey", "api_key", "token", "access_token", "key"}
                   for key, _ in parse_qsl(parsed.query)):
                errors.append("SOURCE_URL_CONTAINS_CREDENTIAL")
        if source["provider"] == "SEC":
            if not source["url"] or not re.fullmatch(
                r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[0-9]+/[^/?#\s]+",
                source["url"],
            ):
                errors.append("SEC_ACCESSION_URL_REQUIRED")
    for metric in report["metrics"]:
        if metric["metric_id"] not in {"profit_margin", "price_change"} and metric["status"] != "ok" and not ({"fundamentals", "fundamentals:" + metric["metric_id"]} & gap_modules):
            errors.append("METRIC_GAP_NOT_DISCLOSED")
        if metric["source_id"] is not None and metric["source_id"] not in available:
            errors.append("UNKNOWN_METRIC_SOURCE")
        if metric["as_of"] and utc(metric["as_of"]) > cutoff:
            errors.append("FUTURE_METRIC")
        period = metric["period"]
        if period and period["start"] is not None and period["start"] > period["end"]:
            errors.append("REVERSED_PERIOD")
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


def main():
    schema = json.loads((ROOT / "report.schema.json").read_text())
    contract = (ROOT / "API_CONTRACT.md").read_text()
    prd = (ROOT / "deliverables/USTradingAgents_MVP_PRD.md").read_text()
    original_text = re.search(r"```json\n(.*?)\n```", prd, re.S).group(1)
    original = json.loads(original_text)
    Draft202012Validator.check_schema(schema)
    checker = FormatChecker()
    for name in ("date", "date-time", "uri"):
        if name not in checker.checkers:
            raise RuntimeError("Missing format checker " + name + "; install jsonschema[format]==4.26.0")
    validator = Draft202012Validator(schema, format_checker=checker)
    embedded = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", contract, re.S)]
    assert schema in embedded, "embedded schema differs from report.schema.json"
    assert original_text in contract, "PRD original example was changed"
    cases = []

    def check(name, payload, valid, *, semantic=False):
        issues = list(validator.iter_errors(payload))
        if not issues and semantic:
            issues = semantic_errors(payload)
        assert (not issues) == valid, name
        cases.append({"name": name, "passed": True, "layer": "schema+consistency" if semantic else "schema"})

    # Original SEC search URL is a structural-only example, never production provenance.
    check("original_prd_example_structure", original, True)
    assert "SEC_ACCESSION_URL_REQUIRED" in semantic_errors(original)
    cases.append({"name": "original_generic_sec_url_not_production_provenance", "passed": True, "layer": "consistency"})

    valid = copy.deepcopy(original)
    for source in valid["sources"]:
        source.update(provider="Demo", url=None)
    check("valid_partial_payload", valid, True, semantic=True)
    complete = copy.deepcopy(valid)
    complete["status"] = "completed"
    complete["data_gaps"] = []
    complete["source_status"] = dict.fromkeys(complete["source_status"], "ok")
    complete["price_bars"] = [
        {"time": "2026-11-19", "open": 98, "high": 101, "low": 97, "close": 99, "volume": 1000},
        {"time": "2026-11-20", "open": 99, "high": 102, "low": 98, "close": 100, "volume": 1100.5},
    ]
    check("valid_completed_and_fractional_volume", complete, True, semantic=True)
    derived_null=copy.deepcopy(complete)
    derived_null['metrics'].append({'metric_id':'price_change','value':None,'unit':'ratio',
        'period':None,'as_of':None,'status':'missing','source_id':None})
    check('completed_null_derived_without_financial_gap',derived_null,True,semantic=True)
    referenced_null=copy.deepcopy(derived_null)
    referenced_null['sections']['risks']['metric_refs']=['price_change']
    check('null_derived_not_referenceable',referenced_null,False,semantic=True)
    raw_null=copy.deepcopy(complete)
    raw_null['metrics'][0].update(status='missing',value=None,period=None,as_of=None,source_id=None)
    check('completed_raw_missing_still_rejected',raw_null,False,semantic=True)

    def mutate(name, base, fn, *, semantic=False):
        payload = copy.deepcopy(base)
        fn(payload)
        check(name, payload, False, semantic=semantic)

    mutate("missing_required_root", valid, lambda p: p.pop("security"))
    mutate("unknown_root_field", valid, lambda p: p.update(is_demo=True))
    mutate("unknown_nested_field", valid, lambda p: p["quote"].update(currency="USD"))
    mutate("non_terminal_report", valid, lambda p: p.update(status="analyzing"))
    mutate("wrong_disclaimer_version", valid, lambda p: p.update(disclaimer_version="2026_11_v2"))
    mutate("modified_disclaimer_text", valid, lambda p: p.update(disclaimer_text="仅供参考"))
    mutate("unknown_metric_id", valid, lambda p: p["metrics"][0].update(metric_id="target_price"))
    mutate("missing_metric_is_not_zero", valid, lambda p: p["metrics"][0].update(status="missing", value=0, period=None, as_of=None, source_id=None))
    missing = copy.deepcopy(valid)
    missing["metrics"][0].update(status="missing", value=None, period=None, as_of=None, source_id=None)
    missing["data_gaps"].append({"module": "fundamentals:revenue", "reason_code": "NO_STANDARD_TAG"})
    for paragraph in [*missing["summary"]["key_points"], *missing["sections"].values()]:
        paragraph["metric_refs"] = []
    check("valid_null_missing_metric", missing, True, semantic=True)
    mutate("ok_metric_cannot_be_null", valid, lambda p: p["metrics"][0].update(value=None))
    mutate("missing_nested_reference_array", valid, lambda p: p["sections"]["risks"].pop("metric_refs"))
    mutate("completed_cannot_have_gaps", complete, lambda p: p.update(data_gaps=[{"module": "news", "reason_code": "PROVIDER_TIMEOUT"}]))
    mutate("partial_requires_gap", valid, lambda p: p.update(data_gaps=[]))
    mutate("missing_bars_cannot_have_candles", complete, lambda p: p["source_status"].update(bars="missing"))
    mutate("bar_wrong_encoding", complete, lambda p: p["price_bars"].__setitem__(0, [1, 2, 3, 4, 5, 6]))
    mutate("bar_missing_volume", complete, lambda p: p["price_bars"][0].pop("volume"))
    mutate("bar_negative_volume", complete, lambda p: p["price_bars"][0].update(volume=-1))
    mutate("invalid_calendar_date", complete, lambda p: p["price_bars"][0].update(time="2026-02-30"))
    mutate("bar_is_not_epoch_timestamp", complete, lambda p: p["price_bars"][0].update(time=1795104000))
    mutate("too_many_bars", complete, lambda p: p.update(price_bars=p["price_bars"] * 61))
    mutate("non_utc_timestamp", valid, lambda p: p.update(generated_at="2026-11-20T16:00:00-05:00"))
    mutate("invalid_utc_calendar_timestamp", valid, lambda p: p.update(generated_at="2026-02-30T21:00:00Z"))
    mutate("url_rejects_script", valid, lambda p: p["sources"][0].update(url="javascript:alert(1)"))
    mutate("more_than_three_key_points", valid, lambda p: p["summary"].update(key_points=p["summary"]["key_points"] * 4))
    mutate("headline_over_120", valid, lambda p: p["summary"].update(headline="研" * 121))
    mutate("key_point_over_200", valid, lambda p: p["summary"]["key_points"][0].update(text="研" * 201))
    edge = copy.deepcopy(valid)
    edge["sections"]["risks"]["markdown"] = "😀" * 500
    check("exactly_500_astral_code_points", edge, True)
    mutate("501_astral_code_points", valid, lambda p: p["sections"]["risks"].update(markdown="😀" * 501))
    mutate("mixed_text_newline_counts", valid, lambda p: p["sections"]["risks"].update(markdown="研" * 499 + "A\n"))
    instant = copy.deepcopy(valid)
    instant["metrics"].append({"metric_id": "cash", "value": 1, "unit": "USD", "period": {"start": None, "end": "2025-12-31", "basis": "instant"}, "as_of": valid["metrics"][0]["as_of"], "status": "ok", "source_id": "f1"})
    check("valid_instant_metric", instant, True, semantic=True)
    mutate("instant_must_not_have_start", instant, lambda p: p["metrics"][1]["period"].update(start="2025-01-01"))
    mutate("duration_requires_start", valid, lambda p: p["metrics"][0]["period"].update(start=None))
    mutate("duplicate_metric_id", valid, lambda p: p["metrics"].append(copy.deepcopy(p["metrics"][0])), semantic=True)
    mutate("duplicate_source_id", valid, lambda p: p["sources"].append(copy.deepcopy(p["sources"][0])), semantic=True)
    mutate("reversed_bar_order", complete, lambda p: p["price_bars"].reverse(), semantic=True)
    mutate("duplicate_bar_date", complete, lambda p: p["price_bars"].append(copy.deepcopy(p["price_bars"][-1])), semantic=True)
    mutate("invalid_ohlc_relationship", complete, lambda p: p["price_bars"][0].update(high=50), semantic=True)
    mutate("unknown_evidence_id", valid, lambda p: p["sections"]["risks"].update(evidence_ids=["unknown"]), semantic=True)
    mutate("unknown_metric_reference", valid, lambda p: p["sections"]["risks"].update(metric_refs=["unknown"]), semantic=True)
    mutate("metric_reference_without_source_evidence", valid, lambda p: p["summary"]["key_points"][0].update(evidence_ids=[]), semantic=True)
    mutate("future_quote", valid, lambda p: p["quote"].update(as_of="2026-11-21T21:00:00Z"), semantic=True)
    mutate("reversed_financial_period", valid, lambda p: p["metrics"][0]["period"].update(start="2026-01-01"), semantic=True)
    mutate("unpaired_surrogate", valid, lambda p: p["sections"]["risks"].update(markdown="\ud800"), semantic=True)
    mutate("nan_is_not_a_json_number", valid, lambda p: p["metrics"][0].update(value=float("nan")), semantic=True)
    mutate("missing_module_gap", valid, lambda p: p.update(data_gaps=[{"module": "bars", "reason_code": "NO_BARS"}]), semantic=True)
    mutate("source_url_contains_credential", valid, lambda p: p["sources"][0].update(url="https://example.org/source?apiKey=synthetic"), semantic=True)

    def all_objects_closed(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node.get("additionalProperties") is False
                assert set(node["required"]) == set(node["properties"])
            for value in node.values():
                all_objects_closed(value)
        elif isinstance(node, list):
            for value in node:
                all_objects_closed(value)
    all_objects_closed(schema)
    cases.append({"name": "all_business_objects_closed_and_required", "passed": True, "layer": "schema-definition"})
    print(json.dumps({"status": "passed", "case_count": len(cases), "schema_sha256": hashlib.sha256((ROOT / "report.schema.json").read_bytes()).hexdigest(), "cases": cases}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
