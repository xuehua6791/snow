from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.db import make_engine
from app.main import create_app
from app.models import Observation, QualityCheck, Security
from app.pipelines.ingest import ingest_call, prepare_rows
from app.providers.akshare import VERSION
from app.providers.base import Call, FetchError, Response
from app.repositories.observations import latest_rows
from app.services.market_board import keep_universe
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]
IDENTITY = "SZ.000001"
CALL = Call("income", "模拟来源", "fixture", {})
PERIOD = date(2025, 12, 31)
START, END = date(2025, 1, 1), date(2026, 6, 1)
STAMP = datetime(2026, 3, 1, 0)


def raw(amount=100):
    return {
        "SECURITY_CODE": "000001",
        "REPORT_DATE": "2025-12-31",
        "REPORT_TYPE": "年报",
        "NOTICE_DATE": "2026-02-28",
        "UPDATE_DATE": "2026-02-28",
        "CURRENCY": "CNY",
        "OPERATE_INCOME": amount,
        "OPERATE_COST": 0,
        "NETPROFIT": -3,
    }


class FakeProvider:
    def __init__(self, rows, stamp=STAMP, cached=False):
        self.rows = rows
        self.stamp = stamp
        self.cached = cached

    def fetch(self, call, *, refresh=False):
        if isinstance(self.rows, Exception):
            raise self.rows
        return Response(VERSION, self.stamp, self.rows, self.cached)


