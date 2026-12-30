"""E5 task 9: scanner intake batches. All state is in the database so a restart loses nothing."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ScanBatch(Base):
    __tablename__ = "scan_batch"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="open")   # open | closed | committed | rejected | cancelled
    kind: Mapped[str] = mapped_column(String, nullable=False, default="intake")   # intake | initial_load
    game_id: Mapped[str] = mapped_column(ForeignKey("game.id"), nullable=False)
    condition: Mapped[str] = mapped_column(String, nullable=False, default="NM")
    language: Mapped[str] = mapped_column(String, nullable=False, default="en")
    finish: Mapped[str] = mapped_column(String, nullable=False, default="normal")
    expected_count: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(String)
    created_by: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)


class ScanItem(Base):
    __tablename__ = "scan_item"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("scan_batch.id"), nullable=False, index=True)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    file_path: Mapped[str] = mapped_column(String, nullable=False)       # relative to data_dir
    original_name: Mapped[str] = mapped_column(String, nullable=False)
    # pending | ok | blank | no_card_detected | multiple_cards | bad_shape | card_back | unreadable | error
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    decision: Mapped[str | None] = mapped_column(String)                 # accept | review (task 5 refines it)
    set_code: Mapped[str | None] = mapped_column(String)
    number: Mapped[str | None] = mapped_column(String)
    ocr_text: Mapped[str | None] = mapped_column(String)                 # JSON list of OCR lines
    candidates: Mapped[str | None] = mapped_column(String)               # JSON list of card ids
    card_id: Mapped[str | None] = mapped_column(String)                  # chosen card (auto or staff)
    condition: Mapped[str | None] = mapped_column(String)                # None = batch default
    language: Mapped[str | None] = mapped_column(String)
    finish: Mapped[str | None] = mapped_column(String)
    removed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error: Mapped[str | None] = mapped_column(String)
    image_score: Mapped[float | None] = mapped_column(Float)
    reasons: Mapped[str | None] = mapped_column(String)                 # JSON list: no_code, code_not_found, image_mismatch…
    timings_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    recognized_at: Mapped[datetime | None] = mapped_column(DateTime)


class CalibrationSample(Base):
    """E5 task 1: a scan with its correct card. Files live in data/recognition/calibration/<game>/ and
    are kept (the 30-day cleanup only touches batch folders)."""
    __tablename__ = "calibration_sample"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    card_id: Mapped[str] = mapped_column(String, nullable=False)
    image_path: Mapped[str] = mapped_column(String, nullable=False)     # relative to data_dir
    source: Mapped[str] = mapped_column(String, nullable=False)
    scan_item_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
