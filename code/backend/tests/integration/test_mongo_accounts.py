"""Real replica set tests: transactions, TTL semantics, identity and concurrency."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import OperationFailure, ServerSelectionTimeoutError

from app.core.security import hash_password, token_digest
from app.db.mongo import check_schema, initialize_schema
from app.db.mongo_manage import import_json
from app.db.repositories.accounts import AccountStorageUnavailable, DuplicateUsername
from app.db.repositories.mongo_accounts import MongoAccountRepository
from app.main import create_app

ACCOUNT = {"username": "Alice_1", "password": "testing-pass-42", "display_name": "安娜"}


def legacy_user(username="legacy"):
    return {
        "_id": str(uuid4()), "username": username, "display_name": "旧账号",
        "password_hash": hash_password("legacy-password"),
        "created_at": datetime.now(UTC).isoformat(), "schema_version": 1,
    }


def session_for(user, key="session", now=None):
    now = now or int(time.time()) + 3600
    return {"_id": token_digest(key), "user_id": user["_id"],
            "created_at": now, "expires_at": now + 60}


def test_registration_login_restart_logout_and_isolation(mongo_database):
    db, settings = mongo_database
    with TestClient(create_app(settings=settings)) as client:
        assert client.get("/api/v1/auth/me").status_code == 401
        registered = client.post("/api/v1/auth/register", json=ACCOUNT)
        assert registered.status_code == 201
        assert set(registered.json()) == {"id", "username", "display_name"}
        assert registered.json()["username"] == "alice_1"
        assert "HttpOnly" in registered.headers["set-cookie"]
        assert "SameSite=strict" in registered.headers["set-cookie"]
        token = client.cookies.get("owl_session")
        user = db.users.find_one()
        session = db.sessions.find_one()
        assert user["_id"] == registered.json()["id"]
        assert user["password_hash"].startswith("scrypt$")
        assert ACCOUNT["password"] not in user["password_hash"]
        assert session["_id"] == token_digest(token)
        assert isinstance(session["expires_at"], datetime)
        assert session["expires_at"].tzinfo == UTC
        assert client.post("/api/v1/auth/register", json=ACCOUNT).status_code == 409
        assert db.users.count_documents({}) == db.sessions.count_documents({}) == 1
        assert client.get("/api/v1/learning/progress").status_code == 200
        assert client.post("/api/v1/auth/login", json={
            "username": "absent", "password": "wrong",
        }).status_code == 401
    with TestClient(create_app(settings=settings)) as restarted:
        restarted.cookies.set("owl_session", token)
        assert restarted.get("/api/v1/auth/me").json()["id"] == user["_id"]
        result = restarted.post("/api/v1/auth/login", json={
            "username": " ALICE_1 ", "password": ACCOUNT["password"],
        })
        assert result.status_code == 200
        assert db.sessions.find_one({"_id": token_digest(token)}) is None
        assert restarted.get("/api/v1/auth/me").headers["Cache-Control"] == "no-store"
        with TestClient(create_app(settings=settings)) as other:
            assert other.post("/api/v1/auth/register", json={
                **ACCOUNT, "username": "other",
            }).status_code == 201
            assert other.get("/api/v1/auth/me").json()["id"] != user["_id"]
            assert restarted.get("/api/v1/auth/me").json()["id"] == user["_id"]
        assert restarted.post("/api/v1/auth/logout").status_code == 204
        assert restarted.get("/api/v1/auth/me").status_code == 401
        assert restarted.get("/api/v1/learning/progress").status_code == 401


def test_concurrent_registration_and_atomic_multikey_throttle(mongo_database):
    db, _ = mongo_database
    user = legacy_user()
    repo = MongoAccountRepository(db)
    now = int(time.time()) + 3600  # Keep documents alive while testing logical expiry.
    a, b = token_digest("a"), token_digest("b")

    def register(_):
        try:
            candidate = {**user, "_id": str(uuid4())}
            repo.create_user_with_session(candidate, session_for(candidate, str(uuid4())), now)
            return True
        except DuplicateUsername:
            return False

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(register, range(12))) == 1
        results = list(pool.map(
            lambda _: repo.consume_auth_attempt({a: 3, b: 5}, now, 60), range(12),
        ))
    assert db.users.count_documents({}) == db.sessions.count_documents({}) == 1
    assert results.count(0) == 3
    assert results.count(60) == 9
    assert {doc["count"] for doc in db.auth_attempts.find()} == {3}
    assert repo.consume_auth_attempt({a: 3, b: 5}, now + 10, 60) == 50
    assert db.auth_attempts.find_one({"_id": b})["count"] == 3
    assert repo.consume_auth_attempt({a: 3, b: 5}, now + 60, 60) == 0
    assert {doc["count"] for doc in db.auth_attempts.find()} == {1}


def test_throttle_survives_restart_and_precedes_password_hash(mongo_database):
    db, settings = mongo_database
    settings.owl_login_account_limit = 2
    body = {"username": "absent", "password": "wrong"}
    with TestClient(create_app(settings=settings)) as first:
        for _ in range(2):
            assert first.post("/api/v1/auth/login", json=body).status_code == 401
    with TestClient(create_app(settings=settings), client=("other-ip", 5000)) as second:
        with patch("app.api.endpoints.auth.verify_password") as verify:
            denied = second.post("/api/v1/auth/login", json=body)
            assert denied.status_code == 429
            assert int(denied.headers["retry-after"]) > 0
            verify.assert_not_called()
    assert db.auth_attempts.find_one({"_id": token_digest("login:ip:other-ip")}) is None


def test_expiry_deleted_user_and_transaction_rollback(mongo_database):
    db, _ = mongo_database
    repo = MongoAccountRepository(db)
    user = legacy_user()
    original = session_for(user)
    now = original["created_at"]
    repo.create_user_with_session(user, original, now)
    assert repo.session_user(original["_id"], now + 59)["_id"] == user["_id"]
    assert repo.session_user(original["_id"], now + 60) is None
    assert db.sessions.find_one({"_id": original["_id"]}) is not None
    # Failure after deleting the old session must restore it.
    with pytest.raises(AccountStorageUnavailable):
        repo.save_session({**original, "_id": "invalid-digest"}, now, original["_id"])
    assert repo.session_user(original["_id"], now) is not None
    # Failure after creating a user must restore the original account/session state.
    second = legacy_user("second")
    with pytest.raises(AccountStorageUnavailable):
        repo.create_user_with_session(second, {**original, "user_id": second["_id"]}, now)
    assert repo.find_user("second") is None
    with pytest.raises(AccountStorageUnavailable):
        repo.save_session({**original, "user_id": str(uuid4())}, now, original["_id"])
    assert repo.session_user(original["_id"], now) is not None
    db.users.delete_one({"_id": user["_id"]})
    assert repo.session_user(original["_id"], now) is None


def test_import_repeatable_preserves_identity_and_rolls_back(mongo_database, tmp_path):
    db, settings = mongo_database
    path = tmp_path / "legacy.json"
    user = legacy_user()
    original = json.dumps({"schema_version": 1, "users": [user], "sessions": [{"_id": "old"}]})
    path.write_text(original)
    assert import_json(db, path, dry_run=True) == (1, 0)
    assert db.users.count_documents({}) == 0
    assert import_json(db, path) == (1, 0)
    assert import_json(db, path) == (0, 1)
    assert path.read_text() == original
    assert db.sessions.count_documents({}) == 0
    initialize_schema(db)
    with TestClient(create_app(settings=settings)) as client:
        result = client.post("/api/v1/auth/login", json={
            "username": "legacy", "password": "legacy-password",
        })
        assert result.status_code == 200
        assert result.json()["id"] == user["_id"]
    path.write_text(json.dumps({"schema_version": 1, "users": [
        legacy_user("newuser"), {**user, "display_name": "conflict"},
    ]}))
    with pytest.raises(ValueError, match="conflict"):
        import_json(db, path)
    assert db.users.find_one({"username": "newuser"}) is None
    assert db.users.find_one({"_id": user["_id"]})["password_hash"] == user["password_hash"]


def test_schema_validators_and_startup_checks(mongo_database):
    db, settings = mongo_database
    with pytest.raises(OperationFailure):
        db.users.insert_one(legacy_user())  # ISO string is not a BSON Date.
    db.sessions.drop_index("session_expiry")
    with pytest.raises(RuntimeError, match="index"):
        with TestClient(create_app(settings=settings)):
            pass
    initialize_schema(db)
    check_schema(db)
    db.schema_migrations.update_one({"_id": "accounts"}, {"$set": {"version": 99}})
    with pytest.raises(RuntimeError, match="schema"):
        initialize_schema(db)


def test_request_privacy_same_origin_and_database_failure(mongo_database):
    db, settings = mongo_database
    settings.owl_secure_cookies = True
    app = create_app(settings=settings)
    with TestClient(app, base_url="https://testserver") as client:
        assert client.post("/api/v1/auth/register", json=ACCOUNT,
                           headers={"Origin": "https://evil.example"}).status_code == 403
        invalid = client.post("/api/v1/auth/register", json={**ACCOUNT, "password": "secret"})
        assert invalid.status_code == 422 and "secret" not in invalid.text
        result = client.post("/api/v1/auth/register", json=ACCOUNT)
        assert result.status_code == 201 and "Secure" in result.headers["set-cookie"]
        with patch.object(app.state.accounts.db.client, "_select_server",
                          side_effect=ServerSelectionTimeoutError("private-db-secret")):
            failure = client.get("/api/v1/auth/me")
        assert failure.status_code == 503
        assert "private-db-secret" not in failure.text
        assert failure.headers["Cache-Control"] == "no-store"
    assert "private-db-secret" not in settings.owl_log_file.read_text()
    assert not settings.owl_learning_file.with_name("accounts.json").exists()
