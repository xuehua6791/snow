from datetime import date, datetime
from decimal import Decimal

from app.providers.tencent_quotes import closing_feed_time, parse_response

DAY = date(2026, 12, 11)
SYMBOL = "SZ.000786"


def message(stamp: str, *, code: str = "000786", price: str = "16.72", capital: str = "283.88") -> bytes:
    columns = [""] * 50
    for index, field in ((2, code), (3, price), (30, stamp), (45, capital)):
        columns[index] = field
    return ('v_sz000786="' + "~".join(columns) + '";').encode()


def test_validated_intraday_price_and_cap_use_provider_timestamp_and_unit():
    rows, rejected = parse_response(
        message("20261211094406"),
        [SYMBOL],
        DAY,
        datetime(2026, 12, 11, 1, 44, 9),
        "intraday",
    )
    assert rejected == {}
    assert rows[0].stamp.isoformat() == "2026-12-11T09:44:06+08:00"
    assert rows[0].capital == Decimal(28_388_000_000)
    assert rows[0].price == Decimal("16.72")


def test_quote_close_cannot_use_morning_or_another_trading_day():
    afternoon = datetime(2026, 12, 11, 9, 15)
    rows, reasons = parse_response(message("20261211094406"), [SYMBOL], DAY, afternoon, "close")
    assert not rows and reasons == {"not_closing_snapshot": 1}
    rows, reasons = parse_response(message("20261210150000"), [SYMBOL], DAY, afternoon, "close")
    assert not rows and reasons == {"wrong_timestamp": 1}
    rows, reasons = parse_response(message("20261211150002"), [SYMBOL], DAY, afternoon, "close")
    assert len(rows) == 1 and not reasons
    rows, reasons = parse_response(
        message("20261211150002"),
        [SYMBOL],
        DAY,
        datetime(2026, 12, 11, 8),
        "close",
    )
    assert not rows and reasons == {"not_closing_snapshot": 1}


def test_wrong_security_rejects_row_and_duplicates_are_ambiguous():
    as_at = datetime(2026, 12, 11, 1, 44, 9)
    rows, reasons = parse_response(message("20261211094406", code="000785"), [SYMBOL], DAY, as_at, "intraday")
    assert not rows and reasons == {"invalid_fields": 1}
    rows, reasons = parse_response(message("20261211094406") * 2, [SYMBOL], DAY, as_at, "intraday")
    assert not rows and reasons == {"duplicate_security": 1}


def test_close_feed_accepts_verified_exchange_publication_windows():
    observed = datetime(2026, 12, 11, 13, 55)
    rows, rejected = parse_response(message("20261211161500"), [SYMBOL], DAY, observed, "close")
    assert len(rows) == 1 and not rejected
    assert closing_feed_time("BJ.920002", datetime.strptime("15:32:32", "%H:%M:%S").time())
    assert not closing_feed_time("BJ.920002", datetime.strptime("16:15:00", "%H:%M:%S").time())
    rows, reasons = parse_response(message("20261211153000"), [SYMBOL], DAY, observed, "close")
    assert not rows and reasons == {"not_closing_snapshot": 1}
