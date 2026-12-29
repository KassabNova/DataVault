# E9 Eventos — Requirements

## Introduction

E9 is the store's **public calendar ("Cartelera") and the staff tool to manage it**. It covers every kind of event, not just tournaments: weekly tournaments, prereleases and launches, casual and league nights, ludoteca nights, learn-to-play sessions, and private events (birthdays, team building) that customers can ask to book.

Tournament play itself (registration rules, Swiss pairings, standings, prizes) stays in E3. E9 owns what people see and how staff schedule: the calendar, event pages, the admin calendar, recurring series (moved here from E3 R1), private-event requests, and **importing the store's official events from Wizards (MTG) and Play! Pokémon** so they don't have to be entered twice.

Decisions referenced: D4, D7, D9 in `../DECISIONS.md`.

## Dependencies

| Needs | From |
|---|---|
| Site shell, `/eventos` paths, roles | E8 |
| Tournament engine, registration, fees through the POS | E3 |
| Customer accounts and emails | E0, E2 |
| Jobs and scheduler (sync job) | E0 (done) |

## Current state (verified 2026-12-29)

- `tournament` table with name, game, format, status, capacity and `entry_fee_cents`; no date, time or description. Staff page `Tournaments.tsx` creates and runs them. The shop home lists open tournaments with no date.
- E3 R1 specifies events with date/time, recurring series and a public calendar; not built.
- **Wizards:** stores schedule events in EventLink; they appear on the public Store & Event Locator. The store page `https://locator.wizards.com/store/<storeId>` is rendered on the server and lists the store's upcoming events (title, date, time, capacity, fee when set) with no login. Wizards publishes no supported export API. **Development store (2026-12-29):** until Sector Seven has its WPN id, use **Deathstar Games, Zapopan (store id 13279)**; a saved copy of its page is `backend/tests/fixtures/wizards/store-13279-2026-12-29.html` (17 events: D&D nights, Commander, Star Trek Standard Showdown, prerelease, store championship). Seed development events from it.
- **Pokémon:** stores schedule sanctioned events in the Play! Pokémon Tournaments tool; they appear on the public event locator at `events.pokemon.com`. There is no documented API; community tools read the locator's data. The endpoint must be confirmed at implementation time.

## Competitor reference

El Duende's `/eventos` is a "Cartelera de eventos" plus a private-events offer: spaces with capacity ("Piso independiente, hasta 80 personas", "Terraza, hasta 24"), what's included (ludoteca access, staff who explain rules, food), bring-your-own-cake fee, and a request flow.

## Glossary

- **Event:** anything on the calendar. A *tournament* is an event with E3 play attached.
- **Series:** a recurring rule that generates events (e.g. Riftbound Nexus Night every Friday 19:00).
- **External event:** an event imported from Wizards or Play! Pokémon, linked by its external id.
- **Private event request:** a customer's request to book a space for a group; staff confirm it into a private event.

## Requirements

### R1. Events of every kind

1. Staff SHALL create events with: title, kind (`tournament`, `prerelease`, `launch`, `league`, `casual`, `learn`, `ludoteca`, `private`, `other`), game (optional), start and end date and time (store time zone, America/Mexico_City), capacity (optional), entry fee (optional, through the POS per E3 R3), cover image, short description, long description, and visibility (`public`, `unlisted`, `private`).
2. An event of kind `tournament` or `prerelease` SHALL be able to have E3 play attached (Swiss, top cut…); other kinds SHALL support a simple sign-up list.
3. Staff SHALL cancel or reschedule an event; signed-up customers with an email SHALL be notified (E0 email).
4. Events SHALL keep their history: completed and cancelled events stay visible to staff and in the customer's history.

### R2. Recurring series

1. Staff SHALL create a series with a weekly (or every-N-weeks, or monthly by "first Friday") rule, start time, duration and the event template.
2. THE system SHALL keep the next 8 weeks of instances generated, and update future instances that haven't been edited by hand when the series changes.
3. Staff SHALL skip or move one instance (e.g. holiday) without breaking the series.

### R3. Public calendar ("Cartelera")

