# E8 Site and navigation — Design

Implements `requirements.md`. Uses E0 (accounts, tokens, route classification) and the shop pages already built.

## Page map

Public (everyone):

| Path | Page | Today |
|---|---|---|
| `/` | Inicio | `/shop` (ShopHome) |
| `/catalogo?juego=&tipo=&q=&orden=` | Catálogo | `/shop/catalog` |
| `/carta/:cardId` | Carta (price per condition) | `/shop/card?id=` |
| `/producto/:skuId` | Producto (sealed, board game, accessory) | new |
| `/carrito` | Carrito y apartado | `/shop/cart` |
| `/eventos`, `/eventos/:id` | Calendario, evento (E9) | new |
| `/ludoteca`, `/ludoteca/:gameId` | Ludoteca (E10) | new |
| `/visitanos` | Horario, mapa, contacto, cómo apartar | home section only |
| `/entrar`, `/recuperar`, `/contrasena/:token` | Login, reset request, set password | `/shop/login` stub |
| `/aviso-de-privacidad`, `/terminos`, `/apartados` | Legal | new |
| `/taller` | Reserved, not linked (R7) | — |

Customer (logged in):

| Path | Page |
|---|---|
| `/cuenta` | Resumen: próximos eventos, apartados abiertos, crédito y puntos (E2) |
| `/cuenta/pedidos`, `/cuenta/pedidos/:id` | `/shop/orders` today |
| `/cuenta/datos` | Name, email, password, marketing opt-in (E2) |

Staff (employee and owner), under `/tienda/` ("the store's back room"):

| Path | Page | Today |
|---|---|---|
| `/tienda/caja` | POS | `/sales` |
| `/tienda` | Resumen (dashboard) | `/` |
| `/tienda/inventario`, `/tienda/productos`, `/tienda/catalogo` | Stock, products, catalog | `/inventory`, `/products`, `/catalog` |
| `/tienda/pedidos` | Online orders | `/orders` |
| `/tienda/compras` | Buylist / trade-ins | `/buylist` |
| `/tienda/escaner`, `/tienda/intake` | Scanner, intake | `/scanner`, `/scan-intake` |
| `/tienda/eventos`, `/tienda/torneos/:id` | Events admin (E9), running a tournament (E3) | `/tournaments` |
| `/tienda/ludoteca` | Library admin and loans (E10) | new |
| `/tienda/kiosko` | Starts kiosk mode on this device | `/kiosk` |

Owner only, under `/tienda/admin/`: `configuracion`, `usuarios`, `juegos`, `tareas` (jobs), `sistema` (E6).

Redirects: a small table in `src/routes/legacy.ts` maps every old path (including query strings like `?id=` → `/carta/:id`) to the new one with `<Navigate replace>`.

## Frontend structure

```
src/
  app/Router.tsx           one route table (public, customer, staff, owner)
  app/Shell.tsx            header + footer for every page (was ShopLayout)
  app/session.ts           useSession(): { role, name, token, login(), logout() }
  app/guards.tsx           <RequireRole role="customer|staff|owner"> with redirect to /entrar?from=
  pages/public/…           Inicio, Catálogo, Carta, Producto, Carrito, Visítanos, Entrar, legal
  pages/account/…          Cuenta, Pedidos, Datos
  pages/staff/…            current staff pages, moved
```

`useSession` reads one token (`s7_token`) and the role claim from `GET /api/v1/auth/me`; the old `customer_token` is migrated on first load. The API client attaches the token to every request, so staff pages stop needing their own headers.

### Header by role

| Element | guest | customer | employee | owner |
|---|---|---|---|---|
| Logo → `/`, search, cart | ✓ | ✓ | ✓ | ✓ |
| Games and type menu, Eventos, Ludoteca, Visítanos | ✓ | ✓ | ✓ | ✓ |
| "Entrar" | ✓ | | | |
| "Mi cuenta" menu | | ✓ | (as customer, Q2) | |
| "Caja" button | | | ✓ | ✓ |
| "Tienda" menu (staff area) | | | ✓ | ✓ |
| "Administración" group in that menu | | | | ✓ |

The staff menu is a dropdown grouped like the current sidebar: Vender (Caja, Pedidos, Compras), Inventario (Inventario, Productos, Catálogo, Escáner, Intake), Comunidad (Eventos, Ludoteca), Administración. On staff pages the shell also shows a slim sub-header with the current section's tabs, so the work tools keep their density.

The role decides what is shown; the API decides what is allowed (E0 R4). Guards are a convenience, not the security boundary.

## Login

One endpoint for both kinds of account, so the page doesn't ask "who are you?":

`POST /api/v1/auth/login {email, password, remember}` → `{token, role, name, can_switch_to_customer}`

1. Look up `staff_user` by email; if active and the password matches, issue a staff token.
2. Otherwise look up `customer`; issue a customer token.
3. Same response time and message for every failure (E0 R3).

`remember` gives staff a 7-day token instead of 12 hours (customers always get 30 days). Rate limiting and password rules are E0's. When E0 task 6 lands, this replaces the separate customer and staff login endpoints planned there (the E0 design is updated in the same commit as this spec).

## Access from outside the store (resolved, D8)

Gated by user, not by network: the same pages and the same login work in the store and from home. The route table assigns each page a role and the API enforces the same role per endpoint. Owner pages (`/tienda/admin/*`) and owner endpoints (`/api/v1/admin/*`) share a prefix so an edge lock can be added later; none for now. Two-step login is deferred; Google sign-in is E0 task 6c.

## Brand variants

Add `--color-s7-lime: #ceff05` to the theme. Lime is for promotions, "nuevo", event highlights and the "Juego de la casa" tag; never for primary buttons. Files: `s77-lime-light.png`, `wordmark-lime-light.png` (and `-dark`). Mascot moods: `mascot-card` (welcome), `mascot-throw` (success, tournaments), `mascot-pack` (new arrivals, sealed, pack opening events), `mascot-tableflip` (errors, 404, "no encontramos nada", cancelled).

## Testing

| Level | What |
|---|---|
| Unit | Legacy redirect table covers every old route; header model per role |
| Component | Guards redirect guest to `/entrar?from=…`, show 403 page to wrong role |
| API | Unified login: staff email gets staff token, customer email gets customer token, wrong password same response for both; `remember` token lifetime |
| Screenshots | Header for guest, customer, employee, owner on desktop and phone |
