"""SQLite: the engine, its error codes, and the triggers in SQLite's SQL.

database/__init__.py imports this file when DATABASE_URL starts with sqlite://.
pg.py has the same names for PostgreSQL.
"""

import sqlite3

from sqlalchemy import create_engine, event

from config import DATABASE_URL
from database.errors import TRIGGER_ERRORS, DBError

engine = create_engine(DATABASE_URL)


@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_connection, connection_record):
    # SQLite checks foreign keys only when each connection asks it to.
    dbapi_connection.execute("PRAGMA foreign_keys = ON")


# sqlite3 puts the extended error code on the exception (Python 3.11 and
# later). All four triggers share the one code SQLITE_CONSTRAINT_TRIGGER, so
# their text tells them apart.
CODES = {
    sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY: DBError.FOREIGN_KEY,
    sqlite3.SQLITE_CONSTRAINT_UNIQUE: DBError.UNIQUE,
}


def get_error(exc):
    """The DBError an IntegrityError came from, or None."""
    code = exc.orig.sqlite_errorcode
    if code == sqlite3.SQLITE_CONSTRAINT_TRIGGER:
        return TRIGGER_ERRORS.get(str(exc.orig))
    return CODES.get(code)


# The collation the table filters use for "contains" (services/filters.py).
# SQLite's LIKE ignores the column's collation and already ignores case (for
# A to Z), so BINARY, SQLite's plain default, changes nothing here.
LIKE_COLLATION = "BINARY"

# SQLite has a NOCASE collation of its own (models.py), so nothing is needed
# before the tables. pg.py creates one here.
BEFORE_TABLES = ()

# An asset's holder_id points to employees or to locations, depending on
# holder_type. Both are NULL when the asset has no holder; only one of them
# NULL counts as a holder that does not exist. A foreign key can point to only
# one table, so these triggers do its job. A trigger runs inside the INSERT,
# UPDATE or DELETE that fires it, and SQLite lets only one connection write at
# a time. So no other request can add or delete a row between the trigger's
# check and the write.
#
# RAISE(ABORT, ...) cancels the statement, and SQLAlchemy raises IntegrityError
# with the message. get_error() above finds the DBError with that text.
#
# The two holder_valid triggers make two checks, in the order written:
# 1. holder_type must be 'employee', 'location' or NULL. (NULL NOT IN (...) is
#    NULL, not true, so NULL passes.)
# 2. The holder must exist.
# A bad holder_type also fails check 2, so check 2 must come second to give the
# real reason. Both checks are in one trigger because SQLite does not promise
# an order for two triggers on the same event.
#
# IF NOT EXISTS keeps a trigger that is already there, so init_db.py can run
# again; a changed trigger reaches only a new database.
TRIGGERS = (
    f"""
    CREATE TRIGGER IF NOT EXISTS asset_insert_holder_valid
    BEFORE INSERT ON assets
    BEGIN
        SELECT RAISE(ABORT, '{DBError.BAD_HOLDER_TYPE.value}')
        WHERE NEW.holder_type NOT IN ('employee', 'location');
        SELECT RAISE(ABORT, '{DBError.HOLDER_MISSING.value}')
        WHERE (NEW.holder_type IS NOT NULL OR NEW.holder_id IS NOT NULL)
          AND NOT EXISTS (SELECT 1 FROM employees WHERE NEW.holder_type = 'employee' AND id = NEW.holder_id)
          AND NOT EXISTS (SELECT 1 FROM locations WHERE NEW.holder_type = 'location' AND id = NEW.holder_id);
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS asset_update_holder_valid
    BEFORE UPDATE OF holder_type, holder_id ON assets
    BEGIN
        SELECT RAISE(ABORT, '{DBError.BAD_HOLDER_TYPE.value}')
        WHERE NEW.holder_type NOT IN ('employee', 'location');
        SELECT RAISE(ABORT, '{DBError.HOLDER_MISSING.value}')
        WHERE (NEW.holder_type IS NOT NULL OR NEW.holder_id IS NOT NULL)
          AND NOT EXISTS (SELECT 1 FROM employees WHERE NEW.holder_type = 'employee' AND id = NEW.holder_id)
          AND NOT EXISTS (SELECT 1 FROM locations WHERE NEW.holder_type = 'location' AND id = NEW.holder_id);
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS employee_delete_unused
    BEFORE DELETE ON employees
    WHEN EXISTS (SELECT 1 FROM assets WHERE holder_type = 'employee' AND holder_id = OLD.id)
    BEGIN
        SELECT RAISE(ABORT, '{DBError.EMPLOYEE_HAS_ASSETS.value}');
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS location_delete_unused
    BEFORE DELETE ON locations
    WHEN EXISTS (SELECT 1 FROM assets WHERE holder_type = 'location' AND holder_id = OLD.id)
    BEGIN
        SELECT RAISE(ABORT, '{DBError.LOCATION_HAS_ASSETS.value}');
    END
    """,
)
