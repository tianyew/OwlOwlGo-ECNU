"""MongoDB migrations: unified init/check and explicit, repeatable historical imports."""

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError, field_validator
from pymongo import timeout
from pymongo.errors import PyMongoError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.data_migration import import_learning, verify_learning
from app.db.mongo import mongo_client, transaction
from app.db.repositories.mongo_accounts import user_document
from app.db.schema import check_schema, initialize_schema
from app.db.session import database_engine


class ImportedUser(BaseModel):
    id: UUID = Field(alias="_id")
    username: str = Field(pattern=r"^[a-z0-9_]{3,32}$")
    display_name: str = Field(min_length=1, max_length=40)
    password_hash: str = Field(pattern=r"^scrypt\$16384\$8\$1\$[0-9a-f]{32}\$[0-9a-f]{128}$")
    created_at: datetime
    schema_version: Literal[1]

    @field_validator("created_at")
    @classmethod
    def timezone_required(cls, value):
        if value.tzinfo is None:
            raise ValueError("created_at must include a timezone")
        return value

    @field_validator("display_name")
    @classmethod
    def nonempty_name(cls, value):
        if not value.strip():
            raise ValueError("display_name must not be blank")
        return value


def validated_users(records):
    try:
        return [user_document(ImportedUser.model_validate(user).model_dump(
            mode="json", by_alias=True,
        )) for user in records]
    except (ValidationError, TypeError, KeyError):
        raise ValueError("Invalid source account fields; no records imported") from None


class DryRunRollback(Exception):
    def __init__(self, result):
        self.result = result


def import_users(db, records, *, dry_run=False):
    records = validated_users(records)

    def write(tx):
        added = skipped = 0
        for record in records:
            existing = list(db.users.find({"$or": [
                {"_id": record["_id"]}, {"username": record["username"]},
            ]}, session=tx))
            if existing:
                if len(existing) != 1 or existing[0] != record:
                    raise ValueError("Account ID/username conflict; entire import rolled back")
                skipped += 1
            else:
                db.users.insert_one(record, session=tx)
                added += 1
        if dry_run:
            raise DryRunRollback((added, skipped))
        return added, skipped

    try:
        # Intended for the current small account dataset, not bulk history migration.
        with timeout(30):
            return transaction(db, write)
    except DryRunRollback as exc:
        return exc.result


def import_json(db, path: Path, *, dry_run=False):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != 1 or (
        not isinstance(data.get("users"), list)
    ):
        raise ValueError("Unsupported JSON account format")
    return import_users(db, data["users"], dry_run=dry_run)


def import_postgres(db, engine, *, dry_run=False):
    # One SELECT supplies a consistent source snapshot. Operator stops old writes for cutover.
    with engine.connect() as connection:
        records = list(connection.execute(text(
            "SELECT id::text AS _id, username, display_name, password_hash, created_at, "
            "1 AS schema_version FROM auth_users"
        )).mappings())
    return import_users(db, records, dry_run=dry_run)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Initialize all application collections and ordinary indexes")
    commands.add_parser("check", help="Read-only verification of all application schemas")
    for name in ("import-learning", "verify-learning"):
        learning = commands.add_parser(name, help="Import/verify JSON learning history")
        learning.add_argument("path", type=Path)
        if name == "import-learning":
            learning.add_argument("--dry-run", action="store_true")
    importer = commands.add_parser("import-json", help="Import users; retain UUIDs and hashes")
    importer.add_argument("path", type=Path)
    importer.add_argument("--dry-run", action="store_true")
    postgres = commands.add_parser("import-postgres", help="Read users from DATABASE_URL")
    postgres.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    client = engine = None
    try:
        settings = Settings()
        client = mongo_client(settings)
        db = client[settings.mongodb_database]
        if args.command == "init":
            initialize_schema(db)
            print("MongoDB accounts, learning, content, lessons, companion and RAG schemas ready.")
        elif args.command == "check":
            check_schema(db)
            print("All MongoDB collection schemas verified.")
        elif args.command in {"import-learning", "verify-learning"}:
            check_schema(db)
            report = (import_learning(db, args.path, dry_run=args.dry_run)
                      if args.command == "import-learning" else verify_learning(db, args.path))
            print(json.dumps(report))
        else:
            check_schema(db)
            if args.command == "import-json":
                result = import_json(db, args.path, dry_run=args.dry_run)
            else:
                url = settings.database_url.get_secret_value()
                if not url:
                    raise ValueError("import-postgres requires source DATABASE_URL")
                engine = database_engine(url)
                result = import_postgres(db, engine, dry_run=args.dry_run)
            print(f"{'Dry run' if args.dry_run else 'Import'}: "
                  f"{result[0]} new, {result[1]} unchanged.")
            print("User IDs/hashes preserved; old sessions omitted. Sign in again after cutover.")
    except (PyMongoError, SQLAlchemyError):
        parser.exit(1, "Database operation failed; check connection, replica set and schema.\n")
    except (ValueError, OSError, RuntimeError):
        # Configuration/JSON errors can contain passwords or source account contents.
        parser.exit(1, "Invalid configuration, schema or account data; no import committed.\n")
    finally:
        if engine is not None:
            engine.dispose()
        if client is not None:
            client.close()


if __name__ == "__main__":
    main()
