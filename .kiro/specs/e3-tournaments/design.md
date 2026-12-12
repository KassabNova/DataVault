# E3 Tournaments — Design

Implements `requirements.md`. Uses E1 (POS, `event` SKUs), E2 (customers, ledger) and E0 (public routes, jobs).

## Data model

```mermaid
erDiagram
  event_series ||--o{ tournament : generates
  tournament ||--o{ tournament_player : has
  tournament ||--o{ tournament_round : has
  tournament_round ||--o{ tournament_match : has
  tournament ||--o{ prize_rule : has
  tournament_player }o--o| customer : is
  tournament_player }o--o| sale_line : "paid by"
  tournament ||--|| sku : "entry SKU"
```

**`event_series`**: `id`, `name`, `game_id`, `format`, `kind`, `weekday` (0–6), `start_time` (local), `duration_minutes`, `capacity`, `entry_fee_cents`, `prize_template` (JSON), `public`, `active`, `generate_weeks` (default 8).

**`tournament`** (changed): adds `series_id`, `kind` (`swiss` \| `swiss_top_cut` \| `single_elimination` \| `casual`), `starts_at` (UTC), `status` (`scheduled` \| `registration` \| `in_progress` \| `top_cut` \| `completed` \| `cancelled`), `entry_fee_cents`, `entry_sku_id`, `swiss_rounds`, `top_cut_size` (0/4/8), `round_minutes` (50), `late_reg_until_round` (2), `tiebreak_profile`, `pairing_seed`, `description`, `rules_notes`, `public`, `public_code` (short code for the player page), `completed_at`, `prizes_paid_at`. `entry_fee` float and `current_round` are replaced (`current_round` derived from rounds).

**`tournament_player`** (changed): adds `customer_id` (nullable = guest), `display_name`, `status` (`signed_up` \| `waitlist` \| `checked_in` \| `dropped` \| `disqualified` \| `cancelled`), `signed_up_at`, `checked_in_at`, `dropped_after_round`, `payment_status` (`unpaid` \| `paid` \| `waived`), `sale_line_id`, `waive_reason`, `had_bye` (derived but cached), `final_place`, `attendance_awarded_at`. Win/loss/draw counters are removed: everything is derived from matches. Unique (`tournament_id`, `customer_id`) when the customer is set.

**`tournament_round`** (changed): `number`, `stage` (`swiss` \| `top8` \| `top4` \| `final` …), `status` (`paired` \| `in_progress` \| `finished`), `started_at`, `timer_ends_at`, `paused_remaining_seconds`. `pairings` JSON is removed.

**`tournament_match`** (new): `id`, `round_id`, `table_number`, `player1_id`, `player2_id` (null = bye), `p1_games`, `p2_games`, `draws`, `result` (`pending` \| `p1` \| `p2` \| `draw` \| `double_loss` \| `bye`), `reported_at`, `reported_by`.

**`prize_rule`**: `tournament_id`, `place_from`, `place_to`, `credit_cents`, `product_text`, `basis` (`fixed` \| `pct_of_fees`), `pct_bp`. Paid prizes: `tournament_prize(tournament_id, player_id, place, credit_cents, product_text, ledger_entry_id, paid_at)`.

## Swiss engine (`app/tournaments/swiss.py`, pure functions)

### Standings

For each player (byes excluded from opponent lists):

- `mp = 3·wins + 1·draws` (bye = win 2–0).
- `mwp = max(mp / (3·rounds_played), 1/3)`; `gwp = max(games_won_points / (3·games_played), 1/3)` where a game win = 3, game draw = 1.
- `omw = mean(mwp of each opponent)`, `ogw = mean(gwp of each opponent)`; no opponents → 0.
- Percentages kept as `Fraction` to avoid float ties; displayed to 2 decimals.
- Profile `mtr` (default for every game): sort by (mp, omw, gwp, ogw) descending, then by player id for a stable order. A second profile `pokemon` (mp, omw with 25 % floor, oomw) is defined for Pokémon so it can be selected per game; per-game defaults are settings.

Matches against dropped players still count; matches in top cut don't affect Swiss standings.

### Pairing a Swiss round

Input: active checked-in players, past opponents, bye history, standings, seed.

1. Round 1: shuffle with `random.Random(seed)`.
2. If odd: the bye candidate is the lowest-ranked player without a previous bye (from the bottom up); remove them.
3. Order the rest by standings. Pair with a depth-first search: take the highest unpaired player, try opponents in standings order (same score first, then down), skipping past opponents; backtrack on dead ends. This yields a pairing with the fewest pair-downs given the order.
4. If no rematch-free pairing exists (very small events late), retry allowing rematches with the fewest repeats.
5. Table numbers follow standings order (top table = 1).

Search size: with ≤ 128 players and rematch-only constraints the DFS finds a solution almost immediately; it's capped at 200k steps, after which step 4 applies. Unit tests include adversarial cases (8 players, 7 rounds).

Suggested rounds: ≤4 → 2, 5–8 → 3, 9–16 → 4, 17–32 → 5, 33–64 → 6, 65–128 → 7, 129–226 → 8.

### Brackets

Top cut of size N seeded by Swiss standings in standard order (1–8, 4–5, 2–7, 3–6 for 8; 1–4, 2–3 for 4). Single elimination: random seed; byes to the top seeds to reach the next power of two. A bracket match can't be a draw; staff record the winner.

Final places: champion 1, finalist 2, semifinal losers 3–4 (ordered by Swiss standing), quarterfinal losers 5–8, then non-cut players by Swiss standing.

