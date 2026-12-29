"""Accounts: staff users and customers, password login and set-password links
(E0 R1–R3, E8 R3). The caller commits."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import email
from app.config import settings
from app.models.account import LoginMethod, StaffUser
from app.models.customer import Customer
from app.security import set_password as links
from app.security import tokens
from app.security.passwords import burn_time, check_policy, hash_password, verify_password

ROLES = ("owner", "employee")


class AccountError(ValueError):
    pass


class EmailTaken(AccountError):
    pass


class LoginFailed(AccountError):
    """Same message for every cause, so a failed login doesn't reveal which accounts exist."""

    def __init__(self):
        super().__init__("correo o contraseña incorrectos")


@dataclass
class Session:
    token: str
    expires_at: datetime
    typ: str          # staff | customer
    role: str         # owner | employee | customer
    account: StaffUser | Customer


def norm_email(value: str) -> str:
    value = (value or "").strip().lower()
    if "@" not in value or value.startswith("@") or value.endswith("@") or " " in value:
        raise AccountError("correo no válido")
    return value


def link_url(token: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/contrasena/{token}"


def verify_url(token: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/verificar/{token}"


async def send_verification(db: AsyncSession, customer: Customer, by: StaffUser | None = None,
                            template: str = "verify_email") -> None:
    """Email a link that confirms the customer's address (7 days, single use; replaces earlier ones)."""
    token = await links.create(db, customer_id=customer.id, purpose=links.VERIFY, created_by=by.id if by else None)
    await email.send(db, customer.email, template, customer.locale, name=customer.name, url=verify_url(token))


async def verify_email(db: AsyncSession, token: str) -> Customer:
    row = await links.consume(db, token, verify=True)
    customer = await db.get(Customer, row.customer_id) if row.customer_id else None
    if customer is None or not customer.is_active or customer.anonymized_at is not None:
        raise links.InvalidLink("esta cuenta está desactivada")
    customer.email_verified_at = customer.email_verified_at or datetime.utcnow()
    return customer


async def _password(db, *, staff_id=None, customer_id=None) -> LoginMethod | None:
    col = LoginMethod.staff_user_id if staff_id else LoginMethod.customer_id
    return (await db.execute(select(LoginMethod).where(col == (staff_id or customer_id),
                                                        LoginMethod.provider == "password"))).scalar_one_or_none()


async def _set_password(db, password: str, *, staff_id=None, customer_id=None) -> None:
    check_policy(password)
    method = await _password(db, staff_id=staff_id, customer_id=customer_id)
    if method is None:
        db.add(LoginMethod(staff_user_id=staff_id, customer_id=customer_id, provider="password",
                           secret_hash=hash_password(password)))
    else:
        method.secret_hash = hash_password(password)


def _session(account, remember: bool = False) -> Session:
    if isinstance(account, StaffUser):
        token, exp = tokens.issue(account.id, "staff", account.role, account.token_version, remember)
        return Session(token, exp, "staff", account.role, account)
    token, exp = tokens.issue(account.id, "customer", "customer", account.token_version)
    return Session(token, exp, "customer", "customer", account)


# ---- staff ---------------------------------------------------------------

async def staff_count(db: AsyncSession) -> int:
    return (await db.execute(select(func.count()).select_from(StaffUser))).scalar_one()


async def create_staff(db: AsyncSession, name: str, email_addr: str, role: str, *, created_by: StaffUser | None = None,
                       password: str | None = None, send_link: bool = True) -> tuple[StaffUser, str | None]:
    """Create a staff account. With `password` (CLI only) it's usable at once;
    otherwise a set-password link is emailed. Returns (staff, link token)."""
    if role not in ROLES:
        raise AccountError("rol no válido")
    if not name.strip():
        raise AccountError("falta el nombre")
    addr = norm_email(email_addr)
    if (await db.execute(select(StaffUser).where(StaffUser.email == addr))).scalar_one_or_none():
        raise EmailTaken("ya hay una cuenta de staff con ese correo")
    staff = StaffUser(name=name.strip(), email=addr, role=role, is_active=True)
    db.add(staff)
    await db.flush()
    token = None
    if password:
        await _set_password(db, password, staff_id=staff.id)
    else:
        token = await links.create(db, staff_id=staff.id, created_by=created_by.id if created_by else None)
        if send_link:
            await email.send(db, addr, "set_password", staff.locale, name=staff.name, url=link_url(token), staff=True)
    return staff, token


async def update_staff(db: AsyncSession, staff: StaffUser, *, by: StaffUser, name: str | None = None,
                       role: str | None = None, is_active: bool | None = None) -> StaffUser:
    if role is not None and role not in ROLES:
        raise AccountError("rol no válido")
    demoting = (role == "employee" and staff.role == "owner") or (is_active is False and staff.role == "owner")
    if demoting:
        owners = (await db.execute(select(func.count()).select_from(StaffUser).where(
            StaffUser.role == "owner", StaffUser.is_active.is_(True), StaffUser.id != staff.id))).scalar_one()
        if owners == 0:
            raise AccountError("debe quedar al menos un dueño activo")
    if name is not None:
        staff.name = name.strip() or staff.name
    if role is not None and role != staff.role:
        staff.role = role
        staff.token_version += 1
    if is_active is not None and is_active != staff.is_active:
        staff.is_active = is_active
        staff.token_version += 1   # deactivation revokes existing sessions (R1.4)
    return staff


async def resend_staff_link(db: AsyncSession, staff: StaffUser, by: StaffUser | None) -> str:
    token = await links.create(db, staff_id=staff.id, purpose="set", created_by=by.id if by else None)
    await email.send(db, staff.email, "set_password", staff.locale, name=staff.name, url=link_url(token), staff=True)
    return token


# ---- customers -----------------------------------------------------------

async def register_customer(db: AsyncSession, name: str, email_addr: str, password: str, phone: str | None = None,
                            marketing_opt_in: bool = False) -> Session:
    addr = norm_email(email_addr)
    check_policy(password)
    if not name.strip():
        raise AccountError("falta el nombre")
    if (await db.execute(select(Customer).where(Customer.email == addr))).scalar_one_or_none():
        raise EmailTaken("ya hay una cuenta con ese correo; entra o recupera tu contraseña")
    from app.services import customers as cust
    phone = cust.norm_phone(phone)
    await cust.ensure_unique_phone(db, phone)
    customer = Customer(name=name.strip(), email=addr, phone=phone, is_active=True, marketing_opt_in=marketing_opt_in,
                        code=await cust.new_code(db), privacy_accepted_at=datetime.utcnow())
    db.add(customer)
    await db.flush()
    await _set_password(db, password, customer_id=customer.id)
    await send_verification(db, customer, template="welcome")   # welcome email carries the confirm button
    return _session(customer)


async def create_customer_by_staff(db: AsyncSession, name: str, email_addr: str, phone: str | None,
                                   by: StaffUser | None) -> Customer:
    """Staff create the account at the counter; the customer gets a set-password link (R2.2)."""
    addr = norm_email(email_addr)
    if (await db.execute(select(Customer).where(Customer.email == addr))).scalar_one_or_none():
        raise EmailTaken("ya hay un cliente con ese correo")
    from app.services import customers as cust
    phone = cust.norm_phone(phone)
    await cust.ensure_unique_phone(db, phone)
    customer = Customer(name=name.strip(), email=addr, phone=phone, is_active=True, code=await cust.new_code(db))
    db.add(customer)
    await db.flush()
    token = await links.create(db, customer_id=customer.id, created_by=by.id if by else None)
    await email.send(db, addr, "set_password", customer.locale, name=customer.name, url=link_url(token))
    return customer


# ---- login, reset, set password -----------------------------------------

async def login(db: AsyncSession, email_addr: str, password: str, remember: bool = False) -> Session:
    """One login for everyone: staff accounts first, then customers (E8 R3)."""
    try:
        addr = norm_email(email_addr)
    except AccountError:
        burn_time(password)
        raise LoginFailed()
    staff = (await db.execute(select(StaffUser).where(StaffUser.email == addr))).scalar_one_or_none()
    if staff is not None and staff.is_active:
        method = await _password(db, staff_id=staff.id)
        if method and verify_password(password, method.secret_hash):
            method.last_used_at = staff.last_login_at = datetime.utcnow()
            return _session(staff, remember)
    customer = (await db.execute(select(Customer).where(Customer.email == addr))).scalar_one_or_none()
    if customer is not None and customer.is_active:
        method = await _password(db, customer_id=customer.id)
        if method and verify_password(password, method.secret_hash):
            method.last_used_at = datetime.utcnow()
            return _session(customer)
    if staff is None and customer is None:
        burn_time(password)
    raise LoginFailed()


async def request_reset(db: AsyncSession, email_addr: str) -> None:
    """Emails a reset link if the address has an account. Same outcome either way (R2.5)."""
    try:
        addr = norm_email(email_addr)
    except AccountError:
        return
    staff = (await db.execute(select(StaffUser).where(StaffUser.email == addr))).scalar_one_or_none()
    if staff is not None and staff.is_active:
        token = await links.create(db, staff_id=staff.id, purpose="reset")
        await email.send(db, addr, "reset_password", staff.locale, name=staff.name, url=link_url(token), staff=True)
        return
    customer = (await db.execute(select(Customer).where(Customer.email == addr))).scalar_one_or_none()
    if customer is not None and customer.is_active:
        token = await links.create(db, customer_id=customer.id, purpose="reset")
        await email.send(db, addr, "reset_password", customer.locale, name=customer.name, url=link_url(token))


async def set_password_with_link(db: AsyncSession, token: str, password: str) -> Session:
    check_policy(password)
    row = await links.consume(db, token)
    if row.staff_user_id:
        account = await db.get(StaffUser, row.staff_user_id)
        if account is None or not account.is_active:
            raise links.InvalidLink("esta cuenta está desactivada")
        await _set_password(db, password, staff_id=account.id)
    else:
        account = await db.get(Customer, row.customer_id)
        if account is None or not account.is_active:
            raise links.InvalidLink("esta cuenta está desactivada")
        await _set_password(db, password, customer_id=account.id)
        account.email_verified_at = account.email_verified_at or datetime.utcnow()
    account.token_version += 1   # a new password ends other sessions
    return _session(account)


def account_dict(s: Session | None = None, account=None) -> dict:
    account = account or s.account
    if isinstance(account, StaffUser):
        return {"type": "staff", "id": account.id, "name": account.name, "email": account.email, "role": account.role}
    return {"type": "customer", "id": account.id, "name": account.name, "email": account.email, "role": "customer",
            "phone": account.phone}
