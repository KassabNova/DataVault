# E25 Buylist offers that follow the trend — Design

- Pure function `trend_factor(chg28, bands)` in `app/buylist/offers.py`, applied after condition/language and before
  rounding; trend read from `hist.trend` (TCGCSV source). Bands stored as JSON setting.
