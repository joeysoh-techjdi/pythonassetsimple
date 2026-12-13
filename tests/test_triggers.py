"""The SQLite triggers from init_db.py, tested with plain SQL and no Flask.

Category 1 comes from the default categories; the holders fixture adds
employee 1 (Ann) and location 1 (HQ).
"""

import sqlite3
from contextlib import contextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from db_messages import TriggerError
from models import engine

BAD_TYPE = TriggerError.BAD_HOLDER_TYPE
HOLDER_MISSING = TriggerError.HOLDER_MISSING
EMPLOYEE_HAS_ASSETS = TriggerError.EMPLOYEE_HAS_ASSETS
LOCATION_HAS_ASSETS = TriggerError.LOCATION_HAS_ASSETS


@contextmanager
def raises(error):
    """Expect exactly this trigger error: the whole text, code included."""
    with pytest.raises(IntegrityError) as info:
        yield
    assert info.value.orig.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_TRIGGER
    assert TriggerError.from_exc(info.value) is error



def run(sql, **params):
    with engine.begin() as c:
        return c.execute(text(sql), params)


def insert_asset(holder_type, holder_id, serial="SN1"):
    run(
        "INSERT INTO assets (serial_number, category_id, brand, holder_type, holder_id, version) "
        "VALUES (:serial, 1, 'Dell', :type, :id, 1)",
        serial=serial, type=holder_type, id=holder_id,
    )


def set_holder(holder_type, holder_id):
    run("UPDATE assets SET holder_type = :type, holder_id = :id WHERE id = 1",
        type=holder_type, id=holder_id)


def count(table):
    return run(f"SELECT count(*) FROM {table}").scalar()


# -------------------------------------------------- asset_insert_holder_valid

@pytest.mark.parametrize("holder_type, holder_id", [
    (None, None),          # no holder
    ("employee", 1),
    ("location", 1),
])
def test_insert_valid_holder(holders, holder_type, holder_id):
    insert_asset(holder_type, holder_id)
    assert count("assets") == 1


@pytest.mark.parametrize("holder_type, holder_id", [
    ("employee", 99),      # no such employee
    ("location", 99),      # no such location
    ("employee", None),    # type without an id
    (None, 1),             # id without a type
])
def test_insert_missing_holder(holders, holder_type, holder_id):
    with raises(HOLDER_MISSING):
        insert_asset(holder_type, holder_id)
    assert count("assets") == 0


def test_insert_bad_holder_type_gives_type_message(holders):
    # A bad type also fails the "exists" check; the type message must win.
    with raises(BAD_TYPE):
        insert_asset("robot", 1)


# -------------------------------------------------- asset_update_holder_valid

def test_update_to_valid_holder(holders):
    insert_asset(None, None)
    set_holder("location", 1)
    assert run("SELECT holder_type, holder_id FROM assets").one() == ("location", 1)


def test_update_to_no_holder(holders):
    insert_asset("employee", 1)
    set_holder(None, None)
    assert run("SELECT holder_type FROM assets").scalar() is None


@pytest.mark.parametrize("holder_type, holder_id, message", [
    ("employee", 99, HOLDER_MISSING),
    ("employee", None, HOLDER_MISSING),
    ("robot", 1, BAD_TYPE),
])
def test_update_to_bad_holder(holders, holder_type, holder_id, message):
    insert_asset("employee", 1)
    with raises(message):
        set_holder(holder_type, holder_id)
    assert run("SELECT holder_type, holder_id FROM assets").one() == ("employee", 1)


def test_update_of_other_columns_does_not_fire(holders):
    # The trigger is "UPDATE OF holder_type, holder_id" only. Slip a bad holder
    # in with the trigger dropped, then check a brand change still saves.
    run("DROP TRIGGER asset_update_holder_valid")
    insert_asset("employee", 1)
    set_holder("employee", 99)
    run(f"CREATE TRIGGER asset_update_holder_valid BEFORE UPDATE OF holder_type, holder_id "
        f"ON assets BEGIN SELECT RAISE(ABORT, '{HOLDER_MISSING.text}'); END")
    run("UPDATE assets SET brand = 'HP' WHERE id = 1")
    assert run("SELECT brand FROM assets").scalar() == "HP"


# -------------------------------------- employee/location_delete_unused

@pytest.mark.parametrize("table, holder_type, message", [
    ("employees", "employee", EMPLOYEE_HAS_ASSETS),
    ("locations", "location", LOCATION_HAS_ASSETS),
])
def test_delete_holder_with_assets_is_blocked(holders, table, holder_type, message):
    insert_asset(holder_type, 1)
    with raises(message):
        run(f"DELETE FROM {table} WHERE id = 1")
    assert count(table) == 1


@pytest.mark.parametrize("table", ["employees", "locations"])
def test_delete_holder_without_assets(holders, table):
    run(f"DELETE FROM {table} WHERE id = 1")
    assert count(table) == 0


def test_delete_only_checks_its_own_holder_type(holders):
    # Employee 1 and location 1 share id 1; an asset at location 1 must not
    # stop employee 1 from being deleted.
    insert_asset("location", 1)
    run("DELETE FROM employees WHERE id = 1")
    assert count("employees") == 0
