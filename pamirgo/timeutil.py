from datetime import datetime, timedelta, timezone

# Таджикистан: UTC+5 круглый год, без перехода на летнее время.
TZ = timezone(timedelta(hours=5))


def local_now() -> datetime:
    """Текущее время Душанбе без tzinfo (так оно хранится в базе)."""
    return datetime.now(TZ).replace(tzinfo=None, microsecond=0)
