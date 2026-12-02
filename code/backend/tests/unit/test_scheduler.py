from app.domain.planning.scheduler import ScheduleError, build_schedule
from app.domain.planning.unit_policy import PolicyUnit, approved_units


def test_thirty_minutes_packs_one_unit_per_day():
    packed = build_schedule(approved_units("travel"), 30)
    assert [day["total_minutes"] for day in packed["days"]] == [20, 25, 20, 25, 20]
    assert [unit["unit_id"] for unit in packed["units"]] == [
        "travel-0",
        "travel-1",
        "travel-2",
        "travel-3",
        "travel-4",
    ]


def test_sixty_minutes_packs_two_units_when_they_fit():
    packed = build_schedule(approved_units("travel"), 60)
    assert packed["days"][0]["unit_ids"] == ["travel-0", "travel-1"]
    assert packed["days"][0]["total_minutes"] == 45
    assert packed["days"][1]["unit_ids"] == ["travel-2", "travel-3"]
    assert packed["days"][1]["total_minutes"] == 45


def test_ten_minutes_is_too_small():
    try:
        build_schedule(approved_units("travel"), 10)
    except ScheduleError as exc:
        assert exc.code == "budget_too_small"
    else:
        raise AssertionError("expected budget_too_small")


def test_completed_units_are_not_rescheduled():
    packed = build_schedule(approved_units("travel"), 30, {"travel-0"})
    assert packed["units"][0]["already_completed"] is True
    assert packed["days"][0]["unit_ids"] == ["travel-1"]


def test_model_explanation_rejects_unknown_unit_id():
    from app.domain.planning.explanation import parse_model_explanation

    plan = {
        "goal": "学会问路",
        "daily_minutes": 30,
        "units": [{"unit_id": "travel-0", "reason": "x", "already_completed": False}],
        "diff": [],
    }
    try:
        parse_model_explanation(
            '{"summary":"ok","unit_reasons":[{"unit_id":"invented","text":"x","evidence_ids":[]}],"change_reasons":[]}',
            plan,
            None,
        )
    except ValueError:
        return
    raise AssertionError("expected invalid unit_id to fail")


def test_cycle_is_rejected():
    units = [
        PolicyUnit("a", "travel", "A", "a", 20, ("b",), "approved", 1, 0),
        PolicyUnit("b", "travel", "B", "b", 20, ("a",), "approved", 1, 1),
    ]
    try:
        build_schedule(units, 30)
    except ScheduleError as exc:
        assert exc.code == "prerequisite_cycle"
    else:
        raise AssertionError("expected cycle")
