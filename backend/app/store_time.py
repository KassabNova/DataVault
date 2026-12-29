"""Store-local days. Timestamps are stored as naive UTC; "today" and a report
day mean the store's calendar day (TCG_STORE_TIMEZONE, Mexico City by default),
so an evening sale at 21:00 is not counted on the next UTC day."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.config import settings


def store_tz() -> ZoneInfo:
    return ZoneInfo(settings.store_timezone)


def today() -> date:
    return datetime.now(store_tz()).date()


def day_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """[start, end) of a store-local day as naive UTC datetimes."""
    tz = store_tz()
    start = datetime.combine(day, time.min, tz).astimezone(timezone.utc).replace(tzinfo=None)
    end = datetime.combine(day + timedelta(days=1), time.min, tz).astimezone(timezone.utc).replace(tzinfo=None)
    return start, end
