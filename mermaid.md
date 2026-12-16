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
22. [Admin pages](#22-admin-pages)
23. [Brand autocomplete](#23-brand-autocomplete)
24. [Sample data: seed.py](#24-sample-data-seedpy)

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
    SQLAlchemy in database.py, models.py and services
      engine and scoped_session in database.py
      DeclarativeBase and Column
      ForeignKey and relationship
      select, scalars and get
      add, delete, commit and rollback
      version_id_col
      IntegrityError and StaleDataError
      create_all and the triggers in init_db.py
    SQLite errors in database.py
      DBError names the sqlite3 codes, such as UNIQUE
      DBError also holds the text of each trigger error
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
      bound attributes and event handlers
      a store for the messages
    Plain JavaScript
      fetch in api.js
      sessionStorage in flash.js
      autocomplete.js
```

## 2. System overview

One Flask process serves three things: the HTML pages, the static files, and
a JSON API under `/api`. The pages arrive with no data in them. Alpine.js
components on each page call the API with `fetch` and draw what it returns.
Everything is kept in one SQLite file. Two terminal commands work on the
database without the web server. Claude Desktop reaches the same API
through `mcp_server.py`, which it starts as a child process.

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
        ORM["SQLAlchemy session and models<br/>database.py, models.py"]
    end
    DB[("SQLite file<br/>assets.sqlite")]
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
- **Data**: `models.py` holds the SQLAlchemy tables. `database.py` holds the
  engine and the session, and names the SQLite errors the app looks for.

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
        MOD["models.py, database.py<br/>SQLAlchemy"]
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
| `database.py` | Data | The SQLite engine and the per-request session `db`. Turns on foreign keys for each connection. Also names the SQLite errors the app looks for: each `DBError` is an SQLite error code or the text of a trigger's error, and `DBError.get_error()` finds the one an `IntegrityError` came from. `init_db.py` builds the triggers from `DBError`. | `DATABASE`, `engine`, `db`, `DBError` |
| `models.py` | Data | The four tables as classes. Gives `Asset` its version counter for optimistic locking. | `Base`, `Category`, `Employee`, `Location`, `Asset`, `HOLDERS` |
| `schemas.py` | Services | Pydantic models for the data the API receives. They check each field and convert it, such as `"3"` to `3`. | `AssetForm`, `CategoryForm`, `NameForm`, `ListQuery` |
| `brands.py` | Services | The list of known brands, and the order the asset form suggests them in: most used first, then A to Z. | `BRANDS`, `ranked_brands()` |
| `services/__init__.py` | Services | Marks `services/` as a package, and says what belongs in it. | |
| `services/errors.py` | Services | The errors a service raises when it cannot do what was asked, each with its HTTP status. Turns Pydantic's errors into `{field: [messages]}`. | `ServiceError`, `NotFound`, `Invalid`, `Conflict`, `validate()`, `form_errors()` |
| `services/assets.py` | Services | Everything about assets: one page of the table, the form's choices, add, edit and delete. Checks that the category and holder exist and that the version matches, and turns database errors into clear messages. | `list_assets()`, `form_options()`, `get_asset()`, `create_asset()`, `update_asset()`, `delete_asset()`, `asset_dict()`, `load_holders()` |
| `services/lists.py` | Services | The admin lists (categories, employees, locations): list, add, rename and delete. `LISTS` holds what differs between the three. Refuses to delete an item that an asset still uses. | `LISTS`, `ListSpec`, `list_items()`, `get_item()`, `add_item()`, `rename_item()`, `delete_item()`, `assets_using()`, `all_rows()` |
| `api/__init__.py` | API | Creates the `api` blueprint under `/api`. Turns every `ServiceError`, and Flask's own errors under `/api`, into a JSON error response. Reads a request's JSON body. | `bp`, `service_error()`, `http_error()`, `http_error_messages()`, `HTTP_ERRORS`, `json_body()` |
| `api/assets.py` | API | The `/api/assets` routes. Each one reads the request and calls one function in `services/assets.py`. | `list_assets()`, `asset_options()`, `create_asset()`, `get_asset()`, `update_asset()`, `delete_asset()`, `parse_query()` |
| `api/lists.py` | API | The `/api/lists/<list_name>` routes. Each one calls one function in `services/lists.py`. | `list_items()`, `add_item()`, `get_item()`, `rename_item()`, `delete_item()` |
| `mcp_server.py` | Client | The MCP server Claude Desktop starts. Each tool sends one HTTP request to the JSON API with httpx, like the browser does with `fetch`, and turns an API error into a `ToolError` that Claude can read. Not part of the Flask app. | `server`, `client`, `call()`, `error_text()`, the 11 tools |
| `web/__init__.py` | Pages | The page routes. Each one sends a page's HTML with no data in it. Sends a 404 for an admin list that does not exist. | `bp`, `list_assets()`, `new_asset()`, `edit_asset()`, `admin_home()`, `admin_list()`, `admin_rename()` |

### Python: scripts and tests

| File | What it does | Main names |
| --- | --- | --- |
| `init_db.py` | Script, run once: creates the tables and the four triggers, and gives a new database the five default categories. Safe to run again. | `init_db()`, `TRIGGERS`, `DEFAULT_CATEGORIES` |
| `seed.py` | Script, optional: adds sample locations and employees, then random assets. | `add_sample_data()`, `add_missing()`, `LOCATIONS`, `EMPLOYEES`, `CATALOG` |
| `tests/conftest.py` | Points the app at a temporary database before anything imports `database.py`, and gives each test a fresh database and a test client. | fixtures `fresh_db`, `client`, `holders` |
| `tests/test_assets.py` | Tests the JSON API: add, edit, delete, sort and page, and each error status. Also checks that every page loads. | `post_asset()` and the `test_...` functions |
| `tests/test_mcp_server.py` | Tests the MCP tools against the Flask app in the same process, through `httpx.WSGITransport`: add, edit and delete, a stale version, the API not running, and the tool hints. | fixture `api`, `call_tool()` and the `test_...` functions |
| `tests/test_triggers.py` | Tests the SQLite triggers with plain SQL, without Flask. | `raises()`, `insert_asset()`, `set_holder()` and the `test_...` functions |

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
| `pyproject.toml` | The project's name, its Python version, its packages (Flask, Pydantic, SQLAlchemy, mcp and httpx for the MCP server, and pytest for development), and pytest's settings. |
| `uv.lock` | The exact package versions `uv sync` installs. Written by uv, not by hand. |
| `.gitignore` | Files git leaves out: the SQLite database, Python caches and the `.venv` folder. |

## 5. Files and imports

Each arrow points from a file to a file it imports. `database.py` and
`models.py` import nothing from this project, so every other file can use them. `schemas.py` does
not import `models.py`: the Pydantic models and the SQLAlchemy models are
separate, and `services/assets.py` copies values from one to the other.

`database.py` also holds the enum `DBError`. It names the SQLite error codes
the app looks for, and holds the text each trigger raises. The triggers in
`init_db.py` are built from it, and `services/assets.py` compares an
`IntegrityError` with it, so both use the same text.

`init_db.py` and `seed.py` are scripts that you run yourself, outside the web
server. They use `database.py` and `models.py` directly, and the app does not import them. The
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
    end
    SCHEMAS["schemas.py<br/>Pydantic models"]
    MODELS["models.py<br/>tables"]
    BRANDS["brands.py<br/>BRANDS, ranked_brands()"]
    DATABASE["database.py<br/>engine, db, DBError"]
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
    CREATE --> SEED["python seed.py, optional<br/>10 locations, 20 employees, 100 assets"]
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
SQLite triggers from `init_db.py` do its job instead:

| Trigger | Fires on | Refuses, with the `DBError` it raises |
| --- | --- | --- |
| `asset_insert_holder_valid` | INSERT into assets | a holder_type that is not employee, location or NULL (`BAD_HOLDER_TYPE`); then a holder that does not exist (`HOLDER_MISSING`) |
| `asset_update_holder_valid` | UPDATE of holder_type or holder_id | a holder_type that is not employee, location or NULL (`BAD_HOLDER_TYPE`); then a holder that does not exist (`HOLDER_MISSING`) |
| `employee_delete_unused` | DELETE from employees | an employee who still has assets (`EMPLOYEE_HAS_ASSETS`) |
| `location_delete_unused` | DELETE from locations | a location that still has assets (`LOCATION_HAS_ASSETS`) |

Every trigger error reaches Python with the same SQLite code,
`DBError.TRIGGER`, so `DBError.get_error()` compares the text to tell them
apart. A trigger that already exists is kept by `init_db.py`, so a changed
text reaches only a new database. An older database keeps raising the old
text, which no `DBError` matches: delete `assets.sqlite` and run `init_db.py`
again.

The services also check first, in `_save()` in `services/assets.py` and
`assets_using()` in `services/lists.py`, to give a clear message. The foreign
key and the triggers catch what changes between the check and the commit.

Names marked NOCASE ignore case: "laptop" and "Laptop" count as the same name,
and sort together.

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
- `ListQuery`: the asset table's sort and page, from the query string of
  `GET /api/assets`. Bad values give the defaults.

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
    BaseModel <|-- AssetForm
    BaseModel <|-- CategoryForm
    BaseModel <|-- NameForm
    BaseModel <|-- ListQuery
    AssetForm ..> Name100
    AssetForm ..> Description
    AssetForm ..> Holder
    CategoryForm ..> Name50
    NameForm ..> Name100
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
        A1["GET /api/assets<br/>?sort, order, page, page_size"] --> S1["list_assets()"] --> J1["200: one page<br/>items, total, page, pages"]
        A2["GET /api/assets/options"] --> S2["form_options()"] --> J2["200: categories, locations,<br/>employees, brands"]
        A3["POST /api/assets"] --> S3["create_asset()"] --> J3["201: the asset<br/>or 409, 422"]
        A4["GET /api/assets/#lt;id#gt;"] --> S4["get_asset()"] --> J4["200: the asset<br/>or 404"]
        A5["PUT /api/assets/#lt;id#gt;<br/>body has version"] --> S5["update_asset()"] --> J5["200: the asset<br/>or 404, 409, 422"]
        A6["DELETE /api/assets/#lt;id#gt;?version=N"] --> S6["delete_asset()"] --> J6["200: the deleted asset<br/>or 404, 409"]
    end
    subgraph ListsAPI["/api/lists/#lt;list_name#gt;"]
        L1["GET"] --> T1["list_items()"] --> K1["200: list settings and items"]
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
    LIST["assets/list.html<br/>x-data=assetTable"]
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
        DATA["fields<br/>items, total, pages, query, loaded"]
        METHODS["methods<br/>init(), load(), remove(asset),<br/>url(), sortUrl(), ariaSort()"]
    end
    subgraph Page["assets/list.html"]
        XFOR["x-for=asset in items<br/>one table row per asset"]
        XBIND["x-text, :href, :aria-sort, x-show<br/>cell text, links, Loading and empty rows"]
        CLICK["@click=remove(asset)<br/>the Delete button"]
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
| `x-model` | Keeps a field and an input in step, both ways | every form field |
| `:attr`, such as `:href` | Sets an attribute from an expression. `null` leaves it out | links, `aria-invalid`, `aria-sort`, `:disabled` on Save while `saving` |
| `@event`, such as `@click` | Runs code on an event. `@submit.prevent` also stops the normal form post | buttons, forms |
| `x-cloak` | Hidden by `styles.css` until Alpine has set the element up | empty-table rows, errors |
| `$store.flash` | Data shared by every component on the page | messages (section 18) |
| `$nextTick()` | Waits until Alpine has updated the HTML | the asset form, before choosing a select's value |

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
    A->>A: parse_query(request.args) gives a ListQuery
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
fail too. `DBError.get_error()` says what failed: it looks up the SQLite error
code (`exc.orig.sqlite_errorcode`), or the text if a trigger raised it. A missing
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

The component sends the page's query string to the API unchanged. The API
turns it into a `ListQuery`, and the service turns the `ListQuery` into one
SQL query. Rows with the same brand or category stay in ID order, so no row
shows up on two pages. The API answers with the sort and page it really
used, and the component shows that in the address bar with
`history.replaceState()`, which changes the address without loading the page.

```mermaid
flowchart LR
    URL["/?sort=category&order=desc&page=2&page_size=10"] --> LOAD["assetTable.load()<br/>GET /api/assets + location.search"]
    LOAD --> LQ["parse_query() in api/assets.py<br/>ListQuery: sort='category', order='desc'<br/>page=2, page_size=10"]
    LQ --> SQL["list_assets() in services/assets.py<br/>SELECT assets.* FROM assets<br/>JOIN categories ON categories.id = assets.category_id<br/>ORDER BY categories.name DESC, assets.id<br/>LIMIT 10 OFFSET 10"]
    BAD["/?sort=brand&page=abc"] --> DEF["validation fails for page only, so parse_query()<br/>drops page and validates again<br/>the address becomes /?sort=brand"]
    BIG["/?page=99"] --> LAST["page is past the last page:<br/>the service uses the last page and says so<br/>the address becomes /?page=2"]
```

## 22. Admin pages

The categories, employees and locations pages share one set of page routes,
API routes and service functions. The `LISTS` dictionary in
`services/lists.py` holds what differs between them: the SQLAlchemy model,
the Pydantic form, the labels and the maximum length. The page routes use it
for the tabs, the titles, the input's `maxlength`, and a 404 for an unknown
list. The services use it for the model and the form. A duplicate category or
location name makes `commit()` raise `IntegrityError`, which shows "already
exists" under the field.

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

## 23. Brand autocomplete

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

## 24. Sample data: seed.py

`seed.py` is a script that you run yourself, like `init_db.py`. The web
server is not involved: the script uses the SQLAlchemy session from
`database.py` directly, not the services. Its `if __name__ == "__main__":`
block reads the options with `argparse`, then calls `add_sample_data()`.
Running it again adds more assets, but no duplicate locations or employees.
With `--random-seed`, it makes the same data each time.

```mermaid
flowchart TB
    CMD["python seed.py --assets 100 --random-seed 1"] --> SC["the __main__ block in seed.py<br/>argparse reads --assets and --random-seed"]
    SC --> ADD["add_sample_data(100, 1)"]
    ADD --> M1["add_missing(Location, LOCATIONS)<br/>add_missing(Employee, EMPLOYEES)<br/>only the names that are not there yet"]
    M1 --> FL["db.flush()<br/>sends the INSERTs, so the queries below see the new rows"]
    FL --> LOOP{"another asset<br/>to make?"}
    LOOP -- yes --> CAT["pick a random category"]
    CAT --> BR["a brand and model from CATALOG,<br/>or any brand from BRANDS"]
    BR --> HOLD["about 1 in 3: an employee<br/>otherwise: a location"]
    HOLD --> SER["a serial number like LAP-042817<br/>try again until it is unused"]
    SER --> ADDA["db.add(Asset(...))"]
    ADDA --> LOOP
    LOOP -- no --> COMMIT["db.commit()<br/>one transaction for everything"]
```
