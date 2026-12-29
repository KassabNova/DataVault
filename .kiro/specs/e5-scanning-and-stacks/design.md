# E5 Scanning, Drawers and Stacks — Design

Implements `requirements.md`. Decisions: D1, D5, D6 in `../DECISIONS.md`.

## Current state (verified in code)

| Area | Today | Problem |
|---|---|---|
| Matcher | `app/services/scanner.py`: 8×8 and 16×16 DCT hashes of the whole image; Python loop over all 102,478 `card_hash` rows | 0/8 correct on real scans; 0.3–0.9 s per lookup; confidence `1 − dist/64` is ~0.9 for unrelated cards |
| Index source | Hashes built from Scryfall `small` (146×204) images downloaded on the fly | Index images look nothing like scans; only MTG, FaB, Riftbound indexed |
| Card crop | `app/services/preprocess.py`: bounding box of non-background pixels, no rotation correction | Fails on skew; can't detect two cards |
| Intake | `routers/scan_intake.py`: polls `data/scans/incoming` over a WebSocket, sends the crop to the browser for Tesseract.js OCR; session state in memory; confirm adds `inventory_item` rows | No batch checks, no review state on the server, lost on restart, no locations |
| Webcam page | `pages/Scanner.tsx` (fixed in 0c43614): pHash then Tesseract.js | Same matcher |

## Architecture

```mermaid
flowchart LR
  subgraph Inputs
    FI[fi-8170<br/>PaperStream → scans/incoming]
    WC[Webcam page]
  end
  W[Folder watcher<br/>job] --> RS
  FI --> W
  WC -->|POST /scan/identify| RS
  subgraph RS[Recognition service]
    D[Detect + warp<br/>OpenCV] --> E[Embed<br/>DINOv2-small ONNX]
    D --> O[Read code strip<br/>RapidOCR]
    E --> V[Vector search<br/>per-game matrix]
    V --> F[Fuse + decide]
    O --> F
  end
  RS --> B[(scan_batch / scan_item)]
  B --> RV[Review UI]
  RV -->|commit| P[Placement planner]
  P --> L[(location / sku_location)]
  IDX[Index build job] -->|reads| M[(E7 image mirror)]
  IDX --> V
```

The recognition service is an in-process Python module. Heavy work (OpenCV, ONNX, OCR) runs in a thread pool (`asyncio.to_thread`) so it doesn't block the API. Models load once at startup.

## Recognition pipeline

### 1. Detect and warp (R1)

OpenCV (`opencv-python-headless`):

1. Downscale to max 1600 px on the long side; keep the scale factor.
2. Grayscale → bilateral blur → Canny edges, and in parallel Otsu threshold against the estimated background (border pixels). Union of both masks, then morphological close.
3. External contours; keep convex quadrilaterals from `approxPolyDP` with area 5–100% of the image and aspect ratio within ±12% of 63:88 (either orientation).
4. 0 candidates → `no_card_detected`. ≥2 non-overlapping candidates each ≥ 40% of the largest → `multiple_cards`.
5. Order corners, `warpPerspective` to 488×680 from the full-resolution image. If the quad is landscape, rotate 90°.
6. Normalize lighting: CLAHE on the L channel in LAB.
7. **180° check:** embed both the image and its 180° rotation; keep the one whose best match is closer (step 2 already computes the first). Costs one extra embedding only when the first best distance is above the accept threshold.

The scanner path skips edge detection when PaperStream already crops (its "automatic size detection" output): if the whole image is card-shaped and fills > 90%, use it directly.

### 2. Embedding and vector search (R2)

