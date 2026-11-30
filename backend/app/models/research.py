"""Two US business tables; the existing account and stock PKs are unchanged."""
import uuid
from datetime import date, datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

def utcnow():
    return datetime.now(timezone.utc)

Json = JSON().with_variant(JSONB, 'postgresql')
ACTIVE = "status IN ('queued','fetching','analyzing','validating')"

class ResearchReport(Base):
    __tablename__ = 'research_reports'
    __table_args__ = (
        CheckConstraint("status IN ('queued','fetching','analyzing','validating','completed','partial','failed')", name='ck_us_report_status'),
        CheckConstraint('attempt BETWEEN 0 AND 2', name='ck_us_report_attempt'),
        CheckConstraint('upstream_attempt_count BETWEEN 0 AND 12', name='ck_us_report_http'),
        CheckConstraint('(lease_token IS NULL) = (lease_until IS NULL)', name='ck_us_report_lease_pair'),
        CheckConstraint("(status IN ('completed','partial','failed')) = (finished_at IS NOT NULL)", name='ck_us_report_terminal'),
        CheckConstraint("status NOT IN ('fetching','analyzing','validating') OR (lease_token IS NOT NULL AND deadline_at IS NOT NULL AND attempt >= 1)", name='ck_us_report_active_lease'),
        CheckConstraint('expires_at IS NULL OR expires_at <= retain_until', name='ck_us_report_retention'),
        Index('uq_us_report_admission', 'admission_key', unique=True, postgresql_where=text(ACTIVE), sqlite_where=text(ACTIVE)),
        Index('uq_us_report_evidence', 'cache_key', unique=True, postgresql_where=text(ACTIVE + ' AND cache_key IS NOT NULL'), sqlite_where=text(ACTIVE + ' AND cache_key IS NOT NULL')),
        Index('ix_us_report_cache', 'cache_key', 'expires_at'),
        Index('ix_us_report_queue', 'status', 'created_at'),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    security_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('stock_master.id'))
    admission_key: Mapped[str] = mapped_column(Text)
    cache_key: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default='queued')
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    lease_token: Mapped[uuid.UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retain_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data_snapshot_jsonb: Mapped[dict | None] = mapped_column(Json)
    source_status_jsonb: Mapped[dict | None] = mapped_column(Json)
    report_jsonb: Mapped[dict | None] = mapped_column(Json)
    token_usage_jsonb: Mapped[dict] = mapped_column(Json, default=lambda: {'calls': []})
    upstream_attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64))
    model_version: Mapped[str] = mapped_column(String(128))
    prompt_version: Mapped[str] = mapped_column(String(32))
    schema_version: Mapped[str] = mapped_column(String(16), default='1.0')

class AnalysisRun(Base):
    __tablename__ = 'analysis_runs'
    __table_args__ = (
        UniqueConstraint('user_id', 'idempotency_key', name='uq_us_run_idempotency'),
        CheckConstraint("quota_state IN ('not_charged','reserved','settled','released')", name='ck_us_run_quota'),
        CheckConstraint("(quota_state = 'not_charged') = (quota_date IS NULL)", name='ck_us_run_quota_date'),
        CheckConstraint("NOT cache_hit OR quota_state IN ('not_charged','released')", name='ck_us_run_cached_quota'),
        Index('ix_us_run_history', 'user_id', 'created_at', 'id'),
        Index('uq_us_run_payer', 'report_id', unique=True,
              postgresql_where=text("quota_state IN ('reserved','settled')"),
              sqlite_where=text("quota_state IN ('reserved','settled')")),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('app_users.id', ondelete='CASCADE'))
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('research_reports.id'))
    idempotency_key: Mapped[uuid.UUID]
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    ticker: Mapped[str] = mapped_column(String(32))
    company_name: Mapped[str] = mapped_column(String(128))
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    quota_state: Mapped[str] = mapped_column(String(16), default='not_charged')
    quota_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    retain_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
