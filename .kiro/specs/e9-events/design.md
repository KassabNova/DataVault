# E9 Eventos — Design

Implements `requirements.md`. Builds on E3's schema: E3's `tournament` becomes the *play* record attached to an E9 `event`. E3 task 2 (schema) and E9 task 1 are done together so the table split happens once.

## Data model

```mermaid
erDiagram
  event_series ||--o{ event : generates
  event ||--o| tournament : "play (E3)"
  event ||--o{ event_signup : has
  event }o--o| event_space : uses
  event }o--o| external_event : "imported from"
  private_event_request }o--o| event : "becomes"
  event_signup }o--o| customer : is
```

**`event`**: `id`, `series_id`, `kind`, `game_id`, `title`, `starts_at`, `ends_at` (UTC; displayed in America/Mexico_City), `visibility` (`public` \| `unlisted` \| `private`), `status` (`scheduled` \| `cancelled` \| `completed`), `capacity`, `entry_fee_cents`, `entry_sku_id`, `space_id`, `cover_url`, `summary`, `description_md`, `prizes_text`, `signup_mode` (`none` \| `list` \| `tournament`), `edited_by_hand` (bool, protects instances from series regeneration), `source` (`local` \| `wizards` \| `pokemon`), `external_id`, `external_locked_fields` (JSON list), `created_by`, timestamps.

**`event_series`** (moves here from E3): `rule` (`weekly` \| `every_n_weeks` \| `monthly_nth_weekday`), `interval`, `weekday`, `nth`, `start_time`, `duration_minutes`, plus the event template fields; `active`, `generate_weeks` (8).

**`event_signup`**: generalises E3's sign-up for non-tournament events: `event_id`, `customer_id` / `guest_name`, `status` (`signed_up` \| `waitlist` \| `cancelled` \| `attended`), timestamps. For `signup_mode = tournament`, E3's `tournament_player` is used instead and the list is derived from it.

**`event_space`**: `id`, `name`, `capacity`, `photo_url`, `description`, `private_bookable`, `active`.

**`external_event`**: raw copy for diffing: `source`, `external_id`, `payload` JSON, `hash`, `first_seen_at`, `last_seen_at`, `gone_at`.

**`private_event_request`**: `customer_id`, contact fields, `date`, `start_time`, `hours`, `people`, `space_id`, `occasion`, `notes`, `status` (`new` \| `proposed` \| `accepted` \| `declined` \| `cancelled`), `staff_reply`, `event_id`.

## Recurrence

A pure function `instances(series, from, to) -> list[datetime]` (unit-tested, DST-safe by computing in the local zone). The daily `event_series_generate` job creates missing instances for the next `generate_weeks`, updates instances where `edited_by_hand` is false, and never touches instances in the past. "Solo este" sets `edited_by_hand`; "este y los siguientes" splits the series at that date.

## Importers

`app/events/sources/` with one adapter per source behind a common interface:

```python
class EventSource(Protocol):
    name: str                      # "wizards" | "pokemon"
    async def fetch(self, store_ref: str, since: date, until: date) -> list[ExternalEvent]: ...
```

`ExternalEvent` = external id, title, starts_at, ends_at?, format, game, fee_text, capacity?, url.

- **Wizards:** GET `https://locator.wizards.com/store/{wizards_store_id}` and parse the server-rendered "Upcoming Events" list (title, date, time, capacity, fee). Event links/ids are taken from the markup when present, else a stable hash of store+title+start. Contract test against `tests/fixtures/wizards/store-13279-2026-12-29.html`. The adapter checks the page structure (store name, "Upcoming Events" heading) and raises `SourceChanged` instead of guessing. The locator's GraphQL backend (`api.tabletop.wizards.com/...`) is a fallback if the page changes.
- **Pokémon:** adapter for the public event locator data, endpoint confirmed at implementation; if none is usable, only the paste-a-URL fallback ships (R6.2), which parses the event page's structured data.

`events_import` job (every 6 hours, one item per source, E0 job runner): fetch → upsert `external_event` by hash → create/update `event` for changed ones → mark `gone_at` and cancel events whose external row disappeared for 2 consecutive runs (avoids cancelling on a transient partial response). Settings: `wizards_org_id`, `pokemon_store_id`, `events_import_enabled`.

Imported fields listed in `external_locked_fields` are read-only in the admin form with a "de Wizards" badge; "desvincular" clears `source`/`external_id`.

## Pages

| Page | Content |
|---|---|
| `/eventos` | Kicker + exploding "CARTELERA"; filters (juego, tipo); list grouped by day with date tiles; month toggle; "Celebra en Sector Seven" section (spaces, includes, request button); iCal subscribe link |
| `/eventos/:id` | Cover, date/time, game, fee, seats, sign-up / waitlist / cancel, description, prizes, `.ics`, share, live pairings link |
| `/cuenta` | "Mis eventos": upcoming sign-ups, private requests and their status |
| `/tienda/eventos` | Week/month calendar (custom grid, no heavy dependency), click to create, drag to move, side panel editor, series dialogs, import status chip per source, private requests inbox |
| Home | "Próximos eventos" with dates replaces the current undated list |

`GET /api/v1/public/events?from=&to=&game=&kind=`, `GET /public/events/{id}`, `GET /eventos.ics`; staff CRUD under `/api/v1/events`, `/event-series`, `/event-spaces`, `/private-event-requests`.

## Testing

| Level | What |
|---|---|
| Unit | Recurrence rules across DST and month ends; series edit "this / following"; import diff (new, changed, removed twice, locked fields) |
| Contract | Wizards and Pokémon adapters against recorded fixtures; shape change raises `SourceChanged` and the job leaves events untouched |
| API | Visibility rules (private and unlisted never in public list), sign-up/waitlist for list events, private request lifecycle with emails (file sender) |
| UI | Calendar create/move/edit; screenshots of `/eventos` desktop and phone |
