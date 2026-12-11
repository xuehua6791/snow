from datetime import date, datetime

from app.pipelines.daily import update_candidate


def test_before_close_weekend_and_unknown_calendar():
    days = {date(2026, 3, 5), date(2026, 3, 6), date(2026, 3, 9)}
    assert update_candidate(days, datetime(2026, 3, 6, 16, 59)) == date(2026, 3, 5)
    assert update_candidate(days, datetime(2026, 3, 6, 17)) == date(2026, 3, 6)
    assert update_candidate(days, datetime(2026, 3, 7, 17)) == date(2026, 3, 6)
    assert update_candidate(days, datetime(2026, 3, 10, 17)) is None
