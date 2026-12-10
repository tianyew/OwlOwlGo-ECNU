"""TC-001~006: daily_minutes and goal equivalence / boundary (pytest)."""

import pytest
from pydantic import ValidationError

from app.schemas.preferences import PreferencesUpdate

def base_payload(**overrides):
    payload = {
        "version": 0,
        "goal": "学会旅行问路",
        "self_reported_level": "beginner",
        "daily_minutes": 30,
    }
    payload.update(overrides)
    return payload


@pytest.mark.unit
@pytest.mark.parametrize(
    ("minutes", "ok"),
    [
        (10, True),
        (120, True),
        (30, True),
        (9, False),
        (121, False),
    ],
    ids=["min-10", "max-120", "mid-30", "below-9", "above-121"],
)
def test_daily_minutes_boundaries(minutes, ok):
    payload = base_payload(daily_minutes=minutes)
    if ok:
        model = PreferencesUpdate(**payload)
        assert model.daily_minutes == minutes
    else:
        with pytest.raises(ValidationError):
            PreferencesUpdate(**payload)


@pytest.mark.unit
def test_daily_minutes_rejects_float():
    with pytest.raises(ValidationError):
        PreferencesUpdate(**base_payload(daily_minutes=30.5))


@pytest.mark.unit
def test_goal_rejects_blank():
    with pytest.raises(ValidationError):
        PreferencesUpdate(**base_payload(goal="   "))


@pytest.mark.unit
def test_goal_accepts_trimmed_length():
    model = PreferencesUpdate(**base_payload(goal="  ok "))
    assert model.goal == "ok"