1. `/eventos` SHALL show upcoming public events as a list grouped by day, with a month view toggle and filters by game and kind.
2. Each event card SHALL show date and time, game colour (GAME_STYLE), title, fee or "entrada libre", seats left, and a sign-up button when sign-up is open.
3. `/eventos/:id` SHALL show the full event: description, what to bring, prizes text, format, capacity, sign-up or waiting list, "agregar a mi calendario" (`.ics`), share link, and a link to live pairings when a tournament is running (E3 R7).
4. THE home page and the header SHALL link to the calendar; the home section SHALL show the next 4 public events with dates.
5. THE site SHALL publish a public iCal feed (`/eventos.ics`, filterable by game) so players can subscribe.

### R4. Admin calendar

1. `/tienda/eventos` SHALL show a week and month calendar of all events (public, unlisted, private, imported) with colour by game and an icon by kind.
2. Staff SHALL create an event by clicking a day/time, drag to move it, and open it to edit; editing an instance of a series SHALL ask "solo este" or "este y los siguientes".
3. Staff SHALL see, per event: sign-ups, waiting list, paid status, check-in, and a button to open the tournament runner (E3).
4. Conflicts SHALL be flagged: two events overlapping in the same space, or an event over the store's opening hours.

### R5. Import from Wizards (MTG)

1. THE owner SHALL configure the store's Wizards organization id (from the Store & Event Locator) in settings.
2. A scheduled job SHALL read the store's upcoming events from the public locator data, at most every 6 hours, with the polite client rules used for other sources (User-Agent with contact email, backoff).
3. Each external event SHALL become an event linked by external id: new ones are created, changed ones updated, removed ones marked cancelled (not deleted).
4. Imported events SHALL be read-only for the fields that come from Wizards (title, date, format, fee shown in the locator) and editable for local fields (cover image, description, sign-up, capacity override); a "desvincular" action SHALL make an event fully local.
5. WHEN the source changes shape or fails, THE job SHALL report it on the jobs panel and SHALL NOT change existing events.

### R6. Import from Play! Pokémon

1. Same as R5, for the store's Play! Pokémon events, configured by the store's location id on the Pokémon event locator.
2. IF no machine-readable source is available, THE fallback SHALL be: staff paste the event's locator URL and the system fills what it can, or staff enter it by hand with an "oficial Play! Pokémon" tag and the sanctioned event id.

### R7. Private events

1. `/eventos` SHALL have a "Celebra en Sector Seven" section: the spaces the store offers (name, capacity, photo), what's included, prices or "cotiza", and house rules, all editable by staff.
2. A customer SHALL request a private event with: date, start time, length, number of people, space, occasion, contact, and notes.
3. Staff SHALL accept (creating a `private` event that blocks the space), propose another time, or decline; the customer SHALL be emailed each step.
4. Private events SHALL appear only in the admin calendar and in the requester's account.

### R8. Notifications and reminders

1. Customers signed up for an event SHALL get a reminder email the day before (opt-out per account).
2. Staff SHALL get a daily summary of the day's events and pending private-event requests on the dashboard.

## Open questions

1. ~~Spaces~~ **Resolved 2026-12-29 (D12):** private events are accepted from launch, for the whole store. The play area is split in two bookable parts: one of 8 seats and one of 16 seats (whole play area = 24).
2. ~~Store ids~~ **Resolved 2026-12-29:** Sector Seven's own ids don't exist yet. Development copies Deathstar Games (Wizards store 13279) and **Kids Stop La Perla** for Play! Pokémon (locator `LocationGuid=2bb07894-ed89-2d9b-7824-108aeb86fbd9`, Zapopan, lat 20.6719563, lon -103.416501). The locator page is a JavaScript shell (1 KB of HTML), so the data endpoint it calls must be found in the browser's network tab at task 8.
3. ~~Other games~~ **Resolved 2026-12-29 (D12):** import what can be imported later; until then staff enter them by hand.
4. ~~Which weekly events to seed~~ **Resolved 2026-12-29 (D12):** seed a couple of made-up example series; the owner adds and edits the real ones from the admin calendar.
