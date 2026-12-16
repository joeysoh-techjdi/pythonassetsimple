"""The database connection, and the SQLite errors this app looks for.

models.py holds the tables. This file imports nothing from the project, so
every other file can import it.
"""

import os
import sqlite3
from enum import Enum

from sqlalchemy import create_engine, event
from sqlalchemy.orm import scoped_session, sessionmaker

DATABASE = os.environ.get(
    "DATABASE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets.sqlite")
)

engine = create_engine(f"sqlite:///{DATABASE}")

# One session per request; app.py removes it when the request ends.
db = scoped_session(sessionmaker(bind=engine))


@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_connection, connection_record):
    dbapi_connection.execute("PRAGMA foreign_keys = ON")


class DBError(Enum):
    """The SQLite errors this app looks for: error codes, then trigger texts.

    All four triggers (init_db.py) share the one code TRIGGER, so their text
    tells them apart. Changing a text here changes only new databases:
    init_db.py keeps triggers that already exist. Delete assets.sqlite and run
    init_db.py again after a change.
    """

    FOREIGN_KEY = sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY
    UNIQUE = sqlite3.SQLITE_CONSTRAINT_UNIQUE
    TRIGGER = sqlite3.SQLITE_CONSTRAINT_TRIGGER
    BAD_HOLDER_TYPE = "asset holder_type must be employee or location"
    HOLDER_MISSING = "asset holder does not exist"
    EMPLOYEE_HAS_ASSETS = "employee still has assets"
    LOCATION_HAS_ASSETS = "location still has assets"

    @classmethod
    def get_error(cls, exc):
        """The DBError an IntegrityError came from, or None."""
        code = exc.orig.sqlite_errorcode
        key = str(exc.orig) if code == cls.TRIGGER.value else code
        return next((e for e in cls if e.value == key), None)
