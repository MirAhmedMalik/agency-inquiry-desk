"""One source of time, so tests can jump forward in seconds.

Times are stored in UTC and shown in Pakistan time.
"""

from datetime import datetime, timedelta, timezone

# Pakistan has no daylight saving, so a fixed offset needs no time zone library.
PKT = timezone(timedelta(hours=5), "PKT")


class Clock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FakeClock(Clock):
    def __init__(self, start: datetime):
        if start.tzinfo is None:
            raise ValueError("start needs a time zone")
        self._now = start.astimezone(timezone.utc)

    def now(self) -> datetime:
        return self._now

    def advance(self, **delta) -> None:
        self._now += timedelta(**delta)


def to_pakistan(moment: datetime) -> datetime:
    return moment.astimezone(PKT)


def in_working_hours(moment: datetime, hours: dict) -> bool:
    local = to_pakistan(moment)
    return local.weekday() in hours["days"] and hours["start_hour"] <= local.hour < hours["end_hour"]
