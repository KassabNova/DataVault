# E5 Scanning, Drawers and Stacks — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`.

**Part A** is code-first (`SCANNING-WORKFLOW.md`, agreed 2026-12-30): read the printed set and number from fi-8170 scans, confirm with the card's catalog image, and send everything else to review. It needs E0 and the catalog, not the E7 mirror. **Phase 2** (tasks 16–18) adds image search for cards without a readable code and the webcam page, after E7 runs on the store server. **Part B** (locations) is done except the intake parts (9, 11).

Owner answers 2026-12-30: PaperStream on a Windows PC drives the scanner; one game per pile; staff set the condition while sorting (one condition per pile, so it's the batch default); Spanish and Japanese cards exist; ~2,000 cards a week plus ~15,000 already in stock for a first scan; only unsleeved or penny-sleeved cards go through the scanner.

## Part A: recognition (code first)

- [ ] 1. Scanner profile and calibration set
  - PaperStream profile «Cartas» from `SCANNING-WORKFLOW.md` (300 dpi colour JPEG, automatic size + deskew, simplex face down, ultrasonic multifeed on, numbered names) documented with screenshots in `docs/SCANNER.md`, saving to the server share (task 9).
  - `calibration_sample` table; `scripts/import_calibration.py` imports a folder of `<card_id>.jpg`; label the 15 existing scans.
  - Collect with the new profile ~200 labeled scans each for MTG, Riftbound, Pokémon, including foils, reprints, old MTG frames, tokens, **Spanish and Japanese** prints and **penny-sleeved** cards (glare, and whether ultrasonic multifeed false-triggers on the sleeve).
  - `scripts/eval_recognition.py` with a matcher interface; baseline on the current pHash matcher. Commit ~20 fixture scans under `backend/tests/fixtures/scans/`.
  - _R5_
  - Profile guide done 2026-12-30: `docs/SCANNER.md`.
  - Tooling done 2026-12-30: migration d3c4d5e6f700 `calibration_sample`; `app/recognition/calibration.py` (copies the scan to `data/recognition/calibration/<game>/`, kept past the 30-day cleanup); review button / key `e` «Guardar para calibración», «Guardar todas para calibración» on commit; `scripts/import_calibration.py <folder> <labels.json>`; `scripts/eval_code_reader - db` evaluates the stored set; counts per game vs 200 in the Escanear progress cards. **Still open: the owner's ~200 scans per game**, then recalibrate `recognition_image_min/margin`. pHash baseline dropped (it scored 0/8; nothing to compare). Wrong samples can be listed and removed («Ver y corregir», `DELETE /scan-batches/calibration/{id}`). Owner checklist for the remaining calibration: `docs/SCANNER.md` §4.

- [x] 2. Crop, orient and card checks
  - `app/recognition/detect.py`: accept PaperStream's crop when the image is card-shaped (63:88 ± 12 %); otherwise background mask + quad + warp (OpenCV); rotate 180° when the code strip is at the top (try OCR on both ends, cheapest first); `multiple_cards`; `no_card_detected`; `card_back` (per-game back image, colour/histogram compare).
  - Add `numpy`, `opencv-python-headless`; recognition tests run in Docker (glibc ≥ 2.28), skipped with a marker locally.
  - Tests: synthetic rotated / two-card / back / blank images; every fixture scan yields one upright card.
  - _R1_
  - Done 2026-12-30: `app/recognition/detect.py` (OpenCV): pre-cropped PaperStream image used as is (card-shaped and < 50 % background, so an A4 page isn't mistaken for a card), otherwise background mask + edges → minAreaRect → warp to 745×1040 (300 dpi), sideways → portrait; `blank`, `no_card_detected`, `multiple_cards`, `bad_shape` (solidity < 0.9: overlapping cards), `card_back` against `data/recognition/backs/<game>.jpg` when present. Upside-down is handled by the code reader. `tests/test_detect.py` (Docker): synthetic cases + all 15 real scans crop to one card. Eval with detect: 15/15, median ~0.8 s per card. Not verified: card backs on real scans (no reference back scanned), black scanner background on real scans.

- [x] 3. Printed code reader
  - `app/recognition/code.py`: RapidOCR (ONNX) on per-game strips of the normalized card; parsers with OCR-confusion fixes: Riftbound `SET · nnn/ttt`, Pokémon `nnn/ttt` (+ set total to narrow sets), MTG 2015+ `rarity nnnn / SET • LANG`.
  - Set-code alias table per game (Scryfall codes; Riftbound `OGN` → origins); lookup `(game, set, number)` → card(s).
  - Language: MTG reads `EN`/`SP`/`JP`… from the strip; other games use the batch default. Japanese printings with their own set codes or numbering are flagged `review` until the catalog has them (Pokémon Japanese is out of E4's scope).
  - Report per game on the calibration set: code read rate, correct-card rate, time per card.
  - _R3_
  - Done 2026-12-30: `app/recognition/code.py` (Pillow crop of full-page scans, per-game strips with 2× upscale for MTG, RapidOCR, 180° retry, parsers, alias table OGN/OGS/SFD/UNL, MTG tokens → `t<set>`, MTG language). Recognition deps in `requirements-recognition.txt`, Docker only (image 441 → 807 MB). `scripts/eval_code_reader.py` on the 15 early scans (`tests/fixtures/scans/labels.json`): **Riftbound 10/10, MTG 5/5 correct and unique**, 1.2–2.2 s per card including cropping a 600 dpi A4 page (PaperStream crops at 300 dpi will be faster). Parser and lookup unit tests run without OCR. Not yet tested: Pokémon (no scans), Spanish/Japanese, foils, old MTG frames, penny sleeves; that's task 1's calibration set.

- [x] 4. Image check against the candidate
  - For the card(s) the code points to, fetch the catalog image once and cache it (`data/recognition/refs/<card_id>.jpg`, no full mirror).
  - Compare the artwork region of the scan and the reference (same normalization; start with perceptual hashes + colour histogram of the art box, upgrade to a small embedding of just those two images if the calibration set needs it). Artwork only, so a Spanish or Japanese print of the same card still matches.
  - Among several printings with the same code (Pokémon totals, promos), pick the best match or send to review.
  - _R1, R3.2–R3.3_
  - Done 2026-12-30: `app/recognition/imagecheck.py`: catalog image of each code candidate fetched once into `data/recognition/refs/`, artwork box per game, score = (grey 64×64 correlation + colour histogram intersection) / 2. On the 15 scans × all same-game references: correct card 0.635–0.71, wrong cards ≤ 0.48. Small sample; recalibrate with task 1's set.

- [x] 5. Decision, identify endpoint and log
  - `app/recognition/service.py`: crop → code → candidates → image check → `accept` / `review` with reasons (`no_code`, `code_not_found`, `image_mismatch`, `ambiguous_printing`, `language_unknown`) and up to 5 candidates (code match, plus name search on OCR'd title as a fallback).
  - Per-game threshold settings chosen by `eval_recognition` so accepted cards are ≥ 99.5 % correct; record accept rate and latency per game in the task notes.
  - `POST /api/v1/scan/identify`; `recognition_log` (images, result, staff choice) with a 30-day cleanup job.
  - _R4, R5.4_
  - Done 2026-12-30: `service.decide` (accept only: code read, in catalog, image ≥ `recognition_image_min` 0.56 and ≥ `recognition_image_margin` 0.08 ahead of another printing; reasons no_code / code_not_found / image_mismatch / image_unavailable / ambiguous_printing). Settings in Configuración → Ubicaciones. Migration d2b3c4d5e600 adds `image_score`, `reasons` to `scan_item`, which is the log for batches; `scan_cleanup` job deletes files of finished batches after 30 days. `POST /api/v1/scan-batches/identify` (multipart image + game_id) for the webcam page, not stored. Thresholds are from 15 scans, not the 99.5 % calibration target yet.

## Part B: intake, locations, binder tiers

- [x] 8. Locations and the inventory service
  - `location`, `sku_location` tables; seed `BIN-SPECIAL`, `BIN-SUPER`, `TRANSIT`, `EXCEPTION`; `sku.reserved_quantity` if E1 hasn't added it.
  - `app/services/inventory_moves.py`: the only code that changes SKU quantity or location counts (add, remove, move, reserve, release, adjust) with audit log entries.
  - Locations API (CRUD, where-is-a-card, move, missing).
  - Tests: property-based invariant test over random operation sequences; missing card flags the stack for audit.
  - _R8.1–R8.3, R8.5, R12.3_
  - Done 2026-12-30: `location`, `location_stock` (migration c6e9fa0b1900 moves current singles into «Sin ubicar» SIN), `services/locations.py`, hook in `inventory.apply` (singles only; out from given location, then SIN, then fullest), `/api/v1/locations` (tree with counts and refill state, create D01 / D01-S01 / B01, edit, contents, where, move, invariant check). Randomized invariant test (200 ops).

- [x] 9. Scan batches, folder watcher and events
  - `scan_batch` (game, condition, language, finish, expected count, kind `intake` | `initial_load`), `scan_item` tables; batch API (create, get, patch item, cancel); folder watcher with stable-size check, per-batch file storage, unassigned folder; per-batch WebSocket events with E0 ticket auth.
  - Server side of the scanner: Samba share of `scans/incoming` on the store network only, documented in `docs/DEPLOYMENT.md`; the PaperStream PC saves there.
  - Replace the old in-memory intake router; keep `scan_session` rows read-only.
  - Tests: files dropped into a temp incoming folder become items in order; restart mid-batch loses nothing; back pages and unreadable files are marked, not counted.
  - _R6.1–R6.3, R6.7_
  - Done 2026-12-30: migration d1a2b3c4e500 (`scan_batch`, `scan_item`); `app/recognition/intake.py` polling watcher started with the app (size-stable check, arrival order, `batches/<id>/<seq>.jpg`, `unassigned/` without an open batch, restart-safe), `service.recognize_file` (detect → code → lookup; unique match = accept, else review; MTG language from the card); `/api/v1/scan-batches` (open: one at a time; get with `after=<seq>` for polling; patch item; cancel; item image). Old intake WebSocket no longer reads the folder (page replaced in task 11). Deviation: live updates by polling instead of WebSocket. Samba share in `docs/SCANNER.md`. End-to-end on a demo container: 3 real scans dropped in the folder → 3 accepted with the right cards in ~12 s. Not done: 30-day file cleanup, close/commit (task 11).

- [x] 10. Batch checks and placement planner
  - Close endpoint with checks (count, multiple cards, all chosen) → `rejected` with reasons or a plan.
  - `app/services/placement.py` pure planner (tier first, refill fullest-below-threshold first, new stacks, contiguous ranges, binder pulls).
  - Commit endpoint: one transaction through the inventory service.
  - Capacity, refill threshold, tier thresholds as settings.
  - Tests: planner cases (exactly fills, overflow to new stack, binder pulls inside ranges, no stacks yet); rejected batch changes nothing; commit is all-or-nothing.
  - _R6.4–R6.6, R9, R11.1–R11.2, R11.5_
  - Done 2026-12-30 (planner part): `locations.plan/apply_plan`, `POST /locations/plan` and `/plan/apply`, «Acomodar» in `/tienda/ubicaciones`: files «Sin ubicar» into the chosen drawer (stacks below refill first, then new stacks), cut points in list order, binder cards (by shelf price ≥ $300 / $1,500) to the binder of their game and tier. Owner 2026-12-30: stacks/drawers may mix games (a drawer with a game set only takes that game); binders stay separated by game. Batch checks from the scanner (R6) wait for the Part A intake.

- [x] 11. Intake review UI
  - Rewrite `ScanIntake.tsx`: start form (game, condition and language of the pile, remembered from the last batch), live grid with accepted cards collapsed, keyboard review of `review` cards (`1`–`5`, `/` search, `L` language, `F` foil, `X` remove), close → plan with cut points → commit, rejection screen. "Wrong? label it" adds a calibration sample.
  - Target: 100 cards in about 5 minutes of staff time; measure on the first real batches.
  - Done 2026-12-30: `pages/ScanIntake.tsx` («Escanear lotes»): start form (remembers game/condition/language), live grid (polling 1.5 s), review panel for exceptions with keys j/k, 1–5, /, c, l, f, x; close with checks (pending, problem images, unchosen cards, count vs loaded) → 409 with the list or reject; reopen; commit = one transaction, cards into their single SKUs in «Sin ubicar», new SKUs get the suggested price, then «Acomodar en Ubicaciones». Browser run on a demo container with 4 real scans: 3 accepted by code + image, 1 MTG scan in a Riftbound batch went to review and was picked by search, close, commit → 4 cards, 3 SKUs. 5-minute target not measured (needs real batches).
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
  - Done 2026-12-30: SKU describe() returns `locations` for singles (POS search, Cartas sueltas list, SKU detail); POS line shows «📍 D01-S01×3 · B01×1» and lets staff pick where the card comes from (`location_id` on the sale line → inventory.sell); order pick list shows locations. Order reservations by location left for later (reservations stay SKU-level).
  - Weekly binder report done 2026-12-30 (`GET /locations/binder-report`, Monday job, Dashboard line, «Hecho» per move).

- [x] 15. Initial load of the existing ~15,000 cards
  - Owner 2026-12-30: the ~15,000 cards are **not** in the system yet, so the initial load is ordinary intake batches (they add stock and place it); no reconciliation needed. What this task adds is throughput: a progress view (batches done, cards added, cards still in «Sin ubicar») and planning for drawer space.
  - Progress view: batches done, cards placed, cards still in «Sin ubicar».
  - At ~100 cards per batch this is ~150 batches; plan it outside store hours over a few weeks.
  - Done 2026-12-30: «Carga inicial» checkbox on the new-batch form (kind `initial_load`); `GET /scan-batches/progress` and three cards on Escanear lotes: initial load (cards vs an editable goal, 15,000 by default; batches; per game), still to file (units in «Sin ubicar», stacks needed vs free stack slots in drawers, warning when they don't fit), calibration counts. Browser-tested on a demo container.

## Phase 2 (after E7 on the store server)

- [ ] 16. Embedding model and index
  - DINOv2-S ONNX (or CLIP if the evaluation says so), `recognition_index_build` job over the E7 mirror, only for sets the store stocks at first; per-game `.npy` matrices with hot reload.
  - Used as the fallback for `no_code` cards (old MTG frames, tokens, damaged codes).
  - _R2_

- [ ] 17. Webcam page on the identify endpoint
  - `Scanner.tsx` calls `/scan/identify`; adds only `accept`; "wrong? label it".
  - _R13_

- [ ] 18. Retire the pHash matcher
  - Remove `card_hash` usage once the evaluation shows the new recognizer is better; the table stays for history.

## Order

1 → 2 → 3 → 4 → 5 → 9 → 11 → 15. Task 9 can start in parallel with 3–4 (it only needs a stub identify). Phase 2 (16 → 17 → 18) after E7 task 9 on the store server.
