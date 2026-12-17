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

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

# The SQLite file. A relative path starts at this folder, not at the folder the
# command was run from; an absolute path is used as it is.
DATABASE = str(ROOT / os.environ.get("DATABASE", "assets.sqlite"))

# Where mcp_server.py finds the JSON API when it runs as its own process.
ASSET_API_URL = os.environ.get("ASSET_API_URL", "http://127.0.0.1:5000/api")

# The site's public host name, without https://. Used by asgi.py.
PUBLIC_HOST = os.environ.get("PUBLIC_HOST", "127.0.0.1")
