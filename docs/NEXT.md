# What's next

Status on 2027-01-01. Epics and tasks live in `.kiro/specs/<epic>/tasks.md`; decisions in `.kiro/specs/DECISIONS.md`.
Go-live steps are in [DEPLOYMENT.md → Checklist](DEPLOYMENT.md#checklist-before-opening-to-the-public).

## Done
E1–E4, E6, E8–E14, E16 and E17 are complete; E15 only waits on the owner's texts and photos.

## Waiting on the owner or the store server
| Task | Waiting on |
|---|---|
| E7 task 9: full image download | The store server (`TCG_IMAGES_HOST_DIR`, then the switch in Configuración → Imágenes) |
| E5 task 1: scanner calibration | ~200 labeled scans per game (MTG, Riftbound, Pokémon) with the «Cartas» profile (`docs/SCANNER.md` §4) |
| E5 tasks 16–18: image recognition, webcam page, retire pHash | E7 task 9 (the index is built from the mirror) and the calibration scans |
| E0 task 6c: «Entrar con Google» | A Google Cloud OAuth client id |
| E15 task 4: condition guide | Owner review of the texts and photos per condition |

## Comes by itself
- Price trends (E17): 4-week changes appear around 2027-01-08, 12-week changes in early March 2027. MTG Scryfall
  history starts 2027-01-01 (Mercado reads TCGCSV for every game until then).
- `history.db` should level off around 0.4–0.5 GB after a year; the Monday `price_history_prune` job reports sizes.

## Ideas not specced yet
- Buylist offers that follow the price trend (E17 «Open»).
- Customer-facing history of our own shelf prices (never market prices).
- Sistema panel with the price history sizes.

## Housekeeping
- Keep a recent `scripts.export_data` bundle off the server (DEPLOYMENT.md §10).
- Push the local commits (`git rev-list --count origin/main..HEAD`).
- `TCG_PUBLIC_BASE_URL` still points to localhost on the development machine.