@pytest.fixture
def isolated_db(monkeypatch, tmp_path):
    from app.core.config import settings

    monkeypatch.setenv("VC_DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    settings.cache_clear()
    migrations = Config(str(ROOT / "backend" / "alembic.ini"))
    command.upgrade(migrations, "head")
    engine = make_engine(settings())
    yield engine, migrations, settings()
    engine.dispose()
    settings.cache_clear()


def test_migration_round_trip(isolated_db):
    engine, migrations, _ = isolated_db
    assert {"security", "observation", "source", "fetch_run", "quality_check"} <= set(
        inspect(engine).get_table_names()
    )
    command.check(migrations)
    command.downgrade(migrations, "base")
    assert "observation" not in inspect(engine).get_table_names()
    command.upgrade(migrations, "head")
    assert "quality_check" in inspect(engine).get_table_names()


def test_writes_are_idempotent_and_keep_revisions(isolated_db):
    engine, _, _ = isolated_db
    a = ingest_call(engine, FakeProvider([raw(), raw()]), IDENTITY, CALL, START, END, False)
    b = ingest_call(engine, FakeProvider([raw()], cached=True), IDENTITY, CALL, START, END, False)
    revised = ingest_call(
        engine, FakeProvider([raw(110)], datetime(2026, 3, 5)), IDENTITY, CALL, START, END, False
    )
    stale = ingest_call(engine, FakeProvider([raw()]), IDENTITY, CALL, START, END, False)
    assert (a["inserted"], b["inserted"], revised["inserted"], stale["inserted"]) == (1, 0, 1, 0)
    with Session(engine) as session:
        assert session.scalar(select(func.count(Observation.id))) == 2
        recent = latest_rows(session, IDENTITY, ("income",))
        assert recent[0].values["revenue"]["value"] == "110"
        assert recent[0].values["cost"]["value"] == "0"
        assert recent[0].values["adjusted_parent_profit"]["value"] is None
        assert latest_rows(session, IDENTITY, ("income",), as_of=date(2026, 3, 1)) == []
        historical = latest_rows(session, IDENTITY, ("income",), as_of=date(2026, 3, 3))
        assert len(historical) == 1 and historical[0].revision == 1
        assert "duplicate_source_row" in session.scalars(select(QualityCheck.rule)).all()


def test_disclosure_must_precede_analysis_date(isolated_db):
    engine, _, _ = isolated_db
    ingest_call(
        engine, FakeProvider([raw() | {"NOTICE_DATE": "2026-03-03"}]), IDENTITY, CALL, START, END, False
    )
    with Session(engine) as session:
        assert latest_rows(session, IDENTITY, ("income",), as_of=date(2026, 3, 3)) == []
        assert len(latest_rows(session, IDENTITY, ("income",), as_of=date(2026, 3, 4))) == 1


def test_conflicting_rows_are_quarantined():
    entries, issues = prepare_rows(
        IDENTITY, CALL, [raw(), raw(110), raw() | {"SECURITY_CODE": "600103"}], START, END
    )
    assert not entries
    assert {rule for rule, _ in issues} == {"conflicting_source_rows", "invalid_row", "no_usable_rows"}


def test_api_and_failed_fetch_preserve_last_good_snapshot(isolated_db):
    engine, migrations, config = isolated_db
    ingest_call(engine, FakeProvider([raw()]), IDENTITY, CALL, START, END, False)
    failed = ingest_call(engine, FakeProvider(FetchError("模拟上游超时")), IDENTITY, CALL, START, END, False)
    assert failed["status"] == "failed"
    with TestClient(create_app(config)) as client:
        assert (
            client.get("/api/v1/health").json()["database_revision"]
            == ScriptDirectory.from_config(migrations).get_current_head()
        )
        assert client.get("/api/v1/version").json()["stage"] == "V0.8_MARKET_COVERAGE_CANDIDATE"
        assert client.get("/api/v1/securities", params={"query": "0000"}).json()[0]["id"] == IDENTITY
        assert client.get("/api/v1/securities", params={"query": "%"}).json() == []
        assert client.get("/api/v1/securities", params={"query": " "}).status_code == 422
        for path in ("bad", "000001/metrics?period=wrong", "000001/market?days=0"):
            response = client.get(f"/api/v1/securities/{path}")
            assert response.status_code == 422 and "error" in response.json()
        assert client.get("/api/v1/securities/600103").status_code == 404
        result = client.get("/api/v1/securities/000001/updates").json()[0]
        assert result["last_success_utc"] == STAMP.isoformat() and result["retrieved_utc"] is None
        assert result["status"] == "failed" and result["reason"] == "模拟上游超时"
        assert client.get("/api/v1/securities/000001/statements").json()[0]["period"] == PERIOD.isoformat()
        result = client.get("/api/v1/securities/000001/quality").json()
        assert result["current_fields"]["income"] == {"known": 3, "total": 8}
    with Session(engine) as session:
        assert session.scalar(select(func.count(Security.id))) == 1


def test_parallel_ingests_preserve_unique_revision(isolated_db):
    engine, _, _ = isolated_db

    def ingest():
        return ingest_call(engine, FakeProvider([raw()]), IDENTITY, CALL, START, END, False)

    with ThreadPoolExecutor(max_workers=2) as workers:
        runs = list(workers.map(lambda _: ingest(), range(2)))
    assert [run["status"] for run in runs] == ["ok", "ok"]
    assert sorted(run["inserted"] for run in runs) == [0, 1]


def test_mobile_directory_and_rating_are_authenticated_and_preserve_missing_inputs(isolated_db, monkeypatch):
    engine, _, config = isolated_db
    with Session(engine) as session, session.begin():
        keep_universe(
            session,
            [{"security": IDENTITY, "name": "*ST 测试证券", "name_risk_warning": True}],
            "fixture:test-universe",
            STAMP,
        )
    attempts = []

    def failed_ingest(_engine, _provider, identity, call, *_args):
        attempts.append((identity, call.dataset))
        return {"dataset": call.dataset, "status": "failed", "rows": 0, "retrieved_utc": None}

    monkeypatch.setattr("app.api.mobile.ingest_call", failed_ingest)
    config = config.model_copy(update={"mobile_token": SecretStr("test-token")})
    with TestClient(create_app(config, mobile_only=True)) as client:
        base = "/api/v1/mobile"
        endpoint = base + "/securities/000001/rate"
        key = {"Authorization": "Bearer test-token"}
        assert client.get("/api/v1/health").status_code == 404
        assert client.post(endpoint).status_code == 401
        assert client.get(base + "/directory", params={"query": "测试"}).status_code == 401
        listing = client.get(base + "/directory", params={"query": "测试"}, headers=key).json()["matches"]
        assert len(listing) == 1 and listing[0]["id"] == IDENTITY and listing[0]["st"]
        assert client.post(base + "/securities/600251/rate", headers=key).status_code == 404
        assert attempts == []
        response = client.post(endpoint, headers=key)
        assert response.status_code == 200
        data = response.json()
        assert data["rating"]["security"] == IDENTITY and data["rating"]["overall"] is None
        assert {row["status"] for row in data["acquisitions"]} == {"failed"}
        assert "listed_name_risk_warning" in [risk["code"] for risk in data["rating"]["risks"]]
        assert len(attempts) == 4
        assert {dataset for _, dataset in attempts} == {"profile", "income", "balance", "cashflow"}


def test_rating_batch_resumes_and_keeps_historical_evidence_cutoff(isolated_db):
    engine, _, config = isolated_db
    ingest_call(engine, FakeProvider([raw()]), IDENTITY, CALL, START, END, False)
    with TestClient(create_app(config)) as client:
        ancient = client.post("/api/v1/securities/000001/rating", json={"as_of": "2026-03-01"}).json()
        present = client.post("/api/v1/securities/000001/rating", json={"as_of": "2026-03-03"}).json()
        repeated = client.post("/api/v1/securities/000001/rating", json={"as_of": "2026-03-03"}).json()
        assert ancient["evidence"] == []
        assert present["evidence"][0]["disclosed"] == "2026-02-28"
        assert repeated == present
        evidence_id = present["evidence"][0]["id"]
        endpoint = f"/api/v1/ratings/{present['id']}/evidence"
        assert client.get(f"{endpoint}/{evidence_id}").status_code == 200
        assert client.get(f"{endpoint}/{evidence_id + 1}").status_code == 404
        batch = client.post(
            "/api/v1/rating-batches",
            json={
                "symbols": ["000001", "SZ.000001", "600103"],
                "as_of": "2026-03-03",
            },
        ).json()
        url = f"/api/v1/rating-batches/{batch['id']}"
        partial = client.post(url + "/run?count=1").json()
        assert partial["total"] == 2 and not partial["finished"]
        assert partial["results"][0]["id"] == present["id"]
        assert client.get(url).json() == partial
        completed = client.post(url + "/run").json()
        assert completed["finished"] and completed["results"][1]["status"] == "missing_security"
        assert client.post(url + "/run").json() == completed


def test_watchlist_import_rejects_link_and_preserves_order(isolated_db):
    _, _, config = isolated_db
    with TestClient(create_app(config)) as client:
        parsed = client.post(
            "/api/v1/watchlists/preview",
            json={
                "content": "代码,名称\n600103,青山纸业\n000786,北新建材\nSH600103\n999999\nhttps://example.invalid/600206",
            },
        ).json()
        assert parsed["symbols"] == ["SH.600103", "SZ.000786"]
        assert parsed["invalid"] == ["999999"] and parsed["unsupported_links"] == 1
        assert parsed["duplicates"] == 1
        response = client.post("/api/v1/watchlists", json={"name": "示例", "symbols": parsed["symbols"]})
        assert response.status_code == 201
        preset = response.json()
        assert client.get("/api/v1/watchlists").json() == [preset]
        assert (
            client.put(
                f"/api/v1/watchlists/{preset['id']}",
                json={
                    "name": "不能覆盖",
                    "symbols": ["invalid"],
                },
            ).status_code
            == 422
        )
        assert client.get("/api/v1/watchlists").json() == [preset]


def test_sqlite_backup_restore_preserves_schema_and_rejects_overwrite(isolated_db, tmp_path):
    from app.pipelines.backup import copy_database

    engine, migrations, _ = isolated_db
    ingest_call(engine, FakeProvider([raw()]), IDENTITY, CALL, START, END, False)
    backup = tmp_path / "backup.db"
    restoration = tmp_path / "restored.db"
    assert (
        copy_database(tmp_path / "test.db", backup)
        == ScriptDirectory.from_config(migrations).get_current_head()
    )
    assert copy_database(backup, restoration)
    assert backup.is_file() and restoration.is_file()
    with pytest.raises(FileExistsError):
        copy_database(backup, restoration)


def test_daily_lease_blocks_duplicate_claim_and_preserves_outcome(isolated_db):
    from app.pipelines.daily import claim, mark

    engine, _, _ = isolated_db
    day = date(2026, 3, 3)
    token = claim(engine, day, False)
    assert token and claim(engine, day, False) is None
    assert not mark(engine, day, "expired", "published", {})
    assert mark(engine, day, token, "partial", {"coverage": 0.1})
    replacement = claim(engine, day, False)
    assert replacement and replacement != token
    assert mark(engine, day, replacement, "published", {"coverage": 0.9})
    assert claim(engine, day, False) is None


def test_thin_market_coverage_produces_diagnostic_board(isolated_db):
    from app.services.market_board import keep_universe, make_board, normalized_members

    engine, _, _ = isolated_db
    real_source_shape = [
        {"代码": "sz000001", "名称": "模拟股票"},
        {"代码": "sh600000", "名称": "*ST模拟"},
        {"代码": "invalid"},
    ]
    members = normalized_members(real_source_shape)
    with Session(engine) as session, session.begin():
        keep_universe(session, members, "fixture-source", STAMP)
        board = make_board(session, day=date(2026, 3, 3))
        assert not board.publishable
        assert board.payload["universe_size"] == 2
        assert board.payload["coverage"] == 0
        assert board.payload["excluded"] == {"name_risk_warning": 1, "missing_foundation_data": 1}


def test_quote_capture_reuses_observation_but_preserves_exact_capture_link(isolated_db):
    from app.models import QuoteCapture, QuoteCaptureItem
    from app.pipelines.quotes import save_capture
    from app.providers.tencent_quotes import TZ, Quote

    engine, _, _ = isolated_db
    ingest_call(engine, FakeProvider([raw()]), IDENTITY, CALL, START, END, False)
    quote_day = date(2026, 3, 3)
    from decimal import Decimal

    observation = Quote(
        IDENTITY,
        datetime(2026, 3, 3, 10, tzinfo=TZ),
        datetime(2026, 3, 3, 2),
        Decimal(15),
        Decimal(1_500_000),
        {"field": "captured"},
    )
    first = save_capture(engine, quote_day, "intraday", "sample", [observation], {"accepted": 1})
    second = save_capture(engine, quote_day, "intraday", "sample", [observation], {"accepted": 1})
    assert first["stored"] == 1 and second["stored"] == 0
    assert first["linked"] == second["linked"] == 1
    with Session(engine) as session:
        links = session.scalars(select(QuoteCaptureItem)).all()
        assert len(links) == 2 and links[0].observation_id == links[1].observation_id
        assert session.get(QuoteCapture, second["id"]).mode == "intraday"


def test_research_directory_includes_unscored_and_keeps_capture_membership(isolated_db):
    """Synthetic fixture for the last page, missing prices and a later universe change."""
    from decimal import Decimal

    from app.models import QuoteCapture
    from app.pipelines.quotes import save_capture
    from app.providers.tencent_quotes import TZ, Quote
    from app.services.breadth import build_pe_board, store_profit
    from app.services.candidate_screen import store_screen

    engine, _, config = isolated_db
    members = [
        {"security": f"SZ.{i:06}", "name": f"模拟{i}", "name_risk_warning": False} for i in range(1, 14)
    ]
    with Session(engine) as session, session.begin():
        universe = keep_universe(session, members, "fixture", STAMP)
        store_screen(
            session,
            PERIOD,
            universe,
            STAMP,
            {
                "candidates": [
                    {**m, "industry": "模拟行业", "roe": "0.1", "net_margin": "0.2"} for m in members[:10]
                ]
            },
        )
        store_profit(
            session,
            PERIOD,
            STAMP,
            "fixture",
            {
                m["security"]: {"disclosed": "2026-02-28", "parent_net_income_cny": "10" if i < 10 else "-1"}
                for i, m in enumerate(members[:11])
            },
            {},
        )
        keep_universe(session, members[:1], "later", datetime(2026, 3, 5))
    stamp = datetime(2026, 3, 3, 15, tzinfo=TZ)
    quotes = [
        Quote(m["security"], stamp, datetime(2026, 3, 3, 7), Decimal(1), Decimal(100), {})
        for m in members[:12]
    ]
    capture = save_capture(
        engine,
        stamp.date(),
        "close",
        "universe",
        quotes,
        {"started_utc": "2026-03-03T07:00:00", "accepted": 12},
    )
    with Session(engine) as session, session.begin():
        board_id = build_pe_board(session, PERIOD, session.get(QuoteCapture, capture["id"])).id
    with TestClient(create_app(config)) as client:
        path = "/api/v1/market-research"
        result = client.get(path, params={"board_id": board_id, "offset": 9}).json()
        assert result["total"] == 13 and result["ranked"] == 10
        assert result["entries"][0]["score"] == 500
        assert [row["reason_code"] for row in result["entries"][1:]] == [
            "non_positive_ttm_profit",
            "unmatched_financials",
            "missing_quote",
        ]
        missing = client.get(path, params={"scope": "unscored", "query": "模拟13"}).json()
        assert missing["total"] == 1 and missing["entries"][0]["score"] is None
        assert client.get(path, params={"offset": -1}).status_code == 422
        assert client.get("/api/v1/market-pe").json()["entries"][0]["score"] == 50


def test_ths_synthetic_file_capture_and_source_isolation(isolated_db, tmp_path, monkeypatch):
    from app.pipelines import quotes
    from app.providers import ths_quotes
    from app.providers.base import FetchError

    engine, _, config = isolated_db
    config = config.model_copy(update={"quote_provider": "ths", "data_dir": tmp_path})
    ingest_call(engine, FakeProvider([raw()]), IDENTITY, CALL, START, END, False)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 3, 3, 18, tzinfo=tz)

    monkeypatch.setattr(quotes, "datetime", Clock)
    monkeypatch.setattr(ths_quotes, "utc_now", lambda: datetime(2026, 3, 3, 10))
    monkeypatch.setattr(quotes, "TencentQuotes", lambda *_: pytest.fail("unexpected fallback"))

    def collect():
        return quotes.capture(engine, config, date(2026, 3, 3), "close", identities=[IDENTITY])

    with pytest.raises(FetchError):
        collect()
    path = tmp_path / "ths" / "2026-03-03-close.csv"
    path.parent.mkdir()
    path.write_text(
        ",".join(ths_quotes.COLUMNS) + "\n000001,2026-03-03 15:00:00,12.34,1234000", encoding="utf-8-sig"
    )
    first, second = collect(), collect()
    assert first["source"] == ths_quotes.FILE and first["stored"] == 1
    assert second["stored"] == 0 and second["linked"] == 1
    with Session(engine) as session:
        record = session.scalar(select(Observation).where(Observation.source_id == ths_quotes.FILE))
        assert record.values["market_cap"]["value"] == "1234000"
        assert record.values["close"]["original_field"] == "不复权价格(元)"


