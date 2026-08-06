"""Booking slot state: title, date, time, duration. This is slot-filling,
not a fixed staircase - the engine always recomputes what's missing from
these four fields rather than tracking a specific "which step" pointer,
so slots can arrive in any order, all at once, or as later corrections.
"""
import datetime as dt
from dataclasses import dataclass, replace

SLOT_NAMES = ("title", "date", "time", "duration")


@dataclass
class BookingSlots:
    title: str | None = None
    date: str | None = None  # YYYY-MM-DD
    time: str | None = None  # HH:MM, 24h
    duration_minutes: int | None = None

    def is_complete(self) -> bool:
        return all([self.title, self.date, self.time, self.duration_minutes])

    def missing(self) -> list[str]:
        result = []
        if not self.title:
            result.append("title")
        if not self.date:
            result.append("date")
        if not self.time:
            result.append("time")
        if not self.duration_minutes:
            result.append("duration")
        return result

    def as_dict(self) -> dict:
        return {
            "title": self.title,
            "date": self.date,
            "time": self.time,
            "duration_minutes": self.duration_minutes,
        }

    def merged_with(self, extraction) -> "BookingSlots":
        """A newly-mentioned value overwrites the old one - this is how
        mid-flow corrections work, with no special-casing needed.
        """
        return replace(
            self,
            title=extraction.title or self.title,
            date=extraction.date or self.date,
            time=extraction.time or self.time,
            duration_minutes=extraction.duration_minutes or self.duration_minutes,
        )

    @classmethod
    def from_row(cls, row: dict) -> "BookingSlots":
        return cls(
            title=row.get("title"),
            date=row.get("date"),
            time=row.get("time"),
            duration_minutes=row.get("duration_minutes"),
        )


def format_slots(slots: BookingSlots) -> str:
    """Human-readable read-back, e.g. 'Standup on Tuesday, August 11 at
    2:00 PM for 30 minutes'. Avoids strftime's %-d / %-I no-leading-zero
    flags since those aren't portable to Windows.
    """
    when = slots.date
    if slots.date:
        try:
            parsed = dt.datetime.strptime(slots.date, "%Y-%m-%d")
            when = f"{parsed.strftime('%A, %B')} {parsed.day}"
        except ValueError:
            when = slots.date

    time_str = slots.time
    if slots.time:
        try:
            parsed = dt.datetime.strptime(slots.time, "%H:%M")
            hour_12 = parsed.hour % 12 or 12
            time_str = f"{hour_12}:{parsed.strftime('%M %p')}"
        except ValueError:
            time_str = slots.time

    return f"{slots.title} on {when} at {time_str} for {slots.duration_minutes} minutes"
