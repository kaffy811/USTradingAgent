from datetime import datetime, timedelta

import pytest

from app.us_research.adapters.calendar import sessions, select_quote
from tests.data_helpers import UTC, millis


def test_real_calendar_holiday_early_close_and_dst():
    schedule = {d: (o, c) for d, o, c in sessions(datetime(2026, 11, 30, 16, tzinfo=UTC))}
    assert '2026-11-26' not in schedule and '2026-11-28' not in schedule
    assert schedule['2026-11-27'][1].hour == 18
    assert schedule['2026-10-30'][0].hour == 13
    assert schedule['2026-11-02'][0].hour == 14
    assert schedule['2026-03-06'][0].hour == 14
    assert schedule['2026-03-09'][0].hour == 13


def test_weekend_and_opening_delay_use_previous_completed_session():
    schedule = sessions(datetime(2026, 11, 30, 14, 45, tzinfo=UTC))
    rows = [{'t': millis('2026-11-27T17:59:00+00:00'), 'c': 100}]
    for now in (datetime(2026, 11, 29, 12, tzinfo=UTC), datetime(2026, 11, 30, 14, 45, tzinfo=UTC)):
        quote = select_quote(rows, now, schedule)
        assert quote['session'] == '2026-11-27'
        assert quote['session_label'] == '上一交易时段数据'
        assert quote['bar_start'] == '2026-11-27T17:59:00+00:00'
    assert select_quote(rows, datetime(2026, 11, 30, 14, 46, tzinfo=UTC), schedule) is None


@pytest.mark.parametrize('age,accepted', [(15, True), (25, True), (26, False)])
def test_intraday_freshness_boundary(age, accepted):
    now = datetime(2026, 11, 30, 16, tzinfo=UTC)
    end = now - timedelta(minutes=age)
    rows = [{'t': int((end-timedelta(minutes=1)).timestamp()*1000), 'c': 100}]
    assert bool(select_quote(rows, now, sessions(now))) is accepted


def test_future_incomplete_premarket_and_afterhours_bars_never_selected():
    now = datetime(2026, 11, 30, 16, tzinfo=UTC)
    rows = [{'t': millis(stamp), 'c': 100} for stamp in (
        '2026-11-30T13:59:00+00:00', '2026-11-30T15:45:00+00:00',
        '2026-11-30T16:00:00+00:00', '2026-11-30T21:00:00+00:00')]
    assert select_quote(rows, now, sessions(now)) is None


def test_conflicting_minute_bars_are_rejected():
    now = datetime(2026, 11, 30, 16, tzinfo=UTC)
    row = {'t': millis('2026-11-30T15:44:00+00:00'), 'c': 100}
    with pytest.raises(ValueError, match='Conflicting'):
        select_quote([row, {**row, 'c': 101}], now, sessions(now))
