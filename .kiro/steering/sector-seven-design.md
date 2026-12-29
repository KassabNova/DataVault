---
inclusion: fileMatch
fileMatchPattern: "frontend/**"
---

# Sector Seven look and feel

Before changing any screen, read `docs/DESIGN.md`. Short version:

- Dark cyberpunk in the store's colours: black ceiling (`s7-ink`), purple walls
  (`s7-wall`), the logo purple `#5d00ff` (`s7-violet`) for every action. Cyan and
  pink are small accents only.
- Tokens and utilities (`s7-cut`, `s7-backdrop`, `s7-crosshairs`, `s7-glow`) live
  in `frontend/src/index.css`. Don't invent new colours; add tokens there.
- Shop pages: mono kicker (`// …`) + `SectionHeading` with exploding pixel title,
  `ProductCard` tiles, `useShopData()` for shared data, Spanish (MX) copy,
  `money()` for prices (IVA included), never a dead-end empty state.
- Use the brand assets in `frontend/public/brand/` (logo light/dark, wordmark,
  mascots). Mascot appears in hero, empty states and confirmations.
- Staff app is themed through `.s7-staff` palette overrides; keep ordinary
  Tailwind classes with `dark:` variants, or use `s7-*` tokens.
- Respect reduced motion. Screenshot with `scripts.seed_shop_demo` on a
  throwaway DB copy, never on `data/store.db`.
