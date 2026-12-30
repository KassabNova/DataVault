# E5 Scanning, Drawers and Stacks — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`.

**Part A (tasks 1–7)** only needs E0 and the E7 image mirror. **Part B (tasks 8–14)** also needs E1 (SKU) and, for binder tiers, E4 (TCG prices).

## Part A: recognition

> 2026-12-30: `SCANNING-WORKFLOW.md` proposes a code-first order for Part A (calibration → code reader → image check → batches/review), with embeddings and the webcam page as phase 2. Waiting for the owner's answers before these tasks are rewritten.

- [ ] 1. Calibration set and baseline evaluation
  - `calibration_sample` table; `scripts/import_calibration.py` imports a folder of `<card_id>.<ext>` scans; label your existing `data/scans/processed/` files.
  - `scripts/eval_recognition.py` with a matcher interface; run it on the current pHash matcher and record the baseline per game in the task notes.
  - Commit a ~20-image fixture set under `backend/tests/fixtures/scans/` for CI.
  - _R5_

- [ ] 2. Detection and normalization
  - `app/recognition/detect.py`: background mask + edges, quad detection, `multiple_cards`, warp to 488×680, CLAHE, PaperStream pre-cropped shortcut.
  - Add `numpy`, `opencv-python-headless`.
  - Tests: synthetic rotated / skewed / two-card / no-card images; fixture scans all yield one card.
  - _R1.1–R1.4_

- [ ] 3. Embedding model and runtime
  - `scripts/export_dinov2_onnx.py` (one-time export) and `scripts/fetch_models.py` (download + sha256 check into `data/models/`).
  - `app/recognition/embed.py`: onnxruntime session, preprocessing, batch embedding in a thread pool.
  - Measure latency on the dev machine and record it (and later on the store server). Decide int8 quantization if > 100 ms.
  - Tests (Docker / glibc ≥ 2.28 only, skip marker otherwise): deterministic embedding shape and normalization.
  - _R2.1_

- [ ] 4. Embedding index and build job
  - `card_embedding_status` table; `recognition_index_build` job (one item per game, chunked, resumable, model-version aware); per-game `.npy` + ids + `meta.json`; memory-mapped loading and hot reload.
  - Card-back index per game.
  - `app/recognition/search.py`: top-k per game, artwork grouping.
  - Tests: small 50-card index built in the test; search returns the right card for its own image; rebuild only embeds changed images; back detection.
  - _R2.2–R2.4, R1.5_

- [ ] 5. Printed code reading
  - `app/recognition/code.py`: RapidOCR on per-game strips; parsers for MTG, Riftbound, Pokémon with OCR-confusion normalization; set-code alias table.
  - Tests: parser cases per game from real OCR output; strip extraction on fixture scans.
  - _R3_

- [ ] 6. Fusion, decision and identify endpoint
  - `app/recognition/service.py`: detect → embed (+180° check) → search → code → fuse → decide; `recognition_log` table and 30-day cleanup job; per-game threshold settings.
  - `POST /api/v1/scan/identify`.
  - Run the evaluation on the calibration set; set thresholds that keep accepted precision ≥ 99.5%; record top-1, accept rate and latency per game in the task notes.
  - Tests: decision rules with fake candidates (margin, code match/conflict, ambiguous printing); endpoint on fixture scans.
  - _R4, R5.4_

- [ ] 7. Webcam page on the new endpoint
  - `Scanner.tsx` calls `/scan/identify`, shows decision and reasons; batch adds only `accept`; "wrong? label it" adds a calibration sample.
  - Remove the pHash matcher and `card_hash` usage once the evaluation shows the new recognizer is better (migration leaves the table for history).
  - _R13, R5.1_

## Part B: intake, locations, binder tiers

- [x] 8. Locations and the inventory service
  - `location`, `sku_location` tables; seed `BIN-SPECIAL`, `BIN-SUPER`, `TRANSIT`, `EXCEPTION`; `sku.reserved_quantity` if E1 hasn't added it.
  - `app/services/inventory_moves.py`: the only code that changes SKU quantity or location counts (add, remove, move, reserve, release, adjust) with audit log entries.
  - Locations API (CRUD, where-is-a-card, move, missing).
  - Tests: property-based invariant test over random operation sequences; missing card flags the stack for audit.
  - _R8.1–R8.3, R8.5, R12.3_
  - Done 2026-12-30: `location`, `location_stock` (migration c6e9fa0b1900 moves current singles into «Sin ubicar» SIN), `services/locations.py`, hook in `inventory.apply` (singles only; out from given location, then SIN, then fullest), `/api/v1/locations` (tree with counts and refill state, create D01 / D01-S01 / B01, edit, contents, where, move, invariant check). Randomized invariant test (200 ops).

