import os

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool


def make_engine(url: str | None = None) -> Engine:
    database = make_url(
        url
        or os.environ.get("AGENT_NETWORK_DATABASE_URL", "sqlite:///./agents.sqlite3")
    )
    options = {"hide_parameters": True}
    if database.get_backend_name() == "sqlite":
        options["connect_args"] = {"check_same_thread": False}
        if database.database in (None, "", ":memory:"):
            options["poolclass"] = StaticPool
    engine = create_engine(database, **options)
    if database.get_backend_name() == "sqlite":
        event.listen(engine, "connect", _enable_foreign_keys)
        event.listen(engine, "begin", _begin_sqlite_transaction)
    return engine


def _enable_foreign_keys(connection, _record) -> None:
    connection.isolation_level = None
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _begin_sqlite_transaction(connection) -> None:
    connection.exec_driver_sql("BEGIN")
