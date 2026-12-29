"""E6 task 7: nightly backup job, retention, disk checks, restore."""
import gzip
import json
import shutil
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import update

from app import backup
from app.config import settings
from app.database import async_session
from app.jobs.runner import create_run, execute_run, sync_jobs
from app.models.job import Job
from tests.conftest import alembic_config

try:
    import pysqlite3 as sqlite3
except ImportError:  # pragma: no cover
    import sqlite3


@pytest.fixture
def disk(tmp_path, monkeypatch):
    """A backup folder with its marker, plus a data dir with a TCGCSV archive."""
    target = tmp_path / "backup"
    target.mkdir()
    (target / backup.MARKER).touch()
    data = tmp_path / "data"
    (data / "tcgcsv" / "archive" / "riftbound").mkdir(parents=True)
    (data / "tcgcsv" / "archive" / "riftbound" / "2026-12-27.zip").write_bytes(b"zip1")
    monkeypatch.setattr(settings, "backup_dir", target)
    monkeypatch.setattr(settings, "data_dir", data)
    monkeypatch.setattr(settings, "backup_allow_same_device", True)
    return target, data


async def _run():
    async with async_session() as db:
        await sync_jobs(db)
        run = await create_run(db, "nightly_backup", "manual")
    return await execute_run(async_session, run.id)


def test_retention_keeps_daily_weekly_monthly():
    days = [date(2026, 12, 29) - timedelta(days=i) for i in range(400)]
    keep = backup.retention(days, daily=14, weekly=8, monthly=12)
    assert set(days[:14]) <= keep
    assert len({d.isocalendar()[:2] for d in keep}) >= 8
    assert len({(d.year, d.month) for d in keep}) == 12
    assert date(2026, 1, 31) in keep and date(2025, 12, 31) not in keep  # 12 months back, newest of each
    assert len(keep) <= 14 + 8 + 12


