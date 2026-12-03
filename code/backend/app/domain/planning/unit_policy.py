"""N08 unit review_status: new plans only include approved catalog units.

Catalog fixture durations stay the source of lesson length. Mongo content_units
stores pending|approved|disabled; missing rows keep the seeded approved default.
The local 700-passage reading bank feeds direction posttests only.
"""

from dataclasses import dataclass, replace

from app.domain.content.catalog import CATALOG, CONTENT_VERSION, TOPIC_IDS

POLICY_VERSION = "whitelist-travel-first-v0"


@dataclass(frozen=True)
class PolicyUnit:
    unit_id: str
    topic_id: str
    title: str
    goal: str
    duration_minutes: int
    prerequisite_ids: tuple[str, ...]
    review_status: str
    content_version: int
    catalog_order: int


def _chain(topic_id: str, durations: tuple[int, ...]) -> list[PolicyUnit]:
    topic = next(item for item in CATALOG["topics"] if item["id"] == topic_id)
    units: list[PolicyUnit] = []
    previous: str | None = None
    for index, (raw, duration) in enumerate(zip(topic["units"], durations, strict=True)):
        unit_id = raw["id"]
        units.append(
            PolicyUnit(
                unit_id=unit_id,
                topic_id=topic_id,
                title=raw["title"],
                goal=raw["goal"],
                duration_minutes=duration,
                prerequisite_ids=(previous,) if previous else (),
                review_status="approved",
                content_version=CONTENT_VERSION,
                catalog_order=index,
            )
        )
        previous = unit_id
    return units


# 20/25 alternating keeps 30-minute and 60-minute packing distinct; 10 minutes is too small.
_DURATIONS = (20, 25, 20, 25, 20)
UNITS: dict[str, PolicyUnit] = {
    unit.unit_id: unit for topic_id in TOPIC_IDS for unit in _chain(topic_id, _DURATIONS)
}


def approved_units(topic_id: str, database=None) -> list[PolicyUnit]:
    stored = {}
    if database is not None:
        stored = {
            item["unit_id"]: item
            for item in database.content_units.find({"topic_id": topic_id})
        }
    units = []
    for unit in UNITS.values():
        if unit.topic_id != topic_id:
            continue
        record = stored.get(unit.unit_id)
        status = record.get("review_status", unit.review_status) if record else unit.review_status
        duration = unit.duration_minutes
        if record and record.get("duration_minutes") is not None:
            duration = record["duration_minutes"]
        if status != "approved":
            continue
        units.append(replace(unit, review_status=status, duration_minutes=int(duration)))
    return sorted(units, key=lambda unit: unit.catalog_order)


def unit_by_id(unit_id: str) -> PolicyUnit | None:
    return UNITS.get(unit_id)
