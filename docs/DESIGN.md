# Sector Seven design guide

How the store's screens should look and feel. Read this before changing anything
under `frontend/src`, and keep it current when you add a pattern.

Sector Seven (sectorseven.mx) is a TCG and board game store in Mexico. The
physical store has **purple walls, a black ceiling and purple chairs**; the
logo is a violet "S77" with a stencil wordmark, and the mascot is a cyborg red
panda in a black jacket who throws Sector Seven cards. The website should feel
like walking into that room: dark, purple light, a little cyberpunk, and very
easy to shop.

## The vibe in one paragraph

Near-black surfaces lit by violet. The logo purple carries every action. Thin
lines, cut corners and corner crosshairs borrowed from the logo artwork make it
feel like a HUD. Small monospace "kicker" labels (`// elige tu juego`) sit over
pixel-font headings that explode into colour on hover. Cards and product photos
are the brightest thing on the page; the chrome stays out of their way. The
mascot shows up where a person would: welcoming you, cheering a finished order,
consoling an empty search.

The layout is borrowed from El Duende (elduende.com.mx), whose structure the
owner likes: **lead with how players look for things** (by game, then by type),
then what's new, events, and how to visit. The look is ours; the structure is
customer-first.

## Principles

1. **Customer first, effect second.** The page must be scannable without the
   animation. Effects (exploding letters, glow, float) decorate headings and
   empty states, never prices, buttons or product names.
2. **Purple means "do something".** `s7-violet` is the primary button, the
   active filter, the selected day. Cyan and pink are small accents only.
3. **Products are the light source.** Card art and product photos are the
   brightest pixels. Don't put gradients or glow on top of them.
4. **Spanish (Mexico), friendly and short.** "Agregar", "Apartar pedido",
   "Última pieza", "Pregúntanos". Prices as `money()` (es-MX, MXN, no decimals
   when whole), always IVA included.
5. **Never a dead end.** Every empty or error state offers a next step:
   catalog link, WhatsApp, "puede estar en tienda".
6. **Reduced motion is respected.** `ExplodingText` only changes colour and
   `.s7-float` stops when the user prefers reduced motion. Keep it that way for
   anything new.

## Tokens (`frontend/src/index.css`, the single source of truth)

| Token | Value | Use |
|---|---|---|
| `s7-ink` | `#07050d` | Page background (the black ceiling) |
| `s7-night` | `#0e0919` | Inputs, image wells, table headers |
| `s7-panel` | `#160e29` | Cards, panels, sidebars |
| `s7-line` | `#2c1b52` | Borders and dividers |
| `s7-wall` | `#3a1780` | Big purple washes (hero gradients) — the walls |
| `s7-violet` | `#5d00ff` | **The logo purple.** Primary buttons, active state |
| `s7-neon` | `#a27bff` | Hover for primary, secondary links, icons |
| `s7-cyan` | `#22e6ff` | Kicker labels, "inscripciones", WhatsApp |
| `s7-pink` | `#ff2bd6` | Low stock, cart badge, errors that aren't fatal |
| `s7-lime` | `#ceff05` | Lime logo variant. Promotions, "nuevo", event highlights; never a primary button |
| `font-s7-mono` | system mono | Kickers, codes, badges, tiny uppercase labels |

Utilities defined there: `s7-cut` / `s7-cut-sm` (cut corners like the logo),
`s7-backdrop` (grid + violet haze page background), `s7-crosshairs` (the four
logo crosshairs on a box), `s7-glow` (purple halo for the main CTA),
`s7-text-glow`, `.s7-float` (gentle mascot bob).

Explosion palette for `ExplodingText`: `S7_COLORS` in
`components/shop/data.ts` (violet, neon, cyan, pink, lavender, white). Don't
use the rainbow default on Sector Seven screens.

Per-game accents live in `GAME_STYLE` (same file): each game gets a short code
(`RIFT`, `MTG`, `PKMN`…) and an accent colour used for tile glows, badges and
filter chips. Riftbound is the house game and is always first.

## Brand assets (`frontend/public/brand/`)

| File | Use |
|---|---|
| `s77-light.png` | S77 logo with white text — header on dark backgrounds |
| `s77-dark.png` | Same with dark text — light backgrounds, print |
| `wordmark-light.png` / `-dark.png` | "SECTOR SEVEN" stencil wordmark — footer, big panels |
| `s77-mark.png`, `favicon.png` | The purple S77 alone — favicon, avatars |
| `mascot-card.webp` | Panda showing a card — hero, empty cart, no orders |
| `mascot-throw.webp` | Panda throwing cards — Riftbound tile, tournaments, order confirmed |
| `mascot-pack.webp` | Panda tearing open a booster — new arrivals, sealed, pack-opening events |
| `mascot-tableflip.webp` | Panda flipping the table — errors, 404, "no encontramos nada", cancelled |
| `mascot-welcome.webp` | Waving hello — login, welcome after sign-up |
| `mascot-thumbsup.webp` | Thumbs up — something finished: order placed, purchase paid, count closed, import done, "todo entregado" |
| `mascot-tablet.webp` | Checking a tablet — working through lists: counts, imports, empty staff tables |
| `mascot-wink.webp` | Winking with a card — buylist, singles, "¿qué cartas traen hoy?" |

