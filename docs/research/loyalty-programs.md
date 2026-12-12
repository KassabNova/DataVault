# Customer Loyalty Program Research — TCG + Board Game Store (Mexico, MXN)

Research date: 2026-12-12. Public web sources only. Every claim carries a source link. Vendor blogs (loyalty-app makers, POS competitors) have a commercial interest; treat their statistics as indicative, not authoritative. This is not legal or tax advice. Items marked **(verify)** should be checked with a Mexican contador or lawyer.

---

## 1. Summary

- TCG-specific POS systems (BinderPOS, CrystalCommerce) are built around **store credit from buylists/trade-ins**, not points. Points programs come from general retail tools (Square Loyalty, Shopify apps such as Smile.io and LoyaltyLion), which support per-visit, per-amount and per-category earning, tiers, and expiry.
- The common benchmark for an effective reward rate is **1–5% of spend**, with 1–3% often called sustainable. Breakage (points never redeemed) is commonly cited at 20–30% in retail.
- Game stores already run three "currencies": trade-in store credit (often a 20–40% bonus over cash), tournament prize credit, and, sometimes, loyalty points. Keeping them on separate ledgers with separate rules is the cleanest approach.
- A Mexican chain competitor (TCG Empire: Guadalajara, CDMX, Puebla) already runs a tiered points program in which both purchases and tournaments earn points, starting at 10 points per MXN 100.
- In Mexico, the LFPC (federal consumer protection law) requires promotions to state their conditions and duration. Raffles (sorteos) and contests need SEGOB permission and a PROFECO notice. Collecting customer data requires a privacy notice under the 2025 LFPDPPP. I found no PROFECO rule that specifically bans expiry of loyalty points. Disclosed expiry appears acceptable **(verify)**.
- **Recommendation:** category-weighted points (5% on high-margin goods, 2% on sealed, 1% on singles, nothing on preorders/gift cards/credit-paid purchases), 1 point = MXN 1, a flat attendance bonus per tournament, a birthday reward, and 12-month rolling expiry. Keep trade-in credit (non-expiring) and tournament prize credit as separate balances.

---

## 2. Findings

### Q1. What TCG/hobby POS systems and loyalty apps offer