def test_target_checks(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(backup.BackupError, match="no está configurado"):
        backup.check_target(None, data)
    folder = tmp_path / "b"
    with pytest.raises(backup.BackupError, match="no existe"):
        backup.check_target(folder, data)
    folder.mkdir()
    with pytest.raises(backup.BackupError, match="no está montado"):
        backup.check_target(folder, data)  # folder there, disk not mounted: no marker
    (folder / backup.MARKER).touch()
    with pytest.raises(backup.BackupError, match="mismo disco"):
        backup.check_target(folder, data)
    assert backup.check_target(folder, data, allow_same_device=True) == folder


async def test_job_writes_verified_copy_and_only_new_files(disk, client):
    target, data = disk
    await client.post("/api/v1/skus", json={"category_id": "drink", "name": "Calpis", "shelf_price_cents": 3500, "quantity": 9})
    run = await _run()
    assert run.status == "succeeded", run.error
    last = json.loads((target / "LAST_BACKUP.json").read_text())
    assert last["status"] == "ok" and last["items"]["database"]["result"]["integrity"] == "ok"
    gz = target / "db" / last["items"]["database"]["result"]["file"]
    raw = target / "check.db"
    raw.write_bytes(gzip.decompress(gz.read_bytes()))
    names = [r[0] for r in sqlite3.connect(raw).execute("select name from sku")]
    assert names == ["Calpis"]
    assert last["items"]["tcgcsv_archive"]["result"]["copied"] == 1
    assert (target / "tcgcsv" / "archive" / "riftbound" / "2026-12-27.zip").read_bytes() == b"zip1"

    (data / "tcgcsv" / "archive" / "riftbound" / "2026-12-28.zip").write_bytes(b"zip2")
    (data / "tcgcsv" / "archive" / "riftbound" / "2026-12-27.zip").unlink()  # gone from data, stays in backup
    again = json.loads((await _run()).summary)
    last = json.loads((target / "LAST_BACKUP.json").read_text())
    assert last["items"]["tcgcsv_archive"]["result"]["copied"] == 1 and again["database"]["integrity"] == "ok"
    assert (target / "tcgcsv" / "archive" / "riftbound" / "2026-12-27.zip").exists()
    assert len(list((target / "db").glob("store-*.db.gz"))) == 1  # same day overwrites


async def test_missing_disk_fails_and_alerts(disk, client):
    target, _ = disk
    (target / backup.MARKER).unlink()
    run = await _run()
    assert run.status == "failed" and "no está montado" in run.error
    alerts = (await client.get("/api/v1/jobs/alerts")).json()
    assert any(a["job"] == "nightly_backup" and not a.get("synthetic") for a in alerts)


async def test_overdue_backup_is_an_alert(client, db):
    await sync_jobs(db)
    assert not any(a["job"] == "nightly_backup" for a in (await client.get("/api/v1/jobs/alerts")).json())
    await db.execute(update(Job).where(Job.name == "nightly_backup").values(updated_at=datetime.utcnow() - timedelta(days=2)))
    await db.commit()
    alerts = [a for a in (await client.get("/api/v1/jobs/alerts")).json() if a["job"] == "nightly_backup"]
    assert alerts and alerts[0]["synthetic"] and "ningún respaldo" in alerts[0]["error"]


def test_restore_round_trip(tmp_path):
    """CI restore test: create DB → back up → change the original → restore → data matches."""
    from alembic import command
    db_path = tmp_path / "store.db"
    command.upgrade(alembic_config(db_path), "head")
    conn = sqlite3.connect(db_path)
    conn.execute("insert into setting(key, value) values ('usd_to_mxn', '\"18.20\"')")
    conn.commit()
    conn.close()
    target = tmp_path / "backup"
    result = backup.backup_database(db_path, target, date(2026, 12, 29))
    conn = sqlite3.connect(db_path)
    conn.execute("delete from setting")
    conn.commit()
    conn.close()
    shutil.copyfile(target / "db" / result["file"], tmp_path / "copy.db.gz")
    done = backup.restore(tmp_path / "copy.db.gz", db_path)
    assert done.safety_copy and done.safety_copy.exists()
    assert sqlite3.connect(db_path).execute("select value from setting where key='usd_to_mxn'").fetchone() == ('"18.20"',)
    (tmp_path / "bad.db.gz").write_bytes(gzip.compress(b"not a database" * 100))
    with pytest.raises(Exception):
        backup.restore(tmp_path / "bad.db.gz", db_path)
    assert sqlite3.connect(db_path).execute("select count(*) from setting").fetchone() == (1,)  # untouched


async def test_system_status_and_audit_log(disk, client, anon, db):
    from app.services import accounts
    await client.post("/api/v1/skus", json={"category_id": "drink", "name": "Calpis", "shelf_price_cents": 3500})
    await _run()
    s = (await client.get("/api/v1/system/status")).json()
    assert s["database"]["bytes"] > 0 and s["database"]["revision"] and s["disks"]["data"]["free_bytes"] > 0
    assert s["backup"]["problem"] is None and s["backup"]["last"]["status"] == "ok"
    assert any(j["name"] == "nightly_backup" and j["last_run"]["status"] == "succeeded" for j in s["jobs"])
    await client.post("/api/v1/shifts", json={"opening_cash_cents": 500})
    log = (await client.get("/api/v1/admin/audit-log", params={"entity": "shift"})).json()
    assert log["total"] == 1 and log["items"][0]["staff_name"] == "Test Owner" and log["items"][0]["changes"] == {"opening_cash_cents": 500}
    assert "shift" in log["entities"]
    assert (await client.get("/api/v1/admin/audit-log", params={"start": "2020-01-01", "end": "2020-01-02"})).json()["total"] == 0
    await accounts.create_staff(db, "E", "emp@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    tok = (await anon.post("/api/v1/public/auth/login", json={"email": "emp@s7.mx", "password": "clave-larga-123"})).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert (await anon.get("/api/v1/admin/audit-log", headers=h)).status_code == 403
    assert (await anon.get("/api/v1/system/status", headers=h)).status_code == 200
