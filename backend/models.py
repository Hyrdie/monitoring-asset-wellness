import enum
from datetime import date, datetime

from sqlalchemy import (
    ARRAY, BigInteger, Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Role(str, enum.Enum):
    admin = "admin"
    uploader = "uploader"
    viewer = "viewer"


class UploadStatus(str, enum.Enum):
    processing = "processing"
    succeeded = "succeeded"
    failed = "failed"


def _enum(cls, name):
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


TextArray = ARRAY(Text)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role, "user_role"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Incremented to revoke issued sessions (password reset, deactivation, role change).
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Upload(Base):
    __tablename__ = "uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(255), default="")
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str | None] = mapped_column(String(512))
    snapshot_date: Mapped[date] = mapped_column(Date)
    status: Mapped[UploadStatus] = mapped_column(_enum(UploadStatus, "upload_status"))
    error: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User | None] = relationship()


class Snapshot(Base):
    __tablename__ = "snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_date: Mapped[date] = mapped_column(Date, unique=True)
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("uploads.id"))
    acr_cutoff: Mapped[float | None] = mapped_column(Float)
    acr_size: Mapped[int] = mapped_column(Integer)
    top_count: Mapped[int] = mapped_column(Integer)
    observed_months: Mapped[list[str]] = mapped_column(TextArray)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def _snapshot_fk():
    return mapped_column(ForeignKey("snapshots.id", ondelete="CASCADE"), index=True)


class MaximoAsset(Base):
    __tablename__ = "maximo_assets"
    __table_args__ = (UniqueConstraint("snapshot_id", "kks"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    snapshot_id: Mapped[int] = _snapshot_fk()
    position: Mapped[int] = mapped_column(Integer)
    kks: Mapped[str] = mapped_column(String(64))
    plant: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    wellness: Mapped[str] = mapped_column(String(32))
    operation: Mapped[str] = mapped_column(String(64))
    last_acr: Mapped[float | None] = mapped_column(Float)
    last_mpi: Mapped[float | None] = mapped_column(Float)
    judgement_at: Mapped[datetime | None] = mapped_column(DateTime)
    install_at: Mapped[datetime | None] = mapped_column(DateTime)
    install_raw: Mapped[str] = mapped_column(Text)
    program: Mapped[str] = mapped_column(Text)
    last_wo: Mapped[str] = mapped_column(String(64))
    judgement_wo: Mapped[str] = mapped_column(String(64))
    judgement_wo_status: Mapped[str] = mapped_column(String(64))
    parent: Mapped[str] = mapped_column(String(64))
    systems: Mapped[list[str]] = mapped_column(TextArray)


class UnitAsset(Base):
    __tablename__ = "unit_assets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    snapshot_id: Mapped[int] = _snapshot_fk()
    position: Mapped[int] = mapped_column(Integer)
    kks: Mapped[str] = mapped_column(String(64), index=True)
    plant: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    sheet_wellness: Mapped[str] = mapped_column(String(32))
    last_wellness: Mapped[str] = mapped_column(String(32))
    sheet_acr: Mapped[float | None] = mapped_column(Float)
    sheet_age: Mapped[str] = mapped_column(String(64))
    operating_age: Mapped[str] = mapped_column(String(64), default="", server_default="")
    spare_parts: Mapped[str] = mapped_column(String(64), default="", server_default="")
    sheet_mpi: Mapped[float | None] = mapped_column(Float)
    age_category: Mapped[str] = mapped_column(String(16), default="", server_default="")
    condition_text: Mapped[str] = mapped_column(Text, default="", server_default="")
    condition_category: Mapped[str] = mapped_column(String(16), default="", server_default="")
    follow_up_points: Mapped[list[str]] = mapped_column(TextArray)
    has_fo_history: Mapped[bool] = mapped_column(Boolean)
    top_acr: Mapped[bool] = mapped_column(Boolean)
    systems: Mapped[list[str]] = mapped_column(TextArray)


class ForcedOutage(Base):
    __tablename__ = "forced_outages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    snapshot_id: Mapped[int] = _snapshot_fk()
    position: Mapped[int] = mapped_column(Integer)
    kks: Mapped[str] = mapped_column(String(64))
    plant: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(64))
    system: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
    mwh_losses: Mapped[float | None] = mapped_column(Float)
    action_plan: Mapped[str] = mapped_column(Text)


class ServiceRequest(Base):
    __tablename__ = "service_requests"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    snapshot_id: Mapped[int] = _snapshot_fk()
    position: Mapped[int] = mapped_column(Integer)
    sr_number: Mapped[str] = mapped_column(String(128))
    kks: Mapped[str] = mapped_column(String(64))
    plant: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32))
    work_order: Mapped[str] = mapped_column(String(64))
    work_order_status: Mapped[str] = mapped_column(String(32))
    sr_type: Mapped[str] = mapped_column(String(32))
    reported_at: Mapped[datetime | None] = mapped_column(DateTime)
    systems: Mapped[list[str]] = mapped_column(TextArray)


class WorkOrder(Base):
    __tablename__ = "work_orders"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    snapshot_id: Mapped[int] = _snapshot_fk()
    position: Mapped[int] = mapped_column(Integer)
    wo_number: Mapped[str] = mapped_column(String(128))
    kks: Mapped[str] = mapped_column(String(64), index=True)
    plant: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    work_type: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))
    reported_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    sr_number: Mapped[str] = mapped_column(String(128))
    systems: Mapped[list[str]] = mapped_column(TextArray)


class DataIssue(Base):
    __tablename__ = "data_issues"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    snapshot_id: Mapped[int] = _snapshot_fk()
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(128))
    kks: Mapped[str] = mapped_column(String(64))
    plant: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(64))
    note: Mapped[str] = mapped_column(Text)
    systems: Mapped[list[str]] = mapped_column(TextArray)


class AgeConfirmation(Base):
    """A user's check of whether an asset's age category (M/T/ST) still matches its current condition."""
    __tablename__ = "age_confirmations"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kks: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(16))  # category recorded in the data at the time
    confirmed_category: Mapped[str] = mapped_column(String(16), default="", server_default="")  # M, T or ST
    decision: Mapped[str] = mapped_column(String(16))  # "sesuai" when confirmed equals recorded, else "tidak_sesuai"
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    username: Mapped[str] = mapped_column(String(64))
    full_name: Mapped[str] = mapped_column(String(120), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    username: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64), index=True)
    target_type: Mapped[str | None] = mapped_column(String(64))
    target_id: Mapped[str | None] = mapped_column(String(128))
    details: Mapped[dict | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)
