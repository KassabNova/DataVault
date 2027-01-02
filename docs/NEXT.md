# What's next

Status on 2027-01-01. Epics and tasks live in `.kiro/specs/<epic>/tasks.md`; decisions in `.kiro/specs/DECISIONS.md`.
Go-live steps are in [DEPLOYMENT.md → Checklist](DEPLOYMENT.md#checklist-before-opening-to-the-public).

## Done
E1–E4, E6, E8–E14, E16, E17 and E23 are complete; E15 only waits on the owner's texts and photos.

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

## Specced, not started (2027-01-02)
| Epic | Waiting on |
|---|---|
| E18 CFDI (factura global diaria/semanal + individual) | RFC, régimen, CP, PAC choice, accountant's answers |
| E19 Mercado Pago | Tasks 1–3 done on the test account. Owner: webhook URL + secret once HTTPS is up. Next: task 4 Caja, task 5 refunds |
| E20 Shipping (labels on the Brother QL-1110, 4×6) | Aggregator/carrier choice; needs E19 |
| E21 Decklist to cart (`/mazo`) | Nothing; can start |
| E22 Preventas | Deposit policy; online deposits need E19 |
| E24 WhatsApp notifications | Meta Business app + approved templates for the store's number |
| E25 Buylist offers follow the trend | After go-live (owner) |

Not doing for now: gift cards (owner).

## Ideas not specced yet
- Customer-facing history of our own shelf prices (never market prices).
- Sistema panel with the price history sizes.

## Housekeeping
- Keep a recent `scripts.export_data` bundle off the server (DEPLOYMENT.md §10).
- Push the local commits (`git rev-list --count origin/main..HEAD`).
- `TCG_PUBLIC_BASE_URL` still points to localhost on the development machine.

## Demo data (2027-01-02)
A simulated year (2026-01-02 → 2027-01-01) is loaded so every view has data: 417 products, 198 customers
(`@demo.invalid`, password `demo-sector-seven`), 3,306 sales, 76 card purchases, 187 online orders, 55 events,
418 ludoteca visits, daily stock-value snapshots. Remove before go-live:
`docker compose exec backend python -m scripts.demo_data purge --yes` (or `restore` for the full snapshot).
