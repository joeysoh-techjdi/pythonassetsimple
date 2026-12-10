"""The database: SQLite engine, session and tables (SQLAlchemy ORM).

An asset can be held by a location, be on loan to an employee, or have no
holder. That is stored as two columns: holder_type ("location" or "employee")
and holder_id, both NULL when there is no holder. A foreign key can point to
only one table, so triggers in init_db.py check holder_id instead.
"""

import os

from sqlalchemy import Column, ForeignKey, Integer, String, create_engine, event
from sqlalchemy.orm import (
    DeclarativeBase,
    object_session,
    relationship,
    scoped_session,
    sessionmaker,
)

DATABASE = os.environ.get(
    "DATABASE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets.sqlite")
)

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
    holder_type = Column(String(8))  # "employee", "location", or NULL for no holder
    holder_id = Column(Integer)  # NULL when holder_type is NULL
    version = Column(Integer, nullable=False)

    category = relationship(Category)

    # Optimistic locking: SQLAlchemy adds 1 to version on every UPDATE, and
    # raises StaleDataError if someone else changed the row in the meantime.
    __mapper_args__ = {"version_id_col": version}

    @property
    def holder(self):
        """The Employee or Location that has this asset, or None."""
        if self.holder_type is None:
            return None
        return object_session(self).get(HOLDERS[self.holder_type], self.holder_id)
