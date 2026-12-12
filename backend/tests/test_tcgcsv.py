"""E4 Part A: TCGCSV parsing, file store, Riftbound catalog import, prices,
sealed catalog and effective price. Uses the real 2026-12-11 Riftbound files in
tests/fixtures/tcgcsv (served by LocalDirTransport, no network)."""
import json
import shutil
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.catalog.riftbound_fixes import remap_old_inventory_ids
from app.catalog.sealed_rules import classify
from app.catalog.tcgcsv_apply import TcgcsvApplier, finish_of, is_single
from app.database import async_session
from app.models.card import Card
from app.models.catalog import CatalogProduct, CurrentPrice
from app.models.game import CardSet, Game
from app.models.inventory import InventoryItem
from app.pricing.effective import pick
from app.tcgcsv.client import LocalDirTransport, TcgcsvClient
from app.tcgcsv.files import FileStore
from app.tcgcsv.parse import InvalidFile, parse_groups, parse_products
from app.tcgcsv.sync import sync_game

FIXTURES = Path(__file__).parent / "fixtures" / "tcgcsv"


# --- fixtures ----------------------------------------------------------------

@pytest.fixture
def snapshot(tmp_path):
    """A writable copy of the fixture snapshot, so tests can change a 'day'."""
    root = tmp_path / "site"
    shutil.copytree(FIXTURES, root)
    return root


@pytest.fixture
async def riftbound(db):
    db.add(Game(id="riftbound", name="Riftbound", tcgcsv_category_id=89, catalog_source="tcgcsv", price_source="tcgcsv"))
    await db.commit()


async def run_sync(snapshot, tmp_path, force=False):
    async with TcgcsvClient(interval=0.0, transport=LocalDirTransport(snapshot)) as client:
        client.interval = 0  # tests skip the 100 ms pacing
        return await sync_game(async_session, "riftbound", client, FileStore(tmp_path / "tcgcsv"),
                               TcgcsvApplier(), window_seconds=0, force=force,
                               retry_base_seconds=0, max_attempts=2)


def set_day(snapshot, stamp):
    (snapshot / "last-updated.txt").write_text(stamp)


