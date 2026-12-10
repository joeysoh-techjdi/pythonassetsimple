"""Create the database: run `python init_db.py` once, before `flask run`.

Creates the tables and the triggers, and gives a new database the default
categories. Safe to run again: tables and triggers that exist are kept as they
are. To start from an empty database, delete assets.sqlite and run this again.
"""

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from models import DATABASE, Base, Category, engine

DEFAULT_CATEGORIES = ("Laptop", "Desktop", "Monitor", "Phone", "Printer")

# An asset's holder_id points to employees or to locations, depending on
# holder_type. A foreign key can point to only one table, so these triggers do
# its job. A trigger runs inside the INSERT, UPDATE or DELETE that fires it, and
# SQLite lets only one connection write at a time. So no other request can add
# or delete a row between the trigger's check and the write.
#
# RAISE(ABORT, ...) cancels the statement, and SQLAlchemy raises IntegrityError
# with the message. app.py looks for "holder does not exist" in it.
TRIGGERS = (
    """
    CREATE TRIGGER IF NOT EXISTS asset_insert_holder_exists
    BEFORE INSERT ON assets
    WHEN NOT EXISTS (SELECT 1 FROM employees WHERE NEW.holder_type = 'employee' AND id = NEW.holder_id)
     AND NOT EXISTS (SELECT 1 FROM locations WHERE NEW.holder_type = 'location' AND id = NEW.holder_id)
    BEGIN
        SELECT RAISE(ABORT, 'asset holder does not exist');
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS asset_update_holder_exists
    BEFORE UPDATE OF holder_type, holder_id ON assets
    WHEN NOT EXISTS (SELECT 1 FROM employees WHERE NEW.holder_type = 'employee' AND id = NEW.holder_id)
     AND NOT EXISTS (SELECT 1 FROM locations WHERE NEW.holder_type = 'location' AND id = NEW.holder_id)
    BEGIN
        SELECT RAISE(ABORT, 'asset holder does not exist');
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS employee_delete_unused
    BEFORE DELETE ON employees
    WHEN EXISTS (SELECT 1 FROM assets WHERE holder_type = 'employee' AND holder_id = OLD.id)
    BEGIN
        SELECT RAISE(ABORT, 'employee still has assets');
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS location_delete_unused
    BEFORE DELETE ON locations
    WHEN EXISTS (SELECT 1 FROM assets WHERE holder_type = 'location' AND holder_id = OLD.id)
    BEGIN
        SELECT RAISE(ABORT, 'location still has assets');
    END
    """,
    # holder_type must be 'employee' or 'location'. The holder_exists triggers
    # above also reject any other value, but say only "holder does not exist".
    # These give the real reason. Keep them last: SQLite runs the newest trigger
    # first, so these run before holder_exists, in new and in old databases.
    """
    CREATE TRIGGER IF NOT EXISTS asset_insert_holder_type_valid
    BEFORE INSERT ON assets
    WHEN NEW.holder_type NOT IN ('employee', 'location')
    BEGIN
        SELECT RAISE(ABORT, 'asset holder_type must be employee or location');
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS asset_update_holder_type_valid
    BEFORE UPDATE OF holder_type ON assets
    WHEN NEW.holder_type NOT IN ('employee', 'location')
    BEGIN
        SELECT RAISE(ABORT, 'asset holder_type must be employee or location');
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
