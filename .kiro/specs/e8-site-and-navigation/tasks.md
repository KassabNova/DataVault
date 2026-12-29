# E8 Site and navigation — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Tasks 1–4 can start now; 5–6 need E0 tasks 6–7 (accounts and route protection).

- [ ] 1. Brand variants
  - `s7-lime` token, lime logo files and the two new mascots in `public/brand/`; DESIGN.md sections on lime and mascot moods; 404 page with the table-flip mascot.
  - _R6_

- [ ] 2. One route table and the shared shell
  - Partly done (2026-12-29): `/` is the public home for everyone (was the staff dashboard, which redirected guests to login); staff dashboard at `/tienda`; `/shop` redirects to `/`. Remaining: Spanish paths, staff pages under `/tienda/`, shared shell, legacy redirect table.
  - `app/Router.tsx` with the page map (public and customer paths now, staff paths under `/tienda/`), `app/Shell.tsx` from `ShopLayout`, staff pages moved under the shell with a section sub-header; sidebar removed.
  - Legacy redirects for `/shop/*`, the old staff paths and `/kiosk`, with a test over the table.
  - _R1, R5.1, R5.2_

- [ ] 3. Session and role-aware header
  - `useSession` (token, role, name; migrates `customer_token`), API client attaches the token, header model per role with the "Caja" button and the "Tienda" menu, guards with `?from=` redirect and a "no tienes acceso" page.
  - Until E0 task 6, staff role comes from a dev-only setting so the menu can be built and tested.
  - _R2_

- [ ] 4. Public pages
  - `/visitanos` (store settings, map link, how apartados work), legal pages with editable text from settings, `/producto/:skuId` for non-card items, Spanish paths for catalog/card/cart.
  - _R4_

- [ ] 4b. Taller
  - `printed_3d` SKU category, `/taller` page with catalog and filters, "sobre pedido" lead time, custom request form with photos, staff inbox (reply price and lead time → order).
  - _R7_

- [ ] 5. One login page (needs E0 task 6)
  - `POST /auth/login` for staff and customers with `remember`; `/entrar`, `/recuperar`, `/contrasena/:token` pages; return to `from`; staff land on the POS; logout.
  - Update E0 design to the unified endpoint.
  - _R3_

- [ ] 6. Enforcement (needs E0 tasks 6b and 7)
  - Guards backed by the API's 401/403; screenshots of the header for each role.
  - _R2.4, R2.5_

## Order

1 → 2 → 3 → 4 now. 5 after E0 task 6, 6 after E0 task 7. E9 and E10 pages plug into the shell from task 2.
