"""Shared test fixtures.

The app creates its database engine at import time from TCG_DATABASE_URL, so this
module points that variable at a temporary file BEFORE importing anything from
`app`. The schema is built once per session with the real Alembic migrations and
saved as a template; every test gets a fresh copy of that template.
"""
import os
import shutil
import tempfile
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="tcg-tests-"))
_DB_PATH = _TMP_DIR / "test.db"
_TEMPLATE_PATH = _TMP_DIR / "template.db"

os.environ["TCG_DATABASE_URL"] = f"sqlite+aiosqlite:///{_DB_PATH}"
os.environ.setdefault("TCG_ENV", "test")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.database import async_session, engine  # noqa: E402
from app.main import app  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent


def alembic_config(db_path: Path) -> Config:
    """Alembic config pointed at `db_path`, usable from any working directory."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    return cfg


def _migrate(db_path: Path) -> None:
    command.upgrade(alembic_config(db_path), "head")


@pytest.fixture(scope="session", autouse=True)
def _template_db():
    """Build the schema once from the migrations."""
    _migrate(_TEMPLATE_PATH)
    yield
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
async def _fresh_db(_template_db):
    """Give each test a clean copy of the migrated schema."""
    await engine.dispose()
    # The app opens the DB in WAL mode; drop leftover -wal/-shm files so they
    # aren't replayed onto the fresh copy.
    for suffix in ("-wal", "-shm"):
        Path(f"{_DB_PATH}{suffix}").unlink(missing_ok=True)
        Path(f"{_TMP_DIR / 'history.db'}{suffix}").unlink(missing_ok=True)
    (_TMP_DIR / "history.db").unlink(missing_ok=True)      # E17: the price history file starts empty too
    shutil.copyfile(_TEMPLATE_PATH, _DB_PATH)
    yield
    await engine.dispose()


@pytest.fixture
async def db():
    """An AsyncSession on the test database."""
    async with async_session() as session:
        yield session


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    from app.security import rate_limit
    rate_limit.reset_all()


@pytest.fixture
async def anon():
    """HTTP client with no session. Lifespan (background workers) does not run."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def client(db):
    """HTTP client logged in as an owner (header token; a per-request
    Authorization header overrides it). Most API tests are about features, not
    access; access rules are in test_route_classification.py."""
    from app.services import accounts
    await accounts.create_staff(db, "Test Owner", "test-owner@s7.mx", "owner", password="clave-de-pruebas")
    await db.commit()
    session = await accounts.login(db, "test-owner@s7.mx", "clave-de-pruebas")
    await db.commit()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test",
                           headers={"Authorization": f"Bearer {session.token}"}) as c:
        yield c


@pytest.fixture(autouse=True)
def outbox(tmp_path):
    """Every test sends email to a temp folder; returns a helper to read them."""
    from email import message_from_bytes, policy

    from app import email as mail

    folder = tmp_path / "outbox"
    mail.use_sender(mail.FileSender(folder))

    class Outbox:
        def messages(self):
            return [message_from_bytes(p.read_bytes(), policy=policy.default) for p in sorted(folder.glob("*.eml"))] if folder.exists() else []

        def last_link(self, to: str | None = None) -> str:
            import re
            for msg in reversed(self.messages()):
                if to and msg["To"] != to:
                    continue
                body = msg.get_body(("plain",)).get_content()
                return re.search(r"/contrasena/([A-Za-z0-9_\-]+)", body).group(1)
            raise AssertionError("no email with a link")

    yield Outbox()
    mail.use_sender(None)


@pytest.fixture
async def owner_token(db):
    """An owner account with a password, logged in."""
    from app.services import accounts
    await accounts.create_staff(db, "Dueña", "owner@s7.mx", "owner", password="contraseña-larga")
    await db.commit()
    s = await accounts.login(db, "owner@s7.mx", "contraseña-larga")
    await db.commit()
    return s.token
