"""Timestamps. Every ts is 'YYYY-MM-DDTHH:MM:SS+06:00' (PS §7.2), i.e. already Dhaka wall-clock time."""
import re
from datetime import date, datetime, timedelta, timezone

TS_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})\+06:00$")
DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
DHAKA = timezone(timedelta(hours=6))


def parse_ts(value):
    """Return a timezone-aware datetime (Dhaka), or None if the string is not a valid timestamp."""
    if not isinstance(value, str):
        return None
    m = TS_RE.match(value)
    if not m:
        return None
    try:
        y, mo, d, h, mi, s = (int(x) for x in m.groups())
        return datetime(y, mo, d, h, mi, s, tzinfo=DHAKA)
    except ValueError:
        return None


def parse_date(value):
    if not isinstance(value, str):
        return None
    m = DATE_RE.match(value)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def epoch(dt):
    return int(dt.timestamp())
