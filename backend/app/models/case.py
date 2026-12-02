from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy import String, Boolean, DateTime, ForeignKey, Integer, BigInteger, Text, JSON, Float, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    case_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    incident_type: Mapped[str] = mapped_column(String(100), default="General Investigation", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Pending", nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(32), default="Medium", nullable=False)
    investigator_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    quota_mb: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    storage_used_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    encryption_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    encryption_salt: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    encryption_verifier: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recovery_key_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    conclusions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    investigator = relationship("User", foreign_keys=[investigator_id])
    evidence_items: Mapped[List["Evidence"]] = relationship("Evidence", back_populates="case", cascade="all, delete-orphan")


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    evidence_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    safe_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    detected_signature: Mapped[str] = mapped_column(String(128), nullable=False)
    extension: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    original_path: Mapped[str] = mapped_column(String(512), nullable=False)
    working_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    encrypted_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_encrypted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    integrity_status: Mapped[str] = mapped_column(String(32), default="Verified", nullable=False, index=True)
    suspicious_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    suspicious_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    malware_scan_status: Mapped[str] = mapped_column(String(64), default="Not Configured", nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), default="Pending", nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    case: Mapped["Case"] = relationship("Case", back_populates="evidence_items")
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_id])
    metadata_record: Mapped[Optional["EvidenceMetadata"]] = relationship(
        "EvidenceMetadata", back_populates="evidence", uselist=False, cascade="all, delete-orphan"
    )
    hashes: Mapped[List["EvidenceHash"]] = relationship(
        "EvidenceHash", back_populates="evidence", cascade="all, delete-orphan"
    )


class EvidenceMetadata(Base):
    __tablename__ = "evidence_metadata"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"), unique=True, nullable=False)
    file_created_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    file_modified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    file_accessed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    file_birth_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    gps_latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gps_longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    camera_make: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    camera_model: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    device_info: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    author: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    software: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    image_width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    image_height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    audio_codec: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    video_codec: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    exiftool_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    raw_metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    evidence: Mapped["Evidence"] = relationship("Evidence", back_populates="metadata_record")


class EvidenceHash(Base):
    __tablename__ = "evidence_hashes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    copy_type: Mapped[str] = mapped_column(String(32), nullable=False)  # original, working, encrypted
    md5_hash: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verified_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    evidence: Mapped["Evidence"] = relationship("Evidence", back_populates="hashes")
    __table_args__ = (Index("ix_evidence_hashes_ev_copy", "evidence_id", "copy_type"),)
