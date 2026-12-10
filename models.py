"""The database: SQLite engine, session and tables (SQLAlchemy ORM).

An asset is held by a location, or is on loan to an employee. That is stored
as two columns: holder_type ("location" or "employee") and holder_id.
"""

import os

from sqlalchemy import Column, ForeignKey, Integer, String, create_engine, event, inspect
from sqlalchemy.orm import (
    DeclarativeBase,
    Session,
    object_session,
    relationship,
    scoped_session,
    sessionmaker,
)

DATABASE = os.environ.get(
    "DATABASE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets.sqlite")
)
DEFAULT_CATEGORIES = ("Laptop", "Desktop", "Monitor", "Phone", "Printer")

engine = create_engine(f"sqlite:///{DATABASE}")

# One session per request; app.py removes it when the request ends.
db = scoped_session(sessionmaker(bind=engine))


@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_connection, connection_record):
    dbapi_connection.execute("PRAGMA foreign_keys = ON")


class Base(DeclarativeBase):
    pass


# NOCASE: "laptop" and "Laptop" count as the same name, and sort together.


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    name = Column(String(50, collation="NOCASE"), nullable=False, unique=True)


class Employee(Base):
    __tablename__ = "employees"
    holder_type = "employee"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)  # two people can share a name


class Location(Base):
    __tablename__ = "locations"
    holder_type = "location"

    id = Column(Integer, primary_key=True)
    name = Column(String(100, collation="NOCASE"), nullable=False, unique=True)


HOLDERS = {"employee": Employee, "location": Location}


class Asset(Base):
    __tablename__ = "assets"

    id = Column(Integer, primary_key=True)
    serial_number = Column(String(100, collation="NOCASE"), nullable=False, unique=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    brand = Column(String(100, collation="NOCASE"), nullable=False)
    description = Column(String(500))
    holder_type = Column(String(8), nullable=False)  # "employee" or "location"
    holder_id = Column(Integer, nullable=False)
    version = Column(Integer, nullable=False)

    category = relationship(Category)

    # Optimistic locking: SQLAlchemy adds 1 to version on every UPDATE, and
    # raises StaleDataError if someone else changed the row in the meantime.
    __mapper_args__ = {"version_id_col": version}

    @property
    def holder(self):
        """The Employee or Location that has this asset."""
        return object_session(self).get(HOLDERS[self.holder_type], self.holder_id)


def init_db():
    """Create the tables. A new database also gets the default categories."""
    is_new = not inspect(engine).has_table(Category.__tablename__)
    Base.metadata.create_all(engine)
    if is_new:
        with Session(engine) as session:
            session.add_all([Category(name=name) for name in DEFAULT_CATEGORIES])
            session.commit()
