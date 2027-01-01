"""E7 tasks 2–4: sources, planner and fetcher (fake HTTP via httpx.MockTransport)."""
import io
import json
from datetime import date, datetime, timedelta

import httpx
import pytest
from PIL import Image
from sqlalchemy import select, text

from app.config import settings
from app.database import async_session
from app.images import fetcher, paths, planner
from app.images.sources import card_assets, scryfall_urls, tcgplayer_url
from app.models.card import Card
from app.models.catalog import CatalogProduct
from app.models.game import CardSet, Game
from app.models.image import ImageAsset, ImageHost, ImageVariant, ImageVersion

SID = "95ebbb6d-04f8-42ec-a1b7-6ca67994b8d3"


def png(color=(200, 10, 10), size=(300, 420), fmt="PNG") -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, fmt)
    return b.getvalue()


@pytest.fixture
def images_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "images_dir", tmp_path / "img")
    return tmp_path / "img"


def test_source_rules():
    assert scryfall_urls(json.dumps({"scryfall": SID}), None) == [("front", f"https://cards.scryfall.io/png/front/9/5/{SID}.png")]
    faces = scryfall_urls(json.dumps({"scryfall": SID}), json.dumps({"layout": "modal_dfc"}))
    assert [f for f, _ in faces] == ["front", "back"] and faces[1][1].startswith("https://cards.scryfall.io/png/back/9/5/")
    assert scryfall_urls(None, None) == [] and scryfall_urls('{"x": 1}', None) == []
    assert tcgplayer_url(123) == "https://tcgplayer-cdn.tcgplayer.com/product/123_in_1000x1000.jpg" and tcgplayer_url(None) is None
    mtg = card_assets("mtg", "mtg:x:1", 5, json.dumps({"scryfall": SID}), None, secondary=True)
    assert [(a["source"], a["role"]) for a in mtg] == [("scryfall", "primary"), ("tcgplayer", "secondary")]
    assert [a["source"] for a in card_assets("mtg", "mtg:x:1", 5, json.dumps({"scryfall": SID}), None, secondary=False)] == ["scryfall"]
    assert [(a["source"], a["role"]) for a in card_assets("pokemon", "p:1", 7, None, None, True)] == [("tcgplayer", "primary")]
    assert card_assets("pokemon", "p:1", None, None, None, True) == []


async def _catalog(db):
    for gid, src in (("mtg", "scryfall"), ("riftbound", "tcgcsv")):
        g = await db.get(Game, gid)
        if g is None:
            db.add(Game(id=gid, name=gid, catalog_source=src, price_source=src, enabled=True))
        else:
            g.enabled = True
    new = (date.today() - timedelta(days=30)).isoformat()
    db.add_all([CardSet(id="mtg:im1", game_id="mtg", code="im1", name="Old", released_at="2015-01-01"),
                CardSet(id="riftbound:im2", game_id="riftbound", code="im2", name="New", released_at=new)])
    db.add_all([
        Card(id="mtg:im1:1", game_id="mtg", set_id="mtg:im1", collector_number="1", name_en="Dfc", tcgplayer_id=9001,
             external_ids=json.dumps({"scryfall": SID}), metadata_=json.dumps({"layout": "transform"}), image_url_small="https://remote/s.jpg"),
        Card(id="riftbound:im2:1", game_id="riftbound", set_id="riftbound:im2", collector_number="1", name_en="Jinx", tcgplayer_id=9002),
        Card(id="riftbound:im2:2", game_id="riftbound", set_id="riftbound:im2", collector_number="2", name_en="Vi"),
    ])
    db.add(CatalogProduct(id="tcg:9003", tcgplayer_id=9003, game_id="riftbound", set_id="riftbound:im2", name="Box"))
    await db.commit()


async def _assets(db):
    return {(a.subject_id, a.face, a.source): a for a in (await db.execute(select(ImageAsset))).scalars()}


