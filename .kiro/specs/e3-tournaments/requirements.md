# E3 Tournaments — Requirements

## Introduction

E3 turns the existing tournament page into the store's event system: an event calendar customers can see and sign up from, players linked to customer accounts, entry fees charged through the POS, correct Swiss pairings with standard tiebreakers, optional top cut, a pairings and timer screen for the store TV, prizes paid as store credit, and loyalty points for attending (E2).

Decisions referenced: D4 (points and credit), D7 (accounts) in `../DECISIONS.md`.

## Dependencies

| Needs | From |
|---|---|
| Customers, ledger, attendance points and prize credit APIs | E2 |
| `event` SKU category, POS sales, cents | E1 |
| Public routes, customer login | E0 task 7 |

## Current state (verified 2026-12-12)

- Tables `tournament`, `tournament_player`, `tournament_round` (created by the catch-up migration). 4 tournaments (FNM, a 9-round Riftbound Nexus Night, two tests), 26 players, 16 rounds.
- Players are free-text names with win/loss/draw counters; no link to customers.
- Pairings are a JSON blob per round. Pairing sorts by wins and pairs neighbours: it doesn't avoid rematches, can give the same player several byes, and has no tiebreakers.
- Entry fee is a float on the tournament; nothing is charged or recorded.
- Staff page `Tournaments.tsx` (create, register, start, report, undo, next round, complete).

## Glossary

- **Event:** a scheduled tournament or casual night (we keep the table name `tournament`).
- **Swiss:** everyone plays every round; players are paired with others on the same score.
- **Match points:** 3 for a win, 1 for a draw, 0 for a loss; a bye is a 2–0 win.
- **Tiebreakers:** OMW% (average match-win % of a player's opponents, each floored at 33 %), GW% (player's game-win %), OGW% (opponents' average GW%, floored at 33 %).
- **Top cut:** single-elimination playoff of the top 4 or 8 after Swiss.
- **Check-in:** a registered player confirmed present on the day.

## Requirements

### R1. Event calendar

> **Moved to E9 (2026-12-29):** the calendar, event pages, recurring series and sign-ups for non-tournament events are specified in `../e9-events/`. E3 keeps the tournament play attached to an event. The criteria below remain as the tournament-specific subset.


1. Staff SHALL create events with: name, game, format, kind (`swiss`, `swiss_top_cut`, `single_elimination`, `casual`), start date and time, capacity, entry fee, description, rules notes, and public flag.
2. Staff SHALL create recurring events (e.g. weekly Nexus Night on Fridays at 19:00); THE system SHALL create the instances 8 weeks ahead and keep them updated when the series changes.
3. Public events SHALL appear on a calendar page in the shop (list and month views) with game, time, fee, seats left and a sign-up button.
4. Staff SHALL cancel an event; signed-up customers with an email SHALL be notified.

### R2. Registration and check-in

1. A logged-in customer SHALL sign up for a public event from the calendar until it starts or is full; a waiting list SHALL fill seats freed by cancellations in order.
2. Staff SHALL register players at the counter by customer search (E2) or as a guest with just a name (guests earn no points and can't receive credit).
3. On the day, staff SHALL check players in; only checked-in players are paired.
4. Late registration SHALL be allowed until a configurable round (default: before round 2 starts); a late player enters with 0 points.
5. A player SHALL be able to drop at any time; dropped players are not paired in later rounds but keep their results.

### R3. Entry fees through the POS

1. Each event with a fee SHALL have an entry SKU (category `event`, untracked) created automatically.
2. Staff SHALL charge entries from the event page ("Cobrar inscripciones"), which puts one entry line per unpaid player into the POS cart linked to that player; completing the sale marks those players paid.
3. Staff SHALL be able to waive a fee (free entry prize, staff), recorded with a reason.
4. Voiding or refunding an entry sale SHALL mark the player unpaid.
5. The event page SHALL show paid, unpaid and waived counts and the total collected.

### R4. Swiss pairings

1. Round 1 SHALL be random among checked-in players, with a stored seed so it can be reproduced.
2. Later rounds SHALL pair players with equal match points where possible, pairing down to the next score group when needed, and SHALL never pair two players who already played each other if any valid pairing avoids it.
3. With an odd number of players, the bye SHALL go to the lowest-ranked player who hasn't had a bye; a player SHALL receive at most one bye unless every remaining player has had one.
4. THE suggested number of Swiss rounds SHALL be shown from the player count (standard table: 2 rounds up to 4 players … 6 rounds for 33–64); staff MAY change it.
5. Staff SHALL be able to swap or re-pair a round before any result is entered.

### R5. Results and standings

1. Staff SHALL enter each match as games won by each player and draws (e.g. 2–1, 1–1–1), or a match draw, or a double loss.
2. A result SHALL be editable until the next round is paired; after that, editing requires re-pairing to be undone first.
3. Standings SHALL rank by match points, then OMW%, GW%, OGW%, with the 33 % floors, byes excluded from opponents' percentages, and dropped players still counted as opponents.
4. THE tiebreaker order SHALL be a profile per game (default the one above), so a game whose official rules differ can use its own.
5. THE system SHALL refuse to pair the next round while any match of the current round has no result.

### R6. Top cut and elimination

1. For `swiss_top_cut`, after the Swiss rounds THE system SHALL seed the top 4 or 8 into a single-elimination bracket (1v8, 4v5, 2v7, 3v6) and advance winners until a champion is decided.
2. For `single_elimination`, the bracket is seeded randomly, with byes for the top seeds when the count isn't a power of two.
3. Final standings SHALL order bracket finishers first, then the rest by Swiss standings.

### R7. Store screen

1. THE system SHALL provide a full-screen view for a TV with the current round's pairings (sorted by player name, with table number), a round timer (default 50 minutes, settable per event) and, between rounds, the standings.
2. Players SHALL be able to see their pairing and table on their phone from a public event page (QR on the TV screen), without logging in.

### R8. Prizes

1. Staff SHALL define a prize plan per event: amounts of store credit per final place (e.g. 1st $400, 2nd $250, 3rd–4th $100), and/or product prizes as free text.
2. When the event is completed, THE system SHALL show the payouts for review; on confirmation it SHALL post store credit to each customer's ledger (E2 reason `tournament_prize`) and record product prizes.
3. Guests with credit prizes SHALL be listed for staff to link to a customer (or create one) before payout.
4. A prize plan template MAY use a share of the collected entry fees (e.g. 70 % of fees split 50/30/20).

### R9. Attendance points

1. On completion, every checked-in player linked to a customer who played at least one round SHALL receive the attendance points (E2 R5.6, default 10).
2. Attendance points SHALL be granted once per player per event, even if the event is reopened.

### R10. Player history

1. A customer's profile (staff and "Mi cuenta") SHALL list their events with date, final place, record and prizes.
2. Event results SHALL be exportable as CSV (standings with record and tiebreakers), for reporting to the game's organized play program by hand.

### R11. Old events

1. The 4 existing tournaments are test data; they are deleted at the E1 switch-over (owner decision 2026-12-12). E3 rebuilds the tournament tables empty and migrates nothing.

## Out of scope

Decklist collection, judge calls, official organized-play software integration (Wizards EventLink, Play! Pokémon TOM, Riftbound play network: the CSV export supports manual entry), player self-reporting of results, prize walls, leagues with season points, online events.
