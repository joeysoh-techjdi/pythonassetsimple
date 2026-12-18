"""PostgreSQL: the engine, its error codes, and the triggers in PL/pgSQL.

database/__init__.py imports this file when DATABASE_URL starts with
postgresql://. sqlite.py has the same names for SQLite.

Needs PostgreSQL 14 or later (CREATE OR REPLACE TRIGGER), built with ICU (the
usual builds and hosted servers are). The driver is psycopg (version 3).
"""

from sqlalchemy import create_engine

from config import DATABASE_URL
from database.errors import TRIGGER_ERRORS, DBError

# PostgreSQL always checks foreign keys, so there is no PRAGMA as in sqlite.py.
# pool_pre_ping tests a pooled connection before using it, because a server
# can close connections that sat unused.
engine = create_engine(DATABASE_URL, pool_pre_ping=True)

# PostgreSQL names each error with a five-character SQLSTATE code. Class 23 is
# "integrity constraint violation": psycopg raises IntegrityError for it, and
# SQLAlchemy wraps that in its own IntegrityError.
CODES = {
    "23503": DBError.FOREIGN_KEY,  # foreign_key_violation
    "23505": DBError.UNIQUE,  # unique_violation
}

# The code the triggers raise their errors with: 23000, the general
# integrity_constraint_violation, which no real constraint uses. RAISE
# EXCEPTION's own default, P0001, would reach Python as InternalError, and
# services/assets.py catches only IntegrityError.
TRIGGER_CODE = "23000"


def get_error(exc):
    """The DBError an IntegrityError came from, or None."""
    code = exc.orig.sqlstate
    if code == TRIGGER_CODE:
        # str(exc.orig) adds a CONTEXT line naming the trigger function; the
        # primary message is the text alone.
        return TRIGGER_ERRORS.get(exc.orig.diag.message_primary)
    return CODES.get(code)


# models.py asks for the collation "NOCASE", which is built into SQLite but
# not PostgreSQL. This creates one with that name from ICU: "und" is no
# particular language, and ks-level2 compares letters and accents but not
# case. deterministic = false lets two strings that are not byte-for-byte the
# same count as equal, so UNIQUE refuses "sn1" when "SN1" exists, and ORDER BY
# sorts "laptop" and "Laptop" together. It must exist before the tables.
BEFORE_TABLES = (
    """
    CREATE COLLATION IF NOT EXISTS "NOCASE"
    (provider = icu, locale = 'und-u-ks-level2', deterministic = false)
    """,
)

# The collation the table filters use for "contains" (services/filters.py).
# PostgreSQL refuses ILIKE (and before version 18, LIKE) on a nondeterministic
# collation such as NOCASE above. "default" is the database's own collation,
# which is deterministic, so the filter switches the column to it first; ILIKE
# then ignores case by itself.
LIKE_COLLATION = "default"

# The same four checks as the SQLite triggers (read the notes in sqlite.py
# first). In PostgreSQL a trigger runs a function, so each check is a PL/pgSQL
# function, and CREATE TRIGGER names the function to run for each row.
#
# One difference matters: PostgreSQL lets many connections write at once. So
# without care, one request could add an asset for employee 5 while another
# deletes employee 5, each trigger would see nothing wrong, and both would
# commit. FOR KEY SHARE stops that, as a foreign key does: it locks the
# holder's row until the asset's transaction ends, so a DELETE of that row
# waits. When the DELETE goes ahead, its trigger sees the new asset and refuses.
# If the DELETE came first, the asset's lock waits for it, then finds no row.
#
# PERFORM runs a query and throws its rows away; FOUND then says whether there
# was a row. RAISE EXCEPTION cancels the statement with the text and code.
#
# CREATE OR REPLACE writes each function and trigger again every time
# init_db.py runs, so a changed trigger reaches a database that already exists.
TRIGGERS = (
    f"""
    CREATE OR REPLACE FUNCTION asset_holder_valid() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        -- NULL NOT IN (...) is NULL, which IF treats as false: NULL passes.
        IF NEW.holder_type NOT IN ('employee', 'location') THEN
            RAISE EXCEPTION '{DBError.BAD_HOLDER_TYPE.value}' USING ERRCODE = '{TRIGGER_CODE}';
        END IF;
        IF NEW.holder_type = 'employee' THEN
            PERFORM 1 FROM employees WHERE id = NEW.holder_id FOR KEY SHARE;
        ELSIF NEW.holder_type = 'location' THEN
            PERFORM 1 FROM locations WHERE id = NEW.holder_id FOR KEY SHARE;
        ELSE  -- no holder_type: holder_id must be NULL too
            PERFORM 1 WHERE NEW.holder_id IS NULL;
        END IF;
        IF NOT FOUND THEN
            RAISE EXCEPTION '{DBError.HOLDER_MISSING.value}' USING ERRCODE = '{TRIGGER_CODE}';
        END IF;
        RETURN NEW;  -- a BEFORE trigger returns the row to write
    END
    $$
    """,
    """
    CREATE OR REPLACE TRIGGER asset_insert_holder_valid
    BEFORE INSERT ON assets
    FOR EACH ROW EXECUTE FUNCTION asset_holder_valid()
    """,
    """
    CREATE OR REPLACE TRIGGER asset_update_holder_valid
    BEFORE UPDATE OF holder_type, holder_id ON assets
    FOR EACH ROW EXECUTE FUNCTION asset_holder_valid()
    """,
    f"""
    CREATE OR REPLACE FUNCTION employee_delete_unused() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        IF EXISTS (SELECT 1 FROM assets WHERE holder_type = 'employee' AND holder_id = OLD.id) THEN
            RAISE EXCEPTION '{DBError.EMPLOYEE_HAS_ASSETS.value}' USING ERRCODE = '{TRIGGER_CODE}';
        END IF;
        RETURN OLD;  -- a BEFORE DELETE trigger returns OLD to let the delete go ahead
    END
    $$
    """,
    """
    CREATE OR REPLACE TRIGGER employee_delete_unused
    BEFORE DELETE ON employees
    FOR EACH ROW EXECUTE FUNCTION employee_delete_unused()
    """,
    f"""
    CREATE OR REPLACE FUNCTION location_delete_unused() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        IF EXISTS (SELECT 1 FROM assets WHERE holder_type = 'location' AND holder_id = OLD.id) THEN
            RAISE EXCEPTION '{DBError.LOCATION_HAS_ASSETS.value}' USING ERRCODE = '{TRIGGER_CODE}';
        END IF;
        RETURN OLD;
    END
    $$
    """,
    """
    CREATE OR REPLACE TRIGGER location_delete_unused
    BEFORE DELETE ON locations
    FOR EACH ROW EXECUTE FUNCTION location_delete_unused()
    """,
)
