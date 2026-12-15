# Asset Management (simple)

A minimal CRUD app for tracking company assets, built with Flask, SQLAlchemy,
Pydantic and SQLite. It is a cut-down version of
[pythonasset](https://github.com/joeysoh-techjdi/pythonasset), with the same
web pages and brand autocomplete.

It is a learning project for getting familiar with Flask, SQLAlchemy and
Pydantic, so it has no security features. Run it on your own computer only.

## Run it

With [uv](https://docs.astral.sh/uv/):

```powershell
uv sync
uv run python init_db.py        # once: creates the database
uv run python seed.py           # optional: sample data (--assets 100 --random-seed N)
uv run flask run --debug        # http://127.0.0.1:5000
```

Or with pip:

```powershell
pip install flask pydantic sqlalchemy
python init_db.py
python seed.py
flask run --debug
```

`init_db.py` creates `assets.sqlite` next to `app.py`, with its tables,
triggers and 5 default categories. Run it before anything else. Running it
again is safe: it keeps the data you have, and adds any missing tables and
triggers. To start again from an empty database, delete
`assets.sqlite` and run `init_db.py` again. To keep the database somewhere
else, set the `DATABASE` environment variable to a file path.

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
                                           └─▶ models.py   the tables (data)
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
| `GET /api/assets`                    | a page of assets: `?sort=&order=&page=&page_size=` |
| `GET /api/assets/options`            | categories, holders and brands for the form  |
| `POST /api/assets`                   | add an asset                                 |
| `GET /api/assets/<id>`               | one asset                                    |
| `PUT /api/assets/<id>`               | edit; the body carries the `version` it read |
| `DELETE /api/assets/<id>?version=N`  | delete, if nobody changed it since version N |
| `GET /api/lists/<list>`              | `<list>` is categories, employees or locations |
| `POST /api/lists/<list>`             | add `{"name": ...}`                          |
| `GET`, `PUT`, `DELETE /api/lists/<list>/<id>` | read, rename, delete               |

Errors come back as `{"errors": {"field": ["message"]}, "conflict": false}`
with status 404, 422 (invalid) or 409 (clashes with the database or with
someone else's change; `conflict` is true for the latter). Flask's own errors
under `/api` (an unknown URL, a wrong method, a crash) use the same shape.

## Files

```
app.py          creates the Flask app and registers the two blueprints
models.py       SQLAlchemy engine, session and tables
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
db_messages.py  the errors the SQLite triggers raise
init_db.py      script: creates the tables, the triggers and the default categories
seed.py         script: adds sample locations, employees and assets
mermaid.md      diagrams of how the app works, and what every file does
changes.md      every change, by commit: the code lines, why and how
CLAUDE.md       instructions for Claude Code, such as keeping changes.md
```

## What is different from pythonasset

- No mypy or type hints, and no CSRF protection.
- The pages need JavaScript: Alpine.js gets all their data from the API.
- Rows are deleted for real. pythonasset only marks them as deleted.
- Each save reads the rows it depends on, then writes. If another request
  changes those rows in between, a foreign key or a SQLite trigger refuses
  the write, and the user sees an error. pythonasset does the check and the
  write in one SQL statement.
- Optimistic locking uses SQLAlchemy's built-in version counter
  (`version_id_col`).
