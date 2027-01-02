"""Job handlers. Each module registers its handler on import."""
from app.jobs.handlers import binder_report, buylist_quotes, mp_reconcile, card_popularity, menu_newest_sets, price_history, stock_value, image_mirror, events_import, scan_cleanup, scryfall_sync, stock_alerts, event_reminders, event_series, nightly_backup, price_check, reengagement, tcgcsv_sync  # noqa: F401
