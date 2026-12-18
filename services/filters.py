"""The tables' filters, as SQL conditions: a text box finds the rows whose
column contains its text, or with exact is its text, ignoring case either way.
"""

from sqlalchemy import func

from database import LIKE_COLLATION


def text_filter(column, text, exact=False):
    """The WHERE condition for one filter box. text is already stripped.

    exact:    lower(column) = lower(text). lower() on both sides makes "ANN"
              equal "Ann", whatever collation the column has.
    contains: icontains() is SQLAlchemy's "contains, ignoring case": it writes
              column ILIKE '%text%' on PostgreSQL and lower(column) LIKE
              lower('%text%') on SQLite. autoescape=True puts an escape
              character before any % or _ in the text, so they are found as
              themselves and not read as LIKE's wildcards. The column is
              switched to LIKE_COLLATION first, because PostgreSQL refuses
              ILIKE on the NOCASE collation (database/pg.py).
    """
    if exact:
        return func.lower(column) == func.lower(text)
    return column.collate(LIKE_COLLATION).icontains(text, autoescape=True)
