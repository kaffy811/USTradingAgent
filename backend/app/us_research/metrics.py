"""Deterministic metrics; missing values never become zeros or LLM estimates."""
import copy
from datetime import date, timedelta
from decimal import Decimal, localcontext

from app.us_research.adapters.calendar import previous_session, sessions
from app.us_research.adapters.common import finite_number, utc
from app.us_research.sec_tags import RAW_METRICS,INSTANT_METRICS


def missing_metric(metric_id, reason='MISSING_INPUT'):
    return {'metric_id': metric_id, 'value': None,
            'unit': 'USD' if metric_id in RAW_METRICS else 'ratio',
            'period': None, 'as_of': None, 'status': 'missing', 'source_id': None,
            'reason_code': reason}


def _ratio(numerator, denominator, subtract_one=False):
    with localcontext() as context:
        context.prec = 34
        value = Decimal(str(numerator)) / Decimal(str(denominator))
        if subtract_one:
            value -= 1
        out = float(value)
    return out if finite_number(out) else None


def _usable(metric):
    return (metric and metric.get('status', 'ok') == 'ok' and finite_number(metric.get('value'))
            and metric.get('unit') == 'USD' and metric.get('period') and metric.get('as_of')
            and metric.get('source_id'))


def compute_metrics(metrics, quote_data, bars, *, schedule=None):
    values = {}
    for metric in metrics:
        key = metric['metric_id']
        if key in values:
            raise ValueError('Duplicate input metric')
        if key in RAW_METRICS:
            item=copy.deepcopy(metric)
            item.setdefault('status','ok')
            if item['status'] in {'ok','stale'}:
                try:
                    period=item['period']
                    end=date.fromisoformat(period['end'])
                    if (not finite_number(item['value']) or item['unit']!='USD' or not item['source_id']
                            or end>utc(item['as_of']).date()):
                        raise ValueError('Invalid metric')
                    if key in INSTANT_METRICS:
                        if period['start'] is not None or period['basis']!='instant':
                            raise ValueError('Instant context required')
                    elif (period['basis'] not in {'Q','YTD','FY'} or
                          date.fromisoformat(period['start'])>end):
                        raise ValueError('Duration context required')
                except (KeyError,TypeError,ValueError):
                    item=missing_metric(key,'INVALID_FINANCIAL_INPUT')
            values[key] = item
    raw = [values.get(key, missing_metric(key, 'NO_STANDARD_TAG')) for key in RAW_METRICS]
    revenue, profit = values.get('revenue'), values.get('net_income')
    margin = missing_metric('profit_margin')
    if _usable(revenue) and _usable(profit):
        if revenue['period'] != profit['period']:
            margin['reason_code'] = 'PERIOD_MISMATCH'
        elif revenue['value'] == 0:
            margin['reason_code'] = 'ZERO_DENOMINATOR'
        elif revenue['period']['basis'] in {'Q', 'YTD', 'FY'}:
            value = _ratio(profit['value'], revenue['value'])
            if value is not None:
                margin = {'metric_id': 'profit_margin', 'value': value, 'unit': 'ratio',
                          'period': copy.deepcopy(revenue['period']),
                          'as_of': max(utc(revenue['as_of']), utc(profit['as_of'])).isoformat(),
                          'status': 'ok', 'source_id': revenue['source_id'],
                          'evidence_ids': sorted({revenue['source_id'], profit['source_id']})}
    change = missing_metric('price_change', 'NO_PREVIOUS_SESSION')
    if (quote_data and finite_number(quote_data.get('price')) and quote_data['price'] > 0
            and quote_data.get('currency', 'USD') == 'USD'
            and quote_data.get('adjustment', 'split_adjusted') == 'split_adjusted'):
        day = quote_data['session']
        # Resolve the actual previous exchange session, not the last available bar.
        calendar = schedule if schedule is not None else sessions(utc(quote_data['as_of']))
        expected = previous_session(day, calendar)
        previous = [bar for bar in bars if bar.get('time') == expected]
        if len(previous) == 1 and finite_number(previous[0].get('close')) and previous[0]['close'] > 0:
            value = _ratio(quote_data['price'], previous[0]['close'], subtract_one=True)
            if value is not None:
                change = {'metric_id': 'price_change', 'value': value, 'unit': 'ratio',
                          'period': {'start': expected, 'end': day, 'basis': 'session'},
                          'as_of': utc(quote_data['as_of']).isoformat(), 'status': 'ok',
                          'source_id': 'quote', 'evidence_ids': ['bars', 'quote']}
    return raw + [margin, change]


def compute_trend(bars, analysis_as_of, *, schedule=None, window=5):
    """Internal qualitative evidence only, never a public metric_id or metric_ref."""
    out = {'status': 'missing', 'direction': None, 'period': None,
           'evidence_ids': [], 'reason_code': 'INSUFFICIENT_BARS'}
    cutoff = utc(analysis_as_of)
    calendar = schedule if schedule is not None else sessions(cutoff)
    days = [day for day, _, closed in calendar if closed <= cutoff - timedelta(minutes=15)][-window:]
    if len(days) < window:
        return out
    by_day = {bar['time']: bar for bar in bars}
    if len(by_day) != len(bars) or any(day not in by_day for day in days):
        return out
    if any(not finite_number(by_day[day].get('close')) or by_day[day]['close'] <= 0 for day in days):
        return out
    first, last = by_day[days[0]]['close'], by_day[days[-1]]['close']
    return {'status': 'ok', 'direction': 'up' if last > first else 'down' if last < first else 'flat',
            'period': {'start': days[0], 'end': days[-1]}, 'evidence_ids': ['bars'], 'reason_code': None}
