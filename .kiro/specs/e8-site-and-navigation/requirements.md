# E8 Site and navigation — Requirements

## Introduction

Today the app has three separate entry points that people have to know about: the staff app at `/`, the online shop at `/shop`, and the kiosk at `/kiosk`. E8 makes **one site at the root**. Everybody lands on the Sector Seven home page; the header shows what that visitor may use. A guest sees the shop and the store's pages; a customer also sees their account; staff also see the store's work tools (caja, inventario, pedidos…); the owner also sees settings and staff accounts.

E8 also adds the public pages the competitor (El Duende) uses to explain the store, adapted to Sector Seven: one login page, events, ludoteca, and visit/contact. Events and the ludoteca have their own epics (E9, E10); E8 owns the site shell, the page map, roles in the navigation and the shared login.

Decisions referenced: D7 (accounts and deployment), D8 (one site, role-aware navigation) in `../DECISIONS.md`. Look and feel: `docs/DESIGN.md`.

## Dependencies

| Needs | From |
|---|---|
| Staff and customer accounts, tokens, roles, route classification | E0 tasks 6–7 |
| Shop home, catalog, card page, cart, orders (already built) | shop redesign (eefe9da, a516c0e) |
| Event calendar data | E3, E9 |
| Ludoteca data | E10 |

## Current state (verified 2026-12-29)

- `App.tsx` mounts three trees: staff layout at `/*` (no login, sidebar with every tool), shop at `/shop/*`, kiosk at `/kiosk`, plus `/shop/login` (a stub that links to the cart).
- Customers log in from the cart (`POST /auth/login`, token in `localStorage.customer_token`). Staff have no accounts yet (E0 task 6).
- Every API route is open; E0 task 7 will split public and staff routes.
- Shop pages use Spanish copy but English paths (`/shop/catalog`, `/shop/card`).

## Competitor reference (elduende.com.mx, 2026-12-29)

| Page | What it does | What we take |
|---|---|---|
| `/` | Mega-menu grouped by intent ("Comprar", "Venir a jugar", "Hacer comunidad"), store sections, visit block | Header grouped by intent; home sections already built |
| `/login` | One "Tu cuenta" page: why an account helps (orders, wishlist, card), login, forgot password, keep me signed in, create account | Same page for everyone, staff included |
| `/eventos` | Cartelera plus private-event packages (spaces, capacity, what's included) | E9 |
| `/ludoteca` | In-store library: access fee per person per day, filterable list of games to borrow, house rules | E10 |
| `/taller` | Made-in-store stickers and 3D prints, vote for next game, custom request | Not offered yet (open question) |

## Glossary

- **Visitor roles:** `guest` (not logged in), `customer`, `employee`, `owner` (D7).
- **Site shell:** the header, footer and route table shared by every page.
- **Staff area:** pages only employees and owners can open (POS, inventory, orders, buylist, scanner, intake, tournaments admin, events admin, ludoteca admin, reports). Owner-only: settings, staff users, game support, jobs.

## Requirements

### R1. One site at the root

1. THE site SHALL serve the public home page at `/` for every visitor.
2. Every page SHALL be reachable from the header, the footer or a link on another page; no page SHALL depend on someone knowing its URL.
3. Paths SHALL be Spanish and stable: see the page map in `design.md`.
4. Old paths (`/shop`, `/shop/*`, the staff paths at the root, `/kiosk`) SHALL redirect to their new paths, so bookmarks keep working.
5. THE kiosk SHALL be a mode staff start from the staff menu on the in-store device; it SHALL stay public and need no login once started (D7).

### R2. Role-aware navigation

1. THE header SHALL show the public sections to everyone: Tienda (by game and type), Eventos, Ludoteca, Visítanos, search and cart.
2. WHEN a customer is logged in, THE header SHALL show "Mi cuenta" (orders, store credit and points when E2 lands, event sign-ups).
3. WHEN staff are logged in, THE header SHALL show a "Tienda" work menu with the staff area, and a persistent "Caja" button; the owner SHALL additionally see "Administración".
4. A page SHALL never offer a button its visitor can't use: the staff area pages SHALL redirect a guest to the login page and show a "no tienes acceso" page to a customer or employee who opens an owner page.
5. Hiding a link SHALL NOT be the protection: every staff and owner action SHALL be enforced by the API (E0 R4).

### R3. One login page

1. THE site SHALL have one login page (`/entrar`) for customers and staff, with: email, password, "mantener mi sesión", "¿olvidaste tu contraseña?", and "crear cuenta" for customers.
2. THE page SHALL explain in one or two lines what an account gives a customer (apartados, puntos y crédito, inscripción a eventos).
3. AFTER login, THE site SHALL return the visitor to the page they came from; a staff member with no "from" page SHALL land on the POS.
4. Logging out SHALL clear the token and return to the home page.
5. Staff accounts are created by the owner (E0 R1); the page SHALL NOT offer staff self-registration.

### R4. Public pages

1. THE site SHALL have these public pages in the Sector Seven style: Inicio, Catálogo, Carta, Producto (sealed/board game/accessory detail), Carrito, Pedido, Mi cuenta, Eventos and Evento (E9), Ludoteca (E10), Visítanos, and legal pages (Aviso de privacidad, Términos, Política de apartados).
2. Visítanos SHALL show address, hours, map link, WhatsApp, phone and Instagram from the `store_*` settings, plus how apartados and pickups work.
3. Every public page SHALL work on a phone first (390 px wide) and on the store's kiosk screen.

### R5. Staff area in the same shell

1. Staff pages SHALL use the same header and theme as the public site, with the staff work menu added; the current sidebar SHALL be replaced.
2. THE POS SHALL be one click from anywhere for logged-in staff.
3. Staff SHALL be able to see the public page they're managing (e.g. "ver en la tienda" from a product or event).

### R6. Brand variants

1. THE site SHALL use the purple logo by default and the lime variants (`#ceff05`) as the secondary accent only for promotions, "nuevo" and event highlights, so purple stays the action colour.
2. Mascot poses SHALL be assigned by mood: welcome/hero (card), success (throw), opening product or new arrivals (pack), errors and "no encontramos nada" (table flip).

### R7. Taller (3D-printed inserts and parts)

1. `/taller` SHALL present the store's 3D-printed inserts, organizers and parts: what they are, how ordering works, and a catalog filtered by game (board game or TCG) and type (inserto, organizador, pieza).
2. Taller items SHALL be SKUs in a new category `printed_3d` (tax like accessories), sold in the shop and the POS like any product; made-to-order items SHALL show "sobre pedido" with an estimated lead time instead of stock.
3. A logged-in customer SHALL request a custom piece (game, what they need, photos, notes); staff reply with a price and lead time, and an accepted request becomes an online order.
4. THE header SHALL link to Taller once at least one item or the request form is published.

## Open questions

1. ~~Remote staff access~~ **Resolved 2026-12-29 (D8):** staff and owner pages are reachable from anywhere with a login; access is gated by role, not network. No two-step login and no Cloudflare Access for now; Google sign-in later (E0 task 6c).
2. ~~Same email for staff and customer~~ **Resolved 2026-12-29:** the store gives each employee a staff email (e.g. `nombre@sectorseven.mx`). Employees who also shop use their personal email for a customer account. No "ver como cliente" switch is built.
3. ~~Taller~~ **Resolved 2026-12-29:** yes, Sector Seven sells 3D-printed inserts and parts; R7 is in scope.
4. ~~Domain~~ **Resolved 2026-12-29:** one address for everything (`sectorseven.mx`, staff area at `/tienda`).
