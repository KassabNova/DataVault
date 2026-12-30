# E5 Scanning workflow with the fi-8170 (proposal, 2026-12-30)

Status: **agreed 2026-12-30** (answers at the end); tasks rewritten in `tasks.md`. It refines
`design.md` (recognition pipeline, intake flow) for a fast daily workflow with the
Ricoh/Fujitsu fi-8170. Nothing here is built yet; `tasks.md` changes after the answers.

## Goal

Get a pile of about 100 singles into inventory with **about 5 minutes of staff time**:
feeding the scanner, looking only at the cards the system isn't sure about, and filing
the pile into the stacks the planner chooses.

## What we learned from the webcam and the first scans

- **Webcam:** the printed code (set and collector number) is a few pixels tall at webcam
  resolution, and glare and perspective blur it further. OCR in the browser
  (Tesseract.js) couldn't read it reliably, so recognition fell back to the image
  matcher, which was also weak.
- **The 15 fi-8170 test scans** in `backend/data/scans/processed/` are **full A4 pages at
  600 dpi** (3496×4961 px, ~5.3 MB PNG each) with the card in one corner. That's why the
  old matcher saw "the same three wrong cards": it compared whole pages. Cropped to the
  card, the scan is ~1570×2090 px at 600 dpi.
- **The scanner reads the code easily.** Cropped strips from those scans, downsampled:

  | | 300 dpi | 200 dpi |
  |---|---|---|
  | Riftbound | ![](img/code-riftbound-300dpi.png) | ![](img/code-riftbound-200dpi.png) |
  | MTG | ![](img/code-mtg-300dpi.png) | ![](img/code-mtg-200dpi.png) |

  `OGN • 168/298` and `C 0249 / EOE • EN` are sharp at 300 dpi and still legible at
  200 dpi. MTG also prints the **language** (`EN`), so the language can be read too.
  A 300 dpi card crop is ~200 KB as JPEG, against 5.3 MB for the current full page.

Conclusion: with the scanner, the printed code is the most reliable signal. The design
should lean on it first and use image similarity to confirm it.

## Proposed recognition: code first, image to confirm

| Step | What | Needs |
|---|---|---|
| 1. Crop | The scanner already crops and deskews (automatic size detection). Check the image is card-shaped; otherwise run the OpenCV detect-and-warp from `design.md`. Rotate 180° if the code strip is at the top. | — |
| 2. Read the code | RapidOCR (ONNX, runs on the server) on the game's code strip, at 300 dpi. Parse `set · number/total` (Riftbound, Pokémon) or `rarity number / SET • LANG` (MTG 2015+). | Docker (glibc ≥ 2.28) |
| 3. Look up | `(game, set_code, collector_number)` → card in the catalog. MTG gives the language as well. | Catalog (already there) |
| 4. Confirm | Compare the scan to **that card's** catalog image (downloaded on demand and cached, one image per card, no full mirror). A match confirms; a mismatch sends the card to review. | Image URL from the catalog |
| 5. Decide | `accept` when the code is read, exists, and the image confirms. Everything else → `review` with the best guesses. | Thresholds from the calibration set |

Why this order:

- It works **without the E7 image mirror and without an embedding index**, so scanning can
  start on the store server soon and the dev machine never needs the full download.