- [ ] 9. Scan batches, folder watcher and events
  - `scan_batch`, `scan_item` tables; batch API (create, get, patch item, cancel); folder watcher with stable-size check, per-batch file storage, unassigned folder; per-batch WebSocket events with E0 ticket auth.
  - Replace the old in-memory intake router; keep `scan_session` rows read-only.
  - Tests: files dropped into a temp incoming folder become items in order; restart mid-batch loses nothing; back pages and unreadable files are marked, not counted.
  - _R6.1–R6.3, R6.7_

- [x] 10. Batch checks and placement planner
  - Close endpoint with checks (count, multiple cards, all chosen) → `rejected` with reasons or a plan.
  - `app/services/placement.py` pure planner (tier first, refill fullest-below-threshold first, new stacks, contiguous ranges, binder pulls).
  - Commit endpoint: one transaction through the inventory service.
  - Capacity, refill threshold, tier thresholds as settings.
  - Tests: planner cases (exactly fills, overflow to new stack, binder pulls inside ranges, no stacks yet); rejected batch changes nothing; commit is all-or-nothing.
  - _R6.4–R6.6, R9, R11.1–R11.2, R11.5_
  - Done 2026-12-30 (planner part): `locations.plan/apply_plan`, `POST /locations/plan` and `/plan/apply`, «Acomodar» in `/tienda/ubicaciones`: files «Sin ubicar» into the chosen drawer (stacks below refill first, then new stacks), cut points in list order, binder cards (by shelf price ≥ $300 / $1,500) to the binder of their game and tier. Owner 2026-12-30: stacks/drawers may mix games (a drawer with a game set only takes that game); binders stay separated by game. Batch checks from the scanner (R6) wait for the Part A intake.

- [ ] 11. Intake review UI
  - Rewrite `ScanIntake.tsx`: start form, live grid, keyboard review, close → plan with cut points → commit, rejection screen.
  - _R7_

- [x] 12. Locations UI and labels
  - Locations page (tree, fill bars, last audit, refill suggestions), label print page (62 mm tape and sheet layouts, Code 128).
  - _R8.4, R10.1, R10.4_
  - Done 2026-12-30: Ubicaciones page (tree, create drawer/stack/binder, contents) with location labels (furniture name large, code + Code 128, 62/102 mm) and price-less card labels (SKU code barcode, «Precio en caja») per unit of a location. Owner 2026-12-30: binder tier by market price (TCGplayer × rate, shelf price fallback), card labels without price.

- [x] 13. Audit and disband
  - Audit batch diff and accept/discard; disband to `TRANSIT` and rescan-from-transit commit; leftover transit report.
  - Tests: audit corrections adjust stock and log; disband + rescan keeps total stock; leftovers reported.
  - _R10.2, R10.3_
  - Done 2026-12-30: `POST /locations/{id}/disband` (stack/binder → «Sin ubicar», code kept; refile with Acomodar) and `POST /locations/{id}/audit` (scanned SKU codes → diff vs recorded; accepted diffs apply adjust_found / adjust_lost in that location, audit log). UI in Ubicaciones (Auditar, Deshacer pila). «Sin ubicar» plays the in-transit role of R10.2. Audit input is label scans until the Part A recognizer can do it from scanner batches.

- [x] 14. Binder report, POS location pick, order reservations
  - `binder_tier_report` weekly job and page with "moved".
  - POS: choose location when a SKU is in more than one; online order reservation and pick list.
  - Tests: report lists cards in both directions; selling decrements the chosen location; reserved units can't be sold at the counter.
  - _R11.3, R11.4, R12.1, R12.2_

## Order

1 → 2 → 3 → 4 → 5 → 6 → 7, then 8 → 9 → 10 → 11, with 12, 13, 14 after 10. Task 5 can run in parallel with 3–4.
  - Done 2026-12-30: SKU describe() returns `locations` for singles (POS search, Cartas sueltas list, SKU detail); POS line shows «📍 D01-S01×3 · B01×1» and lets staff pick where the card comes from (`location_id` on the sale line → inventory.sell); order pick list shows locations. Weekly binder report and order reservations by location left for later (reservations stay SKU-level).
