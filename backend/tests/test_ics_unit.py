"""The hand-written .ics builder (no database)."""

from datetime import UTC, datetime

from app.integrations.calendar.ics import IcsEvent, build_calendar


def test_ics_escapes_folds_and_uses_utc() -> None:
    event = IcsEvent(
        uid="abc@relay.local",
        starts_at=datetime(2027, 1, 4, 10, 0, tzinfo=UTC),
        ends_at=datetime(2027, 1, 4, 11, 0, tzinfo=UTC),
        summary="Site visit; Ahmed, DHA",
        description="Line one\nLine two " + "x" * 120,
        location="DHA Phase 5, Lahore",
        sequence=2,
    )
    text = build_calendar([event])
    assert text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
    assert "DTSTART:20270104T100000Z" in text
    assert "SUMMARY:Site visit\\; Ahmed\\, DHA" in text
    assert "SEQUENCE:2" in text
    assert "Line one\\nLine two" in text
    for line in text.split("\r\n"):
        assert len(line.encode()) <= 75  # long lines are folded
    unfolded = text.replace("\r\n ", "")
    assert "x" * 120 in unfolded
