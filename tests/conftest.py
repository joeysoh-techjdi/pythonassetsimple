import os
import tempfile
from pathlib import Path

# database/ builds its engine from DATABASE_URL on import, so set it first.
# The tests drop every table, so they never use the DATABASE_URL in .env: a
# new SQLite file each run, or TEST_DATABASE_URL to test on PostgreSQL, such as
# postgresql://postgres:secret@localhost/assets_test (an empty database).
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or (
    "sqlite:///" + Path(tempfile.mkdtemp(), "test.sqlite").as_posix()
)

import pytest  # noqa: E402

from app import app  # noqa: E402
from database import db, engine  # noqa: E402
from init_db import init_db  # noqa: E402
from models import Base, Employee, Location  # noqa: E402


@pytest.fixture
def fresh_db():
    Base.metadata.drop_all(engine)  # dropping a table drops its triggers too
    init_db()  # tables, triggers and the default categories


@pytest.fixture
def client(fresh_db):
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c
    db.remove()


@pytest.fixture
def holders(fresh_db):
    db.add_all([Employee(name="Ann"), Location(name="HQ")])
    db.commit()
    db.remove()
