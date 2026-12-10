from app.core.config import Settings
from sqlalchemy import Engine, create_engine, event


def make_engine(config: Settings) -> Engine:
    if not config.database_url:
        config.data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(config.db_url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_sqlite_features(connection, _):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return engine
