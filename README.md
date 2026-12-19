# Asset Management (simple)

A minimal CRUD app for tracking company assets, built with Flask, SQLAlchemy,
Pydantic and SQLite or PostgreSQL. It is a cut-down version of
[pythonasset](https://github.com/joeysoh-techjdi/pythonasset), with the same
web pages and brand autocomplete.

It is a learning project for getting familiar with Flask, SQLAlchemy and
Pydantic, so it has no security features. There is no login: if you put it on
a web host, anyone who finds the address can read, change and delete the data.

## Run it

With [uv](https://docs.astral.sh/uv/):

```powershell
uv sync
copy .env.example .env          # once: your settings
uv run python init_db.py        # once: creates the database
uv run python seed.py           # optional: deletes all data, adds sample data (--employees 1000 --assets 10000 --random-seed N)
uv run flask run --debug        # http://127.0.0.1:5000
```

Or with pip:

```powershell
pip install flask pydantic python-dotenv sqlalchemy
python init_db.py
python seed.py
flask run --debug
```

Some sample values contain other values of the same column, such as "HQ
Floor 10" and "HQ Floor 1", or "Hana Lee" and "Ana Lee". A filter for "HQ
Floor 1" finds both; with its exact toggle on, only "HQ Floor 1". They are
for testing the filters, by hand or through an AI agent using the MCP tools.
The docstring at the top of `seed.py` lists them.

## Tests
```powershell
uv run pytest tests/test_asgi.py
uv run pytest tests/test_assets.py
uv run pytest tests/test_mcp_server.py
uv run pytest tests/test_triggers.py
```

`init_db.py` creates `assets.sqlite` next to `app.py`, with its tables,
triggers and 5 default categories. Run it before anything else. Running it
again is safe: it keeps the data you have, and adds any missing tables and
triggers. To start again from an empty database, delete
`assets.sqlite` and run `init_db.py` again. To keep the database somewhere
else, or to use PostgreSQL, set `DATABASE_URL` in `.env` (see below).

### SQLite or PostgreSQL

`DATABASE_URL` says which database to use. Its start, the scheme, picks it,
so there is no second setting to keep in step with it:

```
DATABASE_URL=sqlite:///assets.sqlite                      the default: a file
DATABASE_URL=postgresql://user:password@localhost/assets  a PostgreSQL server
```

For PostgreSQL, create an empty database first (`createdb assets`), then run
`init_db.py`. It needs PostgreSQL 14 or later with ICU, which the usual
installers and hosted servers have. The `database/` folder holds the code
that differs: `sqlite.py` and `pg.py` each have the engine, the triggers and
the error codes, and `__init__.py` imports the one the URL names.

The tests always use a new SQLite file, never `DATABASE_URL`, because they
delete every table. To run them on PostgreSQL, set `TEST_DATABASE_URL` to an
empty database that you can lose:

```
TEST_DATABASE_URL=postgresql://postgres:secret@localhost/assets_test uv run pytest
```

## Settings

The settings are environment variables. `config.py` reads them, and takes them
from a `.env` file in this folder if there is one. A variable that is already
set wins over `.env`. Git ignores `.env`, so `.env.example` is the copy to share.

| Variable        | What it is                                             | If it is not set            |
|-----------------|--------------------------------------------------------|-----------------------------|
| `DATABASE_URL`  | the database: `sqlite:///` and a file path, or `postgresql://...` | `sqlite:///assets.sqlite` |
| `ASSET_API_URL` | where `mcp_server.py` finds the API when Claude Desktop runs it | `http://127.0.0.1:5000/api` |
| `PUBLIC_HOST`   | the site's public host name, without `https://`, for `asgi.py` | `127.0.0.1`         |

## Put it on a web host

`asgi.py` runs everything as one process: the Flask app at `/`, and the MCP
server at `/mcp`. To try it on your own computer, run
`uv run uvicorn asgi:app` and open http://127.0.0.1:8000.

On a host such as Render, use these settings:

- Build command: `uv sync --no-dev`
- Start command:
  `uv run --no-dev python init_db.py && uv run --no-dev uvicorn asgi:app --host 0.0.0.0 --port $PORT`
- Environment variable `PUBLIC_HOST`: the site's host name, such as
  `my-assets.onrender.com`. If it is missing or wrong, the pages work but `/mcp`
  answers "Invalid Host header" (status 421).
- Environment variable `DATABASE_URL`: either the host's PostgreSQL database
  (hosts give its URL, often as `postgres://...`, which `config.py` accepts),
  or a SQLite file on a disk that the host keeps, such as
  `sqlite:////var/data/assets.sqlite` (four slashes for a full path). Many
  hosts, Render included, delete other files at each deploy or restart, and a
  SQLite file there goes with them.

The host sets `PORT` itself. Connect an MCP client to
`https://<PUBLIC_HOST>/mcp`.

## How it is built

It is a multi-page app whose pages draw their data in the browser. Flask
decides which page each URL shows, and every link loads a new page. Jinja
sends that page's HTML with no data in it, and
[Alpine.js](https://alpinejs.dev) components on the page call the JSON API
and show what it returns. So it is neither a single-page app nor MVC:
[mermaid.md](mermaid.md#3-layers-and-what-kind-of-app-this-is), section 3,
explains why.

The code is in four layers, and each one calls only the one below it:

```
browser ──GET /admin/employees──▶ web/        sends the HTML shell (pages)
   │
   └──fetch /api/lists/employees─▶ api/       reads the request (API)
                                     └─▶ services/   the rules (services)
                                           └─▶ models.py, database/     the tables, the session (data)
```

## Pages

- `/`: the asset table. Click the Category or Brand header to sort (A to Z,
  Z to A, then back to ID order). Show 10 or 20 rows per page.
- `/assets/new`, `/assets/<id>/edit`: the asset form. As you type a brand,
  the best match fills in: Tab or Enter keeps it, Backspace removes it. If
  someone else saved the asset after you opened it, you see a message and a
  link to load the latest version.
- `/admin/categories`, `/admin/employees`, `/admin/locations`: add, rename
  and delete. You cannot delete an item that an asset still uses.

## API

| Method and path                      | Does                                         |
|--------------------------------------|----------------------------------------------|
| `GET /api/assets`                    | a page of assets: `?sort=&order=&page=&page_size=`, filters `serial_number=&category=&brand=&holder_name=&description=` (contains, ignoring case), `<filter>_exact=true` for a whole-text match on one filter, `exact=true` on all |
| `GET /api/assets/options`            | categories, holders and brands for the form  |
| `POST /api/assets`                   | add an asset                                 |
| `GET /api/assets/<id>`               | one asset                                    |
| `PUT /api/assets/<id>`               | edit; the body carries the `version` it read |
| `DELETE /api/assets/<id>?version=N`  | delete, if nobody changed it since version N |
| `GET /api/lists/<list>`              | `<list>` is categories, employees or locations; `?name=` filters (contains, ignoring case), `exact=true` for whole-text matches |
| `POST /api/lists/<list>`             | add `{"name": ...}`                          |
| `GET`, `PUT`, `DELETE /api/lists/<list>/<id>` | read, rename, delete               |

Errors come back as `{"errors": {"field": ["message"]}, "conflict": false}`
with status 404, 422 (invalid) or 409 (clashes with the database or with
someone else's change; `conflict` is true for the latter). Flask's own errors
under `/api` (an unknown URL, a wrong method, a crash) use the same shape.

## Use it from Claude Desktop (MCP)

`mcp_server.py` is an [MCP](https://modelcontextprotocol.io) server. MCP is
the protocol Claude uses to find and call tools outside itself. With it,
Claude Desktop can list, add, edit and delete assets, categories, employees
and locations when you ask in a chat.

Each tool sends one request to the JSON API above, the same calls the web
pages make. So the Flask app must be running whenever Claude uses the tools:

```powershell
uv run flask run                 # keep this running
```

Claude Desktop starts `mcp_server.py` itself, as a child process, and talks
to it over stdin and stdout. Register it in Claude Desktop's config file,
then quit Claude Desktop from the tray icon and open it again:

```json
{
  "mcpServers": {
    "assets": {
      "command": "C:\\Python314\\Scripts\\uv.exe",
      "args": ["run", "--directory", "E:\\proj\\pythonassetsimple",
               "python", "mcp_server.py"]
    }
  }
}
```

- `command` is the full path to `uv` (find it with `where.exe uv`). Claude
  Desktop does not always see the same `PATH` as your terminal.
- The config file is `%APPDATA%\Claude\claude_desktop_config.json`. Claude
  Desktop from the Microsoft Store keeps it in
  `%LOCALAPPDATA%\Claude-Data\<package name>\claude_desktop_config.json`
  instead. Settings > Developer > Edit Config opens the right one.
- To use an API at another address, set `ASSET_API_URL` in `.env`.

The tools: `list_assets`, `get_asset`, `asset_options`, `create_asset`,
`update_asset`, `delete_asset`, and `list_items`, `get_item`, `add_item`,
`rename_item`, `delete_item` for the three lists. They take the same values
as the API, and the API's error messages come back to Claude word for word.
Edits and deletes need the asset's `version`, as in the web pages.

### Why through the API, and not straight to the services or the database

The MCP server could import `services/` and call it directly, like `api/`
does. It goes through HTTP instead, for these reasons:

- **One door into the data.** Every change, from a page or from Claude,
  passes the same routes, the same JSON checks and the same error handling.
  A rule added to the API later applies to Claude too, with no second copy.
- **Same behaviour as the pages.** Optimistic locking, the 404, 409 and 422
  errors, and the error texts are exactly what a user sees in the browser.
  This makes it a good way to learn the API: Claude is just another client.
- **One process owns the database.** Only the Flask app opens the database. Two
  processes writing the same SQLite file work, but each holds its own
  session and can wait on the other's locks.
- **It can move.** Set `ASSET_API_URL`, and the same MCP server works with
  the app on another computer.

The cost: Flask must be running. If it is not, every tool answers "The
asset app is not answering at ... Start it with: uv run flask run".

The tools give the same answer if Flask is running but sends nothing for 10
seconds. This limit is `timeout=10` in `mcp_server.py`. Flask can still finish
the request after that, so check the data before you try a create, edit or
delete again. [mermaid.md](mermaid.md#the-10-second-timeout), section 26,
explains the details.

Calling `services/` directly would remove that need, and would suit an app
with no web server at all. Writing SQL in the MCP server would skip the
services' rules, and is the one choice to avoid.

## Files

```
app.py          creates the Flask app and registers the two blueprints
asgi.py         for a web host: the Flask app and the MCP server in one process
config.py       the settings, from environment variables and .env
.env.example    the settings to copy to .env
models.py       the tables, as SQLAlchemy classes
database/       the engine and the session, for SQLite or PostgreSQL:
                __init__.py picks sqlite.py or pg.py from DATABASE_URL; each has
                the engine, the triggers and the error codes; errors.py has DBError
services/       the rules: assets.py, lists.py, errors.py (no Flask)
api/            the JSON API at /api
web/            the page routes: each sends an HTML shell
templates/      Jinja templates for those shells, with Alpine.js attributes
static/js/      app.js starts Alpine; assets.js and admin.js are the components,
                api.js calls the API, flash.js keeps the messages
static/vendor/  Alpine.js 3.17.6, kept here so the app works offline
static/         styles.css, and autocomplete.js for the Brand field
schemas.py      Pydantic models for the API's bodies and the table's query string
brands.py       brand suggestions, most used first
mcp_server.py   MCP server for Claude Desktop: its tools call the JSON API
init_db.py      script: creates the tables, the triggers and the default categories
seed.py         script: deletes all data, then adds sample categories, locations, employees and assets
mermaid.md      diagrams of how the app works, and what every file does
changes.md      every change, by commit: the code lines, why and how
CLAUDE.md       instructions for Claude Code, such as keeping changes.md
```

## What is different from pythonasset

- No mypy or type hints, and no CSRF protection.
- The pages need JavaScript: Alpine.js gets all their data from the API.
- Rows are deleted for real. pythonasset only marks them as deleted.
- Each save reads the rows it depends on, then writes. If another request
  changes those rows in between, a foreign key or a trigger refuses
  the write, and the user sees an error. pythonasset does the check and the
  write in one SQL statement.
- Optimistic locking uses SQLAlchemy's built-in version counter
  (`version_id_col`).
