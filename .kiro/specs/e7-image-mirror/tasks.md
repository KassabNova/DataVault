# E7 Image Mirror — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`. Needs E0 tasks 3 (settings) and 8 (jobs, `HostThrottle`) first.

- [ ] 1. Data directory and serving
  - `TCG_DATA_DIR` setting; `docker-compose.yml` switches `db-data` to a bind mount shared with nginx (read-only); README migration steps for the existing volume.
  - nginx `/images/` location with immutable cache headers.
  - Tests: config resolves paths; compose file passes `docker compose config`.
  - _R9.1, R7.1_

- [ ] 2. Source registry and MTG faces
  - `app/images/sources.py` with Scryfall, TCGplayer and publisher sources; MTG adapter stores `layout`; back-face rules.
  - Probe each publisher host for its largest size (e.g. FaB widths) and record results in the task notes.
  - Tests: URL rules per source, double-faced cards produce two faces, cards without an id produce none.
  - _R1.2, R1.4_

- [ ] 3. Tables and planner job
  - Migration: `image_asset`, `image_version`, `image_variant`, `image_placeholder`.
  - `image_mirror_plan` job: assets per source, priority (inventory, newest sets, rest), disabled games, secondary TCGplayer copies behind `image_mirror_secondary`.
  - Tests: planning is idempotent; priority order; disabling a game marks its assets.
  - _R1.1, R1.3, R1.5, R2.1, R2.2, R5.1_

- [ ] 4. Fetcher
  - `image_mirror_fetch` job: chunked queue, per-host throttle and concurrency, global bandwidth bucket, streaming to tmp with sha256, validation, atomic rename, versions, retries, 429/503 backoff with `Retry-After`, circuit breaker, 404/410 → `source_gone`, disk guard, optional active hours, User-Agent with contact setting.
  - Tests (MockTransport): every fetch-loop branch in the design, crash safety, never overwriting an existing original.
  - Manual: 200 real assets per source; record average size and achieved rate.
  - _R2.3, R2.4, R3, R4.1–R4.4, R5.3, R9.2_

- [ ] 5. Variants and image URLs
  - `image_variants` job (WebP `normal`, `thumb`); `app/images/urls.py`; switch card search, shop, inventory, POS and scanner serializers to it.
  - Tests: variants have the right bounds and orientation; URL helper prefers variant → original → remote.
  - _R6, R7.2, R7.3_

- [ ] 6. Re-check, verify and manifests
  - `image_mirror_recheck` weekly slice with conditional requests; `image_mirror_verify`; daily manifest of originals.
  - Tests: 304 updates only `last_checked_at`; changed image adds a version and keeps the old file; verify reports a deleted and a modified file.
  - _R4.5, R5.2, R10_

- [ ] 7. Status API, UI and alerts
  - Status, failures, retry, pause/resume, plan endpoints; Mirror section with progress, ETA, disk usage, failures; dashboard alerts for failed, `source_gone`, `disk_low`, paused hosts.
  - Tests: status counts and ETA on seeded data; owner-only mutations.
  - _R2.3, R8, R9.3_

- [ ] 8. Placeholder detection
  - Flag a sha256 shared by > 50 assets of one source; owner confirms it into `image_placeholder`, which turns those assets back to `failed`.
  - Tests: detector threshold; confirmed placeholder rejects future downloads.
  - _R4.2_

- [ ] 9. Full mirror run (store server only)
  - On the store server: enable Riftbound first and let it finish, then MTG and the rest; run the full mirror, and record time, bytes and failures per source in the task notes.

## Order

1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9. Task 6 and 8 can follow 4 in any order. E5 Part A task 4 (embedding index) can start after task 4 here has mirrored MTG.
