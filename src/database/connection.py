"""SQLite connection used by the whole application.

Python loads a module only once, so `db` is the same object everywhere (it works as a singleton).
Peewee opens one real connection per thread when it is needed.
"""

import logging

from peewee import SqliteDatabase

from src.paths import DATABASE_FILE

logger = logging.getLogger(__name__)

# WAL mode (reading does not block writing), foreign keys on, and wait up to 5 s if the file is busy
db = SqliteDatabase(str(DATABASE_FILE), pragmas={"journal_mode": "wal", "foreign_keys": 1, "busy_timeout": 5000})


def init_tables(models: list) -> None:
    """Creates the tables that do not exist yet and then closes the connection.

    Args:
        models: The Peewee model classes.
    """
    new_file = not DATABASE_FILE.exists()
    with db.connection_context():
        db.create_tables(models)
    if new_file:
        logger.info("New database created at: %s", DATABASE_FILE)
    else:
        logger.info("Database ready at: %s", DATABASE_FILE)
