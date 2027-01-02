# E25 Buylist offers that follow the trend — Requirements

Owner (2027-01-02): "Spec buylist offers follow trend, but we wont do it until go live likely". Needs E17 history
(4-week trends exist from ~2027-01-08).

## R1. Adjustment
1. The buylist offer (counter and online, E6/E14) MAY be multiplied by a trend factor from the card's 4-week market
   change: rising fast → lower buy % (the price may drop back), falling fast → lower too (risk), stable → normal.
   Default rule (owner to tune): |chg28| ≤ 15 % → ×1.00; rising 15–50 % → ×0.90; rising > 50 % → ×0.80;
   falling 15–40 % → ×0.90; falling > 40 % → ×0.75.
2. Cards on «Buscamos» are never reduced. Cards with < 4 weeks of history get ×1.00.
3. The counter screen SHALL show why an offer was reduced («bajó 30 % en 4 semanas»); staff can override as today.
4. A setting turns it on/off (`buylist_trend_enabled`, default off) and edits the bands.

## R2. Report
Weekly list: cards we bought whose market then fell (loss risk), to tune the bands.
