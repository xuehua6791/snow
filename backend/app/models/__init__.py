from datetime import date, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Security(Base):
    __tablename__ = "security"

    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    code: Mapped[str] = mapped_column(String(6), index=True)
    exchange: Mapped[str] = mapped_column(String(3))
    name: Mapped[str | None] = mapped_column(String(160), index=True)


class Source(Base):
    __tablename__ = "source"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    publisher: Mapped[str] = mapped_column(String(40))
    adapter_version: Mapped[str] = mapped_column(String(30))


class FetchRun(Base):
    __tablename__ = "fetch_run"

    id: Mapped[int] = mapped_column(primary_key=True)
    security_id: Mapped[str] = mapped_column(ForeignKey("security.id"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))
    dataset: Mapped[str] = mapped_column(String(24))
    variant: Mapped[str] = mapped_column(String(24))
    attempted_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(18))
    rows: Mapped[int]
    inserted: Mapped[int]
    message: Mapped[str | None] = mapped_column(Text)


class Observation(Base):
    """Immutable source row and its standardized rendition."""

    __tablename__ = "observation"
    __table_args__ = (
        UniqueConstraint("security_id", "source_id", "dataset", "natural_key", "revision"),
        Index("ix_observation_lookup", "security_id", "dataset", "period"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    security_id: Mapped[str] = mapped_column(ForeignKey("security.id"))
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))
    dataset: Mapped[str] = mapped_column(String(24))
    natural_key: Mapped[str] = mapped_column(String(250))
    period: Mapped[date | None]
    disclosed: Mapped[date | None]
    upstream_updated: Mapped[date | None]
    period_kind: Mapped[str] = mapped_column(String(24))
    revision: Mapped[int]
    digest: Mapped[str] = mapped_column(String(64))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime)
    quality: Mapped[str] = mapped_column(String(24))
    raw: Mapped[dict] = mapped_column(JSON)
    values: Mapped[dict] = mapped_column(JSON)


class QualityCheck(Base):
    __tablename__ = "quality_check"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("fetch_run.id"), index=True)
    severity: Mapped[str] = mapped_column(String(16))
    rule: Mapped[str] = mapped_column(String(64))
    detail: Mapped[str] = mapped_column(Text)


class RatingRecord(Base):
    __tablename__ = "rating_record"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    security_id: Mapped[str] = mapped_column(ForeignKey("security.id"), index=True)
    as_of: Mapped[date] = mapped_column(index=True)
    created_utc: Mapped[datetime]
    payload: Mapped[dict] = mapped_column(JSON)


class RatingBatch(Base):
    __tablename__ = "rating_batch"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    as_of: Mapped[date | None]
    created_utc: Mapped[datetime]
    symbols: Mapped[list] = mapped_column(JSON)
    results: Mapped[list] = mapped_column(JSON)


class Watchlist(Base):
    __tablename__ = "watchlist"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    symbols: Mapped[list] = mapped_column(JSON)
    created_utc: Mapped[datetime]
    updated_utc: Mapped[datetime]


class UniverseSnapshot(Base):
    __tablename__ = "universe_snapshot"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    observed_utc: Mapped[datetime] = mapped_column(index=True)
    source: Mapped[str] = mapped_column(String(100))
    members: Mapped[list] = mapped_column(JSON)


class MarketBoard(Base):
    __tablename__ = "market_board"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    as_of: Mapped[date] = mapped_column(index=True)
    created_utc: Mapped[datetime] = mapped_column(index=True)
    publishable: Mapped[bool]
    payload: Mapped[dict] = mapped_column(JSON)


class DailyRun(Base):
    __tablename__ = "daily_run"

    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    started_utc: Mapped[datetime]
    touched_utc: Mapped[datetime]
    state: Mapped[str] = mapped_column(String(18))
    token: Mapped[str] = mapped_column(String(32))
    attempts: Mapped[int]
    result: Mapped[dict] = mapped_column(JSON)


class EarningsScreen(Base):
    __tablename__ = "earnings_screen"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    period: Mapped[date] = mapped_column(index=True)
    observed_utc: Mapped[datetime] = mapped_column(index=True)
    universe_id: Mapped[str] = mapped_column(ForeignKey("universe_snapshot.id"))
    payload: Mapped[dict] = mapped_column(JSON)


class QuoteCapture(Base):
    __tablename__ = "quote_capture"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.id"))
    trade_day: Mapped[date] = mapped_column(index=True)
    finished_utc: Mapped[datetime] = mapped_column(index=True)
    mode: Mapped[str] = mapped_column(String(12))
    scope: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict] = mapped_column(JSON)


class QuoteCaptureItem(Base):
    __tablename__ = "quote_capture_item"

    capture_id: Mapped[str] = mapped_column(ForeignKey("quote_capture.id"), primary_key=True)
    security_id: Mapped[str] = mapped_column(ForeignKey("security.id"), primary_key=True)
    observation_id: Mapped[int] = mapped_column(ForeignKey("observation.id"))


class ProfitArchive(Base):
    __tablename__ = "profit_archive"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    period: Mapped[date] = mapped_column(index=True)
    observed_utc: Mapped[datetime] = mapped_column(index=True)
    source: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict] = mapped_column(JSON)


class MarketPEBoard(Base):
    __tablename__ = "market_pe_board"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    capture_id: Mapped[str] = mapped_column(ForeignKey("quote_capture.id"))
    created_utc: Mapped[datetime] = mapped_column(index=True)
    payload: Mapped[dict] = mapped_column(JSON)
