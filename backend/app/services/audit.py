"""Audit log helper."""
import json

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog


async def log_action(db: AsyncSession, entity_type: str, entity_id: int, action: str, changes: dict | None = None,
                     user: str = "staff", actor=None):
    """`actor` (app.security.deps.Actor) records the staff user and IP when known."""
    staff = getattr(actor, "staff", None)
    db.add(AuditLog(
        entity_type=entity_type, entity_id=entity_id, action=action,
        changes=json.dumps(changes, default=str) if changes else None,
        user=staff.email if staff else user,
        staff_user_id=staff.id if staff else None,
        ip=getattr(actor, "ip", None),
    ))
