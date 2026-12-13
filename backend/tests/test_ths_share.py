import pytest
from app.providers.base import FetchError
from app.providers.ths_share import PAGE_HOST, PAGE_PATH, ShareUnavailable, parse_share, share_id


def test_ths_share_requires_exact_public_group_url():
    u = f"https://{PAGE_HOST}{PAGE_PATH}"
    assert share_id(f"分享 {u}?client_userid=discard#/index?id=CASEfixture1&st=2") == "CASEfixture1"
    assert share_id(f"https://{PAGE_HOST}.example.test{PAGE_PATH}#/index?id=CASEfixture1&st=2") is None
    for fragment in (
        "#/index?id=CASEfixture1&st=1",
        "#/index?id=CASEfixture1&id=duplicate&st=2",
        "#/index?id=%2f&st=2",
    ):
        with pytest.raises(ValueError):
            share_id(u + fragment)


def test_ths_market_tags_order_dedupe_and_restricted_responses():
    raw = [
        {"market": "151", "code": "920002"},
        {"market": "17", "code": "600251"},
        {"market": "17", "code": "600251"},
        {"market": "33", "code": "600519"},
        {"market": "33", "code": "000786"},
    ]
    payload = {"status_code": 0, "data": {"num": len(raw), "selfstock": raw, "share_userid": "discard"}}
    fields = parse_share(payload)
    assert fields["symbols"] == ["BJ.920002", "SH.600251", "SZ.000786"]
    assert fields["duplicates"] == fields["skipped_count"] == 1
    assert "share_userid" not in fields
    with pytest.raises(FetchError):
        parse_share({"status_code": 0, "data": {"num": len(raw) + 1, "selfstock": raw}})
    with pytest.raises(ShareUnavailable):
        parse_share({"status_code": 30004})
