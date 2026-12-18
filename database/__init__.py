"""The database connection: SQLite or PostgreSQL, picked from DATABASE_URL.

The URL's scheme says which database it is (sqlite:// or postgresql://), so
there is no second setting for that. Each database has a module for the parts
that differ, and both give the same names:

    sqlite.py   engine, get_error(), BEFORE_TABLES, TRIGGERS   in SQLite's SQL,
                and LIKE_COLLATION for the table filters
    pg.py       the same names                                 in PostgreSQL's
    errors.py   DBError: the errors the app looks for, the same for both

The rest of the app imports from `database` only, so it does not know which
database it has. models.py holds the tables. This package imports only
config.py from the project, so every other file can import it.
"""

from sqlalchemy.orm import scoped_session, sessionmaker

from config import DATABASE_URL
from database.errors import DBError

# Import only the module that is used, so SQLite needs no PostgreSQL driver.
BACKEND = DATABASE_URL.get_backend_name()
if BACKEND == "sqlite":
    from database.sqlite import BEFORE_TABLES, LIKE_COLLATION, TRIGGERS, engine, get_error
elif BACKEND == "postgresql":
    from database.pg import BEFORE_TABLES, LIKE_COLLATION, TRIGGERS, engine, get_error
else:
    raise RuntimeError(f"DATABASE_URL: use sqlite:// or postgresql://, not {BACKEND}://")

# One session per request; app.py removes it when the request ends.
db = scoped_session(sessionmaker(bind=engine))

__all__ = ["BACKEND", "BEFORE_TABLES", "LIKE_COLLATION", "TRIGGERS", "DBError", "db", "engine",
           "get_error"]
