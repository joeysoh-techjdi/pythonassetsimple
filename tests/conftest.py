import os
import tempfile

# database.py builds its engine from DATABASE on import, so set it first.
os.environ["DATABASE"] = os.path.join(tempfile.mkdtemp(), "test.sqlite")

import pytest  # noqa: E402

from app import app  # noqa: E402
from database import db, engine  # noqa: E402
from init_db import init_db  # noqa: E402
from models import Base, Employee, Location  # noqa: E402


@pytest.fixture
def fresh_db():
    Base.metadata.drop_all(engine)  # dropping assets drops its triggers too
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