async def test_planner_idempotent_priority_and_disable(db, client):
    await _catalog(db)
    r = await planner.run(db)
    await db.commit()
    a = await _assets(db)
    assert set(a) >= {("mtg:im1:1", "front", "scryfall"), ("mtg:im1:1", "back", "scryfall"), ("mtg:im1:1", "front", "tcgplayer"),
                      ("riftbound:im2:1", "front", "tcgplayer"), ("tcg:9003", "front", "tcgplayer")}
    assert not any(k[0] == "riftbound:im2:2" for k in a)                         # no TCGplayer id: no asset
    assert a[("mtg:im1:1", "front", "tcgplayer")].role == "secondary"
    assert a[("riftbound:im2:1", "front", "tcgplayer")].priority == 1 and a[("mtg:im1:1", "front", "scryfall")].priority == 2
    assert a[("riftbound:im2:1", "front", "tcgplayer")].game_rank < a[("mtg:im1:1", "front", "scryfall")].game_rank   # Riftbound first
    again = await planner.run(db)
    await db.commit()
    assert again["added"] == 0 and again["updated"] == 0 and r["added"] >= 5
    # stocking the MTG card moves it to priority 0
    await client.post("/api/v1/skus", json={"source": "card", "card_id": "mtg:im1:1", "condition": "NM", "language": "en",
                                            "finish": "normal", "shelf_price_cents": 100, "quantity": 1})
    await planner.run(db)
    await db.commit()
    db.expire_all()
    assert (await _assets(db))[("mtg:im1:1", "front", "scryfall")].priority == 0
    # disabling a game disables its assets; secondary off disables MTG's TCGplayer copy
    (await db.get(Game, "riftbound")).enabled = False
    await db.commit()
    await client.patch("/api/v1/admin/settings/image_mirror_secondary", json={"value": False})
    out = await planner.run(db)
    await db.commit()
    db.expire_all()
    a = await _assets(db)
    assert a[("riftbound:im2:1", "front", "tcgplayer")].status == "disabled" and a[("mtg:im1:1", "front", "tcgplayer")].status == "disabled"
    assert out["disabled"] >= 3
    (await db.get(Game, "riftbound")).enabled = True
    await db.commit()
    await planner.run(db)
    await db.commit()
    db.expire_all()
    assert (await _assets(db))[("riftbound:im2:1", "front", "tcgplayer")].status == "pending"


def _transport(routes: dict, calls: list):
    def handler(req: httpx.Request):
        calls.append((req.url.host, str(req.url), dict(req.headers)))
        for key, resp in routes.items():
            if key in str(req.url):
                return resp(req) if callable(resp) else resp
        return httpx.Response(404)
    return httpx.MockTransport(handler)


async def _enable(client, **extra):
    await client.patch("/api/v1/admin/settings/image_mirror_enabled", json={"value": True})
    await client.patch("/api/v1/admin/settings/image_mirror_min_free_gb", json={"value": 1})
    for k, v in extra.items():
        await client.patch(f"/api/v1/admin/settings/{k}", json={"value": v})


