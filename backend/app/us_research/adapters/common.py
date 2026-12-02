"""Shared normalization primitives; no external I/O."""
import hashlib
import json
import math
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from app.us_research.contracts import ToolResult

UTC = timezone.utc
ET = ZoneInfo('America/New_York')


def finite_number(value):
    try:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:
        return False


def safe_url(value):
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return None
    try:
        parsed = urlsplit(value)
        forbidden = {'apikey', 'api_key', 'token', 'access_token', 'key', 'authorization',
                     'password', 'secret', 'alpaca_api_key', 'alpaca_api_secret', 'apca-api-key-id',
                     'apca-api-secret-key', 'x-amz-signature', 'x-amz-credential', 'x-amz-security-token'}
        if (parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username
                or parsed.password or any(k.lower() in forbidden for k, _ in parse_qsl(parsed.query))):
            return None
        return value
    except ValueError:
        return None


def utc(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00')) if isinstance(value, str) else value
    if stamp.tzinfo is None:
        raise ValueError('Timezone required')
    return stamp.astimezone(UTC)


def result(status, provider, data=None, reason=None, as_of=None, url=None):
    return ToolResult(status=status, provider=provider, data=data, reason_code=reason,
                      as_of=as_of, fetched_at=datetime.now(UTC), source_url=safe_url(url))


def evidence_hash(data):
    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in sorted(value.items()) if k != 'fetched_at'}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value
    return hashlib.sha256(json.dumps(clean(data), sort_keys=True, default=str,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()