def test_private_selection_feed(isolated_db, tmp_path):
    """Synthetic universe and THS-format observations only."""
    from decimal import Decimal

    from app.models import QuoteCapture
    from app.pipelines.quotes import save_capture
    from app.providers.tencent_quotes import TZ, Quote
    from app.providers.ths_quotes import FILE, TENCENT
    from app.services.breadth import build_pe_board, store_profit
    from app.services.candidate_screen import store_screen
    from app.services.pick_feed import build_feed, publish

    engine, _, config = isolated_db
    config = config.model_copy(
        update={"mobile_token": SecretStr("testing"), "quote_provider": "ths", "data_dir": tmp_path}
    )
    members = [
        {"security": f"SZ.{i:06}", "name": f"模拟{i}", "name_risk_warning": False} for i in range(1, 12)
    ]
    with Session(engine) as session, session.begin():
        universe = keep_universe(session, members, "fixture", STAMP)
        store_screen(
            session,
            PERIOD,
            universe,
            STAMP,
            {
                "candidates": [
                    {**m, "industry": "模拟行业", "roe": str(11 - i), "net_margin": "0.2"}
                    for i, m in enumerate(members)
                ]
            },
        )
        store_profit(
            session,
            PERIOD,
            STAMP,
            "fixture",
            {m["security"]: {"disclosed": "2026-02-28", "parent_net_income_cny": "10"} for m in members},
            {},
        )
    path = "/api/v1/mobile/selections"
    headers = {"Authorization": "Bearer testing"}
    with TestClient(create_app(config, mobile_only=True)) as client:
        assert client.get(path).status_code == 401
        assert client.get(path, headers=headers).status_code == 503
        for d in (3, 4):
            stamp = datetime(2026, 3, d, 15, tzinfo=TZ)
            quotes = [
                Quote(m["security"], stamp, datetime(2026, 3, d, 7), Decimal(d + 7), Decimal(100 + i), {})
                for i, m in enumerate(members)
            ]
            cap = save_capture(
                engine,
                stamp.date(),
                "close",
                "universe",
                quotes,
                {"started_utc": f"2026-03-0{d}T07:00:00", "accepted": 11, "requested": 11},
                source=FILE,
            )
            with Session(engine) as session, session.begin():
                board = build_pe_board(session, PERIOD, session.get(QuoteCapture, cap["id"]))
                with pytest.raises(ValueError):
                    build_feed(session, board.id, stamp.date(), TENCENT)
                feed, closes = build_feed(session, board.id, stamp.date(), FILE)
            publish(tmp_path, feed, closes, date(2026, 3, d - 1))
            publish(tmp_path, feed, {}, date(2026, 3, d - 1))
        data = client.get(path, headers=headers).json()
        assert len(data["history"]) == 2
        groups = data["selection"]["groups"]
        assert not groups[3]["available"]
        assert groups[1]["picks"][0]["streak"] == 2
        assert groups[1]["review"][0]["pct"] == 10
        assert data["captures"]["source"] == FILE
