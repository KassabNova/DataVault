"""Parse and validate TCGCSV CSV files."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass

GROUP_COLUMNS = {"groupId", "name", "abbreviation", "isSupplemental", "publishedOn", "modifiedOn", "categoryId"}
PRODUCT_COLUMNS = {"productId", "name", "cleanName", "imageUrl", "categoryId", "groupId", "url", "modifiedOn"}
# A group where no product has any price (memorabilia, some old promos) is
# published without these columns at all. All present or all absent.
PRICE_COLUMNS = {"lowPrice", "midPrice", "highPrice", "marketPrice", "subTypeName"}
NO_PRICES = "_no_prices"  # set on every row of a file without price columns
MIN_ROW_RATIO = 0.5


class InvalidFile(ValueError):
    """The file can't be applied (wrong columns, too few rows, unparseable)."""


@dataclass(frozen=True)
class Group:
    group_id: int
    name: str
    abbreviation: str
    is_supplemental: bool
    published_on: str | None
    modified_on: str | None


def _rows(data: bytes, required: set[str]) -> list[dict[str, str]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidFile(f"not UTF-8: {exc}") from exc
    reader = csv.DictReader(io.StringIO(text))
    header = set(reader.fieldnames or [])
    missing = required - header
    if missing:
        raise InvalidFile(f"missing columns: {', '.join(sorted(missing))}")
    try:
        return [{k: (v or "").strip() for k, v in row.items() if k is not None} for row in reader]
    except csv.Error as exc:
        raise InvalidFile(f"bad CSV: {exc}") from exc


def parse_groups(data: bytes) -> list[Group]:
    groups = []
    for r in _rows(data, GROUP_COLUMNS):
        try:
            gid = int(r["groupId"])
        except ValueError as exc:
            raise InvalidFile(f"bad groupId {r['groupId']!r}") from exc
        groups.append(Group(
            group_id=gid,
            name=r["name"],
            abbreviation=r["abbreviation"],
            is_supplemental=r["isSupplemental"].lower() == "true",
            published_on=(r["publishedOn"] or "")[:10] or None,
            modified_on=r["modifiedOn"] or None,
        ))
    if not groups:
        raise InvalidFile("no groups")
    return groups


def parse_products(data: bytes, expected_group_id: int, previous_rows: int | None = None) -> list[dict[str, str]]:
    """Rows of a ProductsAndPrices file.

    A file without any price columns is accepted (rows get NO_PRICES set and
    blank prices). Rejects the file when columns are missing, a row belongs to another group,
    a productId isn't an integer, or it has fewer than half of the rows of the
    last good copy (a truncated or broken download)."""
    # A group with no products yet is published as an empty file.
    rows: list[dict[str, str]] = []
    if data.strip():
        header = set(next(csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace"))), []))
        has_prices = bool(PRICE_COLUMNS & header)
        rows = _rows(data, PRODUCT_COLUMNS | (PRICE_COLUMNS if has_prices else set()))
        if not has_prices:
            for r in rows:
                r.update({c: "" for c in PRICE_COLUMNS}, **{NO_PRICES: "1"})
    for r in rows:
        if r["groupId"] and r["groupId"] != str(expected_group_id):
            raise InvalidFile(f"row for group {r['groupId']} in file for group {expected_group_id}")
        if not r["productId"].isdigit():
            raise InvalidFile(f"bad productId {r['productId']!r}")
    if previous_rows and len(rows) < previous_rows * MIN_ROW_RATIO:
        raise InvalidFile(f"{len(rows)} rows, last good file had {previous_rows}")
    return rows


def parse_last_updated(data: bytes) -> str:
    """'2026-12-11T20:06:12+0000' → '2026-12-11T20:06:12+0000' (validated)."""
    value = data.decode("utf-8").strip()
    if len(value) < 10 or value[4] != "-" or value[7] != "-":
        raise InvalidFile(f"bad last-updated value {value!r}")
    return value
