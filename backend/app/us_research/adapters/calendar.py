"""NYSE sessions, including holidays, early closes and DST; never weekday guesses."""
from datetime import datetime, timedelta
from functools import lru_cache

from app.us_research.adapters.common import UTC, finite_number, utc
from app.us_research.contracts import ResearchError


@lru_cache(maxsize=1)
def _calendar():
    import exchange_calendars
    return exchange_calendars.get_calendar('XNYS')


def sessions(now):
    now = utc(now)
    try:
        frame = _calendar().schedule.loc[(now - timedelta(days=400)).date().isoformat():now.date().isoformat()]
        if frame.empty or now.date() > _calendar().last_session.date():
            raise ValueError('Calendar does not cover cutoff')
        return [(str(index.date()), row['open'].to_pydatetime().astimezone(UTC),
                 row['close'].to_pydatetime().astimezone(UTC)) for index, row in frame.iterrows()]
    except (ImportError, KeyError, ValueError, OverflowError) as exc:
        raise ResearchError('CALENDAR_UNAVAILABLE', '交易日历暂不可用。') from exc


def previous_session(day, schedule):
    days = [date for date, _, _ in schedule if date < day]
    return max(days) if days else None


def quote_session(now, schedule, delay_seconds=900):
    eligible = [row for row in schedule if row[1] + timedelta(minutes=1)
                <= now - timedelta(seconds=delay_seconds)]
    return max(eligible, key=lambda row: row[0]) if eligible else None


def select_quote(rows, now, schedule, delay_seconds=900):
    now = utc(now)
    session = quote_session(now, schedule, delay_seconds)
    if session is None:
        return None
    day, opened, closed = session
    cutoff = now - timedelta(seconds=delay_seconds)
    choices = {}
    for row in rows:
        try:
            if not finite_number(row.get('t')) or not finite_number(row.get('c')) or row['c'] <= 0:
                continue
            start = datetime.fromtimestamp(row['t'] / 1000, UTC)
            end = start + timedelta(minutes=1)
            if start.second or start.microsecond or not opened <= start < end <= min(closed, cutoff):
                continue
            if end in choices and choices[end] != row['c']:
                raise ValueError('Conflicting minute bars')
            choices[end] = row['c']
        except (TypeError, OverflowError, OSError):
            continue
    if not choices:
        return None
    end = max(choices)
    current = next((row for row in schedule if row[1] <= now < row[2]), None)
    if current and now >= current[1] + timedelta(seconds=delay_seconds, minutes=1):
        if day != current[0] or now - end > timedelta(minutes=25):
            return None
    elif end < closed - timedelta(minutes=25):
        return None
    return {'price': choices[end], 'currency': 'USD', 'bar_start': (end - timedelta(minutes=1)).isoformat(),
            'as_of': end.isoformat(), 'delay_seconds': delay_seconds, 'price_type': 'minute_close',
            'source_id': 'quote', 'session': day, 'previous_session': previous_session(day, schedule),
            'adjustment': 'split_adjusted',
            'session_label': '正常交易时段延迟数据' if current and current[0] == day else '上一交易时段数据'}