- Reprints stop being a problem: the code names the exact printing.
- The image check catches OCR mistakes (a misread `168` as `186` points at a different card,
  whose image won't match).

What it doesn't cover, sent to `review` until phase 2:

- MTG cards printed before 2015 (no set code on the card), tokens and some promos.
- Pokémon cards share numbers across sets (`168/198`); the total narrows the set and the image
  check picks one. Ambiguous ones go to review.
- Damaged or heavily foil-glared codes.

**Phase 2** (later, after E7 on the store server): the embedding index from `design.md`
for cards without a readable code and for the webcam page. Indexing only the sets the store
actually stocks keeps it small.

## Scanner setup (PaperStream profile "Cartas")

| Setting | Value | Why |
|---|---|---|
| Resolution | 300 dpi | Code is sharp (see above); fast; small files |
| Color | 24-bit color | The image check needs color |
| Format | JPEG, quality ~85 | ~200 KB per card |
| Paper size | **Automatic size detection** with deskew | Crops to the card. Today's scans are full A4 pages |
| Sides | Simplex, cards face down, top edge first | Half as many images, no backs to skip. The software still rotates 180° and recognizes backs if one goes in wrong |
| Multifeed detection | Ultrasonic (overlap) on, stop on detection | Two cards fed together would make one card disappear from the count |
| Blank page skip | Off | Not needed in simplex |
| File name | Prefix + counter (`scan_0001.jpg`…) | Keeps the order of the pile |
| Save to | The server's `scans/incoming` folder (see "Getting files to the server") | The folder watcher picks them up |

To check on the real machine: how many cards the feed tray takes per load (start with
30–40), and that the rollers don't mark cards. Scan unsleeved cards only. Clean the
rollers regularly, since card stock sheds more dust than paper.

## Getting files to the server

The server runs Linux; PaperStream Capture runs on Windows.

| Option | How | For | Against |
|---|---|---|---|
| **A. Windows PC + shared folder** (recommended to start) | The scanner on a Windows PC or laptop with PaperStream Capture; the profile saves into a folder the server shares on the store network (Samba share of `scans/incoming`, store network only) | It's how the existing scans were probably made; PaperStream does the cropping and multifeed handling | Needs a Windows machine at the counter |
| B. Scanner on the server (USB) | SANE `scanimage --batch` started from the intake page | No Windows; one button in the app | fi-8170 support in SANE's `fujitsu` backend must be confirmed, and crop/multifeed would be done in software |
| C. Scanner's network scanning | Scanner's own scan-to-folder (needs Ricoh's network software) | No PC | More software to manage |

## The workflow at the counter

1. **Sort before scanning:** one game per pile; pull out obviously played or damaged cards
   into their own pile. Each pile is one batch with one default condition (NM, or LP for the
   damaged pile), so most cards never need a condition click.
2. **Start the batch:** on **Escanear** (intake page), choose the game and the default
   condition (remembered from the last batch), and type how many cards you loaded if you
   counted them. One click or Enter.
3. **Feed:** cards face down, top edge first, into the fi-8170. Results appear live as each
   file arrives: thumbnail, name, set and number, a green check for `accept`.
4. **Review only the exceptions:** the page lists `review` cards first. For each, the keys
   `1`–`5` pick a candidate, `/` searches by name, `C` changes the condition, `X` removes
   it (card pulled from the pile). Accepted cards can be opened and changed too, but don't
   need to be.
5. **Close:** the checks run (count matches, no double feed, every card has a card).
   - Pass: the placement plan shows which cards go to binders (pull them out of the pile
     first) and which stack each part of the pile goes on. Confirm → stock, prices and
     locations update in one step.
   - Fail: the whole pile goes to the exception tray with the reason; nothing changes.
6. **File:** put the pile on the stacks shown, print new stack labels if the plan opened a
   new stack, and the cards are sellable from the till.

Rough timing for 100 cards: sorting 1–2 min, scanning 2–3 min including reloads (scanner
speed is not the limit), review of maybe 5–15 exceptions 1–2 min, filing 1 min.
Recognition should take well under a second per card on the server (estimate, to be measured in the code-reader task), so it keeps up with the scanner.

## What changes in the plan

- New first tasks for Part A, replacing the embedding work as the critical path:
  1. **Calibration set from the fi-8170** with the new profile: 200 cards per game (MTG,
     Riftbound, Pokémon), labeled, including foils, reprints and a few old frames. The
     review UI's "this was wrong → label it" keeps adding to it.
  2. **Code reader** (RapidOCR in Docker, strips per game, parser, catalog lookup, MTG
     language) with an evaluation script reporting per game: code read rate, correct-card
     rate, accept precision.
  3. **Image check** against the one candidate's catalog image (cached), and the decision
     rule; thresholds set from the calibration set so accepted cards are ≥ 99.5 % correct.
  4. **Batches, folder watcher and intake review UI** (existing tasks 9 and 11) on the new
     identify endpoint.
- Embedding index (tasks 3–4) and the webcam page (task 7) move to phase 2.

## Owner answers (2026-12-30)

| Question | Answer | What it means for the design |
|---|---|---|
| Computer for the scanner | Windows PC with PaperStream | Option A: PaperStream crops and detects multifeeds; it saves to a Samba share on the server (task 9) |
| Mixed piles | One game per pile | `game_id` is a batch field; the code reader uses that game's strip |
| Condition | Set while sorting | One condition per pile = the batch default; review changes it only for exceptions |
| Languages | Spanish and Japanese exist | MTG reads the language from the card; other games take it from the batch (sort by language too). The image check compares artwork only, so translated prints still match. Japanese printings with their own numbering go to review until the catalog has them |
| Volume | ~2,000 cards a week, ~15,000 in stock | ~20 batches a week; a separate initial-load mode (task 15), ~150 batches |
| Sleeves | Unsleeved or penny-sleeved | The calibration set includes penny-sleeved cards to measure glare on the code and whether ultrasonic multifeed false-triggers on the sleeve |

Open for task 15: are the 15,000 cards already entered as stock in the system (then the scan only places them), or not yet (then the scan adds them)? Probably a mix; the initial-load mode handles both.
