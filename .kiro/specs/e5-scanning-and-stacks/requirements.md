# E5 Scanning, Drawers and Stacks — Requirements

## Introduction

E5 replaces the card matcher and builds the physical inventory workflow around the fi-8170 scanner.

1. **Card recognition (option B):** find and straighten the card, search by image embedding, read the printed set code and collector number, and combine both into one result with a calibrated confidence. One recognition service serves the scanner intake and the webcam scanner page.
2. **Scanner intake:** batches from the fi-8170 feed are recognized, reviewed by staff (condition per card), checked, and committed as a whole or rejected as a whole.
3. **Drawers and chaos stacks:** cards live in unordered stacks of about 100 inside drawers. The system tracks how many copies of each SKU are in each stack, plans where a batch goes, and supports refilling, disbanding and auditing stacks.
4. **Binder tiers:** cards above price thresholds go to a special or super binder, with a weekly report of cards to move.

Decisions referenced: D1, D5, D6 in `../DECISIONS.md`.

**Measured baseline (2026-12-12):** the current pHash matcher identified 0 of 8 real fi-8170 scans. Full-page scans always returned the same three wrong cards at ~0.9 "confidence", and the top result led the second by only 0.01–0.03. Each lookup took 0.3–0.9 s.

## Dependencies

| Needs | From | Used for |
|---|---|---|
| `sku` table, POS selling a SKU | E1 | Cards are stocked and sold as SKUs (card + condition + language + finish) |
| `current_price` (market, mid fallback), `card.tcgplayer_id` | E4 | Binder tiers |
| Local image originals | E7 | Building the embedding index |
| Jobs, settings, staff auth, tests | E0 | Index builds, thresholds, protected routes |

E5 tasks are ordered so recognition (R1–R4) can start once E0 and E7 are done, before E1 and E4.

## Glossary

- **Recognition:** turning one image into a ranked list of card candidates with a confidence.
- **Embedding:** a fixed-length vector a vision model produces for an image; similar-looking cards have nearby vectors.
- **Printed code:** the set code and collector number printed on the card (e.g. Riftbound `OGN · 168/298`, MTG `EOE 0267`, Pokémon `168/198`).
- **Batch:** the images from one scanner run, at most about 100 cards, reviewed and committed together.
- **Location:** a drawer, stack, binder or display case. Stacks sit inside drawers.
- **Stack:** a labeled, unordered pile of about 100 cards of one game.
- **Exception tray:** a physical tray for cards or whole batches that must be rescanned.
- **Calibration set:** real scans with their correct card labeled, used to measure accuracy and set thresholds.

## Requirements

### R1. Card detection and normalization

**User story:** As staff, I want any photo or scan of a card to be cropped and straightened automatically, so that recognition doesn't depend on how the card was placed.

1. WHEN an image is submitted, THE system SHALL find the card's outline and warp it to a portrait image of 488×680 px.
2. THE system SHALL handle rotation up to 180°, a white or black scanner background, a webcam background, and a card occupying 10–100% of the image.
3. IF no card outline is found, THEN THE system SHALL return `no_card_detected` and SHALL NOT guess a card.
4. IF the image contains more than one card-sized outline, THEN THE system SHALL return `multiple_cards` (used to catch double feeds).
5. WHEN the image is a card back, THE system SHALL return `card_back` so duplex back pages are skipped.

### R2. Visual search

1. THE system SHALL compute an embedding of the normalized card with a locally run pretrained vision model, with no internet access needed at scan time.
2. THE system SHALL keep an embedding index of every card with a local image, per game, and return the 20 nearest candidates in under 100 ms on the store server.
3. THE index SHALL be built and updated by a resumable job (E0) from the local image mirror (E7), and SHALL record the model name and version so a model change triggers a rebuild.
4. WHEN a game filter is given, THE search SHALL only return candidates from that game.

### R3. Printed code reading

1. THE system SHALL read text from the game-specific region where the set code and collector number are printed.
2. WHEN a set code and collector number are read and match a card, THE system SHALL use that card to confirm or re-rank the visual candidates.
3. WHEN visual candidates share artwork (reprints), THE system SHALL use the printed code to pick the printing, and SHALL otherwise flag the result as `ambiguous_printing`.
4. Code reading SHALL support MTG, Riftbound and Pokémon in E5; other games use visual search only.

### R4. Result and confidence

**User story:** As staff, I want the system to accept a card on its own only when it's almost certainly right, and show me choices otherwise.

1. THE recognition result SHALL contain up to 5 candidates, each with card, score, which signals agreed (visual, printed code), and a decision: `accept` or `review`.
2. THE system SHALL decide `accept` only when the thresholds set from the calibration set are met; thresholds SHALL be settings (E0).
3. ON the calibration set, results decided `accept` SHALL be correct at least 99.5% of the time, and the correct card SHALL be the first candidate for at least 95% of scans of MTG, Riftbound and Pokémon.
4. THE system SHALL expose one endpoint used by both the scanner intake and the webcam scanner page.
5. THE system SHALL keep the submitted image, normalized image and result of every recognition for 30 days, so wrong results can be investigated and added to the calibration set.

### R5. Calibration and evaluation

1. THE system SHALL provide a way to label scans with the correct card and save them as the calibration set.
2. THE system SHALL provide an evaluation command that reports per game: top-1 accuracy, top-5 accuracy, accepted precision, accept rate, and latency percentiles.
3. THE evaluation SHALL run against the current pHash matcher as the baseline and against the new recognizer.
4. Every change to the model, preprocessing or thresholds SHALL be evaluated before it ships.

### R6. Scanner intake batches

