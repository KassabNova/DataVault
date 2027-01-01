# E7 Image Mirror — Requirements

## Introduction

E7 keeps a complete local copy of every card and product image the store uses, so the app never depends on an external CDN at display time and the store keeps its images if a source changes or disappears (D5). The local copy is the source of truth. It also feeds the E5 recognition index.

Decisions referenced: D5 in `../DECISIONS.md`.

## Measured facts (2026-12-12)

| Source | Used for | Largest size served | Typical file |
|---|---|---|---|
| Scryfall `png` (`cards.scryfall.io/png/front/…`) | MTG singles | 745×1040 | 1.6 MB |
| TCGplayer CDN `_in_1000x1000` | Sealed products; singles of every game as a second copy | ~600×838 singles, ~560×1000 sealed | ~100 KB |
| Publisher sources already used by the card adapters (Ravensburger, YGOProDeck, Bandai TCG+, swu-db, fabmaster) | Lorcana, Yu-Gi-Oh, One Piece, SWU, FaB singles | varies (e.g. YGO 421×614, SWU 1560×1117 landscape leaders, FaB 450×628) | 75–450 KB |

- 103,865 MTG cards in the catalog; 1,450 have no image URL stored, mostly double-faced cards whose images are per face.
- 0 of 30,547 product rows have an image URL; E4's TCGCSV sync provides them.
- Scryfall and TCGplayer images return `ETag` and `Last-Modified`.

## Glossary

- **Asset:** one image of one subject from one source, e.g. the front face of `mtg:eoe:267` from Scryfall.
- **Subject:** a card face or a product.
- **Version:** a distinct image content (sha256) of an asset. A changed image adds a version; old versions are kept.
- **Original:** the downloaded file, never modified.
- **Variant:** a smaller size generated locally from an original.

## Requirements

### R1. Sources and coverage

1. THE system SHALL mirror, for every enabled game: every card face from its primary source, and every product from TCGplayer.
2. Primary sources SHALL be: Scryfall `png` for MTG (both faces of double-faced cards), the adapter's publisher image for other games, and TCGplayer `_in_1000x1000` for products.
3. WHEN a card has a TCGplayer product ID (from E4), THE system SHALL also mirror its TCGplayer image as a secondary copy, unless the `image_mirror_secondary` setting is off (default on).
4. Each source SHALL be defined in one registry: URL pattern, preferred size, host, rate limit. Adding a game means adding a registry entry.
5. WHEN a game is disabled, THE system SHALL stop fetching for it and keep its files.

### R2. Initial full mirror

**User story:** As the owner, I want to download every image once in the background without getting blocked.

1. WHEN a game is enabled, or on owner request, THE system SHALL plan an asset for every subject without a current version, and fetch them in the background.
2. Fetch order SHALL be: subjects in inventory, then the newest sets, then everything else; within each level, games in the order of the `image_mirror_game_order` setting (default Riftbound first).
3. THE initial mirror of all enabled games SHALL finish within 2 days with default limits, and progress SHALL be visible (done, pending, failed, bytes, estimated time left) per source.
4. The download SHALL be resumable at any point; a restart continues where it stopped.

### R3. Politeness and limits

1. Requests SHALL respect a per-host rate limit (defaults: Scryfall 5/s, TCGplayer 2/s, other hosts 2/s) and a global bandwidth cap (default 5 MB/s), all settings.
2. Requests SHALL send the User-Agent `tcg-store-mirror/1.0 (+contact: ckassabandre@gmail.com)` (contact configurable) and an `Accept` header.
3. WHEN a host returns 429 or 503, THE system SHALL pause that host with exponential backoff (honoring `Retry-After`), without pausing other hosts.
4. WHEN a host fails 20 requests in a row, THE system SHALL pause it for 1 hour and raise a job alert.
5. Concurrent connections per host SHALL not exceed 4.

### R4. Integrity and never overwrite

1. Each version SHALL record: source URL, sha256, bytes, width, height, content type, ETag, Last-Modified, fetched time.
2. A downloaded file SHALL be checked before being kept: HTTP 200, image content type, decodes as an image, at least 100×100 px, and not a known placeholder (sha256 deny list per source).
3. Originals SHALL be written to a temporary name and atomically renamed; a crash never leaves a partial file under its final name.
4. THE system SHALL never overwrite or delete an original. A different image for the same asset SHALL be stored as a new version and become current. (D14: for Scryfall the original is the WebP 90 made on download; PNGs kept before D14 are converted once.)
5. A verification command SHALL re-hash every original and report missing or changed files.

### R5. Updates

1. A daily job SHALL plan assets for subjects added since the last run (new cards, faces, products).
2. A weekly job SHALL re-check a rotating slice of current assets (default 1/13, so every asset is checked about once a quarter) with conditional requests (`If-None-Match`, `If-Modified-Since`); a 304 SHALL cost no download.
3. WHEN a source URL returns 404 or 410, THE system SHALL keep the existing versions, mark the asset `source_gone`, and keep serving the local copy.

### R6. Variants

1. THE system SHALL generate from each current original: `normal` (fits 488×680) and `thumb` (fits 146×204), as WebP, keeping orientation.
2. Variants SHALL be regenerable at any time from originals and are not backed up.
3. A changed variant definition SHALL trigger a background regeneration job.

### R7. Serving

1. THE web server SHALL serve originals and variants directly from disk under `/images/`, with long-lived cache headers.
2. Every API response that returns an image URL SHALL return the local URL when a current version exists, and the remote source URL otherwise.
3. Image URLs SHALL be stable across new versions only through the API; files are content-addressed so browsers never see a stale image.

### R8. Monitoring and failures

1. Fetch failures SHALL be retried with backoff (E0 jobs) and, after the attempt limit, listed with URL, HTTP status and error.
2. The mirror page SHALL show per source and per game: totals, done, pending, failed, `source_gone`, disk used, and recent errors, with "retry failed" and "pause / resume".
3. Failed and `source_gone` counts SHALL be part of the dashboard job alerts.

### R9. Storage

1. THE data directory SHALL be configurable (`TCG_DATA_DIR`) so images can live on the large disk, and SHALL be a host bind mount in Docker, not a named volume.
2. THE system SHALL stop fetching and raise an alert when free disk space falls below a setting (default 50 GB).
3. THE system SHALL report the disk used by originals, variants and each source.

### R10. Backup support

1. THE system SHALL write a manifest of every original (path, sha256, bytes) after each run, so a backup can be verified.
2. Originals SHALL be stored so an incremental file copy (e.g. `rsync`) only transfers new files. Nightly backup scheduling to a second disk is part of E6.

## Deployment note

The full mirror runs only on the store server. Development machines run the tests and small samples.

## Out of scope

Recognition preprocessing (E5 warps originals itself), image editing, user-uploaded product photos (E1), redistributing the mirror, CDN or cloud hosting of images.
