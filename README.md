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

## Pages

- `/`: the asset table. Click the Category or Brand header to sort (A to Z,
  Z to A, then back to ID order). Show 10 or 20 rows per page.
- `/assets/new`, `/assets/<id>/edit`: the asset form. As you type a brand,
  the best match fills in: Tab or Enter keeps it, Backspace removes it. If
  someone else saved the asset after you opened it, you see a message and a
  link to load the latest version.
- `/admin/categories`, `/admin/employees`, `/admin/locations`: add, rename
  and delete. You cannot delete an item that an asset still uses.

## Files

```
app.py          the Flask app: every page
models.py       SQLAlchemy engine, session and tables
init_db.py      script: creates the tables, the triggers and the default categories
seed.py         script: adds sample locations, employees and assets
schemas.py      Pydantic models for the forms and the table's query string
brands.py       brand suggestions, most used first
templates/      Jinja templates
static/         styles.css, and autocomplete.js for the Brand field
mermaid.md      diagrams of how the app works
```

## What is different from pythonasset

- No JSON API, no mypy or type hints, no tests, and no CSRF protection.
- Rows are deleted for real. pythonasset only marks them as deleted.
- Each save reads the rows it depends on, then writes. If another request
  changes those rows in between, a foreign key or a SQLite trigger refuses
  the write, and the user sees an error. pythonasset does the check and the
  write in one SQL statement.
- Optimistic locking uses SQLAlchemy's built-in version counter
  (`version_id_col`).
