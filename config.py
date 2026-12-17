"""The settings, read from environment variables.

A file named .env in this folder can hold them (copy .env.example to start).
load_dotenv() copies its lines into os.environ, but never replaces a variable
that is already set. So on a web host, the values set in the host's dashboard
win, and the .env file is not needed there.

Every other file takes its settings from here, not from os.environ.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def database_url(value):
    """DATABASE_URL as a SQLAlchemy URL object, made ready for create_engine().

    make_url() splits the text into its parts: drivername (sqlite, or
    postgresql+psycopg), user, password, host, port and database.
    """
    url = make_url(value)
    if url.drivername == "sqlite" and url.database:
        # A relative file path starts at this folder, not at the folder the
        # command was run from. ROOT / an absolute path gives that path.
        url = url.set(database=str(ROOT / url.database))
    elif url.drivername in ("postgres", "postgresql"):
        # Web hosts give postgres:// or postgresql:// with no driver named.
        # SQLAlchemy reads "postgresql" alone as psycopg2, and does not know
        # "postgres", so name the driver this project installs: psycopg 3.
        url = url.set(drivername="postgresql+psycopg")
    return url


# The database. Its scheme picks SQLite or PostgreSQL (database/__init__.py):
#   sqlite:///assets.sqlite                          a file next to this one
#   postgresql://user:password@host:5432/assets      a PostgreSQL server
DATABASE_URL = database_url(os.environ.get("DATABASE_URL", "sqlite:///assets.sqlite"))

# Where mcp_server.py finds the JSON API when it runs as its own process.
ASSET_API_URL = os.environ.get("ASSET_API_URL", "http://127.0.0.1:5000/api")

# The site's public host name, without https://. Used by asgi.py.
PUBLIC_HOST = os.environ.get("PUBLIC_HOST", "127.0.0.1")