## Fees through the POS

- Creating an event with a fee creates an untracked SKU `Inscripción: <event name> <date>` in category `event` (tax category from the category default).
- "Cobrar inscripciones" sends `{lines: [{sku_id, tournament_player_id}]}` to the POS cart; `sale_line` gets `tournament_player_id` (E1 schema addition). On sale completion, the sale service marks those players `paid` and stores `sale_line_id`; void/return of that line sets them back to `unpaid`.
- Points: entries are category `event` (earn rate 0 % by default); attendance points come from R9 instead.

## Prizes

`prize_plan(tournament)` evaluates rules: fixed amounts, or `pct_of_fees` × collected fees (sum of paid entry lines, tax included) split by the rule percentages, rounded with largest remainder so shares sum exactly. Payout preview lists player, place, credit, product. Confirm posts one E2 ledger entry per credit prize in one transaction and sets `prizes_paid_at`; re-running is refused. Guests block confirmation until linked or skipped (prize recorded, not credited).

## Calendar and recurring events

Job `event_series_generate` (daily): for each active series, create missing instances up to `generate_weeks` ahead; update future instances with no registrations when the series changes; never touch past or started events.

Public routes (E0 R4): `GET /api/v1/public/events?from=&to=&game=`, `GET /api/v1/public/events/{public_code}` (pairings, timer, standings), `POST /api/v1/public/events/{id}/signup` and `DELETE …/signup` (customer token). Waiting list promotion happens on cancellation, with an email to the promoted customer.

## Store screen

`/events/{public_code}/screen` (frontend route, staff opens it full screen on the TV):

- Round in progress: pairings alphabetical by player with table and opponent, large countdown from `timer_ends_at` (server time offset corrected on load), QR to the public event page.
- Between rounds: standings with record and OMW%.
- Polls every 5 s; the timer runs locally between polls.

## API (staff)

| Method | Path | Purpose |
|---|---|---|
| GET / POST | `/api/v1/tournaments` | List (filters: status, date, game) / create |
| GET / PATCH / DELETE | `/api/v1/tournaments/{id}` | Detail / edit / cancel |
| GET / POST / PATCH | `/api/v1/event-series` | Recurring events |
| POST | `/api/v1/tournaments/{id}/players` | Register (customer or guest) |
| POST | `/api/v1/tournaments/{id}/players/{pid}/check-in`, `/drop`, `/waive` | Player actions |
| POST | `/api/v1/tournaments/{id}/charge` | Lines for the POS cart |
| POST | `/api/v1/tournaments/{id}/rounds` | Pair next round (Swiss or bracket) |
| POST | `/api/v1/tournaments/{id}/rounds/{n}/swap` | Swap two players before results |
| DELETE | `/api/v1/tournaments/{id}/rounds/{n}` | Undo pairing (no results yet) |
| PUT | `/api/v1/tournaments/{id}/matches/{mid}` | Enter / change result |
| POST | `/api/v1/tournaments/{id}/rounds/{n}/timer` | Start / pause / add time |
| GET | `/api/v1/tournaments/{id}/standings` (+ `.csv`) | Standings |
| POST | `/api/v1/tournaments/{id}/complete` | Finish, places, attendance points |
| GET / PUT | `/api/v1/tournaments/{id}/prizes` | Plan and preview |
| POST | `/api/v1/tournaments/{id}/prizes/pay` | Post credit |

## Migration

For each old round, parse `pairings` JSON into `tournament_match` rows (`p1_wins`, `p2_wins`, `reported`, `p2_id = null` → bye). Players become guests with `status = checked_in` (or `dropped`), `payment_status = unpaid` for fee events. Tournaments get `kind = swiss`, `entry_fee_cents`, `starts_at = created_at`. The in-progress test event stays `in_progress`. A check compares each player's W/L/D from the old counters with the derived record and prints differences (the old bye code incremented wins directly).

## Frontend

| Page | Change |
|---|---|
| Torneos (staff) | Calendar list, create (single or recurring), event detail with tabs: Jugadores (search customer / guest, check-in, paid status, charge, waive, drop), Rondas (pair, swap, results grid with keyboard entry, timer controls), Clasificación, Premios (plan, preview, pay) |
| Store screen | Full-screen pairings / timer / standings |
| Shop → Eventos | Public calendar, event page, sign up / cancel |
| Player page | Public pairings/standings by event code |
| Customer pages (E2) | Event history |

## Testing

| Level | What |
|---|---|
| Unit | Standings and tiebreakers against hand-worked examples (including byes, drops, 33 % floor, draws); pairing never rematches when avoidable (exhaustive check on small cases, random 8–64 player events over 3–7 rounds); bye rules; suggested rounds; bracket seeding and final places; prize split sums exactly |
| Integration | Full event: create → sign-ups with waitlist → check-in → charge through POS → 4 Swiss rounds → top 8 → complete → attendance points and prize credit in the ledger; void entry sale marks unpaid; late registration; drop; result edit locked after next pairing; recurring generation; public routes don't expose customer emails |
| Migration | Old 4 events: match counts, player records |

## Open questions

1. **Tiebreakers per game:** MTR order (match points, OMW%, GW%, OGW%) for every game, with a Pokémon profile available. Do Riftbound or other games you run use a different official order?
2. **Guests:** allow guest players without an account (no points or credit), or require every player to be a customer?
3. **Prizes:** default to store credit for placings, or do you mostly give packs (product prizes recorded as text)?
4. **Recurring events:** which weekly events do you run (game, day, time, fee), so they can be seeded?
