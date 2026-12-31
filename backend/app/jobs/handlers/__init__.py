"""Job handlers. Each module registers its handler on import."""
from app.jobs.handlers import binder_report, events_import, scan_cleanup, scryfall_sync, event_reminders, event_series, nightly_backup, price_check, price_sync, reengagement, tcgcsv_sync  # noqa: F401
