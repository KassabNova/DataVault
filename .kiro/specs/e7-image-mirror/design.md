# E7 Image Mirror — Design

Implements `requirements.md`. Decision: D5 in `../DECISIONS.md`. Depends on E0 (jobs, settings, staff routes) and uses E4's TCGplayer product IDs when they exist.

## Current state (verified in code and data)

| Area | Today |
|---|---|
| Card image URLs | `card.image_url_small/normal/large` point at remote CDNs; MTG `large` jpg from Scryfall; other games' adapters store publisher URLs (Riftbound uses TCGplayer `_200w`) |
| Double-faced MTG | 1,450 cards have no image URL; the adapter reads `image_uris`, which is null for per-face layouts |
| Products | `product.image_url` empty on all 30,547 rows |
| Local images | None, except `scanner.build_hash_index` downloading `small` images to hash and discarding them |
| Data storage | Docker named volume `db-data` mounted at `/app/data` |

## Size and time estimates

| Source | Assets | Avg size | Originals | Time at default limit |
|---|---|---|---|---|
| Scryfall png (MTG, both faces), kept as WebP 90 (D14) | ~106K | ~0.93 MB down, ~125 KB kept | **~13.5 GB** (was ~100 GB as PNG) | ~5.5 h (bandwidth cap 5 MB/s is the limit, not 5 req/s) |
| Publisher sources (6 games) | ~26K | ~250 KB | ~7 GB | ~3.6 h at 2/s |
| TCGplayer singles (secondary) | ~130K | ~100 KB | ~13 GB | ~18 h at 2/s |
| TCGplayer products (enabled games) | ~30K | ~100 KB | ~3 GB | ~4 h at 2/s |
| Variants (normal + thumb WebP) | ~290K × 2 | ~45 KB total | ~13 GB | CPU only |
| **Total** | | | **~205 GB** | **< 2 days**, hosts run in parallel; TCGplayer total ~22 h is the longest |

Hosts run in parallel, so total time is the slowest host, not the sum. If the store's internet is slower than 5 MB/s (40 Mbps), Scryfall becomes the long pole; lower the cap to keep the connection usable during business hours, or schedule the full mirror overnight (setting: active hours).

## Architecture

```mermaid
flowchart LR
  CAT[(card / product)] --> PL[image_mirror_plan job<br/>daily]
  PL --> A[(image_asset)]
  A --> FE[image_mirror_fetch job<br/>continuous]
  FE --> TH[HostThrottle per host<br/>+ global bandwidth cap]
  TH --> S1[cards.scryfall.io]
  TH --> S2[tcgplayer-cdn]
  TH --> S3[publisher hosts]
  FE --> TMP[tmp file] -->|validate, sha256, rename| OR[(originals/)]
  FE --> V[(image_version)]
  OR --> VG[variant job] --> VR[(variants/)]
  RC[image_mirror_recheck job<br/>weekly slice] --> TH
  NG[nginx /images/] --> OR
  NG --> VR
  API[API image URLs] -->|local if current else remote| UI[Browser]
```

### Storage layout

```
$TCG_DATA_DIR/images/
  originals/<source>/<sha[0:2]>/<sha[2:4]>/<sha256>.<ext>     # never modified
  variants/<variant>/<sha[0:2]>/<sha[2:4]>/<sha256>.webp       # regenerable
  manifests/originals-<UTC date>.tsv                           # path, sha256, bytes
  tmp/                                                         # partial downloads
```

Content addressing by sha256 means:
- a new version is a new file, so nothing is ever overwritten (R4.4);
- identical images from two sources or two printings are stored once;
- URLs change when content changes, so `Cache-Control: immutable` is safe (R7.3);
- `rsync` copies only new files (R10.2).

`TCG_DATA_DIR` defaults to `backend/data`. In Docker, `docker-compose.yml` bind-mounts `${TCG_DATA_DIR:-./backend/data}` to `/app/data` in the backend and read-only to `/srv/images` in the frontend (nginx). This replaces the `db-data` named volume; the migration note in the README covers copying the existing volume out with `docker compose cp`.

## Data model

**`image_asset`**: what should exist.

