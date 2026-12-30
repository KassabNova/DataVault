"""Scanner Intake: WebSocket endpoint that watches a folder for scanned card images."""
import asyncio
import json
import logging
import os
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session, get_db
from app.models.scan import ScanSession
from app.services.scanner import compute_phash, compute_phash16, find_matches
from app.services.preprocess import preprocess_scan

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/scan-intake", tags=["scan-intake"])
# Browsers can't send an Authorization header on a WebSocket, but they send the
# same-origin session cookie; the socket checks it itself (staff only).
ws_router = APIRouter(prefix="/api/v1/scan-intake", tags=["scan-intake"])

SCAN_FOLDER = Path("data/scans/incoming")
PROCESSED_FOLDER = Path("data/scans/processed")

# In-memory session state
_active_sessions: dict[int, dict] = {}


class SessionStart(BaseModel):
    game_id: str | None = None
    condition: str = "NM"


class SessionConfirm(BaseModel):
    session_id: int
    items: list[dict]  # [{"card_id": "...", "quantity": 1, "condition": "NM"}]


@router.post("/sessions")
async def start_session(body: SessionStart, db: AsyncSession = Depends(get_db)):
    """Start a new scan intake session."""
    SCAN_FOLDER.mkdir(parents=True, exist_ok=True)
    PROCESSED_FOLDER.mkdir(parents=True, exist_ok=True)

    session = ScanSession(cards_scanned=0, cards_added=0)
    db.add(session)
    await db.commit()
    await db.refresh(session)

    _active_sessions[session.id] = {
        "game_id": body.game_id,
        "condition": body.condition,
        "items": [],
    }
    return {"session_id": session.id, "status": "active", "watch_folder": str(SCAN_FOLDER)}


@router.post("/sessions/{session_id}/end")
async def end_session(session_id: int, db: AsyncSession = Depends(get_db)):
    """End a scan session."""
    session = (await db.execute(select(ScanSession).where(ScanSession.id == session_id))).scalar_one_or_none()
    if not session:
        raise HTTPException(404, "Session not found")
    session.ended_at = datetime.utcnow()
    state = _active_sessions.pop(session_id, {})
    session.cards_scanned = len(state.get("items", []))
    await db.commit()
    return {"session_id": session_id, "status": "ended", "cards_scanned": session.cards_scanned}


@router.post("/sessions/{session_id}/confirm")
async def confirm_session(session_id: int, body: SessionConfirm, db: AsyncSession = Depends(get_db)):
    """Confirm scanned cards and add them to stock as single SKUs."""
    from app.services.skus import add_single_stock

    session = (await db.execute(select(ScanSession).where(ScanSession.id == session_id))).scalar_one_or_none()
    if not session:
        raise HTTPException(404, "Session not found")

    added = 0
    for item in body.items:
        await add_single_stock(
            db, item["card_id"], int(item.get("quantity", 1)), condition=item.get("condition", "NM"),
            language=item.get("language", "en"), finish="foil" if item.get("is_foil") else "normal",
            reason="intake", ref_type="scan_session", ref_id=session_id)
        added += 1

    session.cards_added = added
    session.ended_at = datetime.utcnow()
    await db.commit()
    _active_sessions.pop(session_id, None)
    return {"session_id": session_id, "cards_added": added}


@router.get("/sessions")
async def list_sessions(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ScanSession).order_by(ScanSession.started_at.desc()).limit(20))).scalars().all()
    return [
        {"id": s.id, "started_at": s.started_at.isoformat() if s.started_at else None,
         "ended_at": s.ended_at.isoformat() if s.ended_at else None,
         "cards_scanned": s.cards_scanned, "cards_added": s.cards_added}
        for s in rows
    ]


async def _ws_is_staff(websocket: WebSocket) -> bool:
    from app.database import async_session
    from app.security.deps import COOKIE, _account
    token = websocket.cookies.get(COOKIE)
    async with async_session() as db:
        claims, account = await _account(token, db)
    return bool(claims and claims.typ == "staff")


@ws_router.websocket("/ws/{session_id}")
async def scan_intake_ws(websocket: WebSocket, session_id: int):
    """WebSocket: watches scan folder and streams match results in real-time."""
    if not await _ws_is_staff(websocket):
        await websocket.close(code=4401)  # not logged in as staff
        return
    await websocket.accept()
    # E5 task 9: the folder now belongs to the batch watcher (app.recognition.intake); this old live view stops reading it.
    await websocket.send_json({"error": "El escaneo ahora va por lotes (Escanear → nuevo lote)."})
    await websocket.close()
    return

    state = _active_sessions.get(session_id)  # noqa: unreachable — kept until task 11 replaces the page
    if not state:
        await websocket.send_json({"error": "Session not found or inactive"})
        await websocket.close()
        return

    game_id = state.get("game_id")
    await websocket.send_json({"type": "connected", "session_id": session_id, "watch_folder": str(SCAN_FOLDER)})

    # Track already-processed files
    seen_files: set[str] = set()

    try:
        while session_id in _active_sessions:
            # Check for new files in scan folder
            new_files = []
            if SCAN_FOLDER.exists():
                for f in SCAN_FOLDER.iterdir():
                    if f.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp', '.bmp') and f.name not in seen_files:
                        new_files.append(f)
                        seen_files.add(f.name)

            for f in new_files:
                try:
                    image_bytes = f.read_bytes()

                    # Preprocess: detect card region and crop from full-page scan
                    cropped_bytes, crop_debug = preprocess_scan(image_bytes, game_id=game_id)
                    debug_info = {"filename": f.name, "size_bytes": len(image_bytes), "cropped_size": len(cropped_bytes), **crop_debug}

                    matches = []

                    # Send cropped image to client for OCR
                    import base64
                    debug_info["method"] = "ocr_pending"
                    debug_info["cropped_b64"] = base64.b64encode(cropped_bytes).decode()

                    # Build result
                    result = {
                        "type": "scan_result",
                        "filename": f.name,
                        "matches": matches,
                        "debug": debug_info,
                        "timestamp": datetime.utcnow().isoformat(),
                    }

                    # Add to session state
                    state["items"].append(result)

                    # Move file to processed
                    f.rename(PROCESSED_FOLDER / f.name)

                    # Send to client
                    await websocket.send_json(result)

                except Exception as e:
                    await websocket.send_json({"type": "error", "filename": f.name, "message": str(e)})

            # Also check for messages from client (e.g., manual end)
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=1.0)
                data = json.loads(msg)
                if data.get("action") == "end":
                    break
            except asyncio.TimeoutError:
                pass

    except WebSocketDisconnect:
        logger.info("Scanner intake WS disconnected for session %d", session_id)
