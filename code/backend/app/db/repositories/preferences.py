"""learning_preferences collection. Lookup is by user_id in application code."""

from datetime import UTC, datetime

from pymongo.database import Database

from app.core.errors import ApiError
from app.schemas.preferences import Preferences, PreferencesUpdate

UNSET = Preferences(
    version=0, goal="", self_reported_level="unknown", daily_minutes=None
)


class PreferenceRepository:
    def __init__(self, database: Database):
        self._col = database.learning_preferences

    def get(self, user_id: str) -> Preferences:
        row = self._col.find_one({"user_id": user_id})
        if not row:
            return UNSET
        return Preferences(
            version=row["version"],
            goal=row["goal"],
            self_reported_level=row["self_reported_level"],
            daily_minutes=row["daily_minutes"],
        )

    def save(self, user_id: str, body: PreferencesUpdate) -> Preferences:
        current = self.get(user_id)
        if current.version != body.version:
            raise ApiError(
                409, "设置已被另一页面修改，请重新加载后再保存。", "preferences_conflict"
            )
        saved = {
            "user_id": user_id,
            "version": body.version + 1,
            "goal": body.goal,
            "self_reported_level": body.self_reported_level,
            "daily_minutes": body.daily_minutes,
            "updated_at": datetime.now(UTC),
            "schema_version": 1,
        }
        self._col.replace_one({"user_id": user_id}, saved, upsert=True)
        return Preferences(
            version=saved["version"],
            goal=saved["goal"],
            self_reported_level=saved["self_reported_level"],
            daily_minutes=saved["daily_minutes"],
        )
