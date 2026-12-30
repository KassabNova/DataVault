# E8 Site and navigation — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Tasks 1–4 can start now; 5–6 need E0 tasks 6–7 (accounts and route protection).

- [x] 1. Brand variants
  - `s7-lime` token, lime logo files and the two new mascots in `public/brand/`; DESIGN.md sections on lime and mascot moods; 404 page with the table-flip mascot.
  - _R6_
  - Done 2026-12-29: `s7-lime` token, lime logo files, mascots and DESIGN.md moods were already in place; added the 404 page (`NotFound`, table-flip mascot) for every unknown path.

- [x] 2. One route table and the shared shell
  - Partly done (2026-12-29): `/` is the public home for everyone (was the staff dashboard, which redirected guests to login); staff dashboard at `/tienda`; `/shop` redirects to `/`. Public Spanish paths done with E8 task 4. Remaining: staff pages under `/tienda/`, shared shell, legacy redirect table.
  - `app/Router.tsx` with the page map (public and customer paths now, staff paths under `/tienda/`), `app/Shell.tsx` from `ShopLayout`, staff pages moved under the shell with a section sub-header; sidebar removed.
  - Legacy redirects for `/shop/*`, the old staff paths and `/kiosk`, with a test over the table.
  - _R1, R5.1, R5.2_

  - Done 2026-12-29: `app/staffPages.tsx` is the staff page map (Spanish paths under `/tienda/`, `old` paths redirect with query and hash); `StaffShell` in `ShopLayout.tsx` uses the shop header (not sticky, no search/cart) plus a section bar (Resumen · Venta · Inventario · Eventos · Administración, pages of the active group underneath); sidebar removed; owner-only pages show `NoAccess`; staff login lands on `/tienda/caja`.
- [x] 3. Session and role-aware header
  - `useSession` (token, role, name; migrates `customer_token`), API client attaches the token, header model per role with the "Caja" button and the "Tienda" menu, guards with `?from=` redirect and a "no tienes acceso" page.
  - Until E0 task 6, staff role comes from a dev-only setting so the menu can be built and tested.
  - _R2_
  - Done 2026-12-29: cookie session (`useSession`), header per role (Caja button and Tienda for staff, Mi cuenta / Mis pedidos for customers), guards with `?from=`; sections as animated folders (`components/shop/FolderNav.tsx`: TCG, Juegos de mesa, Hobby y accesorios, Eventos, Visítanos; phone accordion). Owner pages show an inline "solo el dueño" message rather than a separate page.

- [x] 4. Public pages
  - `/visitanos` (store settings, map link, how apartados work), legal pages with editable text from settings, `/producto/:skuId` for non-card items, Spanish paths for catalog/card/cart.
  - _R4_
  - Done 2026-12-29: `/visitanos`, `/aviso-de-privacidad`, `/terminos`, `/apartados` (setting `pickup_policy_text`), `/producto/:id`, Spanish paths `/catalogo`, `/carta`, `/carrito`, `/mis-pedidos`, `/cuenta` with `/shop/*` redirects; new category `hobby` (Pintura y hobby). Ludoteca page waits for E10.

- [x] 4b. Taller
  - `printed_3d` SKU category, `/taller` page with catalog and filters, "sobre pedido" lead time, custom request form with photos, staff inbox (reply price and lead time → order).
  - _R7_

  - Done 2026-12-29: category `printed_3d` (Taller 3D) with `subtype`, `made_to_order`, `lead_time_days` on the SKU; `/taller` (catalog with game/type filters, "sobre pedido", request form with up to 4 photos shrunk in the browser, Mis solicitudes with accept/decline); staff `/tienda/taller` (quote or reject, emails); accepted quote → confirmed order on a per-request untracked SKU; photos under `data/taller/` (owner customer or staff only), in the nightly backup; nginx allows 26 MB on that one endpoint.
- [x] 5. One login page (needs E0 task 6)
  - `POST /auth/login` for staff and customers with `remember`; `/entrar`, `/recuperar`, `/contrasena/:token` pages; return to `from`; staff land on the POS; logout.
  - Update E0 design to the unified endpoint.
  - _R3_
  - Done 2026-12-29: `/entrar` for staff and customers with remember, reset and sign-up (E0 tasks 6–7); `/contrasena/:token`; return to `from`.

- [x] 6. Enforcement (needs E0 tasks 6b and 7)
  - Guards backed by the API's 401/403; screenshots of the header for each role.
  - _R2.4, R2.5_
  - Done 2026-12-30: role audit (`deploy/role-audit.mjs`, Playwright on a demo copy): 24 staff pages × guest/customer/employee/owner, landing page plus every 401/403 while loading. Found and fixed: Configuración was open to employees while its API (`/admin/settings`, `/admin/games`) refused them → now owner-only; a logged-in customer opening /tienda was sent to the login page → now «No tienes acceso» with a link to Mi cuenta; header said «staff» → «empleado». Final run: guest → login 24/24, customer → no access 24/24, employee → 20 pages with no 401/403 and 4 owner pages blocked, owner 24/24. Header screenshots per role in docs/screens/role-*.png. Not covered: 403s from actions (buttons) after the page loads.

## Order

1 → 2 → 3 → 4 now. 5 after E0 task 6, 6 after E0 task 7. E9 and E10 pages plug into the shell from task 2.
