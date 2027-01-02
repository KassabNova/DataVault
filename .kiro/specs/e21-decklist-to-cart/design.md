# E21 Decklist to cart — Design

- `app/catalog/decklist.py`: parser (regex per format, sections), matcher (slug/number index, name index per game,
  split-card and DFC names, basic lands optional), allocator (cheapest in-stock SKUs meeting condition/finish).
- `POST /api/v1/public/decklist/resolve` {text, game, prefs} → lines with matches and SKUs; rate-limited.
- Frontend `/mazo` page; Caja modal reuses the endpoint.