| Choice | Decision | Why |
|---|---|---|
| Model | **DINOv2 ViT-S/14** exported to ONNX (~85 MB), 224×224 input, 384-dim output, L2-normalized | Self-supervised features are good at "same image under different lighting"; small enough for CPU. CLIP ViT-B/32 is the fallback candidate in the evaluation |
| Runtime | `onnxruntime` CPU | No GPU needed; ~30–60 ms per image on a desktop CPU |
| Input | Full normalized card resized to 224×224 (no crop) | Frame and text help separate cards with similar art |
| Index | Per-game `float16` matrix in a `.npy` file + parallel array of card IDs; brute-force dot product with numpy | 130K × 384 × 2 bytes ≈ 100 MB; a full scan is ~20 ms. No extra index library. Switch to `hnswlib` only if latency measurements require it |
| Index source | E7 originals (Scryfall `png` for MTG, TCGplayer `_in_1000x1000` otherwise), passed through the same warp + CLAHE as queries | Index and query go through the same preprocessing |

**Card backs (R1.5):** each game's back image is embedded into a tiny separate index; similarity above a threshold → `card_back`.

**Files:** `data/recognition/<model_version>/<game>.npy` and `<game>.ids.json`, plus `meta.json` (model file sha256, preprocessing version, built_at, counts). The table `card_embedding_status(card_id, model_version, image_sha256, embedded_at)` lets the build job embed only new or changed images.

**Index build job `recognition_index_build`** (E0 handler): one item per game; within an item, embed in chunks of 256 and checkpoint, so it resumes. Rebuilds when `model_version` changes. Runs nightly after the E7 mirror job to pick up new cards. Estimated full MTG build: ~110K images × ~50 ms ≈ 1.5 h on 4 cores.

**Loading:** matrices are memory-mapped at startup and reloaded when `meta.json` changes, without restarting.

### 3. Printed code reading (R3)

`rapidocr-onnxruntime` (PaddleOCR models in ONNX, ~15 MB) on a strip cut from the normalized card. Strips are per game, defined in config:

| Game | Region (fraction of 488×680) | Pattern |
|---|---|---|
| MTG (2015+ frames) | bottom-left, x 0.03–0.45, y 0.93–0.99 | collector number `\d{1,4}[a-z★]?` and set code `[A-Z0-9]{3,5}`, often on two lines (`0267 C` / `EOE • EN`) |
| Riftbound | bottom, x 0.05–0.60, y 0.92–0.99 | `([A-Z]{3})\s*[•·*-]\s*(\d{1,3})\s*/\s*(\d{2,3})` |
| Pokémon (SV era) | bottom-left, x 0.02–0.45, y 0.92–0.99 | `(\d{1,3})\s*/\s*(\d{2,3})` plus regulation mark / set symbol not read |

The parser normalizes OCR confusions (`O→0`, `I→1`, `S→5` in number positions) and looks up `(game, set_code, collector_number)` through a set-code alias table (Scryfall set codes; Riftbound `OGN` → set `origins`). Pokémon has no set code text; the printed total (`/198`) narrows sets, and the visual candidates choose among them.

Old MTG frames (pre-2015) carry no set code; code reading returns `not_found` and visual search decides.

### 4. Fusion and decision (R4)

For the top 20 visual candidates, `s_i` = cosine similarity.

