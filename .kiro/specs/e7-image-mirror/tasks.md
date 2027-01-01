# E7 Image Mirror — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`. Needs E0 tasks 3 (settings) and 8 (jobs, `HostThrottle`) first.

- [x] 1. Data directory and serving
  - Done 2026-12-31. Deviation: instead of moving the database volume to a bind mount (risky for the live DB), images get their own host bind mount `${TCG_IMAGES_HOST_DIR:-./images}` → backend `/app/data/images`, frontend `/srv/images:ro`; `settings.images_dir`. nginx `/images/` immutable, tmp/ and manifests/ not served. DEPLOYMENT.md §11.
  - `TCG_DATA_DIR` setting; `docker-compose.yml` switches `db-data` to a bind mount shared with nginx (read-only); README migration steps for the existing volume.
  - nginx `/images/` location with immutable cache headers.
  - Tests: config resolves paths; compose file passes `docker compose config`.
  - _R9.1, R7.1_

- [x] 2. Source registry and MTG faces
  - Done 2026-12-31. After D13 there are no publisher sources: `scryfall` (MTG primary, png, both faces for transform / modal_dfc / double_faced_token / reversible_card; layout saved in card.metadata by the Scryfall sync) and `tcgplayer` (`_in_1000x1000`, primary for every other game and sealed, secondary copy for MTG). Host probing for publisher sizes no longer applies.
  - `app/images/sources.py` with Scryfall, TCGplayer and publisher sources; MTG adapter stores `layout`; back-face rules.
  - Probe each publisher host for its largest size (e.g. FaB widths) and record results in the task notes.
  - Tests: URL rules per source, double-faced cards produce two faces, cards without an id produce none.
  - _R1.2, R1.4_

- [x] 3. Tables and planner job
  - Done 2026-12-31. Migration ebd2e3f4a500 (+ `image_host` for pauses/circuit breaker, `card.local_thumb/local_normal`, `catalog_product.local_image`). Job `image_mirror_plan` daily 09:00 UTC.
  - Migration: `image_asset`, `image_version`, `image_variant`, `image_placeholder`.
  - `image_mirror_plan` job: assets per source, priority (inventory, newest sets, rest), disabled games, secondary TCGplayer copies behind `image_mirror_secondary`.
  - Tests: planning is idempotent; priority order; disabling a game marks its assets.
  - _R1.1, R1.3, R1.5, R2.1, R2.2, R5.1_

- [x] 4. Fetcher
  - Done 2026-12-31 except the real 200-per-source sample (see notes below). `image_mirror_fetch` every 10 min, 9-min budget; does nothing until `image_mirror_enabled` (default off; store server only). A run with params `{"limit": ≤500}` works while off, for samples.
  - `image_mirror_fetch` job: chunked queue, per-host throttle and concurrency, global bandwidth bucket, streaming to tmp with sha256, validation, atomic rename, versions, retries, 429/503 backoff with `Retry-After`, circuit breaker, 404/410 → `source_gone`, disk guard, optional active hours, User-Agent with contact setting.
  - Tests (MockTransport): every fetch-loop branch in the design, crash safety, never overwriting an existing original.
  - Manual: 200 real assets per source; record average size and achieved rate.
  - _R2.3, R2.4, R3, R4.1–R4.4, R5.3, R9.2_

- [x] 5. Variants and image URLs
  - Done 2026-12-31. Variants are made right after each download; `image_variants` rebuilds missing/outdated. URLs: denormalized `card.local_*` / `catalog_product.local_image` (set by `variants.publish`) and `Card.img_small/img_normal/img_large`, `CatalogProduct.img` properties used by every serializer; large → `normal` variant (the 1.6 MB png isn't sent to browsers).
  - `image_variants` job (WebP `normal`, `thumb`); `app/images/urls.py`; switch card search, shop, inventory, POS and scanner serializers to it.
  - Tests: variants have the right bounds and orientation; URL helper prefers variant → original → remote.
  - _R6, R7.2, R7.3_

- [x] 6. Re-check, verify and manifests
  - Done 2026-12-31. `image_mirror_recheck` (Mondays, slice `id % 13 == week % 13`), `image_mirror_verify` (manual), manifest written after fetch runs that downloaded and after verify.
  - `image_mirror_recheck` weekly slice with conditional requests; `image_mirror_verify`; daily manifest of originals.
  - Tests: 304 updates only `last_checked_at`; changed image adds a version and keeps the old file; verify reports a deleted and a modified file.
  - _R4.5, R5.2, R10_

- [x] 7. Status API, UI and alerts
  - Done 2026-12-31. `/api/v1/images/status|failures|retry-failed|pause|resume|plan|placeholders`; Sistema → «Imágenes (copia local)»; Dashboard line for failed / source_gone / disk low / paused hosts.
  - Status, failures, retry, pause/resume, plan endpoints; Mirror section with progress, ETA, disk usage, failures; dashboard alerts for failed, `source_gone`, `disk_low`, paused hosts.
  - Tests: status counts and ETA on seeded data; owner-only mutations.
  - _R2.3, R8, R9.3_

- [x] 8. Placeholder detection
  - Done 2026-12-31. Candidates shown on Sistema with a thumbnail; «Es un marcador» confirms.
  - Flag a sha256 shared by > 50 assets of one source; owner confirms it into `image_placeholder`, which turns those assets back to `failed`.
  - Tests: detector threshold; confirmed placeholder rejects future downloads.
  - _R4.2_

- Live sample 2026-12-31 (dev machine, allowed by the spec): plan 321,451 assets in 8 s (Scryfall 108,885; TCGplayer 212,566 = other games' singles + sealed + MTG copies), re-plan 0 changes in 3 s. 200 TCGplayer in 108 s (1.85/s at the 2/s limit, avg 65 KB); 200 Scryfall in 57 s (3.5/s, avg 916 KB, ~3.2 MB/s). 0 failures, 0 throttling. Estimate at default limits: Scryfall ~100 GB / 6 h, TCGplayer ~14 GB / 29.5 h (the long pole). MTG back faces appear after the next Scryfall sync stores the layouts.

- [ ] 9. Full mirror run (store server only)
  - On the store server: enable Riftbound first and let it finish, then MTG and the rest; run the full mirror, and record time, bytes and failures per source in the task notes.
  - Reviewed 2027-01-01 (after D14): steps in DEPLOYMENT.md §11. Estimate ~40 GB on disk (~33 GB without the TCGplayer backup copy of MTG), about 1½ days; web sizes are made for primary images only; minimum free space default lowered to 20 GB; the nightly backup copies originals from the configured images folder. Owner to decide: download hours, backup copy on/off, contact email.

## Order

1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9. Task 6 and 8 can follow 4 in any order. E5 Part A task 4 (embedding index) can start after task 4 here has mirrored MTG.
