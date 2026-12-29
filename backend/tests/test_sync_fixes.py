"""Fixes for the failing price_sync and tcgcsv_sync runs (2026-12-29)."""
import gzip
import json

import pytest

from app.adapters.mtg import iter_bulk_cards
from app.tcgcsv.parse import NO_PRICES, InvalidFile, parse_products

BASE = "productId,name,cleanName,imageUrl,categoryId,groupId,url,modifiedOn,imageCount"


def test_group_without_price_columns_is_accepted():
    # e.g. MTG group 2712 (K-Swiss sneakers): TCGCSV drops every price column.
    data = (BASE + "\n221788,Jace Sneakers,Jace Sneakers,,1,2712,https://x,2020-10-09,2\n").encode()
    rows = parse_products(data, 2712)
    assert len(rows) == 1 and rows[0][NO_PRICES] == "1" and rows[0]["marketPrice"] == ""


def test_partial_price_columns_still_rejected():
    data = (BASE + ",marketPrice\n1,a,a,,1,5,u,m,0,1.00\n").encode()
    with pytest.raises(InvalidFile, match="missing columns"):
        parse_products(data, 5)


def test_priced_group_rows_have_no_flag():
    data = (BASE + ",lowPrice,midPrice,highPrice,marketPrice,directLowPrice,subTypeName\n"
            "1,a,a,,1,5,u,m,0,1,2,3,2.5,,Normal\n").encode()
    assert NO_PRICES not in parse_products(data, 5)[0]


CARDS = [{"name": "Lightning Bolt", "set": "lea"}, {"name": "Island", "set": "lea"}]


@pytest.mark.parametrize("kind", ["jsonl_gz", "jsonl", "json_array", "json_array_gz"])
def test_scryfall_bulk_reader_handles_every_format(tmp_path, kind):
    path = tmp_path / "bulk.data"
    body = json.dumps(CARDS) if "array" in kind else "\n".join(json.dumps(c) for c in CARDS) + "\n"
    if kind.endswith("gz"):
        path.write_bytes(gzip.compress(body.encode()))
    else:
        path.write_text(body)
    assert [c["name"] for c in iter_bulk_cards(path)] == ["Lightning Bolt", "Island"]


def test_scryfall_bulk_reader_empty_file(tmp_path):
    path = tmp_path / "empty.data"
    path.write_text("")
    assert list(iter_bulk_cards(path)) == []
