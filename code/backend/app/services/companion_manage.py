"""Initialize assistant collections without modifying account or learning data."""

import argparse

from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.db.companion_schema import initialize_schema
from app.db.mongo import mongo_client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init"])
    parser.parse_args()
    settings = Settings()
    try:
        with mongo_client(settings) as client:
            initialize_schema(client[settings.mongodb_database])
    except (ValueError, RuntimeError, PyMongoError):
        parser.exit(1, "助手初始化失败，请检查 MongoDB 副本集、权限和迁移版本。\n")
    print("Assistant schema ready (version 2).")


if __name__ == "__main__":
    main()
