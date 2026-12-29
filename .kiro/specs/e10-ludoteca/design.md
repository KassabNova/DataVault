# E10 Ludoteca — Design

Implements `requirements.md`.

## Data model

```mermaid
erDiagram
  library_game ||--o{ library_copy : has
  library_game }o--o| sku : "for sale as"
  library_copy ||--o{ library_loan : "lent in"
  library_visit ||--o{ library_loan : has
  library_visit }o--o| sale : "paid by"
  library_visit }o--o| customer : "optional"
```

**`library_game`**: `id`, `title`, `slug`, `cover_url`, `summary`, `description_md`, `players_min`, `players_max`, `players_best` (JSON list), `minutes_min`, `minutes_max`, `age_min`, `complexity` (1.0–5.0), `text_dependence` (`none` \| `some` \| `heavy`), `tags` (JSON), `bgg_id`, `sale_sku_id`, `active`, timestamps.

**`library_copy`**: `id`, `game_id`, `code` (unique, `L001`…), `language`, `edition`, `condition_notes`, `shelf`, `status` (`available` \| `on_loan` \| `missing_pieces` \| `in_repair` \| `retired`), `acquired_at`, `retired_at`.

**`library_visit`**: `id`, `date` (local), `table_label`, `people`, `customer_id`, `sale_id`, `opened_at`, `closed_at`, `notes`.

**`library_loan`**: `id`, `visit_id`, `copy_id`, `out_at`, `back_at`, `returned_complete` (bool), `return_note`, `staff_user_id`. Partial unique index: one open loan per copy (`back_at IS NULL`).

The access fee is a normal `service` SKU (setting `ludoteca_access_sku_id`, $70 MXN). Its included drink: settings `ludoteca_included_drink_sku_id` (Calpis) and `ludoteca_included_drink_choices` (SKU ids). The POS adds the drink as a $0 line (`line_discount` = full price, reason `incluido en ludoteca`) so stock, the ticket and reports all show it. Selling it at the POS with the "Ludoteca" quick button opens a visit (people = quantity) and asks for the table label. No new money tables.

## Services

`app/services/library.py`: `lend(visit, copy, override=False)` (rejects a second open loan in the visit unless override, rejects copies not `available`), `give_back(loan, complete, note)`, `availability(game_ids)` (counts copies by status, cached per request), `stats(days)`.

BoardGameGeek: `app/library/bgg.py` with `search(title)` and `thing(bgg_id)` against the XML API2 with the registered token from settings (`bgg_api_token`), the shared polite HTTP client, and results mapped to `library_game` fields. Without a token, the admin form is manual only.

## API

Public: `GET /api/v1/public/library/games?q=&players=&minutes=&lang=&text=&complexity=&age=` (only games with a lendable copy; availability per game), `GET /public/library/games/{slug}`, `GET /public/library/info` (fee from the SKU, hours, rules text from settings).

Staff: CRUD `/library/games`, `/library/copies`; `/library/visits` (open, close), `/library/loans` (lend by code, return), `/library/stats`; `/library/bgg/search`.

## Pages

| Page | Content |
|---|---|
| `/ludoteca` | Hero ("JUEGA AQUI" exploding, mascot with a box), fee card from the SKU price, includes, rules accordion, filter bar (chips like the catalog), game grid with availability dot |
| `/ludoteca/:slug` | Cover, metadata icons (players, time, age, complexity, text), copies by language, "¿Te gustó? Llévatelo" to the sale SKU |
| `/tienda/ludoteca` | Tabs: En mesa (open loans, time out, return button), Visitas de hoy, Juegos (list + editor with BGG search), Copias (codes, status, labels), Estadísticas |
| POS | "Ludoteca" quick button sells the access SKU and opens the visit dialog |

Copy labels: reuse the label printing planned in E1 task 9 (code + title + barcode).

## Testing

| Level | What |
|---|---|
| Unit | Filters (players range overlap, minutes buckets, text dependence), one-game-at-a-time rule with override, availability counts |
| API | Lend/return lifecycle, missing pieces status, public list hides retired-only games, library copies absent from inventory valuation and shop |
| Contract | BGG adapter against recorded XML |
| UI | Screenshots of `/ludoteca` desktop and phone, staff "En mesa" tab |
