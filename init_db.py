"""Create the database: run `python init_db.py` once, before `flask run`.

Creates the tables and the triggers, and gives a new database the default
categories. DATABASE_URL (config.py) says which database: SQLite or
PostgreSQL. The SQL that differs between them, such as the triggers, is in
database/sqlite.py and database/pg.py.

Safe to run again: tables that exist are kept as they are. SQLite keeps its
triggers too, so a changed trigger reaches only a new SQLite database;
PostgreSQL replaces them. To start from an empty SQLite database, delete
assets.sqlite and run this again.
"""

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from database import BACKEND, BEFORE_TABLES, TRIGGERS, engine
from models import Base, Category

DEFAULT_CATEGORIES = ("Laptop", "Desktop", "Monitor", "Phone", "Printer")


def init_db():
    """Create the tables and triggers. A new database also gets the default categories."""
    is_new = not inspect(engine).has_table(Category.__tablename__)
    with engine.begin() as connection:
        for sql in BEFORE_TABLES:  # what the tables need, such as a collation
            connection.execute(text(sql))
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        for sql in TRIGGERS:
            connection.execute(text(sql))
    if is_new:
        with Session(engine) as session:
            session.add_all([Category(name=name) for name in DEFAULT_CATEGORIES])
            session.commit()
    return is_new


if __name__ == "__main__":
    if BACKEND == "sqlite":
        where = engine.url.database  # the file path, without URL escapes such as %5C
    else:
        where = engine.url.render_as_string(hide_password=True)  # *** for the password
    if init_db():
        print(f"Created the database at {where}.")
    else:
        print(f"The database at {where} already exists. Added any missing tables and triggers.")
