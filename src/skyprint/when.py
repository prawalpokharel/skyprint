"""Turn what the user typed into a timezone-aware moment."""
from __future__ import annotations

import re
import io
import zipfile
from datetime import datetime, time, timedelta, timezone, tzinfo
from functools import lru_cache
from importlib import resources
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import SkyprintError

DEFAULT_TIME = time(22, 0)

_DATE_FORMATS = [
    "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d",
    "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y",
]
_TIME_FORMATS = ["%H:%M", "%H:%M:%S", "%I:%M %p", "%I %p", "%I:%M%p", "%I%p", "%H.%M"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]

_HINT = (
    'Write it like "2019-06-14 21:30" (year-month-day, then 24-hour time). '
    '"14 June 2019 9:30pm" and "June 14, 2019" also work.'
)


_OFFSET = re.compile(r"^(?:UTC|GMT)?\s*([+-−])\s*(\d{1,2})(?::?(\d{2}))?(?::?(\d{2}))?$", re.I)
# Zone history before this year is less certain, and before it some computers' own
# zone files merge places that kept different time.
RELIABLE_FROM_YEAR = 1970


@lru_cache(maxsize=1)
def _bundled_zones() -> zipfile.ZipFile:
    data = resources.files("skyprint.data").joinpath("tzdata.zip").read_bytes()
    return zipfile.ZipFile(io.BytesIO(data))


def fixed_offset(text: str) -> timezone | None:
    """'+02:00', 'UTC+2', '-0530' or 'UTC' as a fixed offset; None if it is not written that way."""
    text = text.strip()
    if text.upper() in ("UTC", "GMT", "Z"):
        return timezone.utc
    m = _OFFSET.match(text)
    if not m:
        return None
    hours, minutes, seconds = int(m.group(2)), int(m.group(3) or 0), int(m.group(4) or 0)
    if hours > 14 or minutes > 59 or seconds > 59:
        return None
    delta = timedelta(hours=hours, minutes=minutes, seconds=seconds)
    return timezone(-delta if m.group(1) in "-−" else delta)


@lru_cache(maxsize=None)
def get_zone(name: str) -> tzinfo:
    """A time zone by name ("Europe/Oslo") or as a fixed offset ("+02:00").

    Named zones come from the copy of the IANA database bundled with skyprint. It
    includes each place's own history from before 1970, which the copy on many
    computers leaves out, and it means every computer gives the same answer.
    """
    name = name.strip()
    fixed = fixed_offset(name)
    if fixed is not None:
        return fixed
    try:
        with _bundled_zones().open(name) as fh:
            return ZoneInfo.from_file(io.BytesIO(fh.read()), key=name)
    except (KeyError, ValueError, OSError):
        pass
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise SkyprintError(
            f'I don\'t know the timezone "{name}".',
            'Use a name like "Europe/Paris", "America/New_York" or "Asia/Kolkata", '
            'or an offset from UTC like "+02:00" or "-05:30".',
        ) from None


def zone_name(zone: tzinfo) -> str:
    return getattr(zone, "key", None) or "fixed offset"


def _split(text: str) -> tuple[str, str]:
    text = text.strip().replace(",", " ")
    text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text, flags=re.I)
    text = re.sub(r"\s+", " ", text)
    # ISO "2019-06-14T21:30"
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[T ](\d{1,2}[:.]\d{2}(?::\d{2})?)$", text)
    if m:
        return m.group(1), m.group(2)
    m = re.search(r"\s(?:at\s)?(\d{1,2}(?:[:.]\d{2}){0,2}\s?(?:[ap]\.?m\.?)?)$", text, flags=re.I)
    if m and (":" in m.group(1) or "." in m.group(1) or re.search(r"[ap]\.?m", m.group(1), re.I)):
        return text[: m.start()].strip(), m.group(1).strip()
    return text, ""


def parse_when(text: str, tz: tzinfo) -> tuple[datetime, bool]:
    """Return (aware datetime, whether a default time was filled in)."""
    if not text or not text.strip():
        raise SkyprintError("The date is empty.", _HINT)
    if text.strip().lower() in ("now", "tonight"):
        now = datetime.now(tz)
        if text.strip().lower() == "tonight":
            return now.replace(hour=22, minute=0, second=0, microsecond=0), False
        return now.replace(microsecond=0), False

    date_part, time_part = _split(text)
    day = None
    for fmt in _DATE_FORMATS:
        try:
            day = datetime.strptime(date_part, fmt).date()
            break
        except ValueError:
            continue
    if day is None:
        if re.match(r"^\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}$", date_part):
            raise SkyprintError(
                f'"{text}" could be read two ways (day first or month first).', _HINT
            )
        raise SkyprintError(f'I couldn\'t read "{text}" as a date.', _HINT)

    used_default = not time_part
    clock = DEFAULT_TIME
    if time_part:
        cleaned = re.sub(r"\.(?=m|\b)", "", time_part.upper().replace("A.M", "AM").replace("P.M", "PM"))
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        for fmt in _TIME_FORMATS:
            try:
                clock = datetime.strptime(cleaned, fmt).time()
                break
            except ValueError:
                continue
        else:
            raise SkyprintError(f'I couldn\'t read the time "{time_part}".', _HINT)

    return datetime.combine(day, clock, tzinfo=tz), used_default


def format_offset(dt: datetime) -> str:
    """'UTC+02:00', or 'UTC+00:09:21' for the local mean time used before time zones."""
    total = int(dt.utcoffset().total_seconds())
    sign = "-" if total < 0 else "+"
    hours, rest = divmod(abs(total), 3600)
    minutes, seconds = divmod(rest, 60)
    text = f"UTC{sign}{hours:02d}:{minutes:02d}"
    return text + (f":{seconds:02d}" if seconds else "")


def settle_clock_change(dt: datetime, later: bool = False) -> tuple[datetime, str]:
    """Deal with times that fall on a daylight-saving change.

    Returns the moment to use and a note for the user ("" on an ordinary day).
    """
    zone = dt.tzinfo
    first, second = dt.replace(fold=0), dt.replace(fold=1)
    real = first.astimezone(timezone.utc).astimezone(zone)
    if real.replace(tzinfo=None) != first.replace(tzinfo=None):
        return real, (
            f"{format_time(dt)} did not exist on {format_date(dt)} there, because the clocks jumped forward. "
            f"I used {format_time(real)} instead."
        )
    if first.utcoffset() != second.utcoffset():
        chosen = second if later else first
        which = "second" if later else "first"
        other = "Leave out --later for the first." if later else "Add --later for the second."
        return chosen, (
            f"{format_time(dt)} happened twice on {format_date(dt)} there, because the clocks went back. "
            f"I used the {which} one ({format_offset(chosen)}). {other}"
        )
    return dt, ""


def format_date(dt: datetime) -> str:
    return f"{dt.day} {MONTHS[dt.month - 1]} {dt.year}"


def format_time(dt: datetime, twelve_hour: bool = True) -> str:
    if not twelve_hour:
        return f"{dt.hour:02d}:{dt.minute:02d}"
    hour = dt.hour % 12 or 12
    return f"{hour}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"


def to_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc)