async def test_fetch_ok_variants_publish_and_branches(db, client, images_dir):
    await _catalog(db)
    await planner.run(db)
    await db.commit()
    st = await fetcher.run(async_session, transport=_transport({}, []))
    assert st.stopped == "disabled" and st.downloaded == 0                       # off by default (store server only)
    await _enable(client)
    calls = []
    routes = {
        f"/png/front/9/5/{SID}.png": httpx.Response(200, content=png(), headers={"content-type": "image/png", "etag": '"e1"'}),
        f"/png/back/9/5/{SID}.png": httpx.Response(404),
        "9001_in_1000x1000": httpx.Response(200, content=b"<html>no</html>", headers={"content-type": "text/html"}),
        "9002_in_1000x1000": httpx.Response(200, content=png((1, 2, 3), (500, 700), "JPEG"), headers={"content-type": "image/jpeg"}),
        "9003_in_1000x1000": httpx.Response(200, content=png((9, 9, 9), (50, 50)), headers={"content-type": "image/png"}),
    }
    st = await fetcher.run(async_session, transport=_transport(routes, calls))
    assert (st.downloaded, st.gone, st.failed) == (2, 1, 2)
    assert all(h[2]["user-agent"].startswith("tcg-store-mirror/1.0 (+contact: ckassabandre@gmail.com)") for h in calls)
    db.expire_all()
    a = await _assets(db)
    front = a[("mtg:im1:1", "front", "scryfall")]
    v = await db.get(ImageVersion, front.current_version_id)
    import hashlib
    assert front.status == "ok" and v.width == 300 and front.etag == '"e1"'
    # D14: Scryfall PNGs are kept as WebP 90, named by the sha256 of what Scryfall sent
    assert v.ext == "webp" and v.content_type == "image/webp" and v.sha256 == hashlib.sha256(png()).hexdigest()
    kept = paths.original_path("scryfall", v.sha256, "webp")
    assert kept.read_bytes()[8:12] == b"WEBP" and v.bytes == kept.stat().st_size and v.source_bytes == len(png())
    assert v.stored_sha256 == hashlib.sha256(kept.read_bytes()).hexdigest()
    assert not paths.original_path("scryfall", v.sha256, "png").exists()
    with Image.open(kept) as im:
        assert im.size == (300, 420)
    tp = await db.get(ImageVersion, a[("riftbound:im2:1", "front", "tcgplayer")].current_version_id)
    assert tp.ext == "jpg" and tp.stored_sha256 is None                              # TCGplayer JPGs kept as sent
    assert a[("mtg:im1:1", "back", "scryfall")].status == "source_gone"
    assert a[("mtg:im1:1", "front", "tcgplayer")].status == "failed" and "no es imagen" in a[("mtg:im1:1", "front", "tcgplayer")].last_error
    assert "muy chica" in a[("tcg:9003", "front", "tcgplayer")].last_error
    vs = {x.variant: x for x in (await db.execute(select(ImageVariant).where(ImageVariant.sha256 == v.sha256))).scalars()}
    assert (vs["normal"].width, vs["normal"].height) == (300, 420) and max(vs["thumb"].width, vs["thumb"].height) <= 204
    card = await db.get(Card, "mtg:im1:1")
    assert card.local_thumb == paths.variant_url("thumb", v.sha256) and card.img_small == card.local_thumb
    assert (await db.get(Card, "riftbound:im2:1")).local_normal.endswith(".webp")
    assert not list(paths.tmp_dir().glob("*.part"))                              # nothing half-written left
    from app.images import maintenance
    assert (await maintenance.verify(db))["changed"] == []                       # re-encodes check against their own hash
    # nothing due now (failed ones wait for their backoff): a second run downloads nothing
    st2 = await fetcher.run(async_session, transport=_transport(routes, calls := []))
    assert st2.downloaded == 0 and calls == []


async def test_429_pauses_only_that_host_and_circuit_breaker(db, client, images_dir):
    await _catalog(db)
    await planner.run(db)
    await db.commit()
    await _enable(client)
    routes = {"cards.scryfall.io": httpx.Response(429, headers={"retry-after": "120"}),
              "9002_in": httpx.Response(200, content=png((5, 5, 5)), headers={"content-type": "image/png"}),
              "tcgplayer-cdn": httpx.Response(500)}
    st = await fetcher.run(async_session, transport=_transport(routes, []))
    assert st.throttled >= 1 and st.downloaded == 1
    db.expire_all()
    h = await db.get(ImageHost, "cards.scryfall.io")
    assert h.paused_until > datetime.utcnow() + timedelta(seconds=100) and "429" in h.pause_reason
    assert (await db.get(ImageHost, "tcgplayer-cdn.tcgplayer.com")).paused_until is None
    a = await _assets(db)
    assert a[("mtg:im1:1", "front", "scryfall")].attempts == 0                    # throttling isn't a failed attempt
    # circuit breaker: 20 failures in a row pause the host for an hour
    h2 = await db.get(ImageHost, "tcgplayer-cdn.tcgplayer.com")
    h2.consecutive_failures = 19
    await db.execute(text("UPDATE image_asset SET next_attempt_at = NULL WHERE source = 'tcgplayer' AND status = 'failed'"))
    await db.commit()
    st = await fetcher.run(async_session, transport=_transport(routes, []))
    db.expire_all()
    assert "tcgplayer-cdn.tcgplayer.com" in st.hosts_paused
    assert (await db.get(ImageHost, "tcgplayer-cdn.tcgplayer.com")).paused_until > datetime.utcnow() + timedelta(minutes=55)


