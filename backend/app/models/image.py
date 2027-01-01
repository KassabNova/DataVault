"""E7 image mirror tables (see .kiro/specs/e7-image-mirror/design.md)."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ImageAsset(Base):
    """What should exist: one image of one subject (card face or product) from one source."""
    __tablename__ = "image_asset"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_type: Mapped[str] = mapped_column(String, nullable=False)      # card | product
    subject_id: Mapped[str] = mapped_column(String, nullable=False)
    face: Mapped[str] = mapped_column(String, nullable=False, default="front")
    source: Mapped[str] = mapped_column(String, nullable=False)            # scryfall | tcgplayer
    role: Mapped[str] = mapped_column(String, nullable=False)              # primary | secondary
    game_id: Mapped[str | None] = mapped_column(String)
    source_url: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")  # pending ok failed source_gone disabled
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    game_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=99)
    current_version_id: Mapped[int | None] = mapped_column(Integer)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_error: Mapped[str | None] = mapped_column(String)
    last_http_status: Mapped[int | None] = mapped_column(Integer)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    etag: Mapped[str | None] = mapped_column(String)
    last_modified: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    __table_args__ = (UniqueConstraint("subject_type", "subject_id", "face", "source"),
                      Index("ix_image_asset_queue", "status", "priority", "game_rank", "next_attempt_at"))


class ImageVersion(Base):
    """What was downloaded: one distinct content (sha256) of an asset. Never deleted."""
    __tablename__ = "image_version"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("image_asset.id"), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String, nullable=False)
    sha256: Mapped[str] = mapped_column(String, nullable=False, index=True)
    ext: Mapped[str] = mapped_column(String, nullable=False)
    bytes: Mapped[int] = mapped_column(Integer, nullable=False)                  # the file kept on disk
    source_bytes: Mapped[int | None] = mapped_column(Integer)                  # what was downloaded
    stored_sha256: Mapped[str | None] = mapped_column(String)                  # set when the kept file is a re-encode (D14)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String, nullable=False)
    source_url: Mapped[str] = mapped_column(String, nullable=False)
    etag: Mapped[str | None] = mapped_column(String)
    last_modified: Mapped[str | None] = mapped_column(String)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    __table_args__ = (UniqueConstraint("asset_id", "sha256"),)


class ImageVariant(Base):
    """A smaller WebP made from an original. Regenerable; not backed up."""
    __tablename__ = "image_variant"

    sha256: Mapped[str] = mapped_column(String, primary_key=True)
    variant: Mapped[str] = mapped_column(String, primary_key=True)        # normal | thumb
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    definition_version: Mapped[int] = mapped_column(Integer, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class ImagePlaceholder(Base):
    """A confirmed «image not available» picture of a source: never stored as a real image."""
    __tablename__ = "image_placeholder"

    source: Mapped[str] = mapped_column(String, primary_key=True)
    sha256: Mapped[str] = mapped_column(String, primary_key=True)
    note: Mapped[str | None] = mapped_column(String)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ImageHost(Base):
    """Per-host state across runs: pauses from 429/503 backoff and the circuit breaker."""
    __tablename__ = "image_host"

    host: Mapped[str] = mapped_column(String, primary_key=True)
    paused_until: Mapped[datetime | None] = mapped_column(DateTime)
    pause_reason: Mapped[str | None] = mapped_column(String)
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    backoff_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
