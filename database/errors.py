"""The database errors the app looks for: the same names for SQLite and PostgreSQL.

The two databases report an error in different ways. sqlite.py and pg.py each
have a get_error() that turns their own error into one of these names, so
services/ compares with DBError and does not know which database it has.
"""

from enum import Enum


class DBError(Enum):
    """A refused write: a constraint, or one of the triggers (sqlite.py, pg.py).

    FOREIGN_KEY and UNIQUE come from error codes, which differ between the two
    databases. The others are the texts the triggers raise. Both databases'
    triggers raise the same texts, so the texts live here only once.

    Changing a text changes only new SQLite databases: SQLite keeps triggers
    that already exist. PostgreSQL replaces them each time init_db.py runs.
    """

    # Error codes: sqlite.py and pg.py map their own codes to these.
    FOREIGN_KEY = "foreign key"
    UNIQUE = "unique"
    # The texts of the trigger errors.
    BAD_HOLDER_TYPE = "asset holder_type must be employee or location"
    HOLDER_MISSING = "asset holder does not exist"
    EMPLOYEE_HAS_ASSETS = "employee still has assets"
    LOCATION_HAS_ASSETS = "location still has assets"


# The trigger errors by their text, for get_error() in sqlite.py and pg.py.
TRIGGER_ERRORS = {
    e.value: e
    for e in (
        DBError.BAD_HOLDER_TYPE,
        DBError.HOLDER_MISSING,
        DBError.EMPLOYEE_HAS_ASSETS,
        DBError.LOCATION_HAS_ASSETS,
    )
}