async def test_never_overwrites_crash_safety_and_disk_guard(db, client, images_dir, monkeypatch):
    await _catalog(db)
    await planner.run(db)
    await db.commit()
    await _enable(client)
    body = png((7, 7, 7))
    import hashlib
    sha = hashlib.sha256(body).hexdigest()
    existing = paths.original_path("tcgplayer", sha, "png")
    existing.parent.mkdir(parents=True)
    existing.write_bytes(body)
    import os
    os.utime(existing, (1_000_000, 1_000_000))

    def broken(req):
        raise httpx.ReadError("connection reset mid-body")
    routes = {"9002_in": httpx.Response(200, content=body, headers={"content-type": "image/png"}), "9003_in": broken,
              "scryfall": httpx.Response(404), "9001_in": httpx.Response(404)}
    st = await fetcher.run(async_session, transport=_transport(routes, []))
    assert st.downloaded == 1 and existing.stat().st_mtime == 1_000_000        # same content already there: untouched
    assert not list(paths.tmp_dir().glob("*.part"))
    db.expire_all()
    p = (await _assets(db))[("tcg:9003", "front", "tcgplayer")]
    assert p.status == "failed" and "ReadError" in p.last_error and p.attempts == 1
    monkeypatch.setattr(fetcher.shutil, "disk_usage", lambda _p: type("U", (), {"free": 10 * 1e9})())
    await client.patch("/api/v1/admin/settings/image_mirror_min_free_gb", json={"value": 50})
    assert (await fetcher.run(async_session, transport=_transport(routes, []))).stopped == "disk_low"


def test_active_hours_and_retry_after():
    assert fetcher.in_active_hours("", 13) and fetcher.in_active_hours("22-8", 23) and fetcher.in_active_hours("22-8", 3)
    assert not fetcher.in_active_hours("22-8", 12) and fetcher.in_active_hours("9-17", 10) and not fetcher.in_active_hours("9-17", 18)
    now = datetime(2026, 12, 31, 12, 0, 0)
    assert fetcher.retry_after_seconds("30", now) == 30 and fetcher.retry_after_seconds(None, now) is None
    assert fetcher.retry_after_seconds("Thu, 31 Dec 2026 12:01:00 GMT", now) == 60


async def _mirror_one(db, client, body_by_key: dict, extra: dict | None = None):
    await _catalog(db)
    await planner.run(db)
    await db.commit()
    await _enable(client)
    routes = {k: httpx.Response(200, content=v, headers={"content-type": "image/png", "etag": '"v1"'}) for k, v in body_by_key.items()}
    routes.update(extra or {})
    routes.setdefault("scryfall", httpx.Response(404))
    return await fetcher.run(async_session, transport=_transport(routes, []))


async def test_api_serves_local_urls_and_landscape_variant(db, client, images_dir):
    await _mirror_one(db, client, {"9002_in": png((1, 1, 1), (1100, 800))})
    db.expire_all()
    found = (await client.get("/api/v1/cards/search", params={"q": "Jinx"})).json()
    jinx = next(c for c in found if c["id"] == "riftbound:im2:1")
    assert jinx["image_url"].startswith("/images/variants/thumb/")
    card = await db.get(Card, "riftbound:im2:1")
    sha = card.local_normal.rsplit("/", 1)[1].split(".")[0]
    vs = {x.variant: x for x in (await db.execute(select(ImageVariant).where(ImageVariant.sha256 == sha))).scalars()}
    assert (vs["normal"].width, vs["normal"].height) == (671, 488) and vs["thumb"].width > vs["thumb"].height   # landscape kept
    vi = await db.get(Card, "riftbound:im2:2")
    assert vi.img_small is None and vi.local_thumb is None                               # not mirrored: remote (none here)


