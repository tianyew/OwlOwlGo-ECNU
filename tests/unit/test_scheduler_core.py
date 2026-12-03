"""Scheduler core logic — complements code/backend/tests/unit/test_scheduler.py."""

import pytest

from app.domain.planning.scheduler import ScheduleError, build_schedule
from app.domain.planning.unit_policy import approved_units


@pytest.mark.unit
def test_budget_too_small_rejected():
    with pytest.raises(ScheduleError) as exc:
        build_schedule(approved_units("travel"), 10)
    assert exc.value.code == "budget_too_small"


@pytest.mark.unit
def test_daily_budget_caps_minutes_per_day():
    packed = build_schedule(approved_units("travel"), 30)
    assert all(day["total_minutes"] <= 30 for day in packed["days"])
    assert packed["units"][0]["unit_id"] == "travel-0"