from sqlalchemy import Column, Integer, String, Float, DateTime, Text, ForeignKey, Boolean, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func
from app.database import Base


class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True, index=True)
    cik = Column(String(20), unique=True, index=True, nullable=False)
    ticker = Column(String(20), index=True)
    name = Column(String(500))
    sic = Column(String(10))
    sector_bucket = Column(String(50))  # regular | banking | insurance
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Filing(Base):
    __tablename__ = "filings"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    accession_number = Column(String(50), index=True)
    form = Column(String(20), index=True)
    filing_date = Column(DateTime(timezone=True))
    fiscal_year_end = Column(DateTime(timezone=True))
    fiscal_year = Column(Integer, index=True)
    report_url = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class FinancialMetric(Base):
    __tablename__ = "financial_metrics"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    fiscal_year = Column(Integer, nullable=False)
    metric_name = Column(String(100), nullable=False)
    value = Column(Float)
    unit = Column(String(20))
    source_tag = Column(String(200))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (Index("ix_financial_metrics_company_year_name", "company_id", "fiscal_year", "metric_name", unique=True),)


class LLMCache(Base):
    __tablename__ = "llm_cache"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    filing_accession = Column(String(50))
    history = Column(Text)
    mdna_analysis = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class PrefetchQueue(Base):
    __tablename__ = "prefetch_queue"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(20), unique=True, nullable=False)
    status = Column(String(20), default="pending")  # pending | in_progress | done | failed
    last_run = Column(DateTime(timezone=True))
    error = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AsianStockCache(Base):
    __tablename__ = "asian_stock_cache"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(20), unique=True, nullable=False, index=True)
    name = Column(String(500))
    exchange = Column(String(50))
    currency = Column(String(10))
    market_cap = Column(Float)
    financial_data = Column(Text)  # JSON string of financial table
    cached_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# --------------------------------------------------------------------------- #
# email subscriptions
# --------------------------------------------------------------------------- #
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(320), unique=True, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AuthToken(Base):
    """Single-use, short-lived magic-link token. Only the SHA-256 hash is stored."""

    __tablename__ = "auth_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    email = Column(String(320), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    purpose = Column(String(30), default="magic_link", nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    ticker = Column(String(20), nullable=False, index=True)
    market = Column(String(10), nullable=False)  # US | HK | CN
    company_name = Column(String(500))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("user_id", "ticker", name="uq_watchlist_user_ticker"),)


class FilingEvent(Base):
    """Annual filing discovered by the watcher (one row per company/form/period)."""

    __tablename__ = "filing_events"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(20), nullable=False, index=True)
    market = Column(String(10), nullable=False)
    form = Column(String(30), nullable=False)
    fiscal_period = Column(String(20), nullable=False)  # e.g. "2024"
    filed_at = Column(DateTime(timezone=True), nullable=False)
    url = Column(Text)
    accession = Column(String(60))
    source = Column(String(30))  # SEC | HKEX | CNINFO
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("market", "ticker", "form", "fiscal_period", name="uq_filing_event_period"),
    )


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    filing_event_id = Column(Integer, ForeignKey("filing_events.id"), nullable=False, index=True)
    ticker = Column(String(20), nullable=False, index=True)
    fiscal_period = Column(String(20), nullable=False)
    status = Column(String(20), default="sent", nullable=False)  # sent | dryrun | failed
    detail = Column(Text)
    sent_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("user_id", "ticker", "fiscal_period", name="uq_notification_user_period"),
    )


class PeValueDigest(Base):
    """One immutable weekly P/E-under-3 digest per ISO week."""

    __tablename__ = "pe_value_digests"

    id = Column(Integer, primary_key=True, index=True)
    week = Column(String(10), unique=True, nullable=False, index=True)  # 2026-W50
    payload = Column(Text, nullable=False)
    html = Column(Text, nullable=False)
    item_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    sent_at = Column(DateTime(timezone=True))
    send_mode = Column(String(20))
    send_detail = Column(Text)


class FeedProfile(Base):
    """Interest chips for a signed-in user or an anonymous cookie id."""

    __tablename__ = "feed_profiles"

    id = Column(Integer, primary_key=True, index=True)
    profile_key = Column(String(80), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    interests = Column(Text, default="[]")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class FeedEvent(Base):
    """Impression, click, view or save on one feed card."""

    __tablename__ = "feed_events"

    id = Column(Integer, primary_key=True, index=True)
    profile_key = Column(String(80), nullable=False, index=True)
    content_id = Column(String(120), nullable=False, index=True)
    event_type = Column(String(20), nullable=False)
    tags = Column(Text, default="[]")  # JSON snapshot of the card tags
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
