# E15 Card condition guide — Design

- `app/catalog/conditions.py`: the five codes with Spanish names, default short and long texts, allowed/not-allowed
  lists and the comparison table (one source for the page, tooltips and staff reminders).
- Settings group `conditions`: `condition_<code>_text` (markdown, default from the module), `condition_special_text`;
  photos stored as product photos under `condition/<code>/` with `condition_<code>_photos` (list of ids).
- `GET /public/shop/conditions`: codes, names, texts, photos, and the buylist percentages (never market prices).
- Frontend: `/condiciones` (`ConditionGuide.tsx`) with anchors `#nm … #dmg`; `ConditionBadge` gets a tooltip and link;
  staff `ConditionHint` component reused in scan intake and Compras.
- SEO: nginx SSI head like the other public pages; sitemap entry.
- Drawings: one inline SVG per condition in `components/shop/ConditionArt.tsx` (a card outline with the allowed wear
  drawn in), used until the owner uploads photos.
- Signed / altered: SKU attribute `marks` (`signed`, `altered`; JSON list) set at intake or in Inventario, shown as a
  «Firmada» / «Alterada» chip on tiles and the card page; not a condition.
