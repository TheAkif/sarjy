"""app/booking/slots.py - pure logic, no external deps.

format_slots() in particular has real off-by-one risk (12-hour clock
conversion around midnight/noon) that's easy to get wrong and easy to
verify, so it gets dedicated edge-case coverage rather than trusting the
happy-path cases alone.
"""
from app.booking.extraction import Extraction
from app.booking.slots import BookingSlots, format_slots


def test_is_complete_false_when_any_slot_missing():
    assert BookingSlots(title="Standup").is_complete() is False
    assert BookingSlots(title="Standup", date="2025-01-01", time="09:00", duration_minutes=30).is_complete() is True


def test_missing_returns_only_unfilled_slots_in_order():
    slots = BookingSlots(title="Standup", duration_minutes=30)
    assert slots.missing() == ["date", "time"]


def test_merged_with_overwrites_only_mentioned_fields():
    slots = BookingSlots(title="Standup", date="2025-01-01", time="09:00", duration_minutes=30)
    # A correction message that only mentions a new time - everything else
    # must survive untouched, this is what makes mid-flow corrections work.
    correction = Extraction(intent="booking", time="16:00")
    merged = slots.merged_with(correction)
    assert merged.title == "Standup"
    assert merged.date == "2025-01-01"
    assert merged.time == "16:00"
    assert merged.duration_minutes == 30


def test_merged_with_does_not_mutate_original():
    slots = BookingSlots(title="Standup")
    slots.merged_with(Extraction(intent="booking", title="Something else"))
    assert slots.title == "Standup"


def test_from_row_round_trips():
    row = {"title": "Sync", "date": "2025-02-01", "time": "10:00", "duration_minutes": 45}
    slots = BookingSlots.from_row(row)
    assert slots == BookingSlots(title="Sync", date="2025-02-01", time="10:00", duration_minutes=45)


class TestFormatSlotsTimeEdgeCases:
    def test_midnight_is_12am_not_0am(self):
        text = format_slots(BookingSlots(title="X", date="2025-01-01", time="00:00", duration_minutes=30))
        assert "12:00 AM" in text

    def test_noon_is_12pm_not_0pm(self):
        text = format_slots(BookingSlots(title="X", date="2025-01-01", time="12:00", duration_minutes=30))
        assert "12:00 PM" in text

    def test_afternoon_hour_converts_from_24h(self):
        text = format_slots(BookingSlots(title="X", date="2025-01-01", time="15:30", duration_minutes=30))
        assert "3:30 PM" in text

    def test_single_digit_morning_hour(self):
        text = format_slots(BookingSlots(title="X", date="2025-01-01", time="09:05", duration_minutes=30))
        assert "9:05 AM" in text

    def test_invalid_time_falls_back_to_raw_string_instead_of_crashing(self):
        text = format_slots(BookingSlots(title="X", date="2025-01-01", time="not-a-time", duration_minutes=30))
        assert "not-a-time" in text

    def test_invalid_date_falls_back_to_raw_string_instead_of_crashing(self):
        text = format_slots(BookingSlots(title="X", date="not-a-date", time="09:00", duration_minutes=30))
        assert "not-a-date" in text