| System | Loyalty model | Key mechanics | Cost | Sources |
|---|---|---|---|---|
| **BinderPOS** (TCGplayer) | Store credit, not points | The buylist pays cash or credit, and credit is applied automatically on approval. Store credit is used as a payment method in the POS. A competitor comparison says the credit runs on a discount-code-based system. | Monthly subscription + 2% web sales, 2.5% via marketplace integration (per competitor page) | [TCGplayer: BinderPOS buylist](https://seller.tcgplayer.com/blog/articles/grow-your-inventory-leveraging-the-binderpos-buylist-feature), [TCGplayer help: add credit to a sale](https://help.tcgplayer.com/hc/en-us/articles/23077470430871-How-to-Add-Credit-to-a-Sale), [TCGplayer help: adjust store credit](https://help.tcgplayer.com/hc/en-us/articles/22976989467671-How-to-Adjust-Store-Credit), [Storepass vs BinderPOS (competitor)](https://storepass.co/compare/binderpos) |
| BinderPOS status | — | A competitor reports that new BinderPOS onboarding is paused and that Riftbound is missing from its catalog. That page is a competitor's marketing; verify before relying on it. | — | [Storepass vs BinderPOS](https://storepass.co/compare/binderpos) |
| **CrystalCommerce** | Store credit via buylist | A "store credit multiplier" on the cash buy price sets the credit payout. Credit lands in the customer's account when a buy order is paid. Stores on the platform advertise a 30% credit trade bonus and say credit "never expires". | Not checked | [CC help: buylist settings](https://help.crystalcommerce.com/en/articles/1389623-restock-buylist-settings), [CC help: paid tab](https://help.crystalcommerce.com/en/articles/1383464-restock-paid-tab-explained), [Wizard's Tower (CC store) 30% bonus](https://kanatacg.crystalcommerce.com/faq_and_policies), [The Comic Hunter (CC store)](https://comichunter.crystalcommerce.com/buylist_rules) |
| **TCGplayer (marketplace / Pro)** | Store credit as cashback | Subscribers earn store credit on orders over USD 35. Promotions give 10% credit (12–13% for subscribers), capped at USD 50 per item. TCGplayer funds these promos, not the sellers. | — | [Subscription FAQ](https://help.tcgplayer.com/hc/en-us/articles/360035393833-TCGplayer-Subscription-FAQ), [Promo disclaimer](https://help.tcgplayer.com/hc/en-us/articles/360019079273-Promotional-Store-Credit-Disclaimer), [Per-item cap](https://help.tcgplayer.com/hc/en-us/articles/360037135814-How-do-I-get-Store-Credit-during-a-promotion), [Cyber Weekend 2026](https://seller.tcgplayer.com/cyber-weekend-2026) |
| **Shopify POS** | No native loyalty | Built-in store credit only. Points, tiers and referrals need third-party apps. | — | [Shopify community](https://community.shopify.com/t/does-shopify-have-a-built-in-loyalty-program-feature-or-do-i-need-third-party-apps/422211), [Shopify: POS loyalty](https://www.shopify.com/ph/blog/pos-loyalty-program) |
| **Smile.io** | Points, referrals, VIP tiers | The free plan covers 200 orders/month. Store-credit rewards need the USD 79 Standard plan. VIP tiers and points expiry need the USD 199 Growth plan. In-store loyalty runs only through Shopify POS. | USD 0–999+/mo | [Smile pricing](https://smile.io/pricing), [Froonze breakdown](https://www.froonze.com/blog/smile-io-pricing), [Bubblehouse review](https://www.bubblehouse.com/blog/smile-io-review) |
| **LoyaltyLion** | Points, referrals, tiers | Free up to 400 orders/month. Classic costs USD 199/mo for 500 orders and supports Shopify POS for one location. | USD 199+/mo | [Toki comparison](https://www.buildwithtoki.com/compare/loyaltylion-alternative), [Compass listing](https://compass.reasonableproduct.com/saas/loyaltylion), [MyShopKit review](https://myshopkit.app/reviews/loyaltylion) |
| **Square Loyalty** | Points by visit, amount spent, or item/category | Customers enroll by phone number. Items can be excluded from earning. Up to 15 rewards. Example tiers at 1.5x/2x/3x multipliers. SMS 14 days before points expire. | Bundled in Square Plus, USD 49/location/mo (was a USD 45 add-on) | [Passtastic review](https://passtastic.io/en/blog/square-loyalty-program-review), [Square community: exclusions](https://community.squareup.com/t5/Payments-Troubleshooting/tracking-rewards/m-p/277985), [Square dev docs](https://developer.squareup.com/docs/loyalty/overview) |

**Takeaway:** The TCG systems treat **store credit** as their loyalty currency. Points programs come from generic retail tools, and those charge per order or per location. Because this store runs its own system (customer accounts with passwords), the useful lessons are the *mechanics*: category exclusions, expiry reminders, and caps per item.

### Q2. Program types and fit for small specialty / game stores

| Type | How it works | Fit for a game store | Sources |
|---|---|---|---|
| Points per currency spent | E.g. 1 point per $1, 100 points = $5 | Standard and easy to tune by category | [Kangaroo Rewards](https://loyalty.kangaroorewards.com/how-to-set-point-values-and-earn-rates-without-destroying-your-margins), [Nector](https://www.nector.io/blog/points-based-vs-tiered-loyalty-programs) |
| Visit / punch card | "Buy N, get 1"; the median Passtastic card asks for 8 stamps | Good for café items (drinks, snacks) and recurring events | [Passtastic](https://passtastic.io/en/blog/square-loyalty-program-review) |
| Tiers / VIP | Status levels with multipliers | Works when the next tier feels reachable and the top tier feels rare. Suits frequent, mid-margin retail. | [SupremeTech](https://www.supremetech.vn/tiered-loyalty-program/), [Open Loyalty](https://www.openloyalty.io/insider/best-retail-loyalty-programs) |
| Paid membership | Fee for perks | Legacy Games (US): USD 35/mo, 89/qtr, 299/yr for 2x points, USD 1 off events, a 5% trade-in bonus, and quarterly packs | [Legacy Games membership](https://legacygamestore.com/become-an-lgs-member/) |
| Store credit / cashback | Rewards paid directly as credit | Simple and drives return visits, but it is a liability on the books | [Shopify community](https://community.shopify.com/t/store-credit-as-a-loyalty-strategy/569222), [Smile: store credit liability](https://smile.io/learn/store-credit-liability-breakage-and-expiry) |
| Event-based | Points for participation, wins, sportsmanship; prize walls | WPN recommends participation points and prize walls (e.g. 3 pts = Play Booster, 12 pts = free entry) and lists "loyalty programs" as a Promo Pack use | [WPN: prizing guide](https://wpn.wizards.com/news/how-to-prize-your-magic-events-for-maximum-impact) |
| Birthday | Annual reward | A vendor claims about 30% higher two-year LTV for members enrolled in birthday rewards (vendor data) | [DataCandy](https://datacandy.com/resources/top-loyalty-program-statistics-trends-and-tips-to-think-about-in-2027) |
| Referral | Reward referrer and/or friend | Double-sided rewards are reported to raise participation by 29% (vendor aggregate) | [Shno referral stats](https://www.shno.co/marketing-statistics/incentivized-referral-statistics) |

**Which work best here:** The evidence favors combining spend-based points (with tunable category rates) and **event attendance rewards**, because tournaments are the store's main frequency driver. Real examples: TCG Empire in Mexico gives points for both purchases and tournaments ([TCG Empire](https://www.tcgempire.com.mx/)), and Legacy Games bundles event discounts and trade bonuses into its membership ([Legacy Games](https://legacygamestore.com/become-an-lgs-member/)). Tiers and paid memberships add complexity that pays off mainly for stores with a large regular base.

### Q3. Earn/redeem economics

- **Reward rate** = earn rate × point value. Example: 1 pt/$1 with 100 pts = $5 gives 5% ([Kangaroo](https://loyalty.kangaroorewards.com/how-to-set-point-values-and-earn-rates-without-destroying-your-margins)). Typical range is 1–5% ([Yotpo](https://www.yotpo.com/blog/how-are-loyalty-points-calculated/)), and 1–3% is often called sustainable ([Nector](https://www.nector.io/blog/loyalty-points-program-guide)).
- **Breakage:** 20–30% is the retail figure most often cited, but published ranges run from 5% to 30% ([Rivo benchmarks](https://www.rivo.io/blog/loyalty-program-breakage-redemption-rate)). There is no reliable cross-industry average. Dutch Bros reported that about 16% of 2021 points expired ([Brandmovers](https://blog.brandmovers.com/what-is-point-breakage-and-why-should-you-care)). Antavo data: 26.2% of points unspent, and 11.9% expired in programs that use expiry ([Review42](https://resources.review42.com/customer-loyalty-statistics/)).
- **Customer reaction to expiry:** 41.1% of customers report frustration with expiring points ([Rivo](https://www.rivo.io/blog/points-expiry-impact-statistics)). Dutch Bros drew backlash when it moved to 180-day expiry ([Yahoo](https://www.yahoo.com/lifestyle/articles/why-dutch-bros-rewards-program-183000716.html)). Square texts customers 14 days before their points expire ([Passtastic](https://passtastic.io/en/blog/square-loyalty-program-review)).
- **Excluding low-margin items:** Square allows excluding items from earning ([Square community](https://community.squareup.com/t5/Payments-Troubleshooting/tracking-rewards/m-p/277985)). Bindo's POS shows per-department earn rules ([Bindo KB](https://kb.bindolabs.com/pos-operations/customer-loyalty-program)). TCGplayer caps promo credit at USD 50 per item ([TCGplayer](https://help.tcgplayer.com/hc/en-us/articles/360037135814-How-do-I-get-Store-Credit-during-a-promotion)). One LGS lets players spend prize credit on anything "excluding preorders and tournament entry" ([TappedOut forum](https://tappedout.net/mtg-forum/general/prizes-question/)). CrystalCommerce stores exclude bulk from trade bonuses ([Face to Face Games](https://facetofacegames.crystalcommerce.com/buylist)). I found no public source that gives a standard singles-exclusion policy. Category-weighted rates are the general mechanism available.
- **Margin rule:** One model shows a 5% points program pays off if it drives at least 0.4 extra orders per customer per year at 42% gross margin and 70% redemption ([Hashnode analysis](https://loyaltyprogramms.hashnode.dev/open-source-points-programs-clarity-control-and-better-unit-economics)). For sealed TCG at thin margins, a 5% reward would consume a large share of the margin, which argues for lower rates there.

### Q4. Combining loyalty with trade-in credit and tournament prizes; accounting

**Practice**
- Credit payouts on trade-ins usually beat cash. CrystalCommerce stores advertise a +30% credit bonus ([Wizard's Tower](https://kanatacg.crystalcommerce.com/promotions)). LGS Nexus's demo shows 70% credit vs 50% cash ([LGS Nexus](https://lgsnexus.net/)). Legacy Games gives members an extra 5% ([Legacy](https://legacygamestore.com/become-an-lgs-member/)).
- Tournament prizes are often paid as store credit: e.g. "90% of entries in store credit" or "50% of the prize pool as store credit or equivalent sealed product" in Pokémon events ([Pokémon event 25-04-001765](https://www.pokemon.com/us/play-pokemon/pokemon-events/25-04-001765/), [Pokémon event 25-03-004058](https://www.pokemon.com/us/play-pokemon/pokemon-events/25-03-004058/)). WPN covers store credit/cash as a prize option alongside packs, promos, and entries ([WPN](https://wpn.wizards.com/news/how-to-prize-your-magic-events-for-maximum-impact)).
- Store credit guarantees a return visit, and customers often spend more than their credit ([Shopify community](https://community.shopify.com/t/store-credit-as-a-loyalty-strategy/569222)).

**Accounting (IFRS 15 / ASC 606; Mexico's NIF D-1 is the local equivalent)**
- Points that give a "material right" are a separate performance obligation. Part of the sale is deferred as a liability until redemption or expiry ([Beancount](https://beancount.io/blog/2026/07/19/loyalty-points-liability-not-revenue-asc-606-guide), [LJI](https://lji.io/guides/points-liability-accounting)). Mexico's NIF D-1 (Ingresos por contratos con clientes) has applied since 2018 ([IMCP](https://imcp.org.mx/norma-de-informacion-financiera-d-1-ingresos-por-contratos-con-clientes/)).
- Treatment depends on the type of credit. Cashback earned on a sale is a deferred material right. Refund-as-credit is a full-value liability. Goodwill credit is a price concession ([Smile finance guide](https://smile.io/learn/store-credit-liability-breakage-and-expiry)). By extension, trade-in credit is a purchase of inventory paid with a liability, and tournament prize credit funded from entry fees is a liability against entry revenue **(verify)**.
- **Materiality shortcut:** if points are worth under about 2% of the transaction and fewer than 5% of customers use them, a materiality memo can justify skipping deferral ([Phoenix Strategy Group](https://phoenixstrategy.group/blog/loyalty-program-accounting-best-practices)). For a single small store, the practical step is to keep **ledger balances** (points outstanding × value, credit outstanding) and a monthly rollforward: opening balance + issued − redeemed − expired = closing balance (same source).
- Breakage should be estimated from the store's own redemption cohorts after about 12 months of data, then trued up (same source).
- US escheat rules don't apply in Mexico. A California court held that non-cash-redeemable merchandise credits are outside its unclaimed property law ([Lexology](https://www.lexology.com/library/detail.aspx?g=0126ed35-3445-47c4-8e7e-4cba9020a9e4)). That is context only.

### Q5. Mexico-specific

**Consumer protection (PROFECO / LFPC)**
- LFPC Art. 46 defines promotions to include offering goods or services "con el incentivo de proporcionar adicionalmente otro bien o servicio... gratuita, a precio reducido". A points program fits this definition. Art. 48 requires ads to state **conditions and duration**. If no duration is stated, the promotion is presumed indefinite until publicly revoked. Art. 50 lets a consumer demand fulfillment or the price difference if the store fails to honor a promotion ([LFPC text, ordenjuridico.gob.mx](https://www.ordenjuridico.gob.mx/Documentos/Federal/html/wo12974.html); [official PDF](https://www.diputados.gob.mx/LeyesBiblio/pdf/LFPC.pdf)).
  - Implication: publish written T&Cs (earn rates, exclusions, expiry, right to modify with notice). Without a stated expiry, points are arguably perpetual. Changes should be announced through the same channels (Art. 48 I).
- Art. 47: ordinary promotions need no authorization or notice unless an NOM requires one. PROFECO's guidance (NOM-028-SCFI-2007) requires an **Aviso de Promoción** at least 3 business days ahead for **coleccionable** promotions (collecting series of coupons, stamps, labels…) and for **sorteos/concursos**. Sorteos and concursos also need **SEGOB (Dirección General de Juegos y Sorteos)** authorization ([PROFECO: Aviso de Promoción](https://www.gob.mx/profeco/documentos/aviso-de-promocion)).
  - Implication: avoid raffles tied to purchases. A paper stamp card ("collect 8 stamps") may fall under "coleccionable" **(verify)**. Tracking digital points in the account is safer. Whether paid-entry tournaments with prizes count as "concursos" needs checking **(verify)**.
- I found no specific PROFECO rule on points expiry in public sources. Large Mexican programs operate with expiry, and Colecciona MX markets its gift cards as "Tu tarjeta no vence" ([Colecciona MX](https://colecciona.mx/)). This suggests that **paid-for value (gift cards)** is expected not to expire, while promotional points can expire with disclosure. That reading parallels the US distinction ([Smile guide](https://smile.io/learn/store-credit-liability-breakage-and-expiry)) **(verify)**.

**Data protection**
- The new LFPDPPP took effect on 2025-03-21 and replaced the 2010 law ([Cosío](https://cosio.mx/publicaciones/guia-proteccion-datos-personales-mexico/), [Greenberg Traurig](https://www.gtlaw.com/es/insights/2025/3/nueva-ley-general-proteccion-de-datos)). A privacy notice (aviso de privacidad) is required when collecting personal data. Oversight moved from INAI to the Secretaría Anticorrupción y Buen Gobierno ([Legiscope](https://www.legiscope.com/blog/lfpdppp-mexico-guia-cumplimiento.html), [Legiscope: aviso](https://www.legiscope.com/blog/aviso-privacidad-mexico-lfpdppp.html)). A birthday reward means storing birthdates, and purchase history counts as personal data. Both should be covered in the aviso.

**Tax**
- LIVA Art. 7 covers returns, discounts and bonuses (devoluciones, descuentos y bonificaciones), which reduce the IVA base ([SAT: LIVA](https://www.sat.gob.mx/ordenamiento/37585/ley-del-impuesto-al-valor-agregado)). Redeeming points as a discount at the time of sale most likely reduces the taxable price on the CFDI **(verify)**. Soriana's invoicing guidance notes that points explain discounts but don't replace the CFDI ([sorianafacturacion.com](https://sorianafacturacion.com/recompensas-soriana/)).
- CFDI payment form "05 Monedero electrónico" is meant for **SAT-authorized** e-wallets such as grocery or fuel vouchers ([Clara](https://www.clara.com/es-mx/cfdi/forma-pago-05-monedero-electronico)). A store's own points are not an authorized monedero, so redemption should appear as a discount, not as payment form 05 **(verify)**.
- Issuing stored-value cards outside financial entities can be a "vulnerable activity" under anti-money-laundering law ([PLD Hacienda](https://www.pld.hacienda.gob.mx/work/models/PLD/documentos/actividades/act_tdr.pdf)). Thresholds likely exceed small-store volumes, but this should be checked if gift cards or reloadable credit become large **(verify)**.
- Accounting for deferral under NIF D-1 is a book question. ISR timing may differ **(verify with contador)**.

**Local market**
- The Mexican loyalty market is estimated at USD 1.55B in 2025 (+16.8% YoY). PAYBACK (Soriana), Club Premier and BBVA Points lead, with cashback and personalization as trends ([BusinessWire / ResearchAndMarkets](https://www.businesswire.com/news/home/20250317083326/en/Mexico-Loyalty-Programs-Market-Future-Growth-Dynamics-Databook-2025-Leading-Players-such-as-PAYBACK-Grupo-Soriana-Club-Premier-Aeromexico-and-BBVA-Points-Dominate-the-Space---ResearchAndMarkets.com)). Supermarkets, Oxxo, cinemas and pharmacies all run programs, so customers are familiar with "puntos" and "dinero electrónico" ([El Economista](https://www.eleconomista.com.mx/finanzaspersonales/tarjetas-lealtad-ayuda-bolsillo-utilizas-20250303-748811.html)). Milenio notes that customers increasingly understand they "pay" with their data ([Milenio](https://www.milenio.com/negocios/programas-lealtad-mexico-beneficios-datos-estrategias-3-0)).
- **TCG competitors:** TCG Empire runs 5 tiers (Iniciado 0 → Dominus Imperii 50,000 pts). Entry earns 10 pts per MXN 100, earning rises with rank, and "cada compra y cada torneo te dan puntos" ([TCG Empire](https://www.tcgempire.com.mx/)). Colecciona MX runs "Puntos Colecciona" and sells gift cards with up to 10% bonus value ([Colecciona MX](https://colecciona.mx/)).

---

## 3. Candidate designs

All amounts MXN. "Reward rate" = value returned ÷ eligible spend.

| | **A. Flat cashback to store credit** | **B. Category-weighted points + event rewards** | **C. Tiered status (TCG Empire style) or paid membership (Legacy style)** |
|---|---|---|---|
| Mechanic | 3% of every purchase credited to the account balance | Points at different rates per category; flat points per tournament; birthday bonus; 1 pt = $1 | Points with rising multipliers by annual points, or a monthly fee for 2x points, event discounts and a trade bonus |
| Reward rate | 3% on everything | ~1–5% by category; blended ~2.5–3.5% | 1–5% rising by tier; members 2x |
| Pros | Easiest to explain; reuses the existing credit ledger; matches TCG POS norms | Protects thin margins (sealed, singles); rewards attendance, the store's main frequency driver; aligns with WPN prize-wall practice | Strong engagement for regulars; status is "on brand" for gamers; paid version brings recurring revenue |
| Cons | Erodes margin on sealed/singles; credit mixes with trade-in credit; less "game-like" | More rules to explain and configure; needs category mapping in POS | Most complex; top tiers concentrate cost on heavy singles buyers; a paid tier needs enough regulars; tier downgrade disputes |
| Liability risk | Higher; credit looks like cash | Moderate; points expire | Highest for paid: members paid for value |
| Sources | [Smile](https://smile.io/learn/store-credit-liability-breakage-and-expiry), [CrystalCommerce](https://help.crystalcommerce.com/en/articles/1389623-restock-buylist-settings) | [Square exclusions](https://community.squareup.com/t5/Payments-Troubleshooting/tracking-rewards/m-p/277985), [WPN](https://wpn.wizards.com/news/how-to-prize-your-magic-events-for-maximum-impact) | [TCG Empire](https://www.tcgempire.com.mx/), [Legacy Games](https://legacygamestore.com/become-an-lgs-member/) |

---

## 4. Recommended design: B (category-weighted points + event rewards)

The rates below are starting proposals derived from the 1–5% benchmark ([Yotpo](https://www.yotpo.com/blog/how-are-loyalty-points-calculated/), [Nector](https://www.nector.io/blog/loyalty-points-program-guide)). They are not observed industry standards for TCG stores. Tune them against the store's real margins.

**Point value:** 1 punto = MXN 1 at redemption.

**Earning (on amount paid, after discounts, excluding IVA or including it, applied consistently):**

| Category | Earn | Reward rate | Rationale |
|---|---|---|---|
| Board games, accessories (sleeves, deck boxes, playmats) | 5 pts / $100 | 5% | Higher margin; encourages basket add-ons |
| Drinks, snacks, food | 5 pts / $100 | 5% | High margin; drives in-store time |
| Sealed TCG at or below MSRP | 2 pts / $100 | 2% | Thin margin |
| Singles | 1 pt / $100 | 1% | Variable margin; competes on price |
| Tournament entry | +10 pts flat per event attended (not % based) | — | Rewards frequency; equals ~10% of a $100 entry |
| Preorders/allocated products, gift cards, purchases paid with store credit or points | 0 | 0% | Avoid double rewards and paying out on hot items |

- **Per-transaction cap:** maximum 500 points earned per ticket. This limits exposure on large singles or case purchases.
- **Birthday:** 50 points in the birthday month. Requires a birthdate in the profile and in the aviso de privacidad.
- **Referral (optional):** 50 points each to referrer and new customer after the new customer's first purchase of $300 or more.
- **Event extras (optional, from the prize budget):** +5 pts for a sportsmanship award, in line with WPN practice.

**Redemption**
- Minimum 50 points. Redeem in multiples of 50. Applied as a **discount line** on the ticket/CFDI, not as a payment form **(verify)**.
- Usable on anything, including tournament entries, which have high margin. Not usable on gift cards.
- Maximum 50% of a ticket's total may be paid with points.

**Expiry**
- Points expire **12 months after the customer's last earning or redemption activity** (rolling). Notify by email/app 30 days and 7 days before expiry; Square uses a 14-day reminder ([Passtastic](https://passtastic.io/en/blog/square-loyalty-program-review)). A rolling window reduces the frustration that hard expiry causes ([Rivo](https://www.rivo.io/blog/points-expiry-impact-statistics)).
- Publish T&Cs in store and online: conditions, exclusions, expiry, and the right to modify with 30 days' notice through the same channels (LFPC Art. 48).

**Separate balances (do not merge)**

| Balance | Source | Expiry | Notes |
|---|---|---|---|
| Points | Loyalty earning | 12 months rolling | Promotional; not cash; not transferable |
| Trade-in credit | Buylist | Never | The customer gave goods for it. Pay credit at cash offer × 1.3 (in line with the 30% bonus at CrystalCommerce stores). Earns no points when spent. |
| Prize credit | Tournament prizes | 6 months **(verify)** | Funded from entry fees; spend excludes preorders; earns no points when spent |
| Gift cards | Purchased | Never | Paid-for value |

**Expected cost (illustrative):** For a blended reward rate of about 3% and 20–30% breakage ([Rivo](https://www.rivo.io/blog/loyalty-program-breakage-redemption-rate)), the real cost is about 2.1–2.4% of eligible sales, plus 10 pts per tournament attendee.

**Accounting:** Track outstanding points × MXN 1 as a liability, with a monthly rollforward (issued, redeemed, expired). Re-estimate breakage after 12 months of data ([Phoenix Strategy Group](https://phoenixstrategy.group/blog/loyalty-program-accounting-best-practices)). Ask the contador whether NIF D-1 deferral is material at this scale.

**Phase 2 (after 6–12 months of data):** Consider a light 2-tier status ("Regular": 1.5x points after 12 tournaments or $6,000 spend in a rolling 6 months), only if data shows a solid regular base.

---

## 5. Open questions

1. **Real margins by category.** What are actual gross margins for sealed, singles, board games, accessories and food in this store? The 5/2/1% rates assume sealed and singles are thin.
2. **IVA base.** Should points be earned on prices with or without IVA? How should a points redemption appear on the CFDI (discount line vs. other)? **(contador)**
3. **Mixed IVA rates.** Some food items may carry different IVA rates. A ticket-level points discount must be allocated across lines correctly. **(contador)**
4. **Tournaments as "concursos".** Do paid-entry tournaments with prizes require SEGOB authorization or a PROFECO aviso under NOM-028-SCFI-2007? **(lawyer)**
5. **Stamp cards.** Would a café punch card count as a "promoción coleccionable" that needs an aviso? Prefer digital points to sidestep the question. **(lawyer)**
6. **Expiry of prize credit.** Is a 6-month expiry on tournament prize credit acceptable if disclosed? How should "never expires" trade-in credit be handled for inactive accounts? **(lawyer)**
7. **Program changes.** What notice period protects the store when it changes rates, given LFPC Art. 48/50?
8. **Privacy.** Does the current aviso de privacidad cover birthdate, purchase history and marketing messages under the 2025 LFPDPPP?
9. **Account security.** Points and credit stored in password accounts are fraud targets. Require staff confirmation or PIN for redemption above a threshold?
10. **Competitive response.** TCG Empire's entry rate is 10 pts/MXN 100. Its point value was not visible publicly. Check its redemption table (`/perfil/puntos` requires login) to compare real reward rates.
