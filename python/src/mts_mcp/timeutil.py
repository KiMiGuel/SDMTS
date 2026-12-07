"""Parsing for dates/times supplied as free text."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import config


def now() -> datetime:
    return datetime.now(ZoneInfo(config.TIMEZONE))


def parse_when(when: str | None) -> tuple[date, int]:
    """Return (service_date, seconds since midnight).

    Accepts 'now', 'HH:MM', 'tomorrow HH:MM', 'today HH:MM',
    'YYYY-MM-DD', 'YYYY-MM-DD HH:MM', or ISO datetime strings.
    """
    n = now()
    if not when or when.strip().lower() == "now":
        return n.date(), n.hour * 3600 + n.minute * 60

    w = when.strip()
    low = w.lower()
    base: date | None = None
    if low.startswith("tomorrow"):
        base, w = n.date() + timedelta(days=1), w[8:].strip()
    elif low.startswith("today"):
        base, w = n.date(), w[5:].strip()
    elif low.startswith("tonight"):
        base, w = n.date(), w[7:].strip() or "20:00"

    if not w:
        return base or n.date(), 8 * 3600

    try:
        dt = datetime.fromisoformat(w)
    except ValueError:
        pass
    else:
        secs = dt.hour * 3600 + dt.minute * 60 + dt.second
        if dt.hour == 0 and dt.minute == 0 and dt.second == 0 and len(w) <= 10:
            secs = 8 * 3600  # date-only input defaults to 8 AM
        return dt.date(), secs

    if ":" in w:
        h, m = w.split(":")[:2]
        return base or n.date(), int(h) * 3600 + int(m) * 60

    raise ValueError(f"Cannot understand time {when!r}. Use 'now', 'HH:MM', 'tomorrow HH:MM' or an ISO date.")
