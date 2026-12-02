"""Pack approved catalog units into daily budgets without inventing lessons."""

from collections import defaultdict, deque

from app.domain.planning.unit_policy import PolicyUnit


class ScheduleError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def build_schedule(
    units: list[PolicyUnit],
    daily_minutes: int,
    completed_ids: set[str] | None = None,
) -> dict:
    if daily_minutes < 10 or daily_minutes > 120:
        raise ScheduleError("invalid_budget", "每天学习时间须为 10 到 120 分钟的整数。")
    completed = set(completed_ids or ())
    eligible = [
        unit
        for unit in units
        if unit.review_status == "approved" and unit.duration_minutes > 0
    ]
    if not eligible:
        raise ScheduleError("no_approved_content", "当前方向没有已审核且可安排的课程。")
    missing_duration = [unit.unit_id for unit in units if unit.duration_minutes <= 0]
    if missing_duration:
        raise ScheduleError("missing_duration", "有课程缺少预计时长，不能编入新安排。")

    remaining = [unit for unit in eligible if unit.unit_id not in completed]
    if not remaining:
        raise ScheduleError("all_completed", "该方向课程均已完成，没有需要新安排的单元。")

    shortest = min(unit.duration_minutes for unit in remaining)
    if shortest > daily_minutes:
        raise ScheduleError(
            "budget_too_small",
            "每天可用时间短于最短单元，暂无合适安排。",
        )

    ordered = _stable_topo(remaining, completed)
    days: list[dict] = []
    current_ids: list[str] = []
    current_minutes = 0
    for unit in ordered:
        if unit.duration_minutes > daily_minutes:
            raise ScheduleError(
                "budget_too_small",
                "每天可用时间短于最短单元，暂无合适安排。",
            )
        if current_ids and current_minutes + unit.duration_minutes > daily_minutes:
            days.append(
                {
                    "day_index": len(days) + 1,
                    "unit_ids": current_ids,
                    "total_minutes": current_minutes,
                }
            )
            current_ids = []
            current_minutes = 0
        current_ids.append(unit.unit_id)
        current_minutes += unit.duration_minutes
    if current_ids:
        days.append(
            {
                "day_index": len(days) + 1,
                "unit_ids": current_ids,
                "total_minutes": current_minutes,
            }
        )

    catalog = {unit.unit_id: unit for unit in eligible}
    scheduled = [
        {
            "unit_id": unit.unit_id,
            "content_version": unit.content_version,
            "title": unit.title,
            "goal": unit.goal,
            "duration_minutes": unit.duration_minutes,
            "prerequisite_ids": list(unit.prerequisite_ids),
            "reason": f"按先修顺序安排：{unit.goal}",
            "completion_rule": "完成本单元正式小测且全部答对。",
            "already_completed": False,
        }
        for unit in ordered
    ]
    kept = [
        {
            "unit_id": unit.unit_id,
            "content_version": unit.content_version,
            "title": unit.title,
            "goal": unit.goal,
            "duration_minutes": unit.duration_minutes,
            "prerequisite_ids": list(unit.prerequisite_ids),
            "reason": "已完成，保留成果，不重复安排为必学。",
            "completion_rule": "已通过正式小测。",
            "already_completed": True,
        }
        for unit in eligible
        if unit.unit_id in completed
    ]
    return {"days": days, "units": kept + scheduled, "catalog": catalog}


def _stable_topo(units: list[PolicyUnit], completed: set[str]) -> list[PolicyUnit]:
    ids = {unit.unit_id for unit in units}
    incoming: dict[str, int] = {unit.unit_id: 0 for unit in units}
    edges: dict[str, list[str]] = defaultdict(list)
    lookup = {unit.unit_id: unit for unit in units}
    for unit in units:
        for prerequisite in unit.prerequisite_ids:
            if prerequisite in completed:
                continue
            if prerequisite not in ids:
                raise ScheduleError(
                    "missing_prerequisite",
                    f"单元 {unit.unit_id} 的先修课程尚未审核，不能编造替代课。",
                )
            incoming[unit.unit_id] += 1
            edges[prerequisite].append(unit.unit_id)

    ready = deque(
        sorted(
            (unit_id for unit_id, count in incoming.items() if count == 0),
            key=lambda unit_id: lookup[unit_id].catalog_order,
        )
    )
    ordered: list[PolicyUnit] = []
    while ready:
        current = ready.popleft()
        ordered.append(lookup[current])
        nxt = []
        for child in edges[current]:
            incoming[child] -= 1
            if incoming[child] == 0:
                nxt.append(child)
        for child in sorted(nxt, key=lambda unit_id: lookup[unit_id].catalog_order):
            ready.append(child)
    if len(ordered) != len(units):
        raise ScheduleError("prerequisite_cycle", "课程先修关系存在循环，无法生成安排。")
    return ordered
