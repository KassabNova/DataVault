"""Server-side account commands (work without the API):

    python -m app.cli create-owner --name "Andre" --email you@example.com
    python -m app.cli reset-staff-password --email you@example.com

Both print a one-time set-password link (valid 48 h) and also email it when
email is configured. `--password` sets it directly instead (asked twice when
the flag is given without a value).
"""
import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from app.database import async_session
from app.models.account import StaffUser
from app.security.passwords import WeakPassword
from app.services import accounts


def _ask_password() -> str:
    first = getpass.getpass("Contraseña (mín. 10): ")
    if first != getpass.getpass("Repite la contraseña: "):
        sys.exit("las contraseñas no coinciden")
    return first


async def create_owner(name: str, email: str, password: str | None) -> None:
    async with async_session() as db:
        try:
            staff, token = await accounts.create_staff(db, name, email, "owner", password=password)
        except (accounts.AccountError, WeakPassword) as exc:
            sys.exit(f"error: {exc}")
        await db.commit()
        print(f"Dueño creado: {staff.name} <{staff.email}> (id {staff.id})")
        if token:
            print(f"Enlace para crear la contraseña (48 h): {accounts.link_url(token)}")


async def reset_staff_password(email: str, password: str | None) -> None:
    async with async_session() as db:
        staff = (await db.execute(select(StaffUser).where(StaffUser.email == email.strip().lower()))).scalar_one_or_none()
        if staff is None:
            sys.exit("no hay staff con ese correo")
        staff.is_active = True
        if password:
            try:
                await accounts._set_password(db, password, staff_id=staff.id)
            except WeakPassword as exc:
                sys.exit(f"error: {exc}")
            staff.token_version += 1
            await db.commit()
            print(f"Contraseña cambiada para {staff.email}")
        else:
            token = await accounts.resend_staff_link(db, staff, None)
            await db.commit()
            print(f"Enlace para crear la contraseña (48 h): {accounts.link_url(token)}")


async def run_job(name: str, params: dict) -> int:
    """Run a scheduled job now and wait for it (used by deploy/setup.sh)."""
    import app.jobs.handlers  # noqa: F401  registers every job
    from app.jobs.runner import create_run, execute_run, sync_jobs
    async with async_session() as db:
        await sync_jobs(db)
        await db.commit()
        run = await create_run(db, name, "cli", params)
    done = await execute_run(async_session, run.id)
    print(f"{name}: {done.status}" + (f" — {done.error}" if done.error else ""))
    return 0 if done.status == "succeeded" else 1


async def enable_games(ids: list[str]) -> None:
    from datetime import datetime
    from app.models.game import Game
    async with async_session() as db:
        for g in (await db.execute(select(Game))).scalars():
            want = g.id in ids
            if want and not g.enabled:
                g.enabled_at = datetime.utcnow()
            g.enabled = want
        await db.commit()
        print("enabled:", ", ".join(g.id for g in (await db.execute(select(Game).where(Game.enabled.is_(True)))).scalars()))


async def mp_check(amount_cents: int, email: str, get: str | None, max_installments: int, return_url: str | None) -> int:
    """E19: create one Checkout Pro order on a Mercado Pago TEST account (no database rows) and print its checkout
    link, or `--get ORD…` to print an order's status. Refuses a non-test account so it can never charge anyone."""
    import uuid
    from app.payments import mercadopago as mp
    if not mp.configured():
        print("TCG_MP_ACCESS_TOKEN is not set (backend/.env)")
        return 2
    c = mp.Client()
    try:
        if not await c.is_test_account():
            print("Refusing: this token is not a Mercado Pago test user. Use the test credentials of the app.")
            return 2
        if get:
            data = await c.get_order(get)
        else:
            body = mp.order_body(amount_cents=amount_cents, external_reference=f"S7-check-{uuid.uuid4().hex[:8]}",
                                 email=email, items=[{"title": "Prueba Sector Seven", "quantity": 1, "unit_price_cents": amount_cents}],
                                 max_installments=max_installments, return_url=return_url)
            data = await c.create_order(body, str(uuid.uuid4()))
    except mp.MPError as e:
        print(f"error {e.status}: {e.body}")
        return 1
    for k, v in mp.summary(data).items():
        print(f"{k}: {v}")
    return 0


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-owner")
    c.add_argument("--name", required=True)
    c.add_argument("--email", required=True)
    c.add_argument("--password", nargs="?", const="__ask__")
    r = sub.add_parser("reset-staff-password")
    r.add_argument("--email", required=True)
    r.add_argument("--password", nargs="?", const="__ask__")
    j = sub.add_parser("run-job")
    j.add_argument("name")
    j.add_argument("--params", default="{}", help="JSON")
    g = sub.add_parser("enable-games")
    g.add_argument("ids", help="comma list, e.g. riftbound,mtg,pokemon")
    m = sub.add_parser("mp-check", help="E19: create a Checkout Pro order on the Mercado Pago test account")
    m.add_argument("--amount", type=float, default=50.0, help="MXN")
    m.add_argument("--email", default="test_payer@example.com")
    m.add_argument("--months", type=int, default=1, help="max installments")
    m.add_argument("--return-url", default=None)
    m.add_argument("--get", default=None, help="print the status of this MP order id instead")
    args = ap.parse_args(argv)
    if args.cmd == "run-job":
        import json
        sys.exit(asyncio.run(run_job(args.name, json.loads(args.params))))
    if args.cmd == "mp-check":
        sys.exit(asyncio.run(mp_check(round(args.amount * 100), args.email, args.get, args.months, args.return_url)))
    if args.cmd == "enable-games":
        asyncio.run(enable_games([x.strip() for x in args.ids.split(",") if x.strip()]))
        return
    password = _ask_password() if args.password == "__ask__" else args.password
    if args.cmd == "create-owner":
        asyncio.run(create_owner(args.name, args.email, password))
    else:
        asyncio.run(reset_staff_password(args.email, password))


if __name__ == "__main__":
    main()