| Column | Notes |
|---|---|
| id | |
| subject_type | `card` \| `product` |
| subject_id | card id or product id |
| face | `front` \| `back` (double-faced cards), `front` otherwise |
| source | `scryfall` \| `tcgplayer` \| `publisher:<game>` |
| role | `primary` \| `secondary` |
| source_url | |
| status | `pending` \| `ok` \| `failed` \| `source_gone` \| `disabled` |
| priority | 0 inventory, 1 newest sets, 2 rest; ordered within each level by `image_mirror_game_order` |
| current_version_id | FK |
| attempts, next_attempt_at, last_error, last_http_status | |
| last_checked_at, etag, last_modified | for conditional re-checks |

Unique: (`subject_type`, `subject_id`, `face`, `source`). Index on (`status`, `priority`, `next_attempt_at`) for the fetch queue.

**`image_version`**: what was downloaded. `id, asset_id, sha256, bytes, width, height, content_type, etag, last_modified, fetched_at`. Unique (`asset_id`, `sha256`).

**`image_variant`**: `sha256, variant, width, height, bytes, generated_at, definition_version`. PK (`sha256`, `variant`).

**`image_placeholder`**: `source, sha256, note`. Deny list for "image not available" placeholders (R4.2). Seeded empty; the fetch job flags a sha256 that appears for more than 50 different assets of one source for the owner to confirm.

Per-asset state lives in `image_asset`, not in E0 `job_item`, so the job tables don't grow to 300K rows. Fetch runs use job items per **chunk of 500 assets**.

## Source registry

`app/images/sources.py`:

```python
@dataclass(frozen=True)
class ImageSource:
    name: str                      # "scryfall"
    host: str                      # "cards.scryfall.io"
    rate_per_sec: float            # default, overridable by setting
    max_concurrency: int
    urls: Callable[[Subject], list[FaceUrl]]   # faces and URLs for a subject
```

| Source | URL rule |
|---|---|
| `scryfall` | `https://cards.scryfall.io/png/{face}/{id[0]}/{id[1]}/{id}.png`, where `id` is the Scryfall id from `card.external_ids`; `back` only for layouts `transform`, `modal_dfc`, `double_faced_token`, `reversible_card`, `meld` back side excluded |
| `tcgplayer` | `https://tcgplayer-cdn.tcgplayer.com/product/{productId}_in_1000x1000.jpg` (productId from `card.tcgplayer_id`, E4, or `product.tcgplayer_id`) |
| `publisher:<game>` | the adapter's stored image URL, upgraded to its largest size where the host supports it (e.g. FaB `width-450` → test larger widths in task 2) |

The MTG adapter is changed to store `layout` in `card.metadata` so the registry knows which cards have a back face (covers the 1,450 cards with no image today).

## Jobs (E0 handlers)

| Job | Schedule | Items | Work |
|---|---|---|---|
| `image_mirror_plan` | daily 03:00 local + when a game is enabled | one per source | Insert `pending` assets for subjects without one; set priority; mark assets of disabled games `disabled` |
| `image_mirror_fetch` | every 10 min, runs until the queue is empty or the active-hours window ends | chunks of 500 due assets | Download, validate, store, create version; schedule variants |
| `image_variants` | after fetch chunks; on variant definition change | chunks of 500 versions | Generate WebP variants with Pillow |
| `image_mirror_recheck` | weekly | one per source | Conditional GET on assets where `id % 13 == week % 13`; 304 → update `last_checked_at`; 200 with new sha256 → new version; 404/410 → `source_gone` |
| `image_mirror_verify` | manual / monthly | chunks | Re-hash originals; report missing or changed files |

### Fetch loop

```mermaid
sequenceDiagram
  participant J as fetch job
  participant T as HostThrottle(host)
  participant H as Source host
  participant FS as Disk
  participant DB
  J->>DB: next due assets (status pending/failed, next_attempt_at ≤ now, priority)
  loop per asset (≤ 4 concurrent per host)
    J->>T: acquire (rate, bandwidth)
    J->>H: GET (If-None-Match when re-checking)
    alt 200
      H-->>J: body (streamed to tmp, sha256 on the fly)
      J->>J: validate (type, decode, ≥100px, not placeholder)
      J->>FS: rename tmp → originals/…/sha.ext (skip if exists)
      J->>DB: insert version, asset ok, current_version
    else 429 / 503
      J->>T: pause host (Retry-After or backoff)
    else 404 / 410
      J->>DB: source_gone (keep versions)
    else other error
      J->>DB: attempts+1, next_attempt_at = backoff
    end
  end
```

