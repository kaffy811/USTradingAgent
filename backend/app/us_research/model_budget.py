"""Internal accounting policy over the existing PostgreSQL call journal (UTC)."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING

MONTHLY_LIMIT_MICRO_USD = 50_000_000
BILLING_TIMEZONE = "UTC"


def month_key(at):
    if at.tzinfo is None:
        raise ValueError("Accounting requires an aware timestamp")
    return at.astimezone(timezone.utc).strftime("%Y-%m")


def committed(call):
    state = call["state"]
    if state not in ("reserved", "settled"):
        raise ValueError("Unknown accounting state")
    amount = call["reserved_micro_usd"] if state == "reserved" else call["actual_micro_usd"]
    hold = call.get("repair_hold_micro_usd", 0)
    if any(type(v) is not int or v < 0 for v in (amount, hold)):
        raise ValueError("Invalid cost journal")
    return amount + hold


def month_committed(calls, at):
    # Unknown outcomes remain liabilities across month boundaries; no reset escape.
    month = month_key(at)
    return sum(committed(c) if c["state"] == "reserved" or c.get("billing_month", c["day"][:7]) == month
               else c.get("repair_hold_micro_usd", 0) for c in calls)


def validate_usage_link(row):
    """A live successful report must have bounded, settled, model-linked receipts."""
    if row.model_version == "demo-v1" or row.status not in ("completed", "partial"):
        return
    calls = (row.token_usage_jsonb or {}).get("calls", [])
    if not 1 <= len(calls) <= 2 or len({c.get("id") for c in calls}) != len(calls):
        raise ValueError("Missing or duplicate model usage")
    for c in calls:
        if (c.get("state") != "settled" or c.get("model") != row.model_version
                or not c.get("provider_request_id") or not c.get("provider_usage")
                or not c.get("id") or c.get("repair_hold_micro_usd", 0)):
            raise ValueError("Unverified model usage association")
        committed(c)
        if (type(c.get('input_tokens')) is not int or type(c.get('output_tokens')) is not int
                or not 0 <= c['input_tokens'] <= c['input_token_limit']
                or not 0 <= c['output_tokens'] <= c['output_token_limit']
                or actual_cost(c,c['input_tokens'],c['output_tokens'],c['provider_usage']) != c['actual_micro_usd']
                or c['actual_micro_usd'] > c['reserved_micro_usd']):
            raise ValueError('Inconsistent actual usage')


def actual_cost(call, input_tokens, output_tokens, usage=None):
    cached = 0
    if usage is not None:
        def numeric_tree(value):
            if value is None: return True
            if type(value) is int: return value>=0
            return isinstance(value,dict) and all(isinstance(k,str) and numeric_tree(v) for k,v in value.items())
        if not numeric_tree(usage): raise ValueError('Non-numeric usage receipt')
        if usage.get("prompt_tokens") != input_tokens or usage.get("completion_tokens") != output_tokens:
            raise ValueError("Receipt token mismatch")
        details = usage.get("prompt_tokens_details") or {}
        cached = details.get("cached_tokens", 0)
        if type(cached) is not int or not 0 <= cached <= input_tokens:
            raise ValueError("Invalid cached tokens")
        # Unknown separately billable write categories cannot silently settle at read rates.
        if any(details.get(k, 0) for k in ("cache_write_tokens", "cache_creation_tokens")):
            raise ValueError("Cache write billing requires reconciliation")
    cached_rate = call.get("cached_input_usd_per_million")
    if cached and cached_rate is None:
        raise ValueError("Missing cached rate snapshot")
    ratein=Decimal(call["input_usd_per_million"])
    rateout=Decimal(call["output_usd_per_million"])
    ratecached=Decimal(cached_rate) if cached_rate is not None else ratein
    cost=(input_tokens-cached)*ratein+cached*ratecached+output_tokens*rateout
    if not cost.is_finite() or cost<0:
        raise ValueError("Invalid frozen rates")
    return int(cost.to_integral_value(rounding=ROUND_CEILING))
