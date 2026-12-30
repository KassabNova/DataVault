"""Entry fees through the POS (E3 R3). Each event with a fee gets an untracked entry SKU; a sale line
carrying `tournament_player_id` marks that player paid; void or return marks them unpaid again."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event
from app.models.sale import Sale
from app.models.sku import SaleLine, Sku
from app.models.tournament import Tournament, TournamentPlayer
from datetime import timezone

from app.store_time import store_tz


def to_local(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc).astimezone(store_tz())


class FeeError(Exception):
    pass


async def ensure_entry_sku(db: AsyncSession, t: Tournament) -> Sku | None:
    """The event's entry SKU, created on first use and kept at the event's current fee. None when it's free."""
    from app.services import skus as sku_svc
    ev = await db.get(Event, t.event_id)
    fee = ev.entry_fee_cents if ev else t.entry_fee_cents
    if not fee:
        return None
    name = f"Inscripción: {t.name} {to_local(ev.starts_at):%d/%m/%Y}" if ev else f"Inscripción: {t.name}"
    sku = await db.get(Sku, ev.entry_sku_id) if ev and ev.entry_sku_id else None
    if sku is None:
        sku = await sku_svc.create_sku(db, {"source": "scratch", "category_id": "event", "name": name, "game_id": t.game_id,
                                            "shelf_price_cents": fee, "tracked": False})
        if ev:
            ev.entry_sku_id = sku.id
    elif sku.shelf_price_cents != fee or sku.name != name:
        sku.shelf_price_cents, sku.name = fee, name
    await db.flush()
    return sku


async def check_lines(db: AsyncSession, pairs: list[tuple[int, Sku | None, int]]) -> None:
    """pairs = (tournament_player_id, sku, quantity) for each entry line of a sale, before it is written."""
    seen = set()
    for pid, sku, qty in pairs:
        if pid in seen:
            raise FeeError("el mismo jugador aparece dos veces en el ticket")
        seen.add(pid)
        p = await db.get(TournamentPlayer, pid)
        if p is None:
            raise FeeError("jugador de torneo no encontrado")
        if p.payment_status != "unpaid":
            raise FeeError(f"{p.display_name} ya tiene su inscripción {'pagada' if p.payment_status == 'paid' else 'exenta'}")
        t = await db.get(Tournament, p.tournament_id)
        ev = await db.get(Event, t.event_id) if t else None
        if sku is None or ev is None or ev.entry_sku_id != sku.id:
            raise FeeError(f"la línea de {p.display_name} no es la inscripción de su torneo")
        if qty != 1:
            raise FeeError("una inscripción por jugador")


async def mark_paid(db: AsyncSession, lines: list[SaleLine]) -> None:
    for ln in lines:
        if ln.tournament_player_id:
            p = await db.get(TournamentPlayer, ln.tournament_player_id)
            p.payment_status, p.sale_line_id, p.waive_reason = "paid", ln.id, None


async def mark_unpaid(db: AsyncSession, lines: list[SaleLine]) -> None:
    for ln in lines:
        if ln.tournament_player_id:
            p = await db.get(TournamentPlayer, ln.tournament_player_id)
            if p is not None and p.sale_line_id == ln.id:
                p.payment_status, p.sale_line_id = "unpaid", None


async def waive(db: AsyncSession, p: TournamentPlayer, reason: str | None) -> None:
    if p.payment_status == "paid":
        raise FeeError("ya pagó; para devolverle el dinero haz una devolución de la venta")
    if reason is None:
        p.payment_status, p.waive_reason = "unpaid", None
        return
    if not reason.strip():
        raise FeeError("escribe el motivo")
    p.payment_status, p.waive_reason = "waived", reason.strip()[:200]


async def summary(db: AsyncSession, t: Tournament) -> dict:
    players = (await db.execute(select(TournamentPlayer).where(TournamentPlayer.tournament_id == t.id,
                                                               TournamentPlayer.status.in_(("checked_in", "dropped", "registered")))
                                .order_by(TournamentPlayer.display_name))).scalars().all()
    line_ids = [p.sale_line_id for p in players if p.sale_line_id]
    lines = {}
    if line_ids:
        for ln, sale in (await db.execute(select(SaleLine, Sale).join(Sale, Sale.id == SaleLine.sale_id).where(SaleLine.id.in_(line_ids)))).all():
            lines[ln.id] = (ln, sale)
    out = []
    for p in players:
        ln = lines.get(p.sale_line_id)
        out.append({"id": p.id, "name": p.display_name, "customer_id": p.customer_id, "status": p.status,
                    "payment_status": p.payment_status, "waive_reason": p.waive_reason,
                    "sale_id": ln[1].id if ln else None, "sale_number": ln[1].number if ln else None,
                    "paid_cents": ln[0].total_cents if ln else 0})
    sku = await ensure_entry_sku(db, t)
    return {"entry_sku_id": sku.id if sku else None, "entry_sku_code": sku.code if sku else None,
            "fee_cents": sku.shelf_price_cents if sku else 0, "players": out,
            "paid": sum(1 for p in out if p["payment_status"] == "paid"),
            "waived": sum(1 for p in out if p["payment_status"] == "waived"),
            "unpaid": sum(1 for p in out if p["payment_status"] == "unpaid"),
            "collected_cents": sum(p["paid_cents"] for p in out)}


async def unpaid_today(db: AsyncSession) -> list[dict]:
    """For the POS: tournaments not finished with checked-in players who still owe the entry."""
    ts = (await db.execute(select(Tournament).where(Tournament.status.in_(("registration", "in_progress", "top_cut")))
                           .order_by(Tournament.id.desc()))).scalars().all()
    out = []
    for t in ts:
        sku = await ensure_entry_sku(db, t)
        if sku is None:
            continue
        ps = (await db.execute(select(TournamentPlayer).where(TournamentPlayer.tournament_id == t.id,
                                                              TournamentPlayer.status.in_(("checked_in", "dropped", "registered")),
                                                              TournamentPlayer.payment_status == "unpaid")
                               .order_by(TournamentPlayer.display_name))).scalars().all()
        if ps:
            out.append({"tournament_id": t.id, "name": t.name, "sku_id": sku.id, "fee_cents": sku.shelf_price_cents,
                        "players": [{"id": p.id, "name": p.display_name, "customer_id": p.customer_id, "status": p.status} for p in ps]})
    return out