async def test_recheck_304_changed_and_verify(db, client, images_dir):
    from app.images import maintenance
    await _mirror_one(db, client, {"9002_in": png((2, 2, 2))})
    db.expire_all()
    a = (await _assets(db))[("riftbound:im2:1", "front", "tcgplayer")]
    first = await db.get(ImageVersion, a.current_version_id)
    aid, first_id, first_sha = a.id, first.id, first.sha256
    calls = []
    st = await fetcher.run(async_session, ids=[aid], conditional=True,
                           transport=_transport({"9002_in": httpx.Response(304)}, calls))
    assert st.not_modified == 1 and calls[0][2]["if-none-match"] == '"v1"'
    db.expire_all()
    assert (await db.get(ImageAsset, aid)).last_checked_at is not None
    st = await fetcher.run(async_session, ids=[aid], conditional=True, transport=_transport(
        {"9002_in": httpx.Response(200, content=png((3, 3, 3)), headers={"content-type": "image/png"})}, []))
    db.expire_all()
    a2 = await db.get(ImageAsset, aid)
    cur_id = a2.current_version_id
    assert st.downloaded == 1 and cur_id != first_id
    assert paths.original_path("tcgplayer", first_sha, "png").exists()                  # old version kept
    assert len((await db.execute(select(ImageVersion).where(ImageVersion.asset_id == aid))).scalars().all()) == 2
    st = await fetcher.run(async_session, ids=[aid], transport=_transport({"9002_in": httpx.Response(410)}, []))
    db.expire_all()
    gone = await db.get(ImageAsset, aid)
    assert gone.status == "source_gone" and gone.current_version_id == cur_id           # still served
    assert (await db.get(Card, "riftbound:im2:1")).local_normal is not None
    # verify: one deleted, one modified
    paths.original_path("tcgplayer", first_sha, "png").unlink()
    cur = await db.get(ImageVersion, cur_id)
    paths.original_path("tcgplayer", cur.sha256, "png").write_bytes(b"tampered")
    r = await maintenance.verify(db)
    assert len(r["missing"]) == 1 and len(r["changed"]) == 1 and r["done"]
    m = await maintenance.write_manifest(db)
    lines = (paths.root() / "manifests" / m["file"]).read_text().splitlines()
    assert lines[0] == "path\tsha256\tbytes" and len(lines) == 3


async def test_placeholder_detection_and_confirm(db, client, images_dir, monkeypatch):
    from app.images import maintenance
    monkeypatch.setattr(maintenance, "PLACEHOLDER_MIN_ASSETS", 1)
    same = png((4, 4, 4))
    await _mirror_one(db, client, {"9002_in": same, "9003_in": same})
    cands = await maintenance.placeholder_candidates(db)
    assert len(cands) == 1 and cands[0]["assets"] == 2 and cands[0]["source"] == "tcgplayer"
    r = await client.post("/api/v1/images/placeholders", json={"source": "tcgplayer", "sha256": cands[0]["sha256"], "note": "no disponible"})
    assert r.json() == {"assets_reset": 2}
    db.expire_all()
    a = (await _assets(db))[("tcg:9003", "front", "tcgplayer")]
    assert a.status == "failed" and a.current_version_id is None
    assert (await db.get(CatalogProduct, "tcg:9003")).local_image is None
    assert await maintenance.placeholder_candidates(db) == []
    st = await fetcher.run(async_session, transport=_transport(
        {"9002_in": httpx.Response(200, content=same, headers={"content-type": "image/png"}),
         "9003_in": httpx.Response(200, content=same, headers={"content-type": "image/png"})}, []))
    assert st.downloaded == 0 and st.failed == 2                                      # rejected from now on