**User story:** As staff, I want to drop up to 100 cards into the scanner and get them into inventory after one review.

1. WHEN staff start a batch, THE system SHALL record game, condition (chosen while sorting; NM by default), language, finish, and optionally the number of cards loaded. A batch holds one game; staff sort piles by game, condition and language before scanning.
2. WHILE a batch is open, THE system SHALL recognize each new file in the scanner folder in arrival order and show results live.
3. WHEN a file can't be read, has no card, or shows a card back, THE system SHALL mark it without counting it as a card.
4. WHEN staff close the batch, THE system SHALL check that: the number of card images equals the number loaded (when given), no image was `multiple_cards`, and every card has a chosen candidate.
5. IF a check fails, THEN THE system SHALL mark the batch `rejected` with the reasons, tell staff to put the whole stack in the exception tray, and change no inventory.
6. A batch SHALL be committed only as a whole, in one database transaction.
7. Scanner files SHALL be moved out of the incoming folder after processing and kept with the batch for 30 days.

### R7. Batch review

1. Staff SHALL be able to change the card, condition, language and finish of any item in a batch before commit.
2. Items decided `review` SHALL be listed first and SHALL require staff to pick a candidate or search manually.
3. Staff SHALL be able to remove an item (card pulled out of the pile), which counts toward the batch check.
4. Review SHALL work with the keyboard only (next item, pick candidate 1–5, set condition), so 100 cards can be reviewed quickly.

### R8. Locations: drawers and stacks

**User story:** As staff, I want to know which drawer and stack holds a card, so I can find it by searching one stack of 100.

1. THE system SHALL store locations as a hierarchy: drawer → stack, plus binders and display cases. Each location has an **external label** (the name printed on the furniture, chosen by staff, e.g. `Riftbound A`) and an **internal code** generated by the system (e.g. `D03`, stack `D03-S17`, unique and never reused). Staff read the external label, open the drawer and search inside by the internal code (2026-12-29).
2. THE system SHALL store, for each location, how many copies of each SKU it holds. Cards in a stack are not ordered.
3. THE total stock of a SKU SHALL always equal the sum of its location counts, and its reserved units SHALL never exceed that total. A test SHALL check this after every operation.
4. Staff SHALL be able to create, rename (external label only), deactivate and print labels for drawers and stacks. Labels show the external label large, the internal code and its barcode, sized for the store's **Brother QL-1110NWB** (62 mm continuous tape by default; 102 mm wide labels supported), printed from the browser.
5. Searching a card SHALL return every location holding it with the count, e.g. "D03-S17 ×2, Special binder ×1".

### R9. Placement plan

1. WHEN a batch is committed, THE system SHALL suggest a location for each item (binder tier first, R11, then stacks of the batch's game), and **staff choose the drawer** each part of the batch goes to (2026-12-29); the suggestion only pre-fills the choice.
5. WHEN a drawer or stack is full, staff SHALL be able to reassign cards to another location (single card, a count, or the whole stack) without rescanning; the move is recorded and stock totals don't change.
2. Stacks below the refill threshold (default 50) SHALL be filled first, up to the capacity (default 100); then new stacks SHALL be opened in the drawer chosen by staff.
3. THE system SHALL show the plan in scan order as cut points, e.g. "items 1–48 → D03-S17, items 49–100 → D03-S18 (new)", and binder items listed separately, because the physical pile leaves the scanner in scan order.
4. Capacity and refill threshold SHALL be settings.

### R10. Stack maintenance

1. **Refill suggestions:** THE system SHALL list stacks below the refill threshold per game.
2. **Disband:** WHEN staff disband a stack, THE system SHALL move its counts to an `in transit` holding location; the cards are then rescanned as a batch, which places them into other stacks. A disbanded stack keeps its code and can be reused.
3. **Audit:** WHEN staff audit a stack, the stack's cards are scanned as a batch; THE system SHALL show the differences against the stack's recorded counts, and staff SHALL accept or discard the corrections. Accepted corrections change stock and are written to the audit log.
4. THE system SHALL show when each stack was last audited.

### R11. Binder tiers

1. THE tier of a single SHALL be decided by its TCG market price in MXN (USD market × the `usd_to_mxn` setting), for the copy's finish (normal or foil): above the special threshold (default $200 MXN) → special binder; above the super threshold (default $1000 MXN) → super binder; otherwise a stack.
2. IF a card has no market price, THEN THE system SHALL use the TCG mid price, and IF it has neither, it goes to a stack and is listed as `unpriced`.
3. A scheduled weekly job SHALL produce a report of cards whose current location doesn't match their tier, in both directions, grouped by source location.
4. Staff SHALL be able to mark report lines as moved, which updates location counts.
5. Thresholds SHALL be settings.

### R12. Selling from locations

1. WHEN a single is sold at the POS, staff SHALL pick which location the copy comes from (defaulting to the only one when there is one), and THE system SHALL decrease that location's count.
2. WHEN an online order is placed, THE system SHALL reserve the units, so they can't be sold at the counter, and show the order's pick list with locations.
3. IF staff can't find a card in its stack, THEN staff SHALL be able to report it missing, which decreases stock, writes the audit log, and flags the stack for audit.

### R13. Webcam scanner page

1. THE webcam scanner page SHALL use the recognition endpoint (R4.4) and show candidates with the decision.
2. Batch mode on the page SHALL auto-add only results decided `accept`.

## Out of scope

Label printer drivers (browser printing only), recognition of games other than MTG, Riftbound and Pokémon to the R4.3 accuracy target, grading or condition detection from images, foil detection from images, mobile app.
