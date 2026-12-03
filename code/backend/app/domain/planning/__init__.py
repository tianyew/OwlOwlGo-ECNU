"""Rule-based study planning; the model may only explain a legal schedule."""

from app.domain.planning.scheduler import ScheduleError, build_schedule
from app.domain.planning.unit_policy import POLICY_VERSION, approved_units, unit_by_id

__all__ = [
    "POLICY_VERSION",
    "ScheduleError",
    "approved_units",
    "build_schedule",
    "unit_by_id",
]
