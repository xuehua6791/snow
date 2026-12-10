from datetime import date
from decimal import Decimal

import pytest
from app.core.normalize import number, parse_date, security_id


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("000786", "SZ.000786"),
        ("sh600206", "SH.600206"),
        ("603960.SH", "SH.603960"),
        (" BJ:920001 ", "BJ.920001"),
    ],
)
def test_normalizes_a_share_codes(raw, expected):
    assert security_id(raw) == expected


@pytest.mark.parametrize("raw", ["600206.SZ", "123456", "786", "１２３４５６", "SH/600206"])
def test_rejects_incorrect_codes(raw):
    with pytest.raises(ValueError):
        security_id(raw)


def test_dates():
    assert parse_date("20240229") == date(2024, 2, 29)
    assert parse_date("2025-11-03T00:00:00.000") == date(2025, 11, 3)
    assert parse_date(None) is None
    with pytest.raises(ValueError):
        parse_date("20230229")


def test_numbers_have_explicit_units_and_nulls():
    assert number("1,234.50", "万元") == Decimal("12345000")
    assert number("1.23", "亿元") == Decimal("123000000")
    assert number("2.56%", "percent") == Decimal("0.0256")
    assert number(-3, "万股") == Decimal("-30000")
    assert number("0") == 0
    assert number("--") is None and number(float("nan")) is None
    with pytest.raises(ValueError):
        number("2%", "ratio")