async def count(db, model, *where):
    return (await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


# --- parsing -----------------------------------------------------------------

def test_parse_groups_fixture():
    groups = parse_groups((FIXTURES / "89" / "Groups.csv").read_bytes())
    assert len(groups) == 16
    assert {g.abbreviation for g in groups} >= {"OGN", "SFD", "UNL", "VEN", "RAD", "LGC"}


def test_empty_product_file_is_valid():
    assert parse_products(b"\n", 24977) == []


def test_empty_file_rejected_when_last_good_had_rows():
    with pytest.raises(InvalidFile):
        parse_products(b"\n", 24977, previous_rows=10)


def test_missing_columns_rejected():
    with pytest.raises(InvalidFile, match="missing columns"):
        parse_products(b"productId,name\n1,x\n", 1)


def test_truncated_file_rejected():
    data = (FIXTURES / "89" / "24344.csv").read_bytes()
    head = b"\n".join(data.splitlines()[:100])
    with pytest.raises(InvalidFile, match="last good file had"):
        parse_products(head, 24344, previous_rows=776)


def test_rows_from_another_group_rejected():
    data = (FIXTURES / "89" / "24344.csv").read_bytes()
    with pytest.raises(InvalidFile, match="row for group"):
        parse_products(data, 99999)


def test_finish_and_single_rules():
    assert finish_of("Foil", True) == "foil"
    assert finish_of("Normal", True) == "normal"
    assert finish_of("", False) == "none"
    assert is_single({"extNumber": "001/298"}) and is_single({"extRarity": "Common"})  # tokens
    assert not is_single({"extNumber": "", "extRarity": ""})


def test_every_riftbound_sealed_product_is_classified():
    rows = [r for f in (FIXTURES / "89").glob("[0-9]*.csv") for r in parse_products(f.read_bytes(), int(f.stem))]
    sealed = {r["name"] for r in rows if not is_single(r)}
    assert len(sealed) >= 80
    assert [n for n in sealed if classify("riftbound", n) == "unclassified"] == []
    assert classify("riftbound", "Origins - Booster Display Case") == "case"
    assert classify("riftbound", "Origins - Champion Deck (Jinx) Display") == "box"
    assert classify("riftbound", "Origins - Champion Deck (Jinx)") == "deck"
    assert classify("riftbound", "Spiritforged - Pre-Rift Event Kit") == "event_kit"
    assert classify("riftbound", "Origins - Sleeved Booster Pack Art Bundle [Set of 3]") == "bundle"


# --- file store --------------------------------------------------------------

def test_rotate_zips_previous_day_once(tmp_path):
    store = FileStore(tmp_path)
    store.write_current("riftbound", "1.csv", b"a")
    store.set_data_date("riftbound", "2026-12-10")

    zip_path = store.rotate("riftbound", "2026-12-11")
    again = store.rotate("riftbound", "2026-12-11")

    assert zip_path.name == "2026-12-10.zip"
    assert again == zip_path
    assert zipfile.ZipFile(zip_path).namelist() == ["1.csv"]
    assert store.rotate("riftbound", "2026-12-10") is None  # not newer


# --- full sync ---------------------------------------------------------------

async def test_full_riftbound_sync(riftbound, snapshot, tmp_path, db):
    result = await run_sync(snapshot, tmp_path)

    assert result.status == "succeeded" and result.files_ok == 16 and result.failures == []
    assert await count(db, CardSet, CardSet.game_id == "riftbound") == 16
    assert await count(db, Card, Card.game_id == "riftbound", Card.delisted_at.is_(None)) >= 1800
    assert await count(db, CatalogProduct) == 85
    foil = await count(db, CurrentPrice, CurrentPrice.finish == "foil")
    normal = await count(db, CurrentPrice, CurrentPrice.finish == "normal")
    assert foil == 1640 and normal >= 780
    blazing = (await db.execute(select(Card).where(Card.tcgplayer_id == 652771))).scalar_one()
    assert blazing.id == "riftbound:ogn:001/298" and blazing.collector_number == "001/298"
    assert blazing.image_url_large.endswith("_in_1000x1000.jpg")


async def test_existing_card_ids_are_kept_and_sealed_cards_delisted(riftbound, snapshot, tmp_path, db):
    db.add(CardSet(id="riftbound:origins", game_id="riftbound", code="origins", name="Origins"))
    db.add(Card(id="riftbound:origins:my-old-id", game_id="riftbound", set_id="riftbound:origins",
                collector_number="001/298", name_en="Blazing Scorcher", tcgplayer_id=652771))
    db.add(Card(id="riftbound:origins:635368", game_id="riftbound", set_id="riftbound:origins",
                collector_number="635368", name_en="Origins - Booster Display", tcgplayer_id=635368))
    await db.commit()

    await run_sync(snapshot, tmp_path)

    kept = await db.get(Card, "riftbound:origins:my-old-id")
    await db.refresh(kept)
    assert kept.tcgplayer_id == 652771 and kept.delisted_at is None
    sealed_card = await db.get(Card, "riftbound:origins:635368")
    await db.refresh(sealed_card)
    assert sealed_card.delisted_at is not None
    product = await db.get(CatalogProduct, "tcg:635368")
    assert product.product_type == "box"


async def test_unchanged_last_updated_skips(riftbound, snapshot, tmp_path):
    await run_sync(snapshot, tmp_path)
    second = await run_sync(snapshot, tmp_path)
    assert second.status == "skipped" and second.requests == 1


async def test_same_day_rerun_does_not_shift_previous(riftbound, snapshot, tmp_path, db):
    await run_sync(snapshot, tmp_path)
    await run_sync(snapshot, tmp_path, force=True)
    assert await count(db, CurrentPrice, CurrentPrice.prev_market_cents.is_not(None)) == 0


async def test_next_day_moves_values_to_previous_and_archives(riftbound, snapshot, tmp_path, db):
    await run_sync(snapshot, tmp_path)
    path = snapshot / "89" / "24344.csv"
    text = path.read_text()
    old_line = next(line for line in text.splitlines() if line.startswith("652771,") and ",Normal," in line)
    cols = old_line.split(",")
    market_idx = 12  # productId,name,cleanName,imageUrl,categoryId,groupId,url,modifiedOn,imageCount,low,mid,high,market
    old_market = cols[market_idx]
    cols[market_idx] = "9.99"
    path.write_text(text.replace(old_line, ",".join(cols)))
    set_day(snapshot, "2026-12-12T20:05:00+0000")

    result = await run_sync(snapshot, tmp_path)

    row = await db.get(CurrentPrice, ("card", "riftbound:ogn:001/298", "normal", "tcgcsv"))
    await db.refresh(row)
    assert row.market_cents == 999
    assert row.prev_market_cents == int(round(float(old_market) * 100))
    assert row.data_date == "2026-12-12"
    assert Path(result.archived).name == "2026-12-11.zip"


async def test_failed_group_keeps_prices_and_marks_them_stale(riftbound, snapshot, tmp_path, db):
    await run_sync(snapshot, tmp_path)
    (snapshot / "89" / "24344.csv").write_text("productId,name\n1,broken\n")  # bad columns
    set_day(snapshot, "2026-12-12T20:05:00+0000")

    result = await run_sync(snapshot, tmp_path)

    assert result.status == "partial"
    assert [(f.group_id, f.status) for f in result.failures] == [(24344, "rejected")]
    row = await db.get(CurrentPrice, ("card", "riftbound:ogn:001/298", "normal", "tcgcsv"))
    await db.refresh(row)
    assert row.stale is True and row.market_cents is not None and row.data_date == "2026-12-11"
    other = (await db.execute(select(CurrentPrice).where(CurrentPrice.tcgcsv_group_id == 24519).limit(1))).scalar_one()
    assert other.stale is False and other.data_date == "2026-12-12"


async def test_missing_group_file_is_reported(riftbound, snapshot, tmp_path):
    (snapshot / "89" / "24819.csv").unlink()
    result = await run_sync(snapshot, tmp_path)
    assert result.status == "partial"
    assert result.failures[0].group_id == 24819 and result.failures[0].http_status == 404


async def test_remap_old_inventory_ids(riftbound, snapshot, tmp_path, db):
    await run_sync(snapshot, tmp_path)
    db.add_all([
        InventoryItem(card_id="riftbound:ogn:1", quantity=2, condition="NM", language="en", is_foil=False),
        InventoryItem(card_id="riftbound:ogn:9999", quantity=1, condition="NM", language="en", is_foil=False),
    ])
    await db.commit()

    remapped, unmatched = await remap_old_inventory_ids(db)
    await db.commit()

    assert remapped == [("riftbound:ogn:1", "riftbound:ogn:001/298")]
    assert unmatched == ["riftbound:ogn:9999"]


# --- effective price ---------------------------------------------------------

def _row(source, finish="normal", market=None, mid=None, prev_market=None):
    return CurrentPrice(subject_type="card", subject_id="c", finish=finish, source=source,
                        market_cents=market, mid_cents=mid, prev_market_cents=prev_market, stale=False)


def test_effective_price_prefers_market_then_mid():
    assert pick([_row("tcgcsv", market=500, mid=900)], False)[0].basis == "market"
    p = pick([_row("tcgcsv", market=None, mid=900)], False)[0]
    assert (p.basis, p.usd_cents) == ("mid", 900)
    assert pick([_row("tcgcsv")], False) == []


def test_effective_price_scryfall_first_for_mtg():
    rows = [_row("scryfall", market=300), _row("tcgcsv", market=500)]
    assert pick(rows, True)[0].source == "scryfall"
    assert pick(rows, False)[0].source == "tcgcsv"


def test_effective_price_per_finish_sorted():
    rows = [_row("tcgcsv", "foil", market=800), _row("tcgcsv", "normal", market=100)]
    assert [p.finish for p in pick(rows, False)] == ["normal", "foil"]


async def test_product_missing_from_every_file_is_delisted(riftbound, snapshot, tmp_path, db):
    await run_sync(snapshot, tmp_path)
    path = snapshot / "89" / "24344.csv"
    path.write_text("\n".join(l for l in path.read_text().splitlines() if not l.startswith("652771,")) + "\n")
    set_day(snapshot, "2026-12-12T20:05:00+0000")

    await run_sync(snapshot, tmp_path)

    card = (await db.execute(select(Card).where(Card.tcgplayer_id == 652771))).scalar_one()
    await db.refresh(card)
    assert card.delisted_at is not None


async def test_nothing_is_delisted_when_a_file_fails(riftbound, snapshot, tmp_path, db):
    await run_sync(snapshot, tmp_path)
    (snapshot / "89" / "24344.csv").unlink()
    set_day(snapshot, "2026-12-12T20:05:00+0000")

    await run_sync(snapshot, tmp_path)

    assert await count(db, Card, Card.game_id == "riftbound", Card.delisted_at.is_not(None),
                       Card.set_id == "riftbound:ogn") == 0


async def test_card_whose_product_moved_set_follows_it(riftbound, snapshot, tmp_path, db):
    db.add(CardSet(id="riftbound:old", game_id="riftbound", code="old", name="Old place"))
    db.add(Card(id="riftbound:old:x", game_id="riftbound", set_id="riftbound:old",
                collector_number="999", name_en="Blazing Scorcher", tcgplayer_id=652771))
    await db.commit()

    await run_sync(snapshot, tmp_path)

    card = await db.get(Card, "riftbound:old:x")
    await db.refresh(card)
    assert (card.set_id, card.collector_number, card.delisted_at) == ("riftbound:ogn", "001/298", None)


async def test_products_without_image_get_no_url(riftbound, snapshot, tmp_path, db):
    await run_sync(snapshot, tmp_path)
    galio = (await db.execute(select(Card).where(Card.tcgplayer_id == 716022))).scalar_one()  # imageCount=0
    blazing = (await db.execute(select(Card).where(Card.tcgplayer_id == 652771))).scalar_one()
    assert galio.image_url_small is None and galio.image_url_large is None
    assert blazing.image_url_small.endswith("_200w.jpg")