Use `components/Mascot.tsx` (`<Mascot pose="thumbsup" />`, `<MascotEmpty … />`) instead of a bare `<img>`: each pose has its motion (wave, bounce, peek, pop, then a gentle float), and all motion stops under `prefers-reduced-motion`.
| `s77-lime-*.png`, `wordmark-lime-*.png` | Lime variant (`#ceff05`) — promotions, "nuevo", event highlights only |

The originals (4500 px PNGs) are the owner's files; these are cropped and
resized copies. Regenerate rather than hand-edit.

## Building blocks

- **Exploding text** — `components/exploding/` (`ExplodingText`, `defineExplodingText`,
  pixel font in `font.ts`). Used for the hero "SECTOR SEVEN", every section
  heading (`SectionHeading`, trigger `word`) and the staff sidebar logo
  (`StoreLogo`). Pixel font has A–Z, 0–9 and basic punctuation; accents are
  dropped, so write headings without them ("A QUE JUEGAS?").
- **`SectionHeading`** — mono kicker (`// …`) + exploding title + optional
  "Ver todo →" link. Use it for every top-level section of a shop page.
- **`ProductCard`** — one tile for singles and products: image, game badge,
  FOIL badge, name, meta line, price, `StockNote`, "Agregar". Card tiles link
  to the card page through a stretched link.
- **`StockNote`** — "Última pieza" / "Quedan N" in pink, only when ≤ 3.
- **`CategoryIcon`, `CartIcon`** — line icons (`components/shop/icons.tsx`).
  Prefer these over emoji on the shop: emoji render differently per device.
- **`ShopDataProvider` / `useShopData()`** — one `GET /api/v1/shop/home` call
  shared by header, footer and pages (games, categories, new arrivals, events,
  store contact info). Reuse it; don't fetch the same data again.

Patterns that repeat: kicker + title at the top of every page; filter chips
(`bg-s7-violet` when active, game accent as a left border otherwise); panels
`s7-cut bg-s7-panel border border-s7-line`; primary button
`s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink`; secondary button
outlined in `s7-neon` or `s7-cyan`.

## Shop pages

| Route | File | What it is |
|---|---|---|
| `/shop` | `pages/shop/ShopHome.tsx` | Hero (exploding name + mascot) → games (Riftbound big) → by type → new arrivals → tournaments → perks → Visítanos |
| `/shop/catalog?game=&type=&q=&sort=` | `ShopBrowse.tsx` | Filters live in the URL so every link lands pre-filtered; "Cargar más" paging |
| `/shop/card?id=<card id>` | `ShopCard.tsx` | Card art with game-colour halo, market reference per finish, **price per condition** table (NM→DMG × finish) with add buttons, WhatsApp for missing conditions |
| `/shop/cart` | `ShopCheckout.tsx` | Steps (Carrito → Tu cuenta → Recoger), quantity steppers, sticky summary, inline login/register, pickup day chips (next 7 days) and hour |
| `/shop/orders`, `/shop/orders/:id` | `ShopOrders.tsx` | Order list with status badges; confirmation with mascot, status track, pickup day, total to pay at pickup |

The shop wrapper (`ShopLayout`) always applies `dark` + `s7-backdrop`, so shop
pages are dark regardless of the staff theme toggle.

Store contact info (address, hours, WhatsApp, Instagram, Maps) comes from the
`store_*` settings (Configuración → Tienda online · Visítanos). Never hardcode it.

## Staff app

Staff pages predate the brand and use stock Tailwind classes (`indigo-*`,
`gray-*`, `green-50`…). Rather than rewriting each page, `.s7-staff` (on the
staff layout) re-points those palettes in `index.css`:

- `indigo-*`/`violet-*` → the logo purple scale, in both themes;
- in dark mode (now the default) `gray-*` → the shop's purple-blacks, and light
  status tints (`green-50`, `amber-200`, `text-green-700`…) → dark tints with
  neon text.

So: new staff code can keep using ordinary Tailwind classes **or** the `s7-*`
tokens; both land on brand. Always add a `dark:` variant for light surfaces.
The sidebar uses `s7-ink`, `s7-cut-sm` active items and the exploding logo.

## Checking your change

The shop is empty until items are marked for online sale. For screenshots use a
**throwaway copy** of the database with demo stock:

```bash
cd backend
cp data/store.db /tmp/demo.db
TCG_DATABASE_URL=sqlite+aiosqlite:////tmp/demo.db .venv/bin/uvicorn app.main:app --port 8010 &
TCG_DATABASE_URL=sqlite+aiosqlite:////tmp/demo.db .venv/bin/python -m app.cli create-owner --name Demo --email demo@s7.mx --password demo-demo-123
.venv/bin/python -m scripts.seed_shop_demo --api http://localhost:8010 --db /tmp/demo.db --email demo@s7.mx --password demo-demo-123
# then run Vite with /api proxied to :8010 and screenshot desktop (1440) and mobile (390)
```

The seed script refuses to touch `data/store.db`. Check desktop and mobile,
then `npm test`, `npm run build`, and lint the files you touched.

## Reference screenshots

Taken with demo stock (2026-12-29). Update them when a page changes noticeably.

| | |
|---|---|
| ![Home](screens/shop-home.png) | ![Card page](screens/shop-card.png) |
| ![Cart](screens/shop-cart.png) | ![Order confirmed](screens/shop-order.png) |
| ![Staff dashboard](screens/staff-dashboard.png) | ![Card page, mobile](screens/shop-card-mobile.png) |
