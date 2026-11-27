from datetime import datetime, timezone

from shared.clock import FakeClock, in_working_hours, to_pakistan
from shared.config import agency_profile, app_config


def test_fake_clock_jumps_forward():
    clock = FakeClock(datetime(2026, 11, 27, tzinfo=timezone.utc))
    clock.advance(days=14)
    assert clock.now().day == 11


def test_pakistan_time_and_working_hours():
    hours = app_config()["working_hours"]
    friday_11am = datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc)
    assert to_pakistan(friday_11am).hour == 11
    assert in_working_hours(friday_11am, hours)
    assert not in_working_hours(datetime(2026, 11, 28, 6, 0, tzinfo=timezone.utc), hours)
    assert not in_working_hours(datetime(2026, 11, 27, 14, 0, tzinfo=timezone.utc), hours)


def test_hard_cap_matches_the_spec():
    assert app_config()["llm"]["caps_usd"]["total"] <= 3.00
    assert agency_profile()["name"].startswith("Sample")
