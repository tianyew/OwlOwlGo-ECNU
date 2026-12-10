"""Assistant state and event history in separate MongoDB collections."""

from pymongo.errors import DuplicateKeyError, PyMongoError

from app.db.companion_schema import check_schema
from app.db.mongo import transaction
from app.services.companion_errors import fail


class MongoUnitOfWork:
    def __init__(self, db, session):
        self.db, self.session = db, session

    def get(self, name, query):
        return self.db[name].find_one(query, session=self.session)

    def find(self, name, query, *, limit=50, oldest=False):
        direction = 1 if oldest else -1
        rows = (
            self.db[name]
            .find(query, session=self.session)
            .sort([("created_at", direction), ("_id", direction)])
            .limit(limit)
        )
        return list(rows)

    def put(self, name, value):
        self.db[name].replace_one({"_id": value["_id"]}, value, upsert=True, session=self.session)

    def remove(self, name, query):
        self.db[name].delete_many(query, session=self.session)


class MongoCompanionRepository:
    def __init__(self, db):
        self.db = db

    def run(self, operation):
        try:
            check_schema(self.db)
            # A concurrent start/upsert may win a unique index. Re-read on one fresh transaction.
            for retry in range(2):
                try:
                    return transaction(self.db, lambda tx: operation(MongoUnitOfWork(self.db, tx)))
                except DuplicateKeyError:
                    if retry:
                        fail(409, "assistant_conflict", "练习记录已更新，请重新读取后重试。")
        except RuntimeError:
            fail(503, "assistant_schema_missing", "助手数据库未初始化，请先执行助手初始化命令。")
        except PyMongoError:
            fail(503, "assistant_storage_unavailable", "助手记录暂时无法保存，请稍后重试。")


class UnavailableCompanionRepository:
    def run(self, operation):
        fail(503, "assistant_storage_unavailable", "助手尚未配置 MongoDB，暂时无法保存练习记录。")
