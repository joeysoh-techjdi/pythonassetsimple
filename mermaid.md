# Asset Management (simple): diagrams

Mermaid diagrams of this app as it is built today. They show how Flask,
SQLAlchemy, Pydantic and Alpine.js work together in it, from the files down
to single requests. GitHub and GitLab show the diagrams directly. VS Code
needs a Mermaid preview extension, such as "Markdown Preview Mermaid Support".

1. [Where each library is used](#1-where-each-library-is-used)
2. [System overview](#2-system-overview)
3. [Layers, and what kind of app this is](#3-layers-and-what-kind-of-app-this-is)
4. [Every file and what it does](#4-every-file-and-what-it-does)
5. [Files and imports](#5-files-and-imports)
6. [Setup and run order](#6-setup-and-run-order)
7. [Data model](#7-data-model)
8. [SQLAlchemy models](#8-sqlalchemy-models)
9. [Pydantic models](#9-pydantic-models)
10. [Service errors](#10-service-errors)
11. [Routes: pages and API](#11-routes-pages-and-api)
12. [Templates and scripts](#12-templates-and-scripts)
13. [How an Alpine component works](#13-how-an-alpine-component-works)
14. [Opening a page, start to finish](#14-opening-a-page-start-to-finish)
15. [From the form to error messages](#15-from-the-form-to-error-messages)
16. [Saving an asset](#16-saving-an-asset)
17. [Adding an asset, then the table](#17-adding-an-asset-then-the-table)
18. [Messages at the top of the page](#18-messages-at-the-top-of-the-page)
19. [Two people edit one asset: optimistic locking](#19-two-people-edit-one-asset-optimistic-locking)
20. [Life of an object in the session](#20-life-of-an-object-in-the-session)
21. [Sorting and paging the asset table](#21-sorting-and-paging-the-asset-table)
22. [Filtering the tables](#22-filtering-the-tables)
23. [Admin pages](#23-admin-pages)
24. [Brand autocomplete](#24-brand-autocomplete)
25. [Sample data: seed.py](#25-sample-data-seedpy)
26. [MCP: from server start to a tool call](#26-mcp-from-server-start-to-a-tool-call)
27. [On a web host: asgi.py](#27-on-a-web-host-asgipy)
    - [A tool call, from Claude to a Flask route](#a-tool-call-from-claude-to-a-flask-route)

## 1. Where each library is used

A map of the project by library. Use it to find the code for a feature you
want to study.

```mermaid
mindmap
  root((pythonassetsimple))
    Flask
      app.py creates the app and registers two blueprints
      api blueprint returns JSON
        errorhandler for ServiceError
        request.get_json and request.args
      web blueprint returns HTML pages
        render_template, redirect, url_for, abort
      teardown_appcontext removes the session
    SQLAlchemy in database/, models.py and services
      engine and scoped_session in database/
      DeclarativeBase and Column
      ForeignKey and relationship
      select, scalars and get
      where, icontains, collate, in_ and or_ for the table filters
      add, delete, commit and rollback
      version_id_col
      IntegrityError and StaleDataError
      create_all in init_db.py
      make_url reads DATABASE_URL in config.py
    SQLite or PostgreSQL in database/
      the URL's scheme picks sqlite.py or pg.py
      each has the engine, the triggers and get_error
      DBError names the errors the same way for both
    Pydantic in schemas.py
      BaseModel
      Annotated and StringConstraints
      Literal and Field
      model_validate
      ValidationError.errors
    Jinja in templates
      extends and block
      macros that write Alpine attributes
      filters: tojson, lower
    Alpine.js in static/js
      x-data components
      x-for, x-text, x-show, x-model
      the debounce modifier on the filter boxes
      bound attributes and event handlers
      a store for the messages
    Plain JavaScript
      fetch in api.js
      sessionStorage in flash.js
      the Popover API for the filter lists
      autocomplete.js
```

## 2. System overview

One Flask process serves three things: the HTML pages, the static files, and
a JSON API under `/api`. The pages arrive with no data in them. Alpine.js
components on each page call the API with `fetch` and draw what it returns.
Everything is kept in one database: a SQLite file, or a PostgreSQL server
when `DATABASE_URL` names one (see [section 7](#7-data-model)). Two terminal commands work on the
database without the web server. Claude Desktop reaches the same API
through `mcp_server.py`, which it starts as a child process.

On a web host, `asgi.py` puts the Flask app and the MCP tools in one process:
see [section 27](#27-on-a-web-host-asgipy).

```mermaid
flowchart LR
    subgraph Browser
        PAGES["HTML pages<br/>asset table, asset form, admin lists"]
        ALPINE["Alpine.js components<br/>static/js/"]
        AUTO["autocomplete.js<br/>brand completion"]
    end
    subgraph Terminal
        INIT["python init_db.py"]
        SEED["python seed.py"]
        RUN["flask run --debug"]
    end
    subgraph App["Flask app: app.py"]
        WEB["web/<br/>page routes"]
        API["api/<br/>JSON routes"]
        SERV["services/<br/>the rules"]
        PYD["Pydantic models<br/>schemas.py"]
        JINJA["Jinja templates<br/>templates/"]
        STATIC["Static files<br/>static/"]
        ORM["SQLAlchemy session and models<br/>database/, models.py"]
    end
    DB[("SQLite file assets.sqlite<br/>or PostgreSQL")]
    CLAUDE["Claude Desktop"]
    MCP["mcp_server.py<br/>MCP tools"]

    CLAUDE -- "MCP over stdin and stdout" --> MCP
    MCP -- "httpx: GET, POST, PUT, DELETE<br/>JSON" --> API
    PAGES -- "GET a page" --> WEB
    WEB -- "render the empty page" --> JINJA
    JINJA -- "HTML" --> PAGES
    PAGES -- "GET /static/..." --> STATIC
    STATIC --> ALPINE
    STATIC --> AUTO
    ALPINE -- "fetch: GET, POST, PUT, DELETE<br/>JSON" --> API
    API -- "calls" --> SERV
    SERV -- "check the input" --> PYD
    SERV -- "read and write rows" --> ORM
    ORM --> DB
    INIT -- "tables and default categories" --> DB
    SEED -- "sample rows" --> ORM
    RUN -- "starts" --> App
```

## 3. Layers, and what kind of app this is

### Four layers

The code is split into four layers. Each layer calls only the one below it.

- **Pages**: `web/` sends each page's HTML, built by Jinja from
  `templates/`, with no data in it. The Alpine.js components in `static/js/`
  then call the API and fill the page in, in the browser. The pages never
  touch the database or the services. `web/` imports only the `LISTS`
  settings from `services/lists.py`, for the admin tabs and labels.
- **API**: `api/` reads the HTTP request, calls one service function, and
  sends back its result as JSON. It never touches the database itself.
- **Services**: `services/` holds the rules: checks (with the Pydantic
  models in `schemas.py`), version numbers, and what each database error
  means. Services take plain values and return plain dicts. They do not
  import Flask, so you could call them from a script or a test without a web
  server.
- **Data**: `models.py` holds the SQLAlchemy tables. `database/` holds the
  engine and the session, for SQLite or PostgreSQL, and names the database
  errors the app looks for.

```mermaid
flowchart TB
    subgraph Pages["Pages: what the user sees"]
        subgraph Server["on the server"]
            WEB["web/__init__.py<br/>page routes"]
            TPL["templates/<br/>Jinja, with Alpine attributes"]
        end
        subgraph Browser["in the browser"]
            JS["static/js/<br/>Alpine components"]
        end
    end
    subgraph API["API: HTTP in, JSON out"]
        APIF["api/<br/>assets.py, lists.py"]
    end
    subgraph Services["Services: the rules"]
        SERV["services/<br/>assets.py, lists.py, errors.py"]
        SCH["schemas.py<br/>Pydantic"]
    end
    subgraph Data["Data: the tables"]
        MOD["models.py, database/<br/>SQLAlchemy"]
    end
    DB[("assets.sqlite")]

    WEB -- "render_template()" --> TPL
    TPL -- "script tags" --> JS
    JS -- "fetch, JSON" --> APIF
    APIF -- "calls a function" --> SERV
    SERV --> SCH
    SERV --> MOD
    MOD --> DB
    WEB -. "LISTS only: tabs and labels" .-> SERV
```

### A multi-page app that draws its data in the browser

Two things decide what kind of web app this is: who picks the page for a
URL, and who fills the data into it. Here **Flask picks the page**, and
**the browser fills in the data**.

| | Server-rendered pages | **This app** | Single-page app (SPA) |
| --- | --- | --- | --- |
| Who picks the page for a URL | Flask | **Flask** (`web/`) | JavaScript, in the browser |
| Who puts the data into the HTML | Jinja, on the server | **Alpine, in the browser** | JavaScript, in the browser |
| What a link, sort or save does | loads a new page | **loads a new page** | JavaScript redraws, no new page |
| What the server sends | HTML with the data | **HTML without data, then JSON** | one HTML page, then JSON |

So it is not a single-page app, which is what "client-side rendering" (CSR)
usually means. Every link, every sort and page change, and every save loads
a whole new page, which starts a new copy of Alpine. That is why a message
for the next page has to travel in `sessionStorage` (section 18).

It is not MVC either. In MVC, one request goes to a controller, which asks
the model for data and picks a view to draw it. Here the page and its data
come in two separate requests, handled by different code (section 14):

```mermaid
flowchart LR
    subgraph R1["Request 1: the page"]
        G1["GET /"] --> W1["web/<br/>calls no service"] --> H1["HTML, no data"]
    end
    subgraph R2["Request 2: the data, sent by Alpine"]
        G2["GET /api/assets"] --> A2["api/"] --> S2["services/"] --> J2["JSON, no HTML"]
    end
    H1 -- "Alpine starts and calls fetch()" --> G2
```

`web/` never asks for data, and `api/` never picks what the user sees. The
code that draws the data and handles clicks is each Alpine component, in the
browser: it holds the page's state and its event handlers together.

## 4. Every file and what it does

Every code file in the project, by folder. The layer column refers to
section 3.

### Python: the Flask app

| File | Layer | What it does | Main names |
| --- | --- | --- | --- |
| `app.py` | | Creates the Flask app, registers the `api` and `web` blueprints, and throws away each request's database session when the request ends. `flask run` finds the `app` object here. | `create_app()`, `app` |
| `config.py` | | The settings. Reads the environment variables, and the `.env` file if there is one. | `DATABASE_URL`, `database_url()`, `ASSET_API_URL`, `PUBLIC_HOST` |
| `asgi.py` | | For a web host: one app with the MCP server at `/mcp` and the Flask app at every other path. uvicorn runs it. | `app` |
| `database/__init__.py` | Data | Reads the scheme of `DATABASE_URL` and imports `sqlite.py` or `pg.py`, then makes the per-request session `db`. The rest of the app imports from here only. | `engine`, `db`, `get_error()`, `DBError`, `TRIGGERS`, `BEFORE_TABLES`, `LIKE_COLLATION`, `BACKEND` |
| `database/errors.py` | Data | The enum `DBError`: the errors the app looks for, the same for both databases. `FOREIGN_KEY` and `UNIQUE`, then the text each trigger raises. | `DBError`, `TRIGGER_ERRORS` |
| `database/sqlite.py` | Data | The SQLite engine, which turns on foreign keys for each connection; the four triggers in SQLite's SQL; and `get_error()`, which turns an SQLite error code (or a trigger's text) into a `DBError`. | `engine`, `get_error()`, `TRIGGERS`, `LIKE_COLLATION` |
| `database/pg.py` | Data | The same names for PostgreSQL: the engine, the triggers as PL/pgSQL functions, `get_error()` from SQLSTATE codes, and the `NOCASE` collation that must exist before the tables (`BEFORE_TABLES`), and the collation the contains filters switch to (`LIKE_COLLATION`). | `engine`, `get_error()`, `TRIGGERS`, `BEFORE_TABLES`, `LIKE_COLLATION` |
| `models.py` | Data | The four tables as classes. Gives `Asset` its version counter for optimistic locking. | `Base`, `Category`, `Employee`, `Location`, `Asset`, `HOLDERS` |
| `schemas.py` | Services | Pydantic models for the data the API receives. They check each field and convert it, such as `"3"` to `3`. | `AssetForm`, `CategoryForm`, `NameForm`, `ListQuery`, `NameQuery` |
| `brands.py` | Services | The list of known brands, and the order the asset form suggests them in: most used first, then A to Z. | `BRANDS`, `ranked_brands()` |
| `services/__init__.py` | Services | Marks `services/` as a package, and says what belongs in it. | |
| `services/errors.py` | Services | The errors a service raises when it cannot do what was asked, each with its HTTP status. Turns Pydantic's errors into `{field: [messages]}`. | `ServiceError`, `NotFound`, `Invalid`, `Conflict`, `validate()`, `form_errors()` |
| `services/filters.py` | Services | Turns one filter box into a SQL condition: contains or exact, ignoring case. Switches the column to `LIKE_COLLATION` first, because PostgreSQL refuses ILIKE on `NOCASE`. | `text_filter()` |
| `services/assets.py` | Services | Everything about assets: one page of the table, filtered, the form's choices, add, edit and delete. Checks that the category and holder exist and that the version matches, and turns database errors into clear messages. | `list_assets()`, `filter_conditions()`, `form_options()`, `get_asset()`, `create_asset()`, `update_asset()`, `delete_asset()`, `asset_dict()`, `load_holders()` |
| `services/lists.py` | Services | The admin lists (categories, employees, locations): list (filtered by name), add, rename and delete. `LISTS` holds what differs between the three. Refuses to delete an item that an asset still uses. | `LISTS`, `ListSpec`, `list_items()`, `get_item()`, `add_item()`, `rename_item()`, `delete_item()`, `assets_using()`, `all_rows()` |
| `api/__init__.py` | API | Creates the `api` blueprint under `/api`. Turns every `ServiceError`, and Flask's own errors under `/api`, into a JSON error response. Reads a request's JSON body, and its query string as a Pydantic model. | `bp`, `service_error()`, `http_error()`, `http_error_messages()`, `HTTP_ERRORS`, `json_body()`, `query_args()` |
| `api/assets.py` | API | The `/api/assets` routes. Each one reads the request and calls one function in `services/assets.py`. | `list_assets()`, `asset_options()`, `create_asset()`, `get_asset()`, `update_asset()`, `delete_asset()` |
| `api/lists.py` | API | The `/api/lists/<list_name>` routes. Each one calls one function in `services/lists.py`. | `list_items()`, `add_item()`, `get_item()`, `rename_item()`, `delete_item()` |
| `mcp_server.py` | Client | The MCP server Claude Desktop starts. Each tool sends one HTTP request to the JSON API with httpx, like the browser does with `fetch`, and turns an API error into a `ToolError` that Claude can read. Not part of the Flask app. | `server`, `client`, `call()`, `error_text()`, the 11 tools |
| `web/__init__.py` | Pages | The page routes. Each one sends a page's HTML with no data in it. Sends a 404 for an admin list that does not exist. | `bp`, `list_assets()`, `new_asset()`, `edit_asset()`, `admin_home()`, `admin_list()`, `admin_rename()` |

### Python: scripts and tests

| File | What it does | Main names |
| --- | --- | --- |
| `init_db.py` | Script, run once: runs `BEFORE_TABLES`, creates the tables and the four triggers from `database/`, and gives a new database the five default categories. Safe to run again. | `init_db()`, `DEFAULT_CATEGORIES` |
| `seed.py` | Script, optional: adds sample locations and employees, then random assets. | `add_sample_data()`, `add_missing()`, `employee_names()`, `LOCATIONS`, `FIRST_NAMES`, `LAST_NAMES`, `CATALOG` |
| `tests/conftest.py` | Points the app at a temporary SQLite file (or `TEST_DATABASE_URL`) before anything imports `database/`, and gives each test a fresh database and a test client. | fixtures `fresh_db`, `client`, `holders` |
| `tests/test_asgi.py` | Runs `asgi.py` with uvicorn on a real port. Tests the pages, the API, an MCP tool call, and the host name check. | fixture `site` and the `test_...` functions |
| `tests/test_assets.py` | Tests the JSON API: add, edit, delete, sort and page, and each error status. Also checks that every page loads. | `post_asset()` and the `test_...` functions |
| `tests/test_mcp_server.py` | Tests the MCP tools against the Flask app in the same process, through `httpx.WSGITransport`: add, edit and delete, a stale version, the API not running, and the tool hints. | fixture `api`, `call_tool()` and the `test_...` functions |
| `tests/test_triggers.py` | Tests the triggers of whichever database the tests use, with plain SQL, without Flask. | `raises()`, `insert_asset()`, `set_holder()` and the `test_...` functions |

### Templates (the pages layer, on the server)

| File | What it does |
| --- | --- |
| `templates/base.html` | The layout every page extends: the header and navigation, the messages from the flash store, and the script tag for `app.js`. |
| `templates/_form.html` | Jinja macros that write Alpine attributes for a field's errors: `invalid()` marks the field invalid, `field_errors()` shows its messages, and `form_errors()` shows errors about the whole form. |
| `templates/assets/list.html` | The asset table, its sort links and its paging buttons. Uses the `assetTable` component. |
| `templates/assets/form.html` | The add and edit asset form. Uses the `assetForm` component, and loads `autocomplete.js` for the Brand field. |
| `templates/admin/list.html` | An admin list's table and its Add form. Uses the `adminList` component. |
| `templates/admin/form.html` | The rename form for a category, employee or location. Uses the `renameForm` component. |
| `templates/admin/_tabs.html` | The Categories, Employees and Locations tabs, built from `LISTS`. |

### JavaScript and CSS (the pages layer, in the browser)

| File | What it does | Main names |
| --- | --- | --- |
| `static/js/app.js` | The one script every page loads. Imports Alpine, registers the components and the flash store, then starts Alpine. | |
| `static/js/api.js` | Calls the JSON API with `fetch`, and reads the errors from a failed call. Never throws: when the server cannot be reached, it returns status 0. | `api()`, `errorsOf()`, `errorText()` |
| `static/js/flash.js` | The messages at the top of the page, as an Alpine store. Keeps a message in `sessionStorage` for the next page. | `flashStore`: `show()`, `next()`, `clear()` |
| `static/js/assets.js` | The Alpine components for the asset pages. | `assetTable()`, `assetForm()` |
| `static/js/admin.js` | The Alpine components for the admin pages. | `adminList()`, `renameForm()` |
| `static/autocomplete.js` | Completes the Brand field as you type, from its `<datalist>`. Works without Alpine. | `bestMatch()`, `enhance()` |
| `static/vendor/alpine-3.17.6.esm.js` | Alpine.js itself, downloaded so the app works offline. Not edited by hand. | `Alpine` |
| `static/styles.css` | All the styles: layout, table, forms, buttons, messages, light and dark colours. Also hides `x-cloak` parts until Alpine has set them up. | |

### Project files

| File | What it does |
| --- | --- |
| `pyproject.toml` | The project's name, its Python version, its packages (Flask, Pydantic, SQLAlchemy, python-dotenv for `.env`, mcp and httpx for the MCP server, a2wsgi, starlette and uvicorn for `asgi.py`, and pytest for development), and pytest's settings. |
| `uv.lock` | The exact package versions `uv sync` installs. Written by uv, not by hand. |
| `.gitignore` | Files git leaves out: the SQLite database, Python caches, the `.venv` folder and `.env`. |
| `.env.example` | The settings with their usual values. Copy it to `.env`. |

## 5. Files and imports

Each arrow points from a file to a file it imports. `database/` imports only
`config.py`, and `models.py` imports nothing from this project, so every other
file can use them. `schemas.py` does
not import `models.py`: the Pydantic models and the SQLAlchemy models are
separate, and `services/assets.py` copies values from one to the other.

`database/` also holds the enum `DBError` (in `errors.py`). It names the
errors the app looks for, and holds the text each trigger raises. The
triggers in `sqlite.py` and `pg.py` are built from it, and
`services/assets.py` compares the result of `get_error()` with it, so all of
them use the same text. Inside `database/`, `__init__.py` imports `errors.py`
and only one of `sqlite.py` or `pg.py`, so SQLite runs without the PostgreSQL
driver ever being imported.

`init_db.py` and `seed.py` are scripts that you run yourself, outside the web
server. They use `database/` and `models.py` directly, and the app does not import them. The
tests in `tests/` (run with `pytest`) import `app.py` and `init_db.py`, and
build a new database in a temporary file for each run.

```mermaid
flowchart TB
    APP["app.py<br/>create_app()"]
    subgraph APIDIR["api/"]
        APII["api/__init__.py<br/>bp, json_body()"]
        APIA["api/assets.py"]
        APIL["api/lists.py"]
    end
    WEB["web/__init__.py<br/>page routes"]
    subgraph Services["services/"]
        SERR["services/errors.py<br/>ServiceError, validate()"]
        SA["services/assets.py"]
        SL["services/lists.py<br/>LISTS"]
        SF["services/filters.py<br/>text_filter()"]
    end
    SCHEMAS["schemas.py<br/>Pydantic models"]
    MODELS["models.py<br/>tables"]
    BRANDS["brands.py<br/>BRANDS, ranked_brands()"]
    DATABASE["database/<br/>engine, db, DBError, get_error(), LIKE_COLLATION<br/>from sqlite.py or pg.py"]
    CONFIG["config.py<br/>settings from .env"]
    MCP["mcp_server.py<br/>MCP tools"]
    ASGI["asgi.py<br/>Flask and MCP in one app"]
    subgraph Scripts["Scripts: python ..."]
        INITPY["init_db.py"]
        SEEDPY["seed.py"]
    end
    subgraph Tests["Tests: pytest"]
        CONF["tests/conftest.py"]
        TESTS["tests/test_assets.py<br/>tests/test_triggers.py"]
    end

    APP --> APII
    APP --> WEB
    APP --> DATABASE
    DATABASE --> CONFIG
    MCP --> CONFIG
    ASGI --> APP
    ASGI --> MCP
    ASGI --> CONFIG
    APII --> SERR
    APII -. "imports its route modules" .-> APIA
    APII -.-> APIL
    APIA --> APII
    APIA --> SCHEMAS
    APIA --> SA
    APIL --> APII
    APIL --> SL
    WEB --> SL
    SA --> SERR
    SA --> SL
    SA --> SCHEMAS
    SA --> MODELS
    SA --> BRANDS
    SA --> DATABASE
    SL --> SERR
    SL --> SCHEMAS
    SL --> MODELS
    SL --> DATABASE
    SA --> SF
    SL --> SF
    SF --> DATABASE
    INITPY --> MODELS
    INITPY --> DATABASE
    SEEDPY --> MODELS
    SEEDPY --> DATABASE
    SEEDPY --> BRANDS
    CONF --> APP
    CONF --> INITPY
    CONF --> MODELS
    CONF --> DATABASE
    TESTS --> MODELS
    TESTS --> DATABASE
```

In the browser, the files load each other through tags and `import`. Every
page loads `app.js`, which imports the rest. The components are registered on
every page, but Alpine only sets up the ones a page names in `x-data`.

```mermaid
flowchart TB
    BASE["templates/base.html"]
    AFORM["templates/assets/form.html"]
    CSS["static/styles.css"]
    APPJS["static/js/app.js"]
    ALP["static/vendor/alpine-3.17.6.esm.js"]
    ASSETS["static/js/assets.js<br/>assetTable, assetForm"]
    ADMIN["static/js/admin.js<br/>adminList, renameForm"]
    FLASH["static/js/flash.js<br/>flashStore"]
    APIJS["static/js/api.js<br/>api(), errorsOf()"]
    AUTO["static/autocomplete.js"]

    BASE -- "link tag" --> CSS
    BASE -- "script type=module" --> APPJS
    AFORM -- "script defer, before app.js" --> AUTO
    APPJS -- import --> ALP
    APPJS -- import --> ASSETS
    APPJS -- import --> ADMIN
    APPJS -- import --> FLASH
    ASSETS -- import --> APIJS
    ADMIN -- import --> APIJS
```

## 6. Setup and run order

Run `init_db.py` once, before anything else. It is safe to run again: it only
adds tables and triggers that are missing and keeps your data. `seed.py` is
optional.

```mermaid
flowchart LR
    SYNC["uv sync<br/>installs Flask, SQLAlchemy, Pydantic"] --> INIT["python init_db.py"]
    INIT --> NEW{"categories table<br/>already there?"}
    NEW -- no --> CREATE["create_all() makes the 4 tables, then the 4 triggers<br/>adds Laptop, Desktop, Monitor, Phone, Printer"]
    NEW -- yes --> KEEP["adds only missing tables and triggers<br/>the data is kept"]
    CREATE --> SEED["python seed.py, optional<br/>20 locations, 1000 employees, 10000 assets"]
    KEEP --> SEED
    SEED --> RUN["flask run --debug<br/>http://127.0.0.1:5000"]
    SYNC -. "init_db.py skipped" .-> ERR["flask run starts and pages load,<br/>but every API call fails: no such table: assets"]
```

## 7. Data model

Every asset has exactly one category. It is held by at most one location
(where it is) or one employee (who has it on loan), or by nobody. The holder
is stored as two columns: `holder_type` says which table `holder_id` points
to, and both are NULL when there is no holder. When `holder_type` is set,
`holder_id` must be the id of an existing row in that table: an employee id
when it is `employee`, a location id when it is `location`. A foreign key can
point to only one table, so the holder has none (dotted lines below). Four
triggers do its job instead. `database/sqlite.py` writes them in SQLite's SQL,
`database/pg.py` as PostgreSQL functions, and `init_db.py` creates the ones
for the database in use:

| Trigger | Fires on | Refuses, with the `DBError` it raises |
| --- | --- | --- |
| `asset_insert_holder_valid` | INSERT into assets | a holder_type that is not employee, location or NULL (`BAD_HOLDER_TYPE`); then a holder that does not exist (`HOLDER_MISSING`) |
| `asset_update_holder_valid` | UPDATE of holder_type or holder_id | a holder_type that is not employee, location or NULL (`BAD_HOLDER_TYPE`); then a holder that does not exist (`HOLDER_MISSING`) |
| `employee_delete_unused` | DELETE from employees | an employee who still has assets (`EMPLOYEE_HAS_ASSETS`) |
| `location_delete_unused` | DELETE from locations | a location that still has assets (`LOCATION_HAS_ASSETS`) |

Every trigger error reaches Python with the same code: SQLite's
`SQLITE_CONSTRAINT_TRIGGER`, or `23000` in PostgreSQL, which the PostgreSQL
triggers set with `RAISE EXCEPTION ... USING ERRCODE`. So `get_error()`
compares the text to tell them apart. SQLite keeps a trigger that already
exists, so a changed text reaches only a new SQLite database. An older one
keeps raising the old text, which no `DBError` matches: delete
`assets.sqlite` and run `init_db.py` again. PostgreSQL uses `CREATE OR
REPLACE`, so running `init_db.py` again updates its triggers.

SQLite lets one connection write at a time, so nothing can change between a
trigger's check and the write. PostgreSQL lets many write at once, so its
holder check locks the holder's row with `FOR KEY SHARE`, as a foreign key
does: a delete of that employee or location waits until the asset is saved,
and then its own trigger sees the asset and refuses.

The services also check first, in `_save()` in `services/assets.py` and
`assets_using()` in `services/lists.py`, to give a clear message. The foreign
key and the triggers catch what changes between the check and the commit.

Names marked NOCASE ignore case: "laptop" and "Laptop" count as the same name,
and sort together. SQLite has the `NOCASE` collation built in. PostgreSQL has
none, so `database/pg.py` creates one with the same name before the tables:
an ICU collation that ignores case (`deterministic = false`).

```mermaid
erDiagram
    CATEGORIES ||--o{ ASSETS : "category_id, foreign key"
    LOCATIONS |o..o{ ASSETS : "holder_id when holder_type is location"
    EMPLOYEES |o..o{ ASSETS : "holder_id when holder_type is employee"
    CATEGORIES {
        integer id PK
        varchar(50) name UK "NOCASE"
    }
    EMPLOYEES {
        integer id PK
        varchar(100) name "two employees can share a name"
    }
    LOCATIONS {
        integer id PK
        varchar(100) name UK "NOCASE"
    }
    ASSETS {
        integer id PK
        varchar(100) serial_number UK "NOCASE"
        integer category_id FK "not null"
        varchar(100) brand "NOCASE, so it sorts ignoring case"
        varchar(500) description "nullable"
        varchar(8) holder_type "employee, location, or null for no holder"
        integer holder_id "null if holder_type is null, else must exist in that type's table (triggers check it)"
        integer version "1 on INSERT, plus 1 on every UPDATE"
    }
```

## 8. SQLAlchemy models

Each table is a Python class that inherits from `Base`. `__tablename__` gives
the table's name in the database; `ForeignKey("categories.id")` and the
triggers use that name, not the class name. Each `Column(...)` becomes a
column in the database. `relationship(Category)` lets you write
`asset.category` instead of a second query. `holder` is a plain Python
`@property`, not a relationship: `holder_type` says which class it is
(Employee or Location) and `holder_id` says which row, so it is drawn with
dotted arrows instead of a foreign key.

`db` is a `scoped_session`: each request gets its own session the first time
it uses `db`, and `app.py` calls `db.remove()` when the request ends. Only the
services use `db`; the API and the pages never do.

```mermaid
classDiagram
    direction LR
    class Base {
        <<DeclarativeBase>>
        +metadata
    }
    class Category {
        +__tablename__: categories
        +id: Integer, primary key
        +name: String 50, NOCASE, unique
    }
    class Employee {
        +__tablename__: employees
        +holder_type: employee, class attribute
        +id: Integer, primary key
        +name: String 100
    }
    class Location {
        +__tablename__: locations
        +holder_type: location, class attribute
        +id: Integer, primary key
        +name: String 100, NOCASE, unique
    }
    class Asset {
        +__tablename__: assets
        +id: Integer, primary key
        +serial_number: String 100, NOCASE, unique
        +category_id: Integer, ForeignKey categories.id
        +brand: String 100, NOCASE
        +description: String 500, nullable
        +holder_type: String 8, nullable
        +holder_id: Integer, nullable
        +version: Integer, version_id_col
        +category: relationship to Category
        +holder() Employee, Location or None
    }
    class db {
        <<scoped_session>>
        +get(Model, id)
        +scalars(statement)
        +add(obj)
        +delete(obj)
        +commit()
        +rollback()
        +remove()
    }
    Base <|-- Category
    Base <|-- Employee
    Base <|-- Location
    Base <|-- Asset
    Asset "*" --> "1" Category : category relationship via category_id, loaded on first use or by selectinload
    Asset "*" ..> "0..1" Employee : holder when holder_type is employee
    Asset "*" ..> "0..1" Location : holder when holder_type is location
    db ..> Base : loads and saves
```

## 9. Pydantic models

A Pydantic model describes the data the API receives. `model_validate()`
turns the values into typed values ("3" becomes 3, spaces are stripped), or
raises `ValidationError`. Pydantic only checks input; SQLAlchemy stores it.
The services call Pydantic through `validate()` in `services/errors.py`, which
turns a `ValidationError` into an `Invalid` error (section 10).

- `AssetForm`: the body of `POST /api/assets` and `PUT /api/assets/<id>`,
  checked by `_save()` in `services/assets.py`.
- `CategoryForm` and `NameForm`: the `{"name": ...}` body of the admin lists'
  add and rename calls.
- `ListQuery`: the asset table's sort, page and filters, from the query
  string of `GET /api/assets`. Bad values give the defaults.
- `NameQuery`: the admin lists' name filter, from the query string of
  `GET /api/lists/<list>`.

The `Annotated` types put the rules for a field in one place, so several
fields can share them.

```mermaid
classDiagram
    direction LR
    class BaseModel {
        <<pydantic>>
        +model_validate(data)$
        +model_dump()
    }
    class AssetForm {
        +serial_number: Name100
        +category_id: int
        +brand: Name100
        +holder: Holder or None, default None
        +description: Description, default empty
        +holder_type() str or None
        +holder_id() int or None
    }
    class CategoryForm {
        +name: Name50
    }
    class NameForm {
        +name: Name100
    }
    class ListQuery {
        +sort: id, brand or category, default id
        +order: asc or desc, default asc
        +page: int, at least 1, default 1
        +page_size: int, 1 to 100, default 20
        +serial_number, category, brand: Filter
        +holder_name, description: Filter
        +serial_number_exact, category_exact: bool
        +brand_exact, holder_name_exact: bool
        +description_exact: bool
        +exact: bool, every filter, default false
    }
    class NameQuery {
        +name: Filter
        +exact: bool, default false
    }
    class Name50 {
        <<Annotated str>>
        strip whitespace
        1 to 50 characters
    }
    class Name100 {
        <<Annotated str>>
        strip whitespace
        1 to 100 characters
    }
    class Description {
        <<Annotated str>>
        strip whitespace
        0 to 500 characters
    }
    class Holder {
        <<Annotated str>>
        employee or location, a colon, digits
    }
    class Filter {
        <<Annotated str>>
        strip whitespace
        0 to 500 characters, empty is no filter
    }
    BaseModel <|-- AssetForm
    BaseModel <|-- CategoryForm
    BaseModel <|-- NameForm
    BaseModel <|-- ListQuery
    BaseModel <|-- NameQuery
    AssetForm ..> Name100
    AssetForm ..> Description
    AssetForm ..> Holder
    CategoryForm ..> Name50
    NameForm ..> Name100
    ListQuery ..> Filter
    NameQuery ..> Filter
```

## 10. Service errors

When a service cannot do what was asked, it raises a `ServiceError`. The
subclass says why, and so which HTTP status the API sends. `errors` holds the
messages by field, the same shape for every error; a message about the whole
form goes under `_form`. `conflict` is true only when someone else changed
the row first, so the page can offer to load the latest version.

The services do not know about HTTP responses. One error handler in
`api/__init__.py` turns any `ServiceError` into JSON, so the API's routes
need no `try` blocks. A second handler, `http_error()`, does the same for
Flask's own errors under `/api`: a URL with no route (404), a wrong method
(405), or a crash (500). They come back in the same shape, so the pages read
every error the same way. Pages outside `/api` keep Flask's HTML error pages.

These errors are not about one field, so each one is three messages under
`_form`: what happened, its possible causes, and who to ask. A form shows
them as three lines; a message at the top of the page joins them into one.

```json
{"errors": {"_form": [
  "The requested item or address was not found (error 404).",
  "Possible causes: the address is mistyped, or the item was deleted.",
  "If the problem continues, please contact the site administrator."
]}, "conflict": false}
```

When the browser cannot reach the server at all, there is no response.
`api()` in `static/js/api.js` then returns status 0, and `errorsOf()` writes
the three messages itself: "The server could not be reached.", its possible
causes, and the same line about the site administrator. It does the same for
an error that arrives without JSON.

```mermaid
classDiagram
    direction LR
    class Exception
    class ServiceError {
        +status = 400
        +errors: dict of field to list of messages
        +conflict: bool
    }
    class NotFound {
        +status = 404
    }
    class Invalid {
        +status = 422
    }
    class Conflict {
        +status = 409
    }
    Exception <|-- ServiceError
    ServiceError <|-- NotFound
    ServiceError <|-- Invalid
    ServiceError <|-- Conflict
```

| Raised as | Status | When | Example `errors` |
| --- | --- | --- | --- |
| `NotFound` | 404 | the asset or item does not exist, or the list name is unknown | `{"_form": ["Asset 9 not found"]}` |
| `Invalid` | 422 | a field fails Pydantic's checks, or the category or holder does not exist (also when the database finds that out at the commit) | `{"brand": ["This field is required."]}` |
| `Conflict` | 409 | the database refuses the change: a duplicate name or serial number, an item still in use | `{"serial_number": ["Serial number 'SN1' is already in use"]}` |
| `Conflict(..., conflict=True)` | 409 | someone else saved the asset first | `{"_form": ["Someone else changed this asset after you opened it."]}` |

```mermaid
flowchart LR
    ROUTE["an API route<br/>calls a service"] --> SERVICE["services/...<br/>raise Invalid(errors)"]
    SERVICE -- "the error passes up<br/>through the route" --> HANDLER["@bp.errorhandler(ServiceError)<br/>service_error(exc) in api/__init__.py"]
    HANDLER --> JSON["exc.status, with the JSON<br/>{errors: exc.errors, conflict: exc.conflict}"]
```

## 11. Routes: pages and API

There are two kinds of route. A page route sends HTML with no data in it. An
API route sends JSON. The pages call the API routes from JavaScript; you can
also call them yourself, for example with `curl`.

The page routes, in `web/__init__.py`:

```mermaid
flowchart LR
    subgraph Assets
        R1["GET /"] --> F1["list_assets()"] --> T1["assets/list.html"]
        R2["GET /assets/new"] --> F2["new_asset()"] --> T2["assets/form.html"]
        R3["GET /assets/#lt;int:asset_id#gt;/edit"] --> F3["edit_asset()"] --> T2
    end
    subgraph Admin
        R5["GET /admin/"] --> F5["admin_home()"] --> X2["redirect to /admin/categories"]
        R6["GET /admin/#lt;list_name#gt;"] --> F6["admin_list()"] --> T3["admin/list.html<br/>or 404 if not in LISTS"]
        R7["GET /admin/#lt;list_name#gt;/#lt;int:item_id#gt;/edit"] --> F7["admin_rename()"] --> T4["admin/form.html"]
    end
```

The API routes, in `api/assets.py` and `api/lists.py`. Each one calls the
service function of the same name.

```mermaid
flowchart LR
    subgraph AssetsAPI["/api/assets"]
        A1["GET /api/assets<br/>?sort, order, page, page_size<br/>serial_number, category, brand,<br/>holder_name, description,<br/>each with its _exact, and exact"] --> S1["list_assets()"] --> J1["200: one page<br/>items, total, page, pages,<br/>and the query as it was used"]
        A2["GET /api/assets/options"] --> S2["form_options()"] --> J2["200: categories, locations,<br/>employees, brands"]
        A3["POST /api/assets"] --> S3["create_asset()"] --> J3["201: the asset<br/>or 409, 422"]
        A4["GET /api/assets/#lt;id#gt;"] --> S4["get_asset()"] --> J4["200: the asset<br/>or 404"]
        A5["PUT /api/assets/#lt;id#gt;<br/>body has version"] --> S5["update_asset()"] --> J5["200: the asset<br/>or 404, 409, 422"]
        A6["DELETE /api/assets/#lt;id#gt;?version=N"] --> S6["delete_asset()"] --> J6["200: the deleted asset<br/>or 404, 409"]
    end
    subgraph ListsAPI["/api/lists/#lt;list_name#gt;"]
        L1["GET ?name, exact"] --> T1["list_items()"] --> K1["200: list settings and items,<br/>name and exact"]
        L2["POST, body name"] --> T2["add_item()"] --> K2["201: the item<br/>or 409, 422"]
        L3["GET /#lt;id#gt;"] --> T3["get_item()"] --> K3["200: the item<br/>or 404"]
        L4["PUT /#lt;id#gt;, body name"] --> T4["rename_item()"] --> K4["200: the item<br/>or 404, 409, 422"]
        L5["DELETE /#lt;id#gt;"] --> T5["delete_item()"] --> K5["200: the deleted item<br/>or 404, 409"]
    end
```

An asset in JSON, as `asset_dict()` in `services/assets.py` makes it:

```json
{
  "id": 7, "serial_number": "LAP-042817", "category_id": 1, "category": "Laptop",
  "brand": "Dell", "description": "", "holder": "employee:3",
  "holder_type": "employee", "holder_name": "Daniel Tan", "version": 2
}
```

## 12. Templates and scripts

Every page extends `base.html`, which draws the header, shows the messages
and loads `app.js`. Each page names its Alpine component in an `x-data`
attribute. `_form.html` holds macros that write the Alpine attributes for a
field's errors. Only the asset form loads `autocomplete.js`, through the
`head` block.

```mermaid
flowchart TB
    BASE["base.html<br/>header, nav, messages, app.js<br/>blocks: title, head, tabs, content"]
    FORMH["_form.html<br/>macros: invalid(), field_errors(), form_errors()"]
    TABS["admin/_tabs.html<br/>Categories, Employees, Locations"]
    LIST["assets/list.html<br/>x-data=assetTable<br/>macro: filter_cell()"]
    AFORM["assets/form.html<br/>x-data=assetForm(asset_id)"]
    ALIST["admin/list.html<br/>x-data=adminList(slug, label)"]
    ARENAME["admin/form.html<br/>x-data=renameForm(slug, id, label)"]
    JS["static/autocomplete.js"]

    LIST -- extends --> BASE
    AFORM -- extends --> BASE
    ALIST -- extends --> BASE
    ARENAME -- extends --> BASE
    AFORM -- import --> FORMH
    ALIST -- import --> FORMH
    ARENAME -- import --> FORMH
    ALIST -- include --> TABS
    ARENAME -- include --> TABS
    AFORM -- "script tag in the head block" --> JS
```

Jinja runs on the server, before the page is sent. Alpine runs in the
browser, after it arrives. A template can use both: Jinja fills in what is
fixed for the page, and Alpine fills in the data.

| Written in the template | Who runs it | Example |
| --- | --- | --- |
| `{{ ... }}`, `{% ... %}` | Jinja, on the server | `{{ spec.title }}`, the admin tabs, `maxlength="{{ spec.max_length }}"` |
| `x-...`, `:attr`, `@event` | Alpine, in the browser | `x-for="asset in items"`, `:href="sortUrl('brand')"`, `@click="remove(asset)"` |
| a macro that writes `x-...` | Jinja writes it, Alpine runs it | `{{ f.field_errors("brand") }}` becomes `<p x-show="errors.brand" x-text="...">` |

## 13. How an Alpine component works

An Alpine component is a function that returns an object. The object's fields
are the data the page shows, and its methods are what the page calls. Alpine
watches the fields: when a method changes one, Alpine updates every part of
the HTML that uses it. No code builds or changes HTML by hand.

```mermaid
flowchart LR
    subgraph Component["assetTable() in static/js/assets.js"]
        DATA["fields<br/>items, total, pages, query, filters,<br/>pickLists, requests, loaded"]
        METHODS["methods<br/>init(), load(), remove(asset),<br/>url(), sortUrl(), ariaSort(),<br/>applyFilters(), clearFilters(), clearBox(), toggleExact(),<br/>loadPickLists(), choices(), placePicker(), choose()"]
    end
    subgraph Page["assets/list.html"]
        XFOR["x-for=asset in items<br/>one table row per asset"]
        XBIND["x-text, :href, :aria-sort, x-show<br/>cell text, links, Loading and empty rows"]
        CLICK["@click=remove(asset)<br/>the Delete button<br/>@input.debounce=applyFilters()<br/>a filter box"]
    end
    API["JSON API"]

    DATA -- "a field changes:<br/>Alpine redraws what uses it" --> XFOR
    DATA --> XBIND
    CLICK -- "calls" --> METHODS
    METHODS -- "api() sends fetch" --> API
    API -- "JSON" --> METHODS
    METHODS -- "set fields" --> DATA
```

The Alpine features this app uses:

| Attribute or name | What it does | Where |
| --- | --- | --- |
| `x-data="assetTable"` | Sets up a component on this element and everything inside it | every page |
| `init()` | A method Alpine calls once when it sets the component up: here it loads the data | every component |
| `x-for` on a `<template>` | Repeats the template's element for each item in a list | table rows, select options |
| `x-text` | Sets an element's text. Text, never HTML, so a name cannot inject a tag | table cells, messages |
| `x-show` | Hides the element while the expression is false | Loading row, error messages |
| `x-model` | Keeps a field and an input in step, both ways | every form field, the filter boxes |
| `:attr`, such as `:href` | Sets an attribute from an expression. `null` leaves it out | links, `aria-invalid`, `aria-sort`, `aria-pressed` on the exact toggles, `:disabled` on Save while `saving` |
| `@event`, such as `@click` | Runs code on an event. `@submit.prevent` also stops the normal form post | buttons, forms |
| `.debounce.300ms` on an `@event` | Waits until the event has stopped for 300 ms, then runs the code once | the filter boxes (section 22) |
| `x-cloak` | Hidden by `styles.css` until Alpine has set the element up | empty-table rows, errors, the Clear button |
| `$store.flash` | Data shared by every component on the page | messages (section 18) |
| `$nextTick()` | Waits until Alpine has updated the HTML | the asset form, before choosing a select's value |
| `x-ref` and `$refs` | `x-ref="filterBox"` names an element; `$refs.filterBox` is that element | the admin list's ×, to put the focus back in the box |

## 14. Opening a page, start to finish

What happens when the browser opens the asset table, sorted by brand, on page
2. It takes two requests: the first gets the page, and the second, sent by
Alpine, gets the data. Every page follows this pattern.

`list_assets()` in `services/assets.py` loads what every row needs in a
fixed number of queries, however many rows there are.
`selectinload(Asset.category)` loads the rows' categories in one more query.
`load_holders()` loads the holders: one query for the employees and one for
the locations, into a dict by `(holder_type, id)`, which it passes to
`asset_dict()`. Without these, each row would send its own SELECTs.

```mermaid
sequenceDiagram
    actor U as User
    participant B as Browser and Alpine
    participant W as web/ page route
    participant A as api/assets.py
    participant SV as services/assets.py
    participant S as db session
    participant D as SQLite

    U->>B: Open /?sort=brand&page=2
    B->>W: GET /?sort=brand&page=2
    W-->>B: assets/list.html: an empty table with a Loading row
    B->>B: load app.js and its imports, then Alpine.start()
    Note over B: Alpine finds x-data="assetTable"<br/>and calls its init(), which calls load()
    B->>A: fetch GET /api/assets?sort=brand&page=2
    A->>A: query_args(ListQuery) gives a ListQuery
    A->>SV: list_assets(query)
    SV->>S: count of assets
    Note over S: the first use of db in this request creates its session
    S->>D: SELECT count(*) FROM assets
    D-->>SV: 35, so there are 2 pages
    SV->>S: select(Asset), sorted, limit, offset
    S->>D: SELECT ... FROM assets ORDER BY brand, id LIMIT 20 OFFSET 20
    Note over S,D: selectinload(Asset.category)
    S->>D: SELECT ... FROM categories WHERE id IN (...)
    SV->>S: load_holders(): the employees and the locations these rows name
    S->>D: SELECT ... FROM employees WHERE id IN (...)
    S->>D: SELECT ... FROM locations WHERE id IN (...)
    SV->>SV: asset_dict(asset, holders) for each row<br/>no more SQL
    SV-->>A: a dict: items, total, page, pages, sort, order, page_size
    A-->>B: 200 OK, Flask sends the dict as JSON
    Note over A,S: the request ends: teardown_appcontext calls db.remove()
    B->>B: load() sets items, total, pages and query
    Note over B: Alpine redraws: x-for adds 15 rows,<br/>the Loading row hides, the paging buttons update
```

## 15. From the form to error messages

`x-model` keeps every field's value in the component's `values`. On submit,
the component sends them as JSON. The service checks them with Pydantic.
When something is wrong, `form_errors()` turns Pydantic's error list into a
dictionary of field name to messages, and the API sends it back with status
422. The component puts it in `errors`, and the macros in `_form.html` show
each message under its field.

```mermaid
flowchart TB
    MODEL["x-model on each field fills values<br/>{serial_number: '  ', category_id: '3', holder: 'location:2', ...}"]
    SAVE["@submit.prevent=save<br/>api('POST', '/api/assets', values)"]
    BODY["json_body() in api/__init__.py<br/>the body must be a JSON object"]
    DROP["validate() in services/errors.py<br/>drops blank strings, so a blank field counts as not sent"]
    VALIDATE["AssetForm.model_validate(values)"]
    OK["An AssetForm object<br/>category_id is now the int 3<br/>the text is stripped"]
    ERR["ValidationError<br/>exc.errors() is a list of dicts<br/>with loc, type and msg"]
    MAP["form_errors(exc)<br/>missing or string_too_short becomes<br/>'This field is required.'"]
    RAISE["raise Invalid(errors)"]
    JSON["service_error() sends 422<br/>{errors: {serial_number: ['This field is required.']}, conflict: false}"]
    COMP["assetForm.save()<br/>this.errors = errorsOf(result)"]
    TPL["assets/form.html<br/>f.field_errors('serial_number'): x-show and x-text on errors.serial_number<br/>f.invalid('serial_number'): :aria-invalid on the input"]

    MODEL --> SAVE --> BODY --> DROP --> VALIDATE
    VALIDATE -- valid --> OK
    VALIDATE -- invalid --> ERR --> MAP --> RAISE --> JSON --> COMP --> TPL
```

## 16. Saving an asset

`_save()` in `services/assets.py` saves both new and edited assets. It runs
the checks in this order and stops at the first one that fails, by raising a
`ServiceError`. The form keeps what the user typed, since nothing reloads the
page. The database also refuses a duplicate serial number, and a category or
holder that someone deleted after the `db.get()` check, so `commit()` can
fail too. `get_error()` from `database/` says what failed: it looks up the
error code (`exc.orig.sqlite_errorcode` in SQLite, `exc.orig.sqlstate` in
PostgreSQL), or the text if a trigger raised it. A missing
category or holder gives the same 422 whether the check or the database found
it, so the user cannot tell the two apart. Any other
`IntegrityError`, such as `BAD_HOLDER_TYPE`, is raised again, so it
shows as a 500 error with its real message.

```mermaid
flowchart TB
    START(["POST /api/assets or PUT /api/assets/7"]) --> EDIT{"editing?"}
    EDIT -- yes --> FIND{"update_asset(): _get(7)<br/>finds the asset?"}
    FIND -- no --> E404["NotFound: 404<br/>'Asset 7 not found'"]
    FIND -- yes --> V
    EDIT -- "no, create_asset()" --> V{"validate(AssetForm, values)<br/>passes?"}
    V -- no --> E422a["Invalid: 422<br/>a message for each bad field"]
    V -- yes --> NEWQ{"editing?"}
    NEWQ -- yes --> VER{"values version<br/>equals asset.version?"}
    VER -- no --> E409a["Conflict, conflict=True: 409<br/>'Someone else changed this asset'"]
    VER -- yes --> REFS
    NEWQ -- no --> REFS{"db.get() finds the category<br/>and the holder, if one was picked?"}
    REFS -- no --> E422b["Invalid: 422<br/>'Category 9 does not exist'<br/>or 'Location 9 does not exist'"]
    REFS -- yes --> COPY["copy the fields into the Asset object<br/>db.add(asset)"]
    COPY --> COMMIT{"db.commit()"}
    COMMIT -- IntegrityError --> CODE{"db.rollback()<br/>which error?"}
    CODE -- "DBError.FOREIGN_KEY" --> E422c["Invalid: 422<br/>'Category 9 does not exist'"]
    CODE -- "DBError.HOLDER_MISSING" --> E422d["Invalid: 422<br/>'Location 9 does not exist'"]
    CODE -- "DBError.UNIQUE" --> E409e["Conflict: 409<br/>the serial number is already in use"]
    CODE -- "anything else" --> E500["raise it again: 500"]
    COMMIT -- StaleDataError --> E409c["db.rollback()<br/>Conflict, conflict=True: 409"]
    COMMIT -- ok --> DONE(["return asset_dict(asset)<br/>201 for a new asset, 200 for an edit"])
```

## 17. Adding an asset, then the table

The form sends the new asset with `fetch`, so the browser does not leave the
page while it saves. `saving` is true from the click until the answer comes,
and the Save button is disabled meanwhile, so a double click sends one
request. Only when the API says it worked does the component move
to the table, with `location.href = "/"`. That is a plain GET, so refreshing
the table never sends the asset again. The success message travels to the
next page in `sessionStorage` (section 18).

```mermaid
sequenceDiagram
    actor U as User
    participant B as Browser and Alpine
    participant F as Flask
    participant SV as services/assets.py
    participant D as SQLite

    U->>B: Fill in the form, click Save
    B->>B: @submit.prevent stops the normal form post, calls save()<br/>saving = true disables the Save button
    B->>F: fetch POST /api/assets, the values as JSON
    F->>SV: create_asset(values)
    SV->>SV: validate with AssetForm, db.get() the category and holder
    SV->>D: INSERT INTO assets (..., version) VALUES (..., 1)
    SV-->>F: asset_dict(asset)
    F-->>B: 201 Created, the asset as JSON
    B->>B: $store.flash.next("Asset SN-1 added.")<br/>writes it to sessionStorage
    B->>F: location.href = "/" sends GET /
    F-->>B: assets/list.html
    B->>B: Alpine starts: the flash store's init() shows the message<br/>and removes it from sessionStorage
    B->>F: fetch GET /api/assets
    F-->>B: 200, the table's rows
    Note over B: Refresh now repeats GET / only.<br/>The message is gone from sessionStorage, so it shows once.
```

If the save fails, nothing moves: the component sets `saving` back to false,
sets `errors` and `conflict` from the JSON, and the form shows the messages
next to what the user typed.

## 18. Messages at the top of the page

The messages live in an Alpine store, `$store.flash`, from
`static/js/flash.js`. `base.html` draws one `<p>` for each message in it with
`x-for`, so any component can add a message and it appears.

A message is shown one of two ways:

- `show()`: now, on this page. Used when the page stays where it is, such as
  after deleting a row or adding an admin item.
- `next()`: on the next page. Used just before moving to another page, such as
  after saving an asset or renaming an item. Moving to another page starts a
  new copy of Alpine with an empty store, so the message is kept in the tab's
  `sessionStorage` on the way.

```mermaid
flowchart LR
    subgraph ThisPage["This page"]
        SHOW["$store.flash.show(message)"] --> MSGS["store.messages"]
        NEXT["$store.flash.next(message)"] --> SS[("sessionStorage<br/>key: flash")]
        MSGS --> BASE["base.html<br/>x-for draws each message"]
    end
    subgraph NextPage["The next page"]
        INIT["flash store init()<br/>when Alpine starts"] --> READ["read the message,<br/>then remove it"]
        READ --> MSGS2["store.messages"] --> BASE2["base.html shows it"]
    end
    SS -- "the tab keeps it<br/>across the page change" --> INIT
```

## 19. Two people edit one asset: optimistic locking

Each asset has a `version` number. The edit form gets it with the asset and
sends it back with the save. `version_id_col` in `models.py` makes SQLAlchemy
add `AND version = <old>` to every UPDATE and DELETE, and raise the version by
1. A save based on an old version is refused, instead of silently overwriting
the other person's change. Delete works the same way, with the version in
the URL: `DELETE /api/assets/7?version=1`.

```mermaid
sequenceDiagram
    actor A as Alice
    actor Bo as Bob
    participant F as Flask and the services
    participant D as SQLite

    A->>F: GET /api/assets/7, from the edit page
    F-->>A: the asset, version 1
    Bo->>F: GET /api/assets/7
    F-->>Bo: the asset, version 1
    A->>F: PUT /api/assets/7, version 1, brand HP
    F->>D: SELECT asset 7: version 1, it matches
    F->>D: UPDATE assets SET brand='HP', version=2 WHERE id=7 AND version=1
    D-->>F: 1 row changed
    F-->>A: 200, the asset with version 2
    Bo->>F: PUT /api/assets/7, version 1, brand Dell
    F->>D: SELECT asset 7: version is now 2
    F-->>Bo: 409, conflict true, "Someone else changed this asset"
    Note over Bo: conflict is true, so the form also shows<br/>a link to load the latest version
    Note over F,D: If Alice's UPDATE lands between Bob's SELECT and his UPDATE,<br/>Bob's UPDATE ... WHERE version=1 changes 0 rows.<br/>SQLAlchemy raises StaleDataError, and Bob gets the same 409.
```

## 20. Life of an object in the session

A SQLAlchemy object moves through these states. Knowing them explains when
SQL is sent: `add()` only plans an INSERT, and `commit()` (or a flush) sends
it.

```mermaid
stateDiagram-v2
    Transient : Transient - exists only in Python
    Pending : Pending - added, not in the database yet
    Persistent : Persistent - has a row and an id
    Deleted : Deleted - the DELETE has been sent
    Detached : Detached - no session any more

    [*] --> Transient : Asset()
    Transient --> Pending : db.add()
    Pending --> Persistent : db.commit() sends the INSERT
    Pending --> Transient : db.rollback(), for example a duplicate serial number
    [*] --> Persistent : db.get() or db.scalars() loads a row
    Persistent --> Persistent : change an attribute, db.commit() sends the UPDATE
    Persistent --> Deleted : db.delete(), then db.commit() sends the DELETE
    Deleted --> Detached : the commit finishes
    Persistent --> Detached : db.remove() at the end of the request
    Detached --> [*]

    note right of Persistent
        After db.commit() every attribute is expired.
        The next read, such as asset.serial_number,
        runs a SELECT to load fresh values.
    end note
```

## 21. Sorting and paging the asset table

Clicking the Brand or Category header cycles through three sort orders.
Clicking a header always goes back to page 1. The links are plain links that
load the page again; `sortUrl()` and `url()` in the `assetTable` component
build them, and leave default values out, so the default table is just `/`.

```mermaid
stateDiagram-v2
    IdOrder : ID order, the default - /
    AtoZ : Brand A to Z - /?sort=brand
    ZtoA : Brand Z to A - /?sort=brand&order=desc

    [*] --> IdOrder
    IdOrder --> AtoZ : click Brand
    AtoZ --> ZtoA : click Brand
    ZtoA --> IdOrder : click Brand

    note right of AtoZ
        Category works the same way.
        Clicking the other header starts
        that column at A to Z.
    end note
```

The filters live in the same query string, and a sort or page link keeps
them (section 22). The component sends the page's query string to the API
unchanged. The API
turns it into a `ListQuery`, and the service turns the `ListQuery` into one
SQL query. Rows with the same brand or category stay in ID order, so no row
shows up on two pages. The API answers with the sort and page it really
used, and the component shows that in the address bar with
`history.replaceState()`, which changes the address without loading the page.

```mermaid
flowchart LR
    URL["/?sort=category&order=desc&page=2&page_size=10"] --> LOAD["assetTable.load()<br/>GET /api/assets + location.search"]
    LOAD --> LQ["query_args() in api/__init__.py<br/>ListQuery: sort='category', order='desc'<br/>page=2, page_size=10"]
    LQ --> SQL["list_assets() in services/assets.py<br/>SELECT assets.* FROM assets<br/>JOIN categories ON categories.id = assets.category_id<br/>ORDER BY categories.name DESC, assets.id<br/>LIMIT 10 OFFSET 10"]
    BAD["/?sort=brand&page=abc"] --> DEF["validation fails for page only, so query_args()<br/>drops page and validates again<br/>the address becomes /?sort=brand"]
    BIG["/?page=99"] --> LAST["page is past the last page:<br/>the service uses the last page and says so<br/>the address becomes /?page=2"]
```

## 22. Filtering the tables

Each column of the asset table except ID has a filter box under its header,
and each admin list has one under Name. A box finds the rows whose value
contains its text, ignoring case: "dell" finds "Dell" and "Dell XPS". The
**exact** toggle beside each box, grey while off and blue while on, makes
that filter match the whole value instead, still ignoring case: "dell" then
finds "Dell" but not "Dell XPS". Pydantic strips the text first, so " dell "
counts as "dell", and an empty box is no filter. Category, Brand and Held by
also have a ▾ button with a list of names to choose from.

The API takes each toggle as `<filter>_exact=true`, such as `brand_exact`.
It also takes `exact=true`, which makes every filter exact at once; the MCP
tools `list_assets` and `list_items` pass that one on.

| Box | Query string | What it looks at |
| --- | --- | --- |
| Serial number | `serial_number` | `assets.serial_number` |
| Category | `category` | `categories.name`, through `assets.category_id` |
| Brand | `brand` | `assets.brand` |
| Held by | `holder_name` | `employees.name` or `locations.name`, through `holder_type` and `holder_id` |
| Description | `description` | `assets.description`; an asset with none never matches |
| Name (admin) | `name` on `/api/lists/<list>` | the list's `name` column |
| exact toggle | `<filter>_exact`, such as `brand_exact`; `exact` on `/api/lists/<list>` | `true`, `1` or `yes`: that filter must match the whole text |
| none | `exact` on `/api/assets` | every filter must match the whole text |

Each query-string name is the name of the field in the asset's JSON that
shows the value, such as `holder_name`. The API's answer repeats the query
as it used it, under the same names: `{"brand": "dell", "brand_exact": true, "exact": false, ...}`.

### From a key press to the table

Typing does not send a request for each key. `x-model` puts each key in
`filters.brand` at once, but `@input.debounce.300ms` calls `applyFilters()`
only when the user has stopped typing for 300 ms. `applyFilters()` puts the
filters in the address with `history.replaceState()`, which does not load
the page again, so the box keeps the focus and Back does not step through
each letter. Then `load()` sends the address's query string to the API, as
it does for sorting and paging (section 21).

```mermaid
sequenceDiagram
    actor U as User
    participant B as assetTable in the browser
    participant A as api/ (Flask)
    participant SV as services/assets.py
    participant D as Database

    U->>B: types d, e, l, l in the Brand box
    Note over B: x-model sets filters.brand at each key.<br/>@input.debounce.300ms waits for a 300 ms pause.
    B->>B: applyFilters(): the address becomes /?brand=dell<br/>by history.replaceState(), and the page goes back to 1
    B->>B: load(): requests goes from 3 to 4, this is load 4
    B->>A: fetch GET /api/assets?brand=dell
    A->>A: query_args(ListQuery) gives brand "dell", exact False
    A->>SV: list_assets(query)
    SV->>SV: filter_conditions(query): one condition, for brand
    SV->>D: SELECT count(*) FROM assets WHERE (brand contains dell)
    SV->>D: SELECT ... FROM assets WHERE (the same) ORDER BY id LIMIT 20
    SV-->>A: items, total, page, pages, and the query: brand "dell" ...
    A-->>B: 200, JSON
    B->>B: 4 is still the newest load: set items, total, pages, query
```

### From a filter to SQL

`filter_conditions()` in `services/assets.py` makes one condition for each
box that has text. `select(...).where(*conditions)` joins them with AND, so
an asset must match every box. With no conditions, `where()` adds no WHERE
at all, so the same code gives the table without filters. The count uses the
same conditions, so `total` and `pages` count only the assets that match. A
filter is exact when its own flag, such as `brand_exact`, or `exact` is true.

```mermaid
flowchart TB
    Q["ListQuery<br/>brand='dell', holder_name='ann', exact=False"] --> FC["filter_conditions(query)<br/>one condition for each box with text"]
    FC --> WHICH{"which box?"}
    WHICH -- "serial_number, brand, description" --> OWN["a column of assets<br/>text_filter(Asset.brand, 'dell', exact)"]
    WHICH -- category --> CAT["a name in categories: a subquery<br/>Asset.category_id.in_(<br/>select(Category.id).where(text_filter(Category.name, ...)))"]
    WHICH -- holder_name --> HOLD["a name in employees or locations<br/>or_(one subquery for each table in HOLDERS,<br/>each with its own holder_type)"]
    OWN --> TF
    CAT --> TF
    HOLD --> TF
    TF{"text_filter()<br/>in services/filters.py<br/>brand_exact or exact?"}
    TF -- "no: contains" --> LIKE["column.collate(LIKE_COLLATION)<br/>.icontains(text, autoescape=True)"]
    TF -- "yes" --> EQ["func.lower(column) == func.lower(text)"]
    LIKE --> SQLITE["SQLite: lower(column COLLATE BINARY) LIKE ...<br/>LIKE_COLLATION from database/sqlite.py"]
    LIKE --> PG["PostgreSQL: column COLLATE default ILIKE ...<br/>LIKE_COLLATION from database/pg.py"]
```

The count for `/?brand=dell&holder_name=ann`, as SQLAlchemy writes it for
SQLite (the spaces are tidied here). `holder_id` alone cannot say which table
it points to, so each subquery is paired with its `holder_type`:

```sql
SELECT count(*) FROM assets
WHERE (lower(assets.brand COLLATE "BINARY") LIKE '%' || lower('dell') || '%' ESCAPE '/')
  AND (assets.holder_type = 'employee' AND assets.holder_id IN (
         SELECT employees.id FROM employees
         WHERE lower(employees.name COLLATE "BINARY") LIKE '%' || lower('ann') || '%' ESCAPE '/')
    OR assets.holder_type = 'location' AND assets.holder_id IN (
         SELECT locations.id FROM locations
         WHERE lower(locations.name COLLATE "BINARY") LIKE '%' || lower('ann') || '%' ESCAPE '/'))
```

On PostgreSQL the same filters are `(assets.brand COLLATE "default") ILIKE
'%' || 'dell' || '%' ESCAPE '/'`, and so on. With `exact=true`, both
databases get `lower(employees.name) = lower('ann')`.

Why the SQL looks like this:

- **`icontains()`** is SQLAlchemy's "contains, ignoring case". Each dialect
  writes it in its own SQL: `lower(...) LIKE lower(...)` for SQLite, `ILIKE`
  for PostgreSQL. `'%' || text || '%'` puts the text between LIKE's
  "anything" wildcards.
- **`autoescape=True`** puts `/` before any `%` or `_` in the text and adds
  `ESCAPE '/'`, so a filter of "50%" finds "50%" and not every value that
  starts with "50".
- **`COLLATE`**. The `NOCASE` collation that `database/pg.py` makes for
  PostgreSQL is nondeterministic, and PostgreSQL refuses ILIKE on it (and,
  before version 18, LIKE). `collate(LIKE_COLLATION)` switches the column to
  `"default"`, the database's own collation, for this comparison only.
  SQLite's LIKE ignores the collation, so `"BINARY"` changes nothing there.
  Each database module sets the name, as it sets the other names that differ
  (section 5).
- **Exact uses `lower()` on both sides**, so it ignores case whatever the
  column's collation: `employees.name` has no `NOCASE`, because two people
  can share a name.
- **A subquery, not a join**, for category and holder. It keeps one row per
  asset, and leaves the join that sorting by category adds (section 21) as
  it is.

### Answers that come back out of order

Each pause in typing sends a load, and the Flask server can answer two
requests at once, so an answer for "de" can arrive after the answer for
"dell". `load()` numbers its requests in the `requests` field and keeps
only the newest answer.

```mermaid
sequenceDiagram
    participant B as assetTable
    participant F as Flask
    B->>F: load 1: GET /api/assets?brand=de
    Note over B: the user types on, then pauses again
    B->>F: load 2: GET /api/assets?brand=dell
    F-->>B: the answer to load 2
    B->>B: requests is 2, so this is the newest: show it
    F-->>B: the answer to load 1, late
    B->>B: requests is 2, not 1: ignore it
```

### What the boxes hold, and what the API used

The component keeps the filters twice:

| Field | Holds | Set by |
| --- | --- | --- |
| `filters` | the text in the boxes, as typed, and the exact toggles (`brand_exact` and so on) | `x-model` at each key, `toggleExact()`, `choose()`; from the API's answer on the first load only |
| `query` | sort, order, page, page_size and the filters with their toggles, as the API used them (stripped) | `load()`, from each answer |

If each answer set the boxes, the answer for "dell " would take the space
away while the user is still typing "dell xps". So the boxes are set from the
answer only once, when the page opens with filters in its address. `url()`
uses the boxes, so the sort and page links keep the filters and toggles. A
toggle goes in the address only while it is on (`brand_exact=true`), as
`url()` leaves out every value that equals its default. "No assets match the
filters." replaces "No assets yet." while `query` has a filter.

### The × inside a box

Each box has a × button at its right end, shown while the box holds text
(`x-show="filters.brand"`). It empties that box only, keeps its exact
toggle, filters at once, and puts the focus back in the box, since the ×
disappears with the text (`clearBox()`; on the admin page, `$refs`). The
box is `position: relative` and the × is `position: absolute` inside it, and
the box's right padding keeps the text from running under the ×. Chrome and
Safari draw their own × in a `type="search"` box; the CSS hides it
(`::-webkit-search-cancel-button`), so every browser shows the same one.
The Clear button under Actions still empties every box and turns every
toggle off.

### The exact toggle

The toggle is a `<button>` with `aria-pressed`. `aria-pressed="true"` tells a
screen reader that the button is on, and the CSS colours the button blue by
the same attribute (`.exact-toggle[aria-pressed='true']`), so the state is
kept in one place. A click runs `toggleExact('brand')`, which flips
`filters.brand_exact` and calls `applyFilters()` at once: there is no typing
to wait for.

### The ▾ lists

The ▾ button beside Category, Brand and Held by opens a list of names. The
list shows the names that contain the box's text, so typing "an" and then
clicking ▾ lists only the names with "an" in them. Clicking a name puts it
in the box and filters at once. The exact toggle stays as it was: with it
on, a chosen name finds that name only.

- **The names** come from `GET /api/assets/options`, the asset form's
  choices, loaded once next to the table (`loadPickLists()`): every category,
  every brand (most used first), and the locations and the employees under
  two headings. A name two employees share is listed once, since the filter
  looks at names.
- **`choices(name)`** filters those names by the box's text and shows at
  most 50, so 1000 employees do not make an endless list. A last line says
  how many more there are.
- **The Popover API.** The list is a `<div popover>`, and the ▾ button has
  `popovertarget` naming it. The browser opens and closes it with no
  JavaScript, closes it on Escape or a click outside, and draws it in the
  top layer, above everything on the page. This matters here: the table sits
  in `.table-wrap`, which scrolls and cuts off what sticks out of it, so a
  list placed inside the header cell would be cut off.
- **`placePicker()`** runs on the popover's `beforetoggle` event, just before
  it opens. A popover is drawn in the middle of the window, so this sets its
  `top`, `left` and `width` from the filter's `getBoundingClientRect()`, and
  moves it left if it would run off the window's right edge.
- **`choose(name, choice)`** sets the box, closes the list with
  `hidePopover()`, puts the focus back in the box, and calls
  `applyFilters()`.

```mermaid
flowchart LR
    TYPE["box: 'an'"] --> BTN["click ▾<br/>popovertarget=pick-holder_name"]
    BTN --> BT["beforetoggle<br/>placePicker(): top, left, width<br/>from the filter's position"]
    BT --> OPEN["the list opens in the top layer<br/>choices('holder_name'):<br/>Locations, Employees with 'an',<br/>at most 50"]
    OPEN -- "click a name" --> CHOOSE["choose(): the box gets the name,<br/>hidePopover(), focus the box"]
    CHOOSE --> APPLY["applyFilters()<br/>/?holder_name=Aisha+Tan"]
    OPEN -- "Escape or a click outside" --> CLOSE["the browser closes it<br/>the box keeps its text"]
```

### The admin lists

The admin list's box works the same way, with less: one box, `filter`, and
its toggle, `exact`. `load()` sends them as `?name=...&exact=...` to
`GET /api/lists/<list>`. There is no ▾ list: the table below already is the
list. `URLSearchParams`
encodes the text, so a name with spaces or `&` arrives as typed. The list is
not paged and its filter is not kept in the address. `list_items()` in
`services/lists.py` gives `text_filter()` the model's `name` column, and
`all_rows(model, *conditions)` adds the condition to its query.

```mermaid
flowchart LR
    BOX["Name box and exact toggle<br/>x-model=filter<br/>@input.debounce.300ms=load()"] --> GET["GET /api/lists/employees<br/>?name=ann&exact=false"]
    GET --> NQ["query_args(NameQuery)<br/>name='ann', exact=False"]
    NQ --> LI["list_items()<br/>text_filter(Employee.name, 'ann')"]
    LI --> ROWS["all_rows(Employee, condition)<br/>WHERE name contains 'ann'<br/>ORDER BY lower(name), id"]
    ROWS --> JSON["200: list, items, name, exact"]
```

## 23. Admin pages

The categories, employees and locations pages share one set of page routes,
API routes and service functions. The `LISTS` dictionary in
`services/lists.py` holds what differs between them: the SQLAlchemy model,
the Pydantic form, the labels and the maximum length. The page routes use it
for the tabs, the titles, the input's `maxlength`, and a 404 for an unknown
list. The services use it for the model and the form. A duplicate category or
location name makes `commit()` raise `IntegrityError`, which shows "already
exists" under the field. The Name filter box above the rows works as the
asset table's filters do (section 22).

```mermaid
flowchart TB
    URL["/admin/#lt;list_name#gt; or /api/lists/#lt;list_name#gt;"] --> SPEC{"a key in LISTS?"}
    SPEC -- no --> NF["page: abort(404)<br/>API: NotFound, 404"]
    SPEC -- categories --> C["ListSpec<br/>model Category, form CategoryForm<br/>up to 50 characters"]
    SPEC -- employees --> E["ListSpec<br/>model Employee, form NameForm<br/>up to 100 characters"]
    SPEC -- locations --> L["ListSpec<br/>model Location, form NameForm<br/>up to 100 characters"]
    C --> SHARED
    E --> SHARED
    L --> SHARED
    SHARED["The same code for every list<br/>pages: admin_list, admin_rename<br/>services: list_items, add_item, rename_item, delete_item"]
```

An item that an asset still uses cannot be deleted. `assets_using()` counts
those assets first. If another request adds an asset between the count and
the commit, the database refuses the DELETE: the foreign key for a category,
a trigger for an employee or a location. Either way the page stays where it
is: the component shows the message and loads the list again.

```mermaid
flowchart LR
    CLICK["Delete button<br/>adminList.remove(item)"] --> CONFIRM{"confirm()"}
    CONFIRM -- cancel --> STAY["nothing happens"]
    CONFIRM -- ok --> DEL["DELETE /api/lists/locations/3<br/>delete_item()"]
    DEL --> GET{"db.get(Location, 3)"}
    GET -- None --> NF["NotFound, 404<br/>Location 3 not found"]
    GET -- found --> COUNT{"assets_using(item)<br/>SELECT count(*) FROM assets<br/>WHERE holder_type='location'<br/>AND holder_id=3"}
    COUNT -- "1 or more" --> REFUSE["Conflict, 409<br/>Location 'Warehouse' still has 4 assets.<br/>Move or delete them first."]
    COUNT -- 0 --> COMMIT{"db.delete(item)<br/>db.commit()"}
    COMMIT -- ok --> GO["200<br/>the page shows: Location 'Warehouse' deleted."]
    COMMIT -- "IntegrityError<br/>location_delete_unused" --> RACE["db.rollback()<br/>Conflict, 409: an asset now uses it"]
    NF --> SHOWERR["$store.flash.show(the message, error)"]
    REFUSE --> SHOWERR
    RACE --> SHOWERR
    GO --> RELOAD["load() gets the list again"]
    SHOWERR --> RELOAD
```

## 24. Brand autocomplete

The server decides the order of the suggestions: the most used brands first,
then A to Z. The asset form gets them from the API and Alpine puts them in
the `<datalist>`. `autocomplete.js` then completes what you type with the
first suggestion that starts with it. Any other brand can still be typed and
saved.

```mermaid
flowchart LR
    Q["SELECT brand, count(*)<br/>FROM assets GROUP BY brand"] --> R["ranked_brands(usage)<br/>in brands.py"]
    B["BRANDS in brands.py<br/>117 names"] --> R
    R --> O["form_options() in services/assets.py<br/>most used first, then A to Z ignoring case"]
    O --> API["GET /api/assets/options<br/>brands, with the categories and holders"]
    API --> DL["assetForm.options.brands<br/>x-for fills the #lt;datalist#gt;"]
    DL --> JS["autocomplete.js bestMatch():<br/>an exact match ignoring case,<br/>else the first option that starts with the text"]
```

`autocomplete.js` and Alpine's `x-model` both listen for the Brand field's
`input` event, and the order matters. `autocomplete.js` must change the text
first, so that `x-model` then reads the completed brand, not only the letters
typed. So `base.html` puts each page's own scripts before `app.js`, which
starts Alpine. When Escape puts back the typed letters, setting the text
sends no event, so `autocomplete.js` sends an `input` event itself, to keep
`x-model` in step.

In the browser, the Brand field works like this. For example, typing "le"
shows "Lenovo", with "novo" selected.

```mermaid
stateDiagram-v2
    Typing : Typing - no completion shown
    Completing : Completing - the rest of the best match is filled in and selected

    [*] --> Typing
    Typing --> Completing : type a letter, and a suggestion starts with the text
    Completing --> Completing : type the next letter, it completes again
    Completing --> Typing : Backspace or Delete removes the added letters
    Completing --> Typing : Escape puts back what was typed and sends an input event
    Completing --> Typing : Tab, Right arrow or Enter keeps the completion
```

## 25. Sample data: seed.py

`seed.py` is a script that you run yourself, like `init_db.py`. The web
server is not involved: the script uses the SQLAlchemy session from
`database/` directly, not the services. Its `if __name__ == "__main__":`
block reads the options with `argparse`, then calls `add_sample_data()`.
It deletes everything first: `reset_database()` drops every table and runs
`init_db()`, which makes them again with the triggers and the default
categories. The employee names come from a shuffle with a fixed seed, so
they are the same on every run. With `--random-seed`, it makes the same
assets each time. The assets go in with one bulk `insert(Asset)`, so 10000
take under a second.

```mermaid
flowchart TB
    CMD["python seed.py --employees 1000 --assets 10000 --random-seed 1"] --> SC["the __main__ block in seed.py<br/>argparse reads --employees, --assets and --random-seed"]
    SC --> ADD["add_sample_data(1000, 10000, 1)"]
    ADD --> RESET["reset_database()<br/>drop_all(), then init_db():<br/>empty tables and the default categories"]
    RESET --> M1["db.add_all(): SAMPLE_CATEGORIES, LOCATIONS,<br/>employee_names(1000): the look-alikes first"]
    M1 --> FL["db.flush()<br/>sends the INSERTs, so the queries below see the new rows"]
    FL --> LOOP{"another asset<br/>to make?"}
    LOOP -- yes --> CAT["pick a random category"]
    CAT --> BR["a brand and model from CATALOG,<br/>or any brand from BRANDS"]
    BR --> HOLD["about 1 in 3: an employee<br/>otherwise: a location"]
    HOLD --> SER["a serial number like LAP-042817<br/>try again until it is unused"]
    SER --> ADDA["rows.append({...})<br/>a plain dict, not an Asset object"]
    ADDA --> LOOP
    LOOP -- no --> LOOK["add_lookalikes(rows, holders)<br/>the first rows: one for each look-alike holder<br/>the last 10 rows: twins with -B after the serial"]
    LOOK --> BULK["db.execute(insert(Asset), rows)<br/>one INSERT run with every row"]
    BULK --> COMMIT["db.commit()<br/>one transaction for everything"]
```

### Look-alikes, for testing the filters

Some sample values contain another value of the same column. A filter that
contains "HQ Floor 1" finds "HQ Floor 10" and "HQ Floor 11" too; with its
exact toggle on (`holder_name_exact=true`), it finds "HQ Floor 1" only
(section 22). Each column has some, so an AI agent using the MCP tools can
be tested on when it asks for `exact`.

| Column | Look-alikes | Where in seed.py |
| --- | --- | --- |
| Serial number | `LAP-123456` and `LAP-123456-B` | `SERIAL_TWINS`: 10 assets get a twin |
| Category | Laptop Bag, Desk Phone, Monitor Arm contain Laptop, Phone, Monitor | `SAMPLE_CATEGORIES`, with their own `CATALOG` entries |
| Brand | Poly and Polycom | the desk phones in `CATALOG` |
| Held by | HQ Floor 1, 10, 11; Warehouse, Warehouse Annex; Ana Lee, Hana Lee, Ana Leeson; Sam Tan, Sam Tanaka | `LOCATIONS`, `LOOKALIKE_LOCATIONS`, `LOOKALIKE_EMPLOYEES` |
| Description | XPS 13 Plus, iPhone 15 Pro, Galaxy S24 Ultra contain XPS 13, iPhone 15, Galaxy S24 | `CATALOG` |

Most of these appear by chance among 10000 random assets. Two are not left
to chance, which is what `add_lookalikes()` is for. With 1000 employees, a
given employee holds about 3 assets and may hold none, so each look-alike
holder gets the first rows. And no random serial number contains another,
because they all have the same length, so the last `SERIAL_TWINS` rows
become copies of the first ones with `-B` after the serial number. A
multi-word category takes its serial prefix from each word
(`serial_prefix()`: "Laptop Bag" gives `LBA`), so its serial numbers do not
start like a laptop's `LAP`.

## 26. MCP: from server start to a tool call

`mcp_server.py` gives Claude 11 tools. Claude does not know them in advance:
the harness asks the server for them each time it connects.
This is called discovery. Three parties take part:

- **The model** (Claude) reads text and picks a tool. It never talks to the
  server itself.
- **The harness** is the program around the model, such as Claude Desktop or
  Claude Code. It starts the server, asks for its tools, shows them to the
  model, and sends the calls the model asks for. MCP calls it the client.
- **The server** (`mcp_server.py`) describes its tools and runs them.

The harness and the server send each other JSON-RPC messages, one per line,
over the server's stdin and stdout. A request has an `id`, and its answer has
the same `id`. A message with no `id` is a notification, and gets no answer.

### The steps

| Step | Who starts it | Message | What happens |
| --- | --- | --- | --- |
| 1. Start | Harness | none | It runs the command in its config file. Python runs `mcp_server.py`, and each `@server.tool()` builds one tool's schema. Then `server.run()` waits for messages on stdin. |
| 2. Handshake | Harness | `initialize`, then `notifications/initialized` | The two agree on a protocol version. The server sends its name, what it can do, and its `instructions`. The harness keeps the instructions. |
| 3. Discovery | Harness | `tools/list` | The server sends every tool as JSON, made by Pydantic: name, docstring, input schema and hints. The harness keeps the list. |
| 4. Inference | Harness | a request to the model, not MCP | The model gets the instructions and the tools from the harness's copy, and the user's question. It answers with a tool name and arguments. |
| 5. Call | Harness | `tools/call` | The SDK checks the arguments and runs the function, which calls the JSON API. |
| 6. Inference again | Harness | a request to the model, not MCP | The model reads the result, then answers the user or asks for another call. |

Steps 1 to 3 happen once, when the harness connects. Steps 4 to 6 repeat for
each question, with no new `tools/list`.

```mermaid
sequenceDiagram
    actor U as User
    participant M as Claude, the model
    participant C as Harness, such as Claude Desktop
    participant S as mcp_server.py
    participant A as Flask API

    rect rgba(128, 128, 128, 0.12)
        Note over C,S: 1. Start
        C->>S: run the command from the config file
        Note right of S: Pydantic builds a JSON Schema from<br/>each tool's type hints,<br/>then server.run() reads stdin
    end
    rect rgba(128, 128, 128, 0.12)
        Note over C,S: 2. Handshake
        C->>S: initialize: protocolVersion, capabilities, clientInfo
        S-->>C: protocolVersion, capabilities, serverInfo, instructions
        Note over C: keeps the instructions
        C-)S: notifications/initialized
    end
    rect rgba(128, 128, 128, 0.12)
        Note over C,S: 3. Discovery
        C->>S: tools/list
        Note right of S: Pydantic turns the Tool objects<br/>into JSON: model_dump(), then<br/>model_dump_json()
        S-->>C: 11 tools: name, description (the docstring),<br/>inputSchema, annotations
        Note over C: keeps the tool list, docstrings included
    end
    U->>C: "Add a Dell laptop, serial SN1"
    rect rgba(128, 128, 128, 0.12)
        Note over M,C: 4. Inference
        Note over C: reads its own copy,<br/>sends nothing to the server
        C->>M: instructions, tools with their docstrings,<br/>and the question
        M-->>C: tool_use: create_asset, with its arguments
    end
    rect rgba(128, 128, 128, 0.12)
        Note over C,A: 5. Call
        C->>S: tools/call: create_asset, with its arguments
        Note right of S: Pydantic checks the arguments
        S->>A: POST /api/assets
        Note over S,A: waits up to 10 seconds for Flask,<br/>then gives up with isError: true
        A-->>S: 201, the new asset as JSON
        S-->>C: content: the JSON as text, isError: false
    end
    rect rgba(128, 128, 128, 0.12)
        Note over M,C: 6. Inference again
        C->>M: the same instructions and tools again,<br/>the question, the tool_use<br/>and the tool_result
        Note over M: the part that did not change<br/>can come from the prompt cache
        M-->>C: "Added SN1, a Dell laptop."
    end
    C-->>U: the answer
    Note over U,S: The next question starts at step 4. The harness still has its copy.
```

To fill in `category_id`, the model would first call `asset_options`, to find
the id of "Laptop". The diagram leaves that call out. It is one more round of
steps 4 and 5.

### The handshake

These are the real messages, with the `instructions` text cut short:

```text
harness: {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "demo", "version": "1"}}}

server:  {"jsonrpc": "2.0", "id": 0, "result": {
            "protocolVersion": "2025-11-25",
            "capabilities": {"prompts": {"listChanged": false},
                             "resources": {"listChanged": false, "subscribe": false},
                             "tools": {"listChanged": false}},
            "serverInfo": {"name": "assets", "version": ""},
            "instructions": "A register of company assets (laptops, ..."}}

harness: {"jsonrpc": "2.0", "method": "notifications/initialized"}
```

`name` and `instructions` are the values given to `MCPServer(...)`. The harness
can show the instructions to the model, so they hold what no single tool can
say, such as "first read it with get_asset and pass its version".

If the harness sends `tools/list` before `initialize`, the server answers with
error -32602, "Invalid request parameters".

Protocol version 2026-07-28 has no handshake. The harness can send
`server/discover` to get the same instructions, or go straight to
`tools/list`. The SDK used here (`mcp` 2.3.0) supports both ways, and the first
message decides which one the connection uses. The tools are the same.

### How the SDK uses Pydantic

`mcp_server.py` never imports Pydantic. The MCP Python SDK (the `mcp` package)
uses it for three jobs.

**1. At start, it builds the schemas.** `@server.tool()` runs when Python loads
the file. It reads the function's signature and uses Pydantic's
`create_model()` to make a model class from it, with one field for each
parameter. It is the same kind of class as `AssetForm` in `schemas.py`, but
made by code. Pydantic's `model_json_schema()` then describes that class as
JSON Schema, a standard way to say which JSON is valid. The server keeps the
class and the schema.

**2. For `tools/list`, it turns the tools into JSON.** Every MCP message is a
Pydantic model too, from the `mcp_types` package. This is the SDK's code,
shortened:

```python
# mcp/server/mcpserver/server.py: one Tool for each function
result = ListToolsResult(tools=[
    Tool(name=info.name, description=info.description,   # the docstring
         input_schema=info.parameters,                   # from model_json_schema()
         annotations=info.annotations)
    for info in tools
])

# mcp/server/runner.py: the Pydantic objects become a dict
data = result.model_dump(by_alias=True, mode="json", exclude_none=True)

# mcp/server/stdio.py: the whole message becomes one line of JSON on stdout
message = JSONRPCResponse(jsonrpc="2.0", id=1, result=data)
line = message.model_dump_json(by_alias=True, exclude_unset=True)
```

- `by_alias=True` changes the names. Python code says `input_schema`, and MCP
  says `inputSchema`. The base class of the models has
  `alias_generator=to_camel`, which makes the second name from the first.
- `mode="json"` leaves only values that JSON can hold.
- `exclude_none=True` leaves out the fields that are not set, such as `title`,
  `icons` and `outputSchema`.

Between the two steps, the SDK checks the dict against the Pydantic model for
the protocol version in use, and drops the fields that version does not have.

**3. For `tools/call`, it checks the arguments.** `model_validate()` runs on the
class from job 1, before your function does.

So one function signature tells the model what to send, and also checks what
arrives. The two cannot disagree.

### What the harness keeps

The harness asks for the `instructions` and the tool list once, and keeps both
in its memory while it is connected. The docstrings are in that copy, as each
tool's `description`. The server is not asked again when the user sends a
question.

The Claude API remembers nothing between requests. So the harness builds each
request from its copy:

| From `mcp_server.py` | Arrives in | Where the model usually sees it |
| --- | --- | --- |
| `instructions=` in `MCPServer(...)` | the `initialize` answer | the system prompt |
| each function's docstring | `tools/list`, as `description` | `tools`, as `description` |
| each function's type hints | `tools/list`, as `inputSchema` | `tools`, as `input_schema` |

There is a second cache, in the Claude API. It is called **prompt caching**, and
the harness turns it on in its requests. The API stores the start of a request,
in the order tools, system prompt, messages. If the next request starts the same
way, the API reads that part from the cache, which costs less. The cache lasts 5
minutes by default, and each use starts the 5 minutes again. A change to one
docstring changes the start of the request, so nothing after it can be reused.

Harnesses differ in what they send:

- **Claude Code** loads the `instructions` and the tool names when a session
  starts. By default, it gives the model a tool's docstring and schema only when
  the model searches for that tool. It cuts off `instructions` after 4,096
  characters.
- **Claude Desktop**: the MCP documentation does not say how it uses
  `instructions`. MCP lets each harness decide.

What this means when you edit `mcp_server.py`: the running server and the
harness both still have the old text. Restart the server (quit Claude Desktop
and open it again) to send the new one. The server does not announce changes:
its handshake says `"listChanged": false`.

### Example: create_asset in tools/list

The code:

```python
@server.tool(annotations=ADD)
def create_asset(
    serial_number: str,
    category_id: int,
    brand: str,
    holder: str | None = None,
    description: str = "",
) -> dict:
    """Adds an asset. holder is 'employee:<id>', 'location:<id>' or null for no
    holder. Serial numbers are unique, ignoring case."""
```

What the SDK sends for it. The other 10 tools are left out:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "tools": [
      {
        "name": "create_asset",
        "description": "Adds an asset. holder is 'employee:<id>', 'location:<id>' or null for no\n    holder. Serial numbers are unique, ignoring case.",
        "inputSchema": {
          "title": "create_assetArguments",
          "type": "object",
          "properties": {
            "serial_number": {"title": "Serial Number", "type": "string"},
            "category_id": {"title": "Category Id", "type": "integer"},
            "brand": {"title": "Brand", "type": "string"},
            "holder": {
              "title": "Holder",
              "anyOf": [{"type": "string"}, {"type": "null"}],
              "default": null
            },
            "description": {"title": "Description", "type": "string", "default": ""}
          },
          "required": ["serial_number", "category_id", "brand"]
        },
        "annotations": {"readOnlyHint": false, "destructiveHint": false}
      }
    ]
  }
}
```

How each part of the Python code becomes JSON Schema:

| In the function | In the tool list |
| --- | --- |
| `category_id: int` | `"type": "integer"` |
| `holder: str \| None` | `"anyOf": [{"type": "string"}, {"type": "null"}]` |
| a parameter with no default | its name is in `required` |
| `description: str = ""` | `"default": ""`, and not in `required` |
| `list_name: Literal["categories", "employees", "locations"]` (in `list_items`) | `"enum": ["categories", "employees", "locations"]` |
| the docstring | `description` |
| `annotations=ADD` | `annotations`: hints for the harness, such as when to ask the user first |
| `-> dict` | nothing: a plain `dict` does not say which keys it has, so there is no `outputSchema` |

The schema can only say what the type hints say. It does not say that `holder`
must look like `employee:3`. The docstring tells the model that, and the API
checks it.

### From the tool list to a call

The model sees the tools as part of its input. It answers with a `tool_use`
block, and the harness turns it into a `tools/call`:

```text
model:   {"type": "tool_use", "id": "toolu_...", "name": "create_asset",
          "input": {"serial_number": "SN1", "category_id": 1, "brand": "Dell"}}

harness: {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "create_asset",
            "arguments": {"serial_number": "SN1", "category_id": 1, "brand": "Dell"}}}

server:  {"jsonrpc": "2.0", "id": 2, "result": {
            "content": [{"type": "text", "text": "{\n  \"brand\": \"Dell\", ... \"version\": 1\n}"}],
            "isError": false}}
```

The arguments are checked twice. The SDK checks their types against the model
it made from the signature. Then the API checks the rules, such as whether
category 99 exists. Either way, a mistake comes back as a normal result with
`isError: true` and a text that the model can read, so it can correct itself
and try again. The same happens when Flask is not running: the text then says
how to start it.

### The 10-second timeout

`mcp_server.py` sends its requests to Flask with one shared `httpx.Client`:

```python
client = httpx.Client(base_url=ASSET_API_URL, timeout=10)
```

If Flask sends nothing for 10 seconds, httpx stops waiting and raises
`httpx.TimeoutException`. That is a kind of `httpx.TransportError`, so `call()`
catches it together with "Flask is not running", and Claude gets the same text
for both:

```text
The asset app is not answering at http://127.0.0.1:5000/api. Start it with: uv run flask run
```

| What happens | What the tool call does |
| --- | --- |
| Flask is not running | fails without waiting for the 10 seconds |
| Flask is running, but sends nothing for 10 seconds (for example, it is stopped at a breakpoint) | fails after 10 seconds, with the same text |
| Flask sends its answer slowly, with no gap of 10 seconds | works, even if the whole answer takes longer than 10 seconds |

The limit is on each wait, not on the whole call: each time data arrives, the 10
seconds start again. Connecting to Flask has its own limit of 10 seconds.

**A timeout does not undo the request.** Only the MCP server stops waiting.
Flask can still finish the work and save the change. So after a timeout on a
create, edit or delete, read the data again before you retry. Two rules limit
the harm if Claude retries anyway: serial numbers are unique, so a second
`create_asset` gets a 409 error, and so does an edit that uses an old version
(section 19).

This timeout covers only the step from `mcp_server.py` to Flask. How long the
harness waits for `mcp_server.py` is the harness's own setting.

This timeout does not apply on a web host, where `asgi.py` calls Flask without
a network (section 27).

## 27. On a web host: asgi.py

A web host gives the app one port, so one process must answer for both Flask and
MCP. They use different interfaces:

- **WSGI** is what Flask speaks: one function call for each request, in a
  thread, which returns the whole answer.
- **ASGI** is what the MCP library's HTTP server speaks: async functions that
  can keep a connection open and send messages over time.

uvicorn is an ASGI server. `a2wsgi` wraps the Flask app so that it looks like an
ASGI app, and runs each Flask request in a thread.

```mermaid
flowchart LR
    BROWSER["Browser"]
    AGENT["MCP client"]
    subgraph Process["One process: uvicorn asgi:app"]
        ROUTER{"path"}
        HOST{"Host header<br/>allowed?"}
        TOOLS["mcp_server.py<br/>the 11 tools"]
        WRAP["a2wsgi<br/>WSGIMiddleware"]
        FLASK["Flask app<br/>web/ and api/"]
    end
    DB[("SQLite file or PostgreSQL")]

    BROWSER -- "/, /assets/new, /api/..." --> ROUTER
    AGENT -- "/mcp" --> ROUTER
    ROUTER -- "/mcp" --> HOST
    HOST -- yes --> TOOLS
    HOST -- no --> REFUSED["421 Invalid Host header"]
    ROUTER -- "any other path" --> WRAP
    WRAP --> FLASK
    TOOLS -- "httpx.WSGITransport<br/>no network" --> FLASK
    FLASK --> DB
```

The tools still send HTTP requests to `/api`, but `asgi.py` gives `mcp_server.py`
an `httpx.Client` that passes them straight to the Flask app. So the same routes
and checks run, and the process needs no address for itself.

The host name check stops a web page on another site from reaching the MCP
server through a visitor's browser. It is not a login. `PUBLIC_HOST` sets the
name that is allowed.

### A tool call, from Claude to a Flask route

This follows one `create_asset` call on the web host, from the moment Claude
sends it to the moment the answer comes back. Two kinds of HTTP take part:

- **Outside HTTP**: real bytes over a real network, from Claude's harness to
  uvicorn.
- **Inside HTTP**: `httpx` objects that look like an HTTP request but never
  become bytes. They go from `mcp_server.py` to Flask by a function call.

Each step links to the lines that do it. Click a link to open the file at that
line. The library files are in `.venv/Lib/site-packages/`, so their links work
on this computer, not on GitHub. The line numbers are for the versions
installed here: uvicorn 0.57, Starlette 1.10, mcp 2.3, httpx 0.29, Flask 3.1
and Werkzeug 3.1. After an upgrade they can move.

#### Where each step happens

| Step | What happens | Where it starts |
| --- | --- | --- |
| 0 | uvicorn imports `asgi.py`, which builds the routes and replaces the client | [`asgi.py:24`](asgi.py#L24) |
| 1 | Claude's harness sends the POST | (claude.ai, not in this project) |
| 2 | uvicorn parses the bytes into a `scope` and calls the app | [`uvicorn/protocols/http/h11_impl.py:216`](.venv/Lib/site-packages/uvicorn/protocols/http/h11_impl.py#L216) |
| 3 | Starlette picks a route: `/mcp` before `/` | [`starlette/routing.py:697`](.venv/Lib/site-packages/starlette/routing.py#L697) |
| 4 | The MCP SDK finds the session, checks headers, parses JSON-RPC | [`mcp/server/streamable_http_manager.py:261`](.venv/Lib/site-packages/mcp/server/streamable_http_manager.py#L261) |
| 5 | The session's task finds the tool and runs it in a thread | [`mcp/server/mcpserver/server.py:437`](.venv/Lib/site-packages/mcp/server/mcpserver/server.py#L437) |
| 6 | The tool calls `call()`, which uses the replaced client | [`mcp_server.py:69`](mcp_server.py#L69) |
| 7 | httpx turns the request into a WSGI `environ` and calls Flask | [`httpx/_transports/wsgi.py:91`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L91) |
| 8 | Flask matches `/api/assets` and runs the view | [`flask/app.py:1479`](.venv/Lib/site-packages/flask/app.py#L1479) |
| 9 | The answer goes back as one SSE event | [`httpx/_transports/wsgi.py:136`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L136) |

```mermaid
sequenceDiagram
    participant H as Claude's harness
    participant U as uvicorn
    participant S as Starlette router
    participant M as MCP SDK (event loop)
    participant T as Tool, in a worker thread
    participant X as httpx.Client + WSGITransport
    participant F as Flask app

    H->>U: [1] POST https://PUBLIC_HOST/mcp<br/>body: JSON-RPC tools/call
    U->>U: [2] parse the bytes into an ASGI scope dict
    U->>S: [2] await app(scope, receive, send)
    S->>S: [3] routes in order: Route /mcp, then Mount /<br/>first full match wins
    S->>M: [4] StreamableHTTPASGIApp(scope, receive, send)
    M->>M: [4] find the session by Mcp-Session-Id<br/>check Content-Type, Host, Origin
    M->>M: [4] JSON text to a JSONRPCRequest (Pydantic)
    M-->>H: [4] 200, Content-Type: text/event-stream (stream stays open)
    M->>M: [5] session task: tools/call, find create_asset<br/>check arguments (Pydantic)
    M->>T: [5] anyio.to_thread.run_sync(create_asset, ...)
    T->>X: [6] client.request("POST", "/assets", json=body)
    X->>X: [7] httpx.Request for http://flask/api/assets<br/>to a WSGI environ dict
    X->>F: [7] flask_app(environ, start_response)
    F->>F: [8] URL map: POST /api/assets to api.create_asset<br/>service, Pydantic, SQLAlchemy, commit
    F->>X: [8] start_response("201 CREATED", headers)<br/>returns the body bytes
    X->>T: [9] httpx.Response(201, JSON)
    T->>M: [9] the dict the tool returns
    M->>M: [9] dict to CallToolResult to JSONRPCResponse id 2
    M-->>H: [9] SSE event: message, data: the response
```

#### 0. Before any request: uvicorn imports asgi.py

`uvicorn asgi:app` imports the module `asgi` and takes its name `app`. Importing
`asgi.py` runs it from top to bottom once, so everything that the later steps
use is set up here.

- [`uvicorn/config.py:434`](.venv/Lib/site-packages/uvicorn/config.py#L434): `load_app()` imports `"asgi:app"` with
  `import_from_string()`.
- [`asgi.py:24`](asgi.py#L24): replaces `mcp_server.client` with a client whose transport
  is `WSGITransport(app=flask_app)` (used in step 6).
- [`asgi.py:30`](asgi.py#L30): `streamable_http_app()` makes the Starlette app.
  - [`mcp/server/lowlevel/server.py:827`](.venv/Lib/site-packages/mcp/server/lowlevel/server.py#L827): inside it, the first route,
    `Route("/mcp", endpoint=StreamableHTTPASGIApp(...))`.
  - [`mcp/server/lowlevel/server.py:847`](.venv/Lib/site-packages/mcp/server/lowlevel/server.py#L847): the Starlette object, with
    `lifespan=lambda app: session_manager.run()`.
- [`asgi.py:37`](asgi.py#L37): `append()` adds `Mount("/", WSGIMiddleware(flask_app))`
  after `/mcp` (step 3).

Then uvicorn sends one `lifespan` event, before any request. Starlette answers
it by running `session_manager.run()`, which starts the task group where every
MCP session's task lives (step 5).

- [`uvicorn/lifespan/on.py:81`](.venv/Lib/site-packages/uvicorn/lifespan/on.py#L81): the `lifespan` scope, and the call to the app.
- [`mcp/server/streamable_http_manager.py:156`](.venv/Lib/site-packages/mcp/server/streamable_http_manager.py#L156): `run()` opens the task group.

#### 1. Claude's harness sends a POST

The model answers with a `tool_use` block (section 26). The harness, here
claude.ai's servers, turns it into one HTTPS request:

```text
POST /mcp HTTP/1.1
Host: <PUBLIC_HOST>
Content-Type: application/json
Accept: application/json, text/event-stream
Mcp-Session-Id: 3f2a...            (from the answer to initialize)
MCP-Protocol-Version: 2025-11-25

{"jsonrpc": "2.0", "id": 2, "method": "tools/call",
 "params": {"name": "create_asset",
            "arguments": {"serial_number": "SN1", "category_id": 1, "brand": "Dell"}}}
```

The web host usually ends the HTTPS (TLS) itself and passes plain HTTP to the
port where uvicorn listens. The `Host` header stays the public name. No code in
this project runs in this step.

#### 2. uvicorn turns bytes into an ASGI call

uvicorn reads the bytes from the socket and parses them. Then it calls the app
that `uvicorn asgi:app` names, the Starlette object from `asgi.py`, with three
things:

- `scope`: a dict that describes the request: `"type": "http"`,
  `"method": "POST"`, `"path": "/mcp"`, `"headers"` and so on. It has no body.
- `receive`: an async function that gives the body, piece by piece.
- `send`: an async function that writes the answer back to the socket.

This is what ASGI means: one async call per request, with the body and the
answer as message streams. The call can run for a long time and send many
pieces, which MCP needs for its event stream.

- [`uvicorn/protocols/http/auto.py:7`](.venv/Lib/site-packages/uvicorn/protocols/http/auto.py#L7): uvicorn uses the `h11` parser here,
  because `httptools` is not installed.
- [`uvicorn/protocols/http/h11_impl.py:216`](.venv/Lib/site-packages/uvicorn/protocols/http/h11_impl.py#L216): builds the `scope` dict from the
  parsed request line and headers.
- [`uvicorn/protocols/http/h11_impl.py:425`](.venv/Lib/site-packages/uvicorn/protocols/http/h11_impl.py#L425):
  `await app(self.scope, self.receive, self.send)`.

#### 3. Starlette: why /mcp wins over /

Starlette first passes the call through its own middleware
(`ServerErrorMiddleware`, which turns a crash into a 500, and
`ExceptionMiddleware`). Then the router looks at its list of routes. In
`asgi.py` the list is `[Route("/mcp"), Mount("/")]`: `/mcp` from
`streamable_http_app()`, then `/` from `append()`.

The router tries the routes in list order and stops at the first full match.
There is no ranking. `/mcp` wins only because it comes first in the list:

| Path | `Route("/mcp")`: regex `^/mcp$` | `Mount("/")`: regex `^/(?P<path>.*)$` | Goes to |
| --- | --- | --- | --- |
| `/mcp` | full match | (not tried) | MCP |
| `/mcp/` | no match | full match | Flask, which answers 404 |
| `/api/assets` | no match | full match | Flask |
| `/` | no match | full match | Flask |

`Mount("/")` matches every path. If `asgi.py` used `routes.insert(0, ...)`
instead of `append()`, the mount would come first and take `/mcp` too: Flask
would answer 404 to every MCP request.

The endpoint of `Route("/mcp")` is an object, not a function, so Starlette
calls it as an ASGI app and accepts every method. POST, GET and DELETE all mean
something in MCP.

- [`starlette/applications.py:92`](.venv/Lib/site-packages/starlette/applications.py#L92): `Starlette.__call__` builds the middleware
  stack once and calls it.
- [`starlette/applications.py:63`](.venv/Lib/site-packages/starlette/applications.py#L63): `build_middleware_stack()`: the
  middleware, with the router at the end.
- [`starlette/routing.py:697`](.venv/Lib/site-packages/starlette/routing.py#L697): `Router.app()`: the loop over the routes, and
  the `return` after the first `Match.FULL`.
- [`starlette/routing.py:249`](.venv/Lib/site-packages/starlette/routing.py#L249): `Route` compiles `"/mcp"` to `^/mcp$`.
- [`starlette/routing.py:385`](.venv/Lib/site-packages/starlette/routing.py#L385) and [`starlette/routing.py:397`](.venv/Lib/site-packages/starlette/routing.py#L397): `Mount` turns
  `"/"` into `""` and compiles `"/{path:path}"`, which matches any path.
- [`starlette/routing.py:227`](.venv/Lib/site-packages/starlette/routing.py#L227): a function endpoint gets `GET` only; any other
  endpoint is used as an ASGI app, with every method.

#### 4. The MCP SDK checks the request and reads the JSON-RPC message

1. The route's endpoint hands the call to the session manager, which first
   refuses a body over the size limit.
2. The `Mcp-Session-Id` header names a session that `initialize` made. The
   manager keeps one transport object per session, and hands the request to
   it. An unknown id gets 404.
3. The transport checks the headers. `Content-Type` must be
   `application/json` (else 400), `Host` must be in `allowed_hosts` from
   `asgi.py` (else **421 Invalid Host header**), and an `Origin`, if there is
   one, must be in `allowed_origins` (else 403). claude.ai's servers send no
   `Origin`, so that check passes. A browser on another site always sends one.
4. It reads the whole body, which calls `receive` until the body ends.
5. Pydantic turns the text into a message object. `pydantic_core.from_json()`
   gives a dict, and a `TypeAdapter` for the JSON-RPC message union picks
   `JSONRPCRequest`, because the dict has both `id` and `method`. Bad JSON gets
   400 "Parse error".
6. A request with an `id` needs an answer, so the transport starts the answer
   at once: status 200 and `Content-Type: text/event-stream` (SSE, server-sent
   events). The connection stays open. Then it puts the message on the
   session's in-memory stream.

The SDK has not run any tool yet. Until now it only checked and parsed.

- [`mcp/server/streamable_http_manager.py:426`](.venv/Lib/site-packages/mcp/server/streamable_http_manager.py#L426): `StreamableHTTPASGIApp`, the
  endpoint of `Route("/mcp")`.
- [`mcp/server/streamable_http_manager.py:114`](.venv/Lib/site-packages/mcp/server/streamable_http_manager.py#L114): the body size limit (1).
- [`mcp/server/streamable_http_manager.py:270`](.venv/Lib/site-packages/mcp/server/streamable_http_manager.py#L270): the session lookup by
  `Mcp-Session-Id` (2), and [`mcp/server/streamable_http_manager.py:282`](.venv/Lib/site-packages/mcp/server/streamable_http_manager.py#L282):
  the call to that session's transport.
- [`mcp/server/streamable_http.py:506`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L506): the transport calls
  `validate_request()` (3).
  - [`mcp/server/transport_security.py:107`](.venv/Lib/site-packages/mcp/server/transport_security.py#L107): 400 Invalid Content-Type header.
  - [`mcp/server/transport_security.py:116`](.venv/Lib/site-packages/mcp/server/transport_security.py#L116): 421 Invalid Host header.
  - [`mcp/server/transport_security.py:121`](.venv/Lib/site-packages/mcp/server/transport_security.py#L121): 403 Invalid Origin header.
- [`mcp/server/streamable_http.py:558`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L558): `_handle_post_request()`.
  - [`mcp/server/streamable_http.py:578`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L578): reads the body (4).
  - [`mcp/server/streamable_http.py:581`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L581): `from_json()`, and
    [`mcp/server/streamable_http.py:588`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L588): the Pydantic adapter (5).
  - [`mcp/server/streamable_http.py:694`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L694): the `EventSourceResponse` (6),
    [`mcp/server/streamable_http.py:706`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L706): starts it, and
    [`mcp/server/streamable_http.py:709`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L709): sends the message to the session's
    task.

#### 5. The session's task finds the tool and starts a thread

Each session has one task, started when `initialize` came, that reads its
stream in a loop. It sees `"method": "tools/call"` and calls the handler that
`MCPServer` registered for it, which finds the tool named `create_asset`.

The SDK built a Pydantic model from the function's signature when
`@server.tool()` ran (section 26). It now checks `arguments` against that
model: `category_id` must be an int, `serial_number` a str, and so on.

`create_asset` is a plain `def`, not `async def`. A plain function would stop
the event loop while it waits for Flask, and every other request in the
process would wait too. So the SDK runs it in a worker thread with
`anyio.to_thread.run_sync()`. The event loop goes on serving other requests.
The task waits for the thread.

- [`mcp/server/streamable_http_manager.py:341`](.venv/Lib/site-packages/mcp/server/streamable_http_manager.py#L341): `run_server()`, the session's
  task, started at [`mcp/server/streamable_http_manager.py:377`](.venv/Lib/site-packages/mcp/server/streamable_http_manager.py#L377).
- [`mcp/server/streamable_http_manager.py:357`](.venv/Lib/site-packages/mcp/server/streamable_http_manager.py#L357): the task runs `serve_loop()`,
  defined at [`mcp/server/runner.py:470`](.venv/Lib/site-packages/mcp/server/runner.py#L470).
- [`mcp/server/mcpserver/server.py:223`](.venv/Lib/site-packages/mcp/server/mcpserver/server.py#L223): `MCPServer` registers
  `_handle_call_tool` for `tools/call`.
- [`mcp/server/mcpserver/server.py:437`](.venv/Lib/site-packages/mcp/server/mcpserver/server.py#L437): `_handle_call_tool()` calls
  `call_tool()` at [`mcp/server/mcpserver/server.py:442`](.venv/Lib/site-packages/mcp/server/mcpserver/server.py#L442). A `ToolError` from
  step 6 becomes `isError: true` at [`mcp/server/mcpserver/server.py:456`](.venv/Lib/site-packages/mcp/server/mcpserver/server.py#L456).
- [`mcp/server/mcpserver/tools/tool_manager.py:83`](.venv/Lib/site-packages/mcp/server/mcpserver/tools/tool_manager.py#L83): finds the tool by name.
- [`mcp/server/mcpserver/tools/base.py:152`](.venv/Lib/site-packages/mcp/server/mcpserver/tools/base.py#L152): `Tool.run()` checks the
  arguments: [`mcp/server/mcpserver/utilities/func_metadata.py:146`](.venv/Lib/site-packages/mcp/server/mcpserver/utilities/func_metadata.py#L146) is the
  Pydantic `model_validate()`.
- [`mcp/server/mcpserver/tools/base.py:179`](.venv/Lib/site-packages/mcp/server/mcpserver/tools/base.py#L179): calls the function through
  `call_fn()`.
- [`mcp/server/mcpserver/utilities/func_metadata.py:164`](.venv/Lib/site-packages/mcp/server/mcpserver/utilities/func_metadata.py#L164): a plain `def`
  runs with `anyio.to_thread.run_sync()`.

#### 6. The tool uses the client that asgi.py put in its place

From here on, everything runs in the worker thread, one call after another.
`create_asset()` builds the body and calls `call("POST", "/assets", json=body)`.

`call()` looks up the name `client` in the module `mcp_server` each time it
runs. In step 0, `asgi.py` changed that name before any tool ran, so `client`
is now the second client, not the first one. This works because Python finds a
global name when the function runs, not when the function was defined. (If
another file had done `from mcp_server import client`, it would still have the
old one.)

- [`mcp_server.py:123`](mcp_server.py#L123): `create_asset()`, and [`mcp_server.py:135`](mcp_server.py#L135): its
  call to `call()`.
- [`mcp_server.py:76`](mcp_server.py#L76): `client.request(...)`, where the name `client` is
  looked up.
- [`mcp_server.py:34`](mcp_server.py#L34): the first client, made when `mcp_server` is imported.
- [`asgi.py:24`](asgi.py#L24): the second client, the one that `call()` finds.

#### 7. httpx builds a request, and the transport turns it into a WSGI environ

`client.request()` does what it always does. It joins `base_url` and the path
into `http://flask/api/assets`, turns `json=body` into bytes, and adds
headers such as `Host: flask`, `Content-Type: application/json` and
`Content-Length`. The result is an `httpx.Request` object, which the client
gives to its **transport**: the part of httpx that delivers a request and gets
a response.

- The usual transport, `HTTPTransport`, opens a TCP connection, writes the
  request as bytes and reads the response bytes. It looks up the host name,
  and it uses the 10-second timeout.
- `WSGITransport` opens nothing. Its `handle_request()` puts the request into
  a dict, in the shape that the WSGI standard gives to a Python web app, and
  calls the app with it: `flask_app(environ, start_response)`.

The dict for this request holds, among others:

| Key | Value |
| --- | --- |
| `REQUEST_METHOD` | `"POST"` |
| `PATH_INFO` | `"/api/assets"` |
| `SCRIPT_NAME` | `""` |
| `QUERY_STRING` | `""` |
| `SERVER_NAME`, `SERVER_PORT` | `"flask"`, `"80"` |
| `CONTENT_TYPE`, `CONTENT_LENGTH` | `"application/json"`, the body's size |
| `HTTP_HOST` | `"flask"` (every other header becomes `HTTP_<NAME>` too) |
| `wsgi.input` | an `io.BytesIO` with the JSON body |
| `wsgi.url_scheme` | `"http"` |

That one call replaces the network. A real web server, such as gunicorn, or
a2wsgi on the browser's path, builds this same dict from the bytes it read and
then makes this same call. `WSGITransport` builds the dict from the
`httpx.Request` object, so no bytes are written or parsed. The host name
`flask` is never looked up. It only fills `SERVER_NAME` and `HTTP_HOST`.

- [`httpx/_client.py:771`](.venv/Lib/site-packages/httpx/_client.py#L771): `Client.request()`: builds the request at
  [`httpx/_client.py:812`](.venv/Lib/site-packages/httpx/_client.py#L812) and sends it at [`httpx/_client.py:825`](.venv/Lib/site-packages/httpx/_client.py#L825).
- [`httpx/_client.py:1005`](.venv/Lib/site-packages/httpx/_client.py#L1005): picks the transport, the `WSGITransport` from
  `asgi.py`, and [`httpx/_client.py:1014`](.venv/Lib/site-packages/httpx/_client.py#L1014): calls its `handle_request()`.
- [`httpx/_transports/wsgi.py:91`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L91): `WSGITransport.handle_request()`.
  - [`httpx/_transports/wsgi.py:93`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L93): the body becomes a `BytesIO`.
  - [`httpx/_transports/wsgi.py:96`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L96): the `environ` dict.
  - [`httpx/_transports/wsgi.py:113`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L113): each header becomes `HTTP_<NAME>`.
  - [`httpx/_transports/wsgi.py:123`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L123): `start_response()`, which only
    remembers the status and headers that Flask gives it.
  - [`httpx/_transports/wsgi.py:134`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L134): `self.app(environ, start_response)`:
    the call to Flask.

#### 8. Flask handles it like any other request

`flask_app(environ, start_response)` is `Flask.__call__`, which calls
`wsgi_app()`. Flask does not know where the dict came from:

1. It makes a request context, which wraps `environ` in a Werkzeug `Request`.
   That is what `flask.request` gives back.
2. When the context is pushed, Werkzeug's URL map matches `PATH_INFO`
   `/api/assets` and the method `POST`. The `api` blueprint has
   `url_prefix="/api"`, so its rule `/assets` became `/api/assets`, with the
   endpoint `api.create_asset`.
3. `full_dispatch_request()` runs that view. The view calls `json_body()`:
   `request.get_json()` reads `wsgi.input`, the `BytesIO` with the body.
4. `services.assets.create_asset()` checks the values with Pydantic, adds the
   row with SQLAlchemy and commits (sections 16 and 19). An invalid value
   raises a `ServiceError`, and the blueprint's error handler turns it into
   a 422 or 409 answer.
5. The view returns `(dict, 201)`. Flask makes a JSON `Response`.
6. The `Response` object is itself a WSGI app. Flask calls
   `response(environ, start_response)`, which calls `start_response()` with
   `"201 CREATED"` and the headers, and returns the body as bytes.
7. In its `finally`, `wsgi_app()` ends the request context. The teardown
   function runs `db.remove()`, which ends this request's SQLAlchemy session.

These are the same route, the same checks and the same JSON that the browser
gets.

- [`flask/app.py:1529`](.venv/Lib/site-packages/flask/app.py#L1529): `Flask.__call__` calls `wsgi_app()`.
- [`flask/app.py:1479`](.venv/Lib/site-packages/flask/app.py#L1479): `wsgi_app()`.
  - [`flask/app.py:1506`](.venv/Lib/site-packages/flask/app.py#L1506): makes the request context (1):
    [`flask/ctx.py:318`](.venv/Lib/site-packages/flask/ctx.py#L318) wraps `environ` in a `Request`, and
    [`flask/ctx.py:323`](.venv/Lib/site-packages/flask/ctx.py#L323) makes the URL adapter.
  - [`flask/app.py:1510`](.venv/Lib/site-packages/flask/app.py#L1510): `ctx.push()`, which calls `match_request()` at
    [`flask/ctx.py:404`](.venv/Lib/site-packages/flask/ctx.py#L404). The match is at [`flask/ctx.py:362`](.venv/Lib/site-packages/flask/ctx.py#L362) (2).
  - [`flask/app.py:1511`](.venv/Lib/site-packages/flask/app.py#L1511): `full_dispatch_request()` (3).
  - [`flask/app.py:1518`](.venv/Lib/site-packages/flask/app.py#L1518): `response(environ, start_response)` (6).
  - [`flask/app.py:1527`](.venv/Lib/site-packages/flask/app.py#L1527): `ctx.pop()`, which runs the teardown (7).
- [`flask/app.py:917`](.venv/Lib/site-packages/flask/app.py#L917): `dispatch_request()`, and [`flask/app.py:902`](.venv/Lib/site-packages/flask/app.py#L902): the
  call to the view function named by the matched rule.
- [`api/__init__.py:16`](api/__init__.py#L16): the blueprint with `url_prefix="/api"`.
- [`api/assets.py:35`](api/assets.py#L35): the view, `@bp.post("/assets")`, the same one the
  browser's `fetch()` reaches.
- [`api/__init__.py:54`](api/__init__.py#L54): `json_body()`.
- [`services/assets.py:121`](services/assets.py#L121): Pydantic checks the values,
  [`services/assets.py:140`](services/assets.py#L140): `db.add()`, and
  [`services/assets.py:142`](services/assets.py#L142): `db.commit()` (4).
- [`flask/app.py:920`](.venv/Lib/site-packages/flask/app.py#L920): `finalize_request()` makes the `Response` (5).
- [`werkzeug/wrappers/response.py:566`](.venv/Lib/site-packages/werkzeug/wrappers/response.py#L566): `Response.__call__`, which calls
  `start_response()` at [`werkzeug/wrappers/response.py:577`](.venv/Lib/site-packages/werkzeug/wrappers/response.py#L577) (6).
- [`app.py:34`](app.py#L34): the teardown, `db.remove()` (7).

#### 9. The answer goes back

- `WSGITransport` takes `201` from the status text that `start_response()`
  received. It wraps the headers and the body in an `httpx.Response`.
- `call()` runs `response.json()`. The status is not an error, so it returns
  the dict. A 4xx answer becomes a `ToolError` with the API's messages, which
  step 5's `_handle_call_tool` turns into `isError: true`.
- The worker thread ends with the dict. The session's task wakes up.
- `Tool.run()` turns the dict into a `CallToolResult` (the dict as JSON text).
  The dispatcher wraps it in a `JSONRPCResponse` with the same `id`, 2.
- The transport writes it to the SSE answer that step 4 opened, as one event,
  and then stops, because a response is the last message for this request:

```text
event: message
data: {"jsonrpc":"2.0","id":2,"result":{"content":[{"type":"text","text":"{...}"}],"isError":false}}
```

- uvicorn's `send` writes those bytes to the socket, and the stream closes. The
  harness gives the result to the model as a `tool_result`.

Code:

- [`httpx/_transports/wsgi.py:143`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L143): the status code from the status text, and
  [`httpx/_transports/wsgi.py:149`](.venv/Lib/site-packages/httpx/_transports/wsgi.py#L149): the `httpx.Response`.
- [`mcp_server.py:83`](mcp_server.py#L83): `response.json()`, and [`mcp_server.py:89`](mcp_server.py#L89): a 4xx
  becomes a `ToolError`.
- [`mcp/server/mcpserver/tools/base.py:192`](.venv/Lib/site-packages/mcp/server/mcpserver/tools/base.py#L192): the dict becomes a
  `CallToolResult`, in `convert_result()` at
  [`mcp/server/mcpserver/utilities/func_metadata.py:186`](.venv/Lib/site-packages/mcp/server/mcpserver/utilities/func_metadata.py#L186).
- [`mcp/shared/jsonrpc_dispatcher.py:800`](.venv/Lib/site-packages/mcp/shared/jsonrpc_dispatcher.py#L800): `_write_result()` wraps it in a
  `JSONRPCResponse`.
- [`mcp/server/streamable_http.py:356`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L356): `_run_sse_writer()` sends the event
  at [`mcp/server/streamable_http.py:369`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L369) and stops after a response.
- [`mcp/server/streamable_http.py:433`](.venv/Lib/site-packages/mcp/server/streamable_http.py#L433): `_create_event_data()`: the
  `event: message` and the JSON in `data`.

#### Outside HTTP and inside HTTP, side by side

| | Claude to `/mcp` | `mcp_server.py` to Flask |
| --- | --- | --- |
| What carries it | TCP socket, TLS at the web host | a Python function call |
| Who reads the request | uvicorn parses bytes into an ASGI `scope` | `WSGITransport` copies an `httpx.Request` into a WSGI `environ` |
| Interface | ASGI: `await app(scope, receive, send)` | WSGI: `app(environ, start_response)` |
| Thread | the event loop | the tool's worker thread: the tool, httpx and Flask all run in it, one after another |
| Host name | checked against `allowed_hosts` | `flask`, never looked up or checked |
| Timeout | the harness's own | none: `WSGITransport` ignores `timeout`, and nothing can stop a function call half way |
| `httpx.TransportError` | (not httpx) | cannot happen, so the "not answering" text in `call()` is never sent |
| Routing | Starlette, by list order | Flask's URL map, exactly as for the browser |

The browser's requests take a third path to the same Flask app: uvicorn,
Starlette, `Mount("/")`, then a2wsgi's `WSGIMiddleware`
([`a2wsgi/wsgi.py:151`](.venv/Lib/site-packages/a2wsgi/wsgi.py#L151)), which builds an `environ` from the ASGI `scope`
([`a2wsgi/wsgi.py:107`](.venv/Lib/site-packages/a2wsgi/wsgi.py#L107)) and runs Flask in a2wsgi's own thread pool
([`a2wsgi/wsgi.py:203`](.venv/Lib/site-packages/a2wsgi/wsgi.py#L203)). Flask's request context and the SQLAlchemy session
belong to one thread, so the requests on the different threads do not mix.
