"""Create the database: run `python init_db.py` once, before `flask run`.

Creates the tables, and gives a new database the default categories. Safe to
run again: tables that exist are kept as they are. To start from an empty
database, delete assets.sqlite and run this again.
"""

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from models import DATABASE, Base, Category, engine

DEFAULT_CATEGORIES = ("Laptop", "Desktop", "Monitor", "Phone", "Printer")


def init_db():
    """Create the tables. A new database also gets the default categories."""
    is_new = not inspect(engine).has_table(Category.__tablename__)
    Base.metadata.create_all(engine)
    if is_new:
        with Session(engine) as session:
            session.add_all([Category(name=name) for name in DEFAULT_CATEGORIES])
            session.commit()
    return is_new


if __name__ == "__main__":
    if init_db():
        print(f"Created the database at {DATABASE}.")
    else:
        print(f"The database at {DATABASE} already exists. Added any missing tables.")