async def test_status_api_and_owner_only_mutations(db, client, anon, images_dir):
    await _mirror_one(db, client, {"9002_in": png((5, 6, 7))}, {"9003_in": httpx.Response(500)})
    s = (await client.get("/api/v1/images/status")).json()
    tcg = next(x for x in s["sources"] if x["source"] == "tcgplayer")
    assert tcg["ok"] == 1 and tcg["failed"] >= 1 and tcg["originals_bytes"] > 0 and s["enabled"] is True
    assert "disk" in s and s["eta_seconds"] >= 0 and any(g["game_id"] == "riftbound" for g in s["games"])
    assert (await client.get("/api/v1/images/failures")).json()[0]["error"]
    assert (await client.post("/api/v1/images/retry-failed", json={})).json()["reset"] >= 1
    assert (await client.post("/api/v1/images/pause")).json() == {"paused": True}
    assert (await fetcher.run(async_session, transport=_transport({}, []))).stopped == "paused"
    await client.post("/api/v1/images/resume")
    d = (await client.get("/api/v1/dashboard")).json()
    assert "images" in d
    from app.services import accounts
    await accounts.create_staff(db, "Emp", "emp@s7.mx", "employee", password="clave-de-pruebas")
    await db.commit()
    tok = (await anon.post("/api/v1/public/auth/login", json={"email": "emp@s7.mx", "password": "clave-de-pruebas"})).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert (await anon.get("/api/v1/images/status", headers=h)).status_code == 200
    for path in ("/api/v1/images/pause", "/api/v1/images/retry-failed", "/api/v1/images/plan"):
        assert (await anon.post(path, headers=h, json={})).status_code == 403


def test_eta_math():
    from app.images.status import eta_seconds
    assert eta_seconds(0, 1, 1, 1) == 0
    assert eta_seconds(1000, 1_600_000, 5, 5_000_000) == pytest.approx(320)      # bandwidth-bound: 3.125 files/s
    assert eta_seconds(1000, 100_000, 2, 5_000_000) == pytest.approx(500)         # request-bound: 2 files/s


def test_sku_image_prefers_upload_then_local_then_remote():
    from types import SimpleNamespace as N
    from app.services.skus import sku_image
    local = {"tcg:1": "/images/variants/normal/aa/bb/x.webp"}
    assert sku_image(N(image_url="/api/v1/public/shop/images/p.jpg", catalog_product_id="tcg:1"), local).startswith("/api/")
    assert sku_image(N(image_url="https://tcgplayer-cdn/x.jpg", catalog_product_id="tcg:1"), local) == local["tcg:1"]
    assert sku_image(N(image_url="https://tcgplayer-cdn/x.jpg", catalog_product_id="tcg:2"), local) == "https://tcgplayer-cdn/x.jpg"


async def test_archive_existing_pngs_as_webp(db, client, images_dir):
    """D14: Scryfall PNGs kept before the change become WebP; variants still work; verify is clean."""
    import hashlib
    from app.images import maintenance, store
    await _catalog(db)
    await planner.run(db)
    await db.commit()
    await _enable(client)
    q = store.ARCHIVE_WEBP.pop("scryfall")
    try:
        await fetcher.run(async_session, source="scryfall", transport=_transport(
            {f"/png/front/9/5/{SID}.png": httpx.Response(200, content=png(), headers={"content-type": "image/png"})}, []))
    finally:
        store.ARCHIVE_WEBP["scryfall"] = q
    db.expire_all()
    v = (await db.execute(select(ImageVersion).where(ImageVersion.source == "scryfall"))).scalars().one()
    assert v.ext == "png" and paths.original_path("scryfall", v.sha256, "png").exists()
    vid = v.id
    r = await maintenance.archive_existing(db)
    await db.commit()
    db.expire_all()
    v = await db.get(ImageVersion, vid)
    kept = paths.original_path("scryfall", v.sha256, "webp")
    assert r["converted"] == 1 and v.ext == "webp" and v.source_bytes == len(png()) and v.bytes == kept.stat().st_size
    assert v.stored_sha256 == hashlib.sha256(kept.read_bytes()).hexdigest()
    assert not paths.original_path("scryfall", v.sha256, "png").exists()
    assert (await maintenance.archive_existing(db))["converted"] == 0
    assert (await maintenance.verify(db))["changed"] == [] and (await maintenance.verify(db))["missing"] == []
    from app.images import variants
    assert await variants.ensure(db, v.sha256, "scryfall", "webp", force=True)
