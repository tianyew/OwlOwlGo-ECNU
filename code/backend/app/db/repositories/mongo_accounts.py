"""MongoDB account adapter; references use existing UUIDs, never ObjectIds."""

from datetime import UTC, datetime, timedelta
from functools import wraps
from math import ceil

from pymongo import timeout
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.db.mongo import transaction
from app.db.repositories.accounts import AccountStorageUnavailable, DuplicateUsername


def storage_operation(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        try:
            # Includes driver transaction retries, not just each individual query.
            with timeout(self.timeout_seconds):
                return method(self, *args, **kwargs)
        except PyMongoError:
            raise AccountStorageUnavailable from None
    return wrapped


def user_document(user: dict) -> dict:
    created = user["created_at"]
    if isinstance(created, str):
        created = datetime.fromisoformat(created)
    if created.tzinfo is None:
        raise ValueError("Account timestamps require a timezone")
    # BSON dates have millisecond precision; normalize before import comparisons.
    created = created.astimezone(UTC)
    created = created.replace(microsecond=(created.microsecond // 1000) * 1000)
    return {**user, "created_at": created}


def account_document(user):
    return {**user, "created_at": user["created_at"].isoformat()} if user else None


def session_document(session):
    return {**session, **{
        key: datetime.fromtimestamp(session[key], UTC) for key in ("created_at", "expires_at")
    }}


class MongoAccountRepository:
    def __init__(self, db, timeout_seconds=5):
        self.db = db
        self.timeout_seconds = timeout_seconds

    def _insert_user(self, user, session=None):
        try:
            self.db.users.insert_one(user_document(user), session=session)
        except DuplicateKeyError as exc:
            if (exc.details or {}).get("keyPattern") == {"username": 1}:
                raise DuplicateUsername from None
            raise

    @storage_operation
    def create_user(self, user: dict) -> None:
        self._insert_user(user)

    @storage_operation
    def create_user_with_session(
        self, user: dict, session: dict, now: int, replace: str | None = None,
    ) -> None:
        def create(tx):
            self._insert_user(user, tx)
            self._save_session(session, replace, tx)
        transaction(self.db, create)

    @storage_operation
    def find_user(self, username: str) -> dict | None:
        return account_document(self.db.users.find_one({"username": username}))

    def _save_session(self, session, replace, tx):
        if self.db.users.find_one({"_id": session["user_id"]}, {"_id": 1}, session=tx) is None:
            raise AccountStorageUnavailable
        if replace:
            self.db.sessions.delete_one({"_id": replace}, session=tx)
        self.db.sessions.insert_one(session_document(session), session=tx)

    @storage_operation
    def save_session(self, session: dict, now: int, replace: str | None = None) -> None:
        transaction(self.db, lambda tx: self._save_session(session, replace, tx))

    @storage_operation
    def session_user(self, token_hash: str, now: int) -> dict | None:
        session = self.db.sessions.find_one({
            "_id": token_hash, "expires_at": {"$gt": datetime.fromtimestamp(now, UTC)},
        })
        if session is None:
            return None
        return account_document(self.db.users.find_one({"_id": session["user_id"]}))

    @storage_operation
    def delete_session(self, token_hash: str) -> None:
        self.db.sessions.delete_one({"_id": token_hash})

    @storage_operation
    def consume_auth_attempt(self, limits: dict[str, int], now: int, window: int) -> int:
        instant = datetime.fromtimestamp(now, UTC)

        def reserve(tx):
            counters = {}
            for key in sorted(limits):
                row = self.db.auth_attempts.find_one({"_id": key}, session=tx)
                counters[key] = row if row and row["expires_at"] > instant else {
                    "_id": key, "count": 0, "expires_at": instant + timedelta(seconds=window),
                }
            retry = max((
                ceil((row["expires_at"] - instant).total_seconds())
                for key, row in counters.items() if row["count"] >= limits[key]
            ), default=0)
            if retry:
                return retry
            for key, row in counters.items():
                self.db.auth_attempts.replace_one(
                    {"_id": key}, {**row, "count": row["count"] + 1}, upsert=True, session=tx,
                )
            return 0

        # First-insert races may raise DuplicateKeyError without a transient label.
        # Retry the entire transaction, never a partial set of counters.
        for attempt in range(8):
            try:
                return transaction(self.db, reserve)
            except DuplicateKeyError:
                if attempt == 7:
                    raise