- `margin = s_1 − s_2`, where `s_2` is the best candidate **with different artwork** than #1 (candidates sharing `illustration_id`/art hash are grouped, so reprints don't shrink the margin).
- Code result: `match` (code card is among the candidates or has the same artwork as #1), `conflict` (code card is a different card), `not_found`.
- If `match`: the code's card becomes #1 (this picks the exact printing among reprints).
- If `conflict`: decision `review`, both listed.
- Within an artwork group with no code read: `ambiguous_printing`, decision `review` unless the group has only one printing in stock-relevant sets.

**Decision `accept`** when `s_1 ≥ T_sim` and `margin ≥ T_margin`, or when code = `match` and `s_1 ≥ T_sim_code`. The three thresholds are per-game settings, chosen by the evaluation script as the lowest values that keep accepted precision ≥ 99.5% on the calibration set.

Response shape (`POST /api/v1/scan/identify`, multipart image, optional `game_id`):

```json
{
  "status": "ok | no_card_detected | multiple_cards | card_back",
  "decision": "accept | review",
  "reasons": ["low_margin", "ambiguous_printing"],
  "candidates": [
    {"card_id": "mtg:eoe:267", "name": "…", "set_id": "mtg:eoe", "collector_number": "267",
     "score": 0.91, "visual": 0.88, "code": "match", "image_url": "/images/…"}
  ],
  "recognition_id": 1234,
  "timings_ms": {"detect": 40, "embed": 45, "search": 18, "ocr": 60, "total": 170}
}
```

`recognition_id` points at the stored record (R4.5): table `recognition_log` with image paths, result JSON, timings, `staff_choice_card_id` (filled when staff pick a candidate). A daily job deletes rows and files older than 30 days, except those added to the calibration set.

### Calibration and evaluation (R5)

- `calibration_sample(id, image_path, game_id, card_id, source, created_at)`. Added from the review UI ("this was wrong → label it") or by importing a folder of scans named `<card_id>.png`.
- `python -m scripts.eval_recognition --game mtg [--matcher phash|v1]` prints top-1, top-5, accept precision, accept rate, p50/p95 latency, and writes the recommended thresholds. CI runs it on a small committed fixture set (about 20 images) to catch regressions; the full set stays local.
- **Target before shipping:** ≥ 200 labeled scans per game for MTG, Riftbound, Pokémon, including foils, old frames and reprints.

## Data model

```mermaid
erDiagram
  location ||--o{ location : contains
  location ||--o{ sku_location : holds
  sku ||--o{ sku_location : "stocked in"
  scan_batch ||--o{ scan_item : has
  scan_item }o--|| recognition_log : "result of"
  scan_item }o--o| sku : "commits to"
  scan_batch }o--o| location : "audits / refills"
```

**`location`**

| Column | Notes |
|---|---|
| id, code (unique) | `D03`, `D03-S17`, `BIN-SPECIAL`, `BIN-SUPER`, `CASE-1`, `TRANSIT`, `EXCEPTION` |
| kind | `drawer` \| `stack` \| `binder` \| `case` \| `transit` |
| parent_id | stack → drawer |
| game_id | stacks only |
| tier | binders: `special` \| `super` |
| capacity | stacks, default from setting (100) |
| is_active, last_audited_at, needs_audit | |

**`sku_location`**: `(sku_id, location_id)` PK, `quantity` (> 0; row deleted at 0).

**`sku.reserved_quantity`** (E1 owns `sku`; E5 adds the column if E1 doesn't). Invariant: `sku.quantity = Σ sku_location.quantity` and `0 ≤ reserved ≤ quantity`, enforced in the inventory service, which is the only code allowed to change either. A property-based test applies random sequences of commit / sell / move / audit / disband and checks the invariant.

**`scan_batch`**: id, kind (`intake` \| `audit` \| `rebalance`), game_id, target_location_id (audit / rebalance), default condition / language / finish, expected_count, status (`open` \| `review` \| `committed` \| `rejected` \| `cancelled`), reject_reasons JSON, created_by_staff_id, timestamps.

**`scan_item`**: id, batch_id, seq (arrival order), file_path, status (`recognized` \| `no_card` \| `card_back` \| `multiple_cards` \| `unreadable` \| `removed`), recognition_id, chosen_card_id, condition, language, finish, sku_id (set on commit), placed_location_id.

`ScanSession` and the in-memory `_active_sessions` are replaced. Existing `scan_session` rows are kept read-only for history.

## Intake flow

```mermaid
sequenceDiagram
  participant St as Staff
  participant UI as Intake page
  participant API
  participant Wa as Folder watcher
  participant RS as Recognition
  St->>UI: Start batch (game, defaults, count 100)
  UI->>API: POST /scan-batches
  St->>St: Scan pile on fi-8170
  loop each new file
    Wa->>RS: identify(file, game)
    RS-->>Wa: result
    Wa->>API: insert scan_item, push event
    API-->>UI: item (WebSocket)
  end
  St->>UI: Review (keyboard), set conditions
  St->>UI: Close batch
  UI->>API: POST /scan-batches/{id}/close
  API->>API: checks (count, multiple_cards, all chosen)
  alt checks fail
    API-->>UI: rejected + reasons → exception tray
  else checks pass
    API-->>UI: placement plan (cut points)
    St->>UI: Confirm
    UI->>API: POST /scan-batches/{id}/commit
    API->>API: one transaction: SKUs, sku_location, audit log
  end
```

- **Folder watcher:** `watchfiles` (already a dependency) on `data/scans/incoming`, one asyncio task. A file is processed after its size is stable for 1 s (PaperStream writes incrementally). Files go to `data/scans/batches/<batch_id>/<seq>.<ext>`. Files arriving with no open batch go to `data/scans/unassigned/` and show a warning.
- **Duplex:** with PaperStream set to duplex, backs are filtered by `card_back`. Recommended PaperStream profile (documented in the README): simplex or duplex, 300 dpi color JPEG, automatic size and skew correction on, **multifeed detection (ultrasonic) on**, blank page skip on.
- **Events:** the existing WebSocket becomes a per-batch event stream (`item_added`, `item_updated`, `batch_status`), authenticated with the E0 WebSocket ticket. All state lives in the database, so a page reload or restart loses nothing.
- **Count check:** `expected_count` is what staff loaded. Removed items count; `no_card`/`card_back` do not.

## Placement planner (R9, R11)

Pure function, unit-tested without the database:

```
plan(items in seq order, game, stacks with free space, tier thresholds, prices) ->
  [(item_seq, location_code)], new_stacks_needed
```

1. Tier each item by MXN market price, mid as fallback (R11). Special/super items → binder; listed separately ("pull these 3 out: #12, #57, #88").
2. Remaining items in seq order fill: stacks of this game with `quantity < refill_threshold`, fullest first (so stacks reach 100 sooner), each up to `capacity`; then the open stack with the most free space; then new stacks `D{drawer}-S{next}` in the drawer staff chose.
3. Output as contiguous ranges, so the physical pile is cut, not sorted: `1–48 → D03-S17`, `49–100 → D03-S18 (new)`. Binder items inside a range are pulled out first, so ranges skip their seq numbers.

**Audit batch:** no placement; diff of recognized SKU counts vs the stack's `sku_location`, shown as missing / extra / condition changes. Accepted diff → inventory service adjustments with reason `audit`, `last_audited_at` set.

**Disband:** stack counts move to `TRANSIT` (stock unchanged), stack becomes empty. The rescan is a normal intake batch with source `TRANSIT`: committing it moves units from `TRANSIT` instead of creating stock. Anything left in `TRANSIT` after the batch is reported.

**Weekly binder report:** job `binder_tier_report` (Mondays 13:00 UTC) compares each single's tier with the tier of its location and stores report lines; the page lists them by source location with "moved" checkboxes that call the move operation.

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/scan/identify` | Recognize one image (webcam, ad hoc) |
| POST | `/api/v1/scan-batches` | Start batch (`intake` \| `audit` \| `rebalance`) |
| GET | `/api/v1/scan-batches/{id}` | Batch with items |
| PATCH | `/api/v1/scan-batches/{id}/items/{item_id}` | Choose card, condition, language, finish, remove |
| POST | `/api/v1/scan-batches/{id}/close` | Run checks; returns plan or rejection |
| POST | `/api/v1/scan-batches/{id}/commit` | Apply plan |
| POST | `/api/v1/scan-batches/{id}/cancel` | Cancel; no inventory change |
| WS | `/api/v1/scan-batches/{id}/events?ticket=` | Live items |
| GET/POST/PATCH | `/api/v1/locations` | Drawers, stacks, binders; label print data |
| POST | `/api/v1/locations/{id}/disband` | Move counts to transit |
| GET | `/api/v1/locations/refill-suggestions` | Stacks below threshold |
| GET | `/api/v1/skus/{id}/locations` | Where a card is |
| POST | `/api/v1/locations/move` | Move units between locations (binder report, manual) |
| POST | `/api/v1/locations/{id}/missing` | Report a card missing |
| GET | `/api/v1/reports/binder-tiers` | Latest weekly report |
| POST | `/api/v1/calibration-samples` | Label a recognition as calibration data |

All are staff routes (E0).

## Frontend

| Page | Changes |
|---|---|
| Scan Intake | Rewritten: start batch form, live grid (thumbnail, top candidate, decision badge), review panel with keyboard (`J/K` next/prev, `1–5` pick, `N/L/M/H/D` condition, `F` foil, `X` remove, `/` search), close → checks → plan with cut points → commit. Rejected batches show reasons and "put in exception tray" |
| Locations | Drawers and stacks tree with counts and fill bars, last audit, refill suggestions, disband, audit, print labels |
| Binder report | Weekly list grouped by source location, mark moved |
| Card / SKU detail, POS | Location list; POS asks which location when there's more than one |
| Scanner (webcam) | Calls `/scan/identify`; shows decision; batch adds only `accept` |

Labels: an HTML page sized for 62 mm continuous tape (Brother QL default) and Avery-style sheets, with Code 128 barcodes generated in the browser (`JsBarcode`), printed with `window.print()`.

## Dependencies and deployment

| Package | Size | Purpose |
|---|---|---|
| `numpy` | 17 MB | Vectors |
| `opencv-python-headless` | 58 MB | Detection, warp |
| `onnxruntime` | 28 MB | Embedding model, OCR |
| `rapidocr-onnxruntime` | 15 MB | Code reading |
| DINOv2-S ONNX model | ~85 MB | Downloaded by a setup script into `data/models/`, sha256-pinned; not in git or the image |

`onnxruntime` current wheels need glibc ≥ 2.28. The Docker image (Debian bookworm) and a modern store server are fine; **this AL2 dev desktop (glibc 2.26) can't run it in the local venv**, so recognition tests run in Docker or are skipped locally with a clear marker.

Model export: `scripts/export_dinov2_onnx.py` (one-time, needs `torch`, run on any machine) produces the ONNX file and its sha256; the setup script downloads that file from wherever it's hosted (a GitHub release on the project repo).

## Testing

| Level | What |
|---|---|
| Unit | Corner ordering and warp on synthetic images (rotated, skewed, two cards, back); code-strip parser on OCR strings per game; fusion and decision rules with fake candidates; placement planner (fill order, ranges, binder pulls, new stacks); inventory invariant property test |
| Integration | Identify endpoint with a tiny 50-card test index and committed fixture scans; batch lifecycle (open → items → close → reject / commit) against the test DB; audit diff; disband + rescan; selling from a location; reservation blocks counter sale |
| Evaluation | `eval_recognition` on the fixture set in CI (thresholds must not regress); full calibration set locally before shipping |

## Risks

| Risk | Mitigation |
|---|---|
| Accuracy below target on foils or old frames | Calibration set includes them; per-game thresholds send them to `review` instead of mis-accepting; CLIP fallback evaluated |
| Index missing new cards | Nightly index job after the image mirror; `review` with manual search covers gaps |
| Store server CPU too slow | Measured in task 3; fall back to quantized (int8) ONNX model or `hnswlib` |
| Stock and location counts drift | Single inventory service, invariant test, audits, missing-card flow |
| E1 SKU schema differs from assumptions | E5 location tasks start after E1's design is approved; only `sku.id`, `sku.quantity`, `sku.reserved_quantity` are assumed |

## Open questions

1. ~~Drawer numbering~~ **Resolved 2026-12-29:** each location has a staff-chosen external label (what's written on the furniture) plus a system internal code (`D03`, `D03-S17`). Staff open the drawer by its label and search inside by the internal code.
2. ~~Label printer~~ **Resolved:** Brother QL-1110NWB (network/USB, up to 102 mm). Labels are rendered for 62 mm continuous tape by default, 102 mm as an option, printed from the browser.
3. ~~Drawer capacity~~ **Resolved:** staff pick the drawer when placing a batch and reassign when one is full; capacity per drawer is a setting (default 30 stacks) used only for "drawer full" warnings.
