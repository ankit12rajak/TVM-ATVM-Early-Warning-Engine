from functools import lru_cache

from pymongo import ASCENDING, DESCENDING, GEOSPHERE, MongoClient
from pymongo.database import Database

from .config import MONGO_DB, MONGO_URI


@lru_cache
def client() -> MongoClient:
    return MongoClient(MONGO_URI, tz_aware=True, serverSelectionTimeoutMS=3000)


def get_db(name: str | None = None) -> Database:
    return client()[name or MONGO_DB]


def ensure_indexes(db: Database) -> None:
    db.machines.create_index([("location", GEOSPHERE)])
    db.machines.create_index("station_code")
    db.machines.create_index("state")
    db.raw_logs.create_index([("machine_id", ASCENDING), ("ts", DESCENDING)])
    db.raw_logs.create_index([("ts", DESCENDING)])
    db.raw_logs.create_index("code")
    db.raw_logs.create_index([("component", ASCENDING), ("ts", DESCENDING)])
    db.raw_logs.create_index("template_id")
    db.raw_logs.create_index([("message", "text")])
    db.transactions.create_index([("machine_id", ASCENDING), ("hour", ASCENDING)], unique=True)
    db.maintenance.create_index([("machine_id", ASCENDING), ("closed_ts", DESCENDING)])
    db.health.create_index("machine_id", unique=True)
    db.health_history.create_index([("machine_id", ASCENDING), ("ts", ASCENDING)])
    db.alerts.create_index([("status", ASCENDING), ("created_ts", DESCENDING)])
    db.alerts.create_index([("machine_id", ASCENDING), ("component", ASCENDING), ("status", ASCENDING)])
    db.tickets.create_index([("status", ASCENDING), ("opened_ts", DESCENDING)])
    db.sim_failures.create_index([("machine_id", ASCENDING), ("failure_ts", ASCENDING)])
