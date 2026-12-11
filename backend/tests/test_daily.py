from datetime import date, datetime, timedelta

from app.pipelines.daily import scheduled_retry, update_candidate


def test_before_close_weekend_and_unknown_calendar():
    days = {date(2026, 3, 5), date(2026, 3, 6), date(2026, 3, 9)}
    assert update_candidate(days, datetime(2026, 3, 6, 16, 59)) == date(2026, 3, 5)
    assert update_candidate(days, datetime(2026, 3, 6, 17)) == date(2026, 3, 6)
    assert update_candidate(days, datetime(2026, 3, 7, 17)) == date(2026, 3, 6)
    assert update_candidate(days, datetime(2026, 3, 10, 17)) is None


def test_screen_starts_with_most_recent_normal_reporting_window():
    from app.pipelines.daily import normal_reporting_period

    assert normal_reporting_period(date(2026, 4, 29)) == date(2025, 9, 30)
    assert normal_reporting_period(date(2026, 4, 30)) == date(2026, 3, 31)
    assert normal_reporting_period(date(2026, 12, 11)) == date(2026, 9, 30)


def test_daily_retries_remain_bounded_across_worker_restarts():
    touched = datetime(2026, 12, 11, 9)
    assert not scheduled_retry("partial", 1, touched, touched + timedelta(minutes=14))
    assert scheduled_retry("partial", 1, touched, touched + timedelta(minutes=15))
    assert not scheduled_retry("failed", 2, touched, touched + timedelta(minutes=44))
    assert scheduled_retry("failed", 2, touched, touched + timedelta(minutes=45))
    assert not scheduled_retry("failed", 3, touched, touched + timedelta(days=1))
    assert scheduled_retry("running", 2, touched, touched + timedelta(minutes=20))
    assert not scheduled_retry("published", 1, touched, touched + timedelta(days=1))
