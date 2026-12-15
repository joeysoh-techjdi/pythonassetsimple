"""Create the database: run `python init_db.py` once, before `flask run`.

Creates the tables and the triggers, and gives a new database the default
categories. Safe to run again: tables and triggers that exist are kept as they
are, so a changed trigger reaches only a new database. To start from an empty
database, delete assets.sqlite and run this again.
"""

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from db_messages import TriggerError
from models import DATABASE, Base, Category, engine

DEFAULT_CATEGORIES = ("Laptop", "Desktop", "Monitor", "Phone", "Printer")

# An asset's holder_id points to employees or to locations, depending on
# holder_type. Both are NULL when the asset has no holder; only one of them
# NULL counts as a holder that does not exist. A foreign key can point to only
# one table, so these triggers do its job. A trigger runs inside the INSERT, UPDATE or DELETE that fires it, and
# SQLite lets only one connection write at a time. So no other request can add
# or delete a row between the trigger's check and the write.
#
# RAISE(ABORT, ...) cancels the statement, and SQLAlchemy raises IntegrityError
# with the message. services/assets.py compares it with TriggerError
# (db_messages.py).
#
# The two holder_valid triggers make two checks, in the order written:
# 1. holder_type must be 'employee', 'location' or NULL. (NULL NOT IN (...) is
#    NULL, not true, so NULL passes.)
# 2. The holder must exist.
# A bad holder_type also fails check 2, so check 2 must come second to give the
# real reason. Both checks are in one trigger because SQLite does not promise
# an order for two triggers on the same event.
TRIGGERS = (
    f"""
    CREATE TRIGGER IF NOT EXISTS asset_insert_holder_valid
    BEFORE INSERT ON assets
    BEGIN
        SELECT RAISE(ABORT, '{TriggerError.BAD_HOLDER_TYPE.text}')
        WHERE NEW.holder_type NOT IN ('employee', 'location');
        SELECT RAISE(ABORT, '{TriggerError.HOLDER_MISSING.text}')
        WHERE (NEW.holder_type IS NOT NULL OR NEW.holder_id IS NOT NULL)
          AND NOT EXISTS (SELECT 1 FROM employees WHERE NEW.holder_type = 'employee' AND id = NEW.holder_id)
          AND NOT EXISTS (SELECT 1 FROM locations WHERE NEW.holder_type = 'location' AND id = NEW.holder_id);
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS asset_update_holder_valid
    BEFORE UPDATE OF holder_type, holder_id ON assets
    BEGIN
        SELECT RAISE(ABORT, '{TriggerError.BAD_HOLDER_TYPE.text}')
        WHERE NEW.holder_type NOT IN ('employee', 'location');
        SELECT RAISE(ABORT, '{TriggerError.HOLDER_MISSING.text}')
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
        SELECT RAISE(ABORT, '{TriggerError.EMPLOYEE_HAS_ASSETS.text}');
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS location_delete_unused
    BEFORE DELETE ON locations
    WHEN EXISTS (SELECT 1 FROM assets WHERE holder_type = 'location' AND holder_id = OLD.id)
    BEGIN
        SELECT RAISE(ABORT, '{TriggerError.LOCATION_HAS_ASSETS.text}');
    END
    """,
)


def init_db():
    """Create the tables and triggers. A new database also gets the default categories."""
    is_new = not inspect(engine).has_table(Category.__tablename__)
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        for trigger in TRIGGERS:
            connection.execute(text(trigger))
    if is_new:
        with Session(engine) as session:
            session.add_all([Category(name=name) for name in DEFAULT_CATEGORIES])
            session.commit()
    return is_new


if __name__ == "__main__":
    if init_db():
        print(f"Created the database at {DATABASE}.")
    else:
        print(f"The database at {DATABASE} already exists. Added any missing tables and triggers.")