- **HTTP client:** one `httpx.AsyncClient` per host with HTTP/2 off, timeouts (connect 10 s, read 60 s), User-Agent `tcg-store-mirror/1.0 (+contact: ckassabandre@gmail.com)` (setting `image_mirror_contact`, this value as default).
- **Bandwidth cap:** a global token bucket in bytes, consumed while streaming chunks; host rate limits use `HostThrottle` from E0.
- **Circuit breaker (R3.4):** 20 consecutive failures on a host → host paused 1 h, alert raised.
- **Disk guard (R9.2):** checked before each chunk with `shutil.disk_usage`; below the threshold the run stops with a `disk_low` alert.
- **Active hours:** optional setting (e.g. 22:00–08:00 local) so the full mirror doesn't saturate the store's connection during business hours. Off by default.

## Serving

nginx in the frontend container:

```nginx
location /images/ {
    alias /srv/images/;
    expires max;
    add_header Cache-Control "public, max-age=31536000, immutable";
    try_files $uri =404;
}
```

`app/images/urls.py` provides `image_url(subject, variant)` used by every serializer that returns images (cards search, shop, inventory, POS, scanner results). It returns `/images/variants/<variant>/…/<sha>.webp` when the current version and variant exist, `/images/originals/…` when only the original exists, else the stored remote URL. To keep requests cheap, the card search query joins `image_asset` → `image_version` for the primary front face.

## API and UI

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/images/status` | Totals per source and game, disk usage, host pauses, ETA |
| GET | `/api/v1/images/failures?source=&status=` | Failed and `source_gone` assets with URL, status, error |
| POST | `/api/v1/images/retry-failed` | Reset failed assets to pending (owner) |
| POST | `/api/v1/images/pause`, `/resume` | Pause/resume fetching (owner) |
| POST | `/api/v1/images/plan` | Run the planner now (owner) |

All are staff routes; mutations are owner-only. A **Mirror** section on the Settings/System page shows progress bars per source, the ETA, disk usage and the failure list.

## Estimating ETA

`remaining_bytes ≈ pending_assets × avg_bytes(source)` (from completed versions), divided by the effective rate `min(rate_per_sec × avg_bytes, bandwidth share)`. Shown per source; the overall ETA is the largest.

## Testing

| Level | What |
|---|---|
| Unit | URL rules per source (including double-faced backs); validation (wrong type, too small, placeholder, truncated); content-addressed paths; bandwidth bucket; ETA math |
| Integration (fake HTTP server via `httpx.MockTransport`) | Plan → fetch → version → variants; 429 with `Retry-After` pauses only that host; circuit breaker; 404 → `source_gone` keeps serving; re-check 304 costs no body; changed image creates a second version and keeps the first file; crash mid-download leaves no final file and resumes; disk-low stops the run; image URL helper prefers local |
| Manual | Fetch 200 real assets per source with default limits and record avg size and rate in the task notes before starting the full mirror |

## Risks

| Risk | Mitigation |
|---|---|
| A source blocks the store's IP | Conservative limits, descriptive User-Agent, per-host backoff and circuit breaker; local copies stay usable |
| Store internet saturated during the first mirror | Bandwidth cap and optional active hours |
| Disk fills | Disk guard and usage report; variants can be deleted and regenerated |
| A source serves a placeholder instead of 404 | Placeholder deny list and the "same sha for > 50 assets" detector |
| Copyright | Images are used for the store's own catalog and shop only; the mirror is never redistributed |
| Docker volume move loses data | README migration steps; backup before switching to the bind mount |

## Resolved questions

1. **Contact address:** `ckassabandre@gmail.com` in the User-Agent. (2026-12-12)
2. **Where it runs:** only on the store server. Development machines run the tests and at most the 200-asset sample (task 4); the full mirror (task 9) is started on the store server. (2026-12-12)
3. **Game order:** Riftbound is mirrored first, before every other game, because it's the store's main TCG (setting `image_mirror_game_order`, default `riftbound, mtg, pokemon, …`). Riftbound is small (~1,800 singles and ~90 sealed products on TCGCSV, ~200–400 MB), so it finishes in about an hour. (2026-12-12)

## Open questions

1. **Store internet speed:** if it's under ~40 Mbps, should the full mirror run only overnight?
