# E6 Remaining Staff UI and Operations — Tasks

Each task leaves the tests passing and `npm run build` succeeding. Requirement IDs refer to `requirements.md`. Tasks 7–9 only need E0 and can be done early; the rest need E1 and E2.

- [ ] 1. Orders service and API
  - Status enum and transitions, status history, emails, overdue query, pick flags, pickup through the POS.
  - _R1.2, R1.4–R1.6_

- [ ] 2. Orders page
  - Tabs by status, sidebar badge, detail with pick list, "Entregar" opening the POS with the order.
  - _R1.1, R1.3_

- [ ] 3. Buylist offers and trade-in API
  - Offer math with condition and language multipliers, exclusions, credit bonus; draft trade-ins; accept in one transaction (payout + receive into SKUs); flags; trade-in receipt.
  - _R2_

- [ ] 4. Buylist page
  - Search, lines, totals cash vs credit, customer, accept; keyboard flow.
  - _R2.1, R2.4_

- [ ] 5. CSV import
  - Format detection (ManaBox, TCGplayer, Moxfield, Delver Lens, store template), normalization, matching, preview batch, resolve, confirm, skipped-rows CSV; sealed by barcode. Sample files of each format as fixtures.
  - _R3_

- [ ] 6. Stock count
  - Count model, scopes, scan/enter counts, differences net of sales, close with adjustments, continue across reloads and staff.
  - _R4_

- [ ] 7. Nightly backup and restore
  - `nightly_backup` job (database with integrity check and retention, images and archives append-only, optional rclone), `LAST_BACKUP.json`, alerts, same-device warning; `scripts/restore_db.py`; CI restore test; README restore steps.
  - _R5_

- [ ] 8. Auto-start and update scripts
  - `deploy/tcg-store.service`, Cloudflare Tunnel notes, `deploy/update.sh` with health check and rollback; README.
  - _R6_

- [ ] 9. System page and audit log viewer
  - `/health` DB check, system status API and page, audit log API and page.
  - _R7, R8_

## Order

7 → 8 → 9 can run any time after E0. Then 1 → 2 → 3 → 4 → 5 → 6.
