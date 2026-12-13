# Asset Management (simple): diagrams

Mermaid diagrams of this app as it is built today. They show how Flask,
SQLAlchemy and Pydantic work together in it, from the files down to single
requests. GitHub and GitLab show the diagrams directly. VS Code needs a
Mermaid preview extension, such as "Markdown Preview Mermaid Support".

1. [Where each library is used](#1-where-each-library-is-used)
2. [System overview](#2-system-overview)
3. [Files and imports](#3-files-and-imports)
4. [Setup and run order](#4-setup-and-run-order)
5. [Data model](#5-data-model)
6. [SQLAlchemy models](#6-sqlalchemy-models)
7. [Pydantic models](#7-pydantic-models)
8. [Routes](#8-routes)
9. [Templates](#9-templates)
10. [One request, start to finish](#10-one-request-start-to-finish)
11. [From a posted form to error messages](#11-from-a-posted-form-to-error-messages)
12. [Saving an asset](#12-saving-an-asset)
13. [Adding an asset: Post/Redirect/Get](#13-adding-an-asset-postredirectget)
14. [Two people edit one asset: optimistic locking](#14-two-people-edit-one-asset-optimistic-locking)
15. [Life of an object in the session](#15-life-of-an-object-in-the-session)
16. [Sorting and paging the asset table](#16-sorting-and-paging-the-asset-table)
17. [Admin pages](#17-admin-pages)
18. [Brand autocomplete](#18-brand-autocomplete)
19. [Sample data: seed.py](#19-sample-data-seedpy)

## 1. Where each library is used

A map of the project by library. Use it to find the code for a feature you
want to study.

```mermaid
mindmap
  root((pythonassetsimple))
    Flask in app.py
      routes with app.get and app.route
      request.args and request.form
      render_template
      redirect and url_for
      flash messages
      abort for a 404
      teardown_appcontext
    SQLAlchemy in models.py
      engine and scoped_session
      DeclarativeBase and Column
      ForeignKey and relationship
      select, scalars and get
      add, delete, commit and rollback
      version_id_col
      IntegrityError and StaleDataError
      create_all and the triggers in init_db.py
    SQLite error codes
      sqlite3 constants such as SQLITE_CONSTRAINT_UNIQUE
      TriggerError codes T101 to T104 in db_messages.py
    Pydantic in schemas.py
      BaseModel
      Annotated and StringConstraints
      Literal and Field
      model_validate
      ValidationError.errors
      model_copy and model_dump
    Jinja in templates
      extends and block
      import of macros, include
      filters: tojson, join, lower
    JavaScript in static
      autocomplete.js
      datalist suggestions
```

## 2. System overview

One Flask process serves the HTML pages and the static files, and keeps
everything in one SQLite file. The pages are plain HTML forms: there is no
JSON API, and the only JavaScript is the brand autocomplete. Two terminal
commands work on the database without the web server.

```mermaid
flowchart LR
    subgraph Browser
        PAGES["HTML pages<br/>asset table, asset form, admin lists"]
        JS["autocomplete.js<br/>brand completion"]
    end
    subgraph Terminal
        INIT["python init_db.py"]
        SEED["python seed.py"]
        RUN["flask run --debug"]
    end
    subgraph App["Flask app: app.py"]
        ROUTES["View functions<br/>one per URL"]
        PYD["Pydantic models<br/>schemas.py"]
        JINJA["Jinja templates<br/>templates/"]
        STATIC["Static files<br/>static/"]
        ORM["SQLAlchemy session and models<br/>models.py"]
    end
    DB[("SQLite file<br/>assets.sqlite")]

    PAGES -- "GET and POST, HTML forms" --> ROUTES
    PAGES -- "GET /static/..." --> STATIC
    STATIC --> JS
    ROUTES -- "check the input" --> PYD
    ROUTES -- "read and write rows" --> ORM
    ROUTES -- "render HTML" --> JINJA
    JINJA -- "HTML response" --> PAGES
    ORM --> DB
    INIT -- "tables and default categories" --> DB
    SEED -- "sample rows" --> ORM
    RUN -- "starts" --> App
```

## 3. Files and imports

Each arrow points from a file to a file it imports. `models.py` imports
nothing from this project, so every other file can use it. `schemas.py` does
not import `models.py`: the Pydantic models and the SQLAlchemy models are
separate, and `app.py` copies values from one to the other.

`db_messages.py` holds `TriggerError`: the text each trigger raises. The
triggers in `init_db.py` are built from it, and `app.py` compares an
`IntegrityError` with it, so the two cannot drift apart.

`init_db.py` and `seed.py` are scripts that you run yourself, outside the web
server. They use `models.py` directly, and `app.py` does not import them.
The tests in `tests/` (run with `pytest`) import `app.py` and `init_db.py`,
and build a new database in a temporary file for each run.

```mermaid
flowchart TB
    subgraph Web["Web server: flask run"]
        APP["app.py<br/>every page"]
        SCHEMAS["schemas.py<br/>Pydantic models"]
        TPL["templates/*.html"]
        STATICF["static/styles.css<br/>static/autocomplete.js"]
    end
    subgraph Scripts["Scripts: python ..."]
        INITPY["init_db.py<br/>init_db()"]
        SEEDPY["seed.py<br/>add_sample_data()"]
    end
    MODELS["models.py<br/>engine, session, tables"]
    BRANDS["brands.py<br/>BRANDS, ranked_brands()"]
    DBMSG["db_messages.py<br/>TriggerError"]
    subgraph Tests["Tests: pytest"]
        CONF["tests/conftest.py<br/>a temporary database"]
        TESTS["tests/test_assets.py<br/>tests/test_triggers.py"]
    end

    APP --> MODELS
    APP --> SCHEMAS
    APP --> BRANDS
    SEEDPY --> MODELS
    SEEDPY --> BRANDS
    INITPY --> MODELS
    APP --> DBMSG
    INITPY --> DBMSG
    CONF --> APP
    CONF --> INITPY
    CONF --> MODELS
    TESTS --> MODELS
    TESTS --> DBMSG
    APP -. "render_template()" .-> TPL
    TPL -. "url_for('static', ...)" .-> STATICF
```

## 4. Setup and run order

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
    SYNC -. "init_db.py skipped" .-> ERR["flask run starts, but the first page fails:<br/>no such table: assets"]
```

## 5. Data model

Every asset has exactly one category. It is held by at most one location
(where it is) or one employee (who has it on loan), or by nobody. The holder
is stored as two columns: `holder_type` says which table `holder_id` points
to, and both are NULL when there is no holder. When `holder_type` is set,
`holder_id` must be the id of an existing row in that table: an employee id
when it is `employee`, a location id when it is `location`. A foreign key can point to
only one table, so the holder has none (dotted lines below).
Four SQLite triggers from `init_db.py` do its job instead:

| Trigger | Fires on | Refuses, with the `TriggerError` it raises |
| --- | --- | --- |
| `asset_insert_holder_valid` | INSERT into assets | a holder_type that is not employee, location or NULL (T101); then a holder that does not exist (T102) |
| `asset_update_holder_valid` | UPDATE of holder_type or holder_id | a holder_type that is not employee, location or NULL (T101); then a holder that does not exist (T102) |
| `employee_delete_unused` | DELETE from employees | an employee who still has assets (T103) |
| `location_delete_unused` | DELETE from locations | a location that still has assets (T104) |

Every trigger error reaches Python with the same SQLite code,
`SQLITE_CONSTRAINT_TRIGGER`, so the code in the text (T101 to T104, from
`db_messages.py`) tells them apart. A trigger that already exists is kept by
`init_db.py`, so a changed message reaches only a new database.

The app also checks first, in `save_asset()` and `assets_using()`, to show a
clear message. The foreign key and the triggers catch what changes between
the app's check and its commit.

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

## 6. SQLAlchemy models

Each table is a Python class that inherits from `Base`. `__tablename__` gives
the table's name in the database; `ForeignKey("categories.id")` and the
triggers use that name, not the class name. Each `Column(...)` becomes a
column in the database. `relationship(Category)` lets you write
`asset.category` instead of a second query. `holder` is a plain Python
`@property`, not a relationship: `holder_type` says which class it is
(Employee or Location) and `holder_id` says which row, so it is drawn with
dotted arrows instead of a foreign key.

`db` is a `scoped_session`: each request gets its own session the first time
it uses `db`, and `app.py` calls `db.remove()` when the request ends.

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
    Asset "*" --> "1" Category : category relationship via category_id, loaded on first use
    Asset "*" ..> "0..1" Employee : holder when holder_type is employee
    Asset "*" ..> "0..1" Location : holder when holder_type is location
    db ..> Base : loads and saves
```

## 7. Pydantic models

A Pydantic model describes the data a page receives. `model_validate()` turns
the form's strings into typed values ("3" becomes 3, spaces are stripped), or
raises `ValidationError`. Pydantic only checks input; SQLAlchemy stores it.

- `AssetForm`: the add and edit asset form, used by `save_asset()`.
- `CategoryForm` and `NameForm`: the admin pages' one-field forms.
- `ListQuery`: the asset table's sort and page, from the URL. Bad values give
  the defaults.

The `Annotated` types put the rules for a field in one place, so several
fields can share them.

```mermaid
classDiagram
    direction LR
    class BaseModel {
        <<pydantic>>
        +model_validate(data)$
        +model_dump()
        +model_copy(update)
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

## 8. Routes

Every URL, the view function in `app.py` that handles it, and what it sends
back. A form posts back to its own URL. When the save works, the view
redirects (section 13). When it fails, the view shows the same template again
with the error messages.

```mermaid
flowchart LR
    subgraph Assets
        R1["GET /"] --> F1["list_assets()"] --> T1["assets/list.html"]
        R2["GET, POST /assets/new"] --> F2["new_asset()"] --> T2["assets/form.html"]
        R3["GET, POST /assets/#lt;int:asset_id#gt;/edit"] --> F3["edit_asset()"] --> T2
        R4["POST /assets/#lt;int:asset_id#gt;/delete"] --> F4["delete_asset()"] --> X1["redirect to /<br/>same sort and page"]
    end
    subgraph Admin
        R5["GET /admin/"] --> F5["admin_home()"] --> X2["redirect to /admin/categories"]
        R6["GET, POST /admin/#lt;list_name#gt;"] --> F6["admin_list()"] --> T3["admin/list.html"]
        R7["GET, POST /admin/#lt;list_name#gt;/#lt;int:item_id#gt;/edit"] --> F7["admin_rename()"] --> T4["admin/form.html"]
        R8["POST /admin/#lt;list_name#gt;/#lt;int:item_id#gt;/delete"] --> F8["admin_delete()"] --> X3["redirect to /admin/#lt;list_name#gt;"]
    end
```

## 9. Templates

Every page extends `base.html`, which draws the header and the flash
messages, and leaves blocks for each page to fill in. `_form.html` holds
macros that show a field's error message. Only the asset form loads
`autocomplete.js`, through the `head` block.

```mermaid
flowchart TB
    BASE["base.html<br/>header, nav, flash messages<br/>blocks: title, head, tabs, content"]
    FORMH["_form.html<br/>macros: invalid(), field_errors()"]
    TABS["admin/_tabs.html<br/>Categories, Employees, Locations"]
    LIST["assets/list.html<br/>table, sort links, pages"]
    AFORM["assets/form.html<br/>add and edit form"]
    ALIST["admin/list.html<br/>table and Add form"]
    ARENAME["admin/form.html<br/>rename form"]
    JS["static/autocomplete.js"]
    CSS["static/styles.css"]

    LIST -- extends --> BASE
    AFORM -- extends --> BASE
    ALIST -- extends --> BASE
    ARENAME -- extends --> BASE
    AFORM -- import --> FORMH
    ALIST -- import --> FORMH
    ARENAME -- import --> FORMH
    ALIST -- include --> TABS
    ARENAME -- include --> TABS
    BASE -- "link tag" --> CSS
    AFORM -- "script tag in the head block" --> JS
```

## 10. One request, start to finish

What happens when the browser opens the asset table, sorted by brand, on
page 2. Every request follows this pattern: Flask finds the view, the view
checks its input with Pydantic and reads rows with SQLAlchemy, then Jinja
turns the result into HTML.

The view loads every holder on the page before it renders: one query for the
employees and one for the locations. Without this, the template would send
one SELECT for each holder. The session keeps only weak references to the
objects it loads, so the view keeps the two lists in local variables. That
way the holders stay in the session until `list_assets()` returns, and
`asset.holder` finds them there without SQL.

```mermaid
sequenceDiagram
    actor U as User
    participant B as Browser
    participant F as Flask
    participant V as list_assets()
    participant P as ListQuery (Pydantic)
    participant S as db session (SQLAlchemy)
    participant D as SQLite
    participant J as Jinja

    U->>B: Open /?sort=brand&page=2
    B->>F: GET /?sort=brand&page=2
    F->>V: the URL matches @app.get("/")
    V->>P: parse_query(request.args)
    P-->>V: ListQuery(sort="brand", order="asc", page=2, page_size=20)
    V->>S: db.scalar(count of assets)
    Note over S: the first use of db in this request creates its session
    S->>D: SELECT count(*) FROM assets
    D-->>S: 35
    S-->>V: 35, so there are 2 pages
    V->>S: db.scalars(select(Asset), sorted, limit, offset)
    S->>D: SELECT ... FROM assets ORDER BY brand, id LIMIT 20 OFFSET 20
    D-->>S: 15 rows
    S-->>V: 15 Asset objects
    V->>S: db.scalars(select(Employee) where id is in the employee holder_ids)
    S->>D: SELECT ... FROM employees WHERE id IN (...)
    V->>S: db.scalars(select(Location) where id is in the location holder_ids)
    S->>D: SELECT ... FROM locations WHERE id IN (...)
    Note over V,S: the employees and locations lists keep these objects<br/>in the session until list_assets() returns
    V->>J: render_template("assets/list.html", assets=..., query=...)
    J->>S: asset.holder for each row
    S-->>J: db.get() finds it in the session, no SQL
    J->>S: asset.category for each row
    Note over J,S: each category is loaded on first use, then reused from the session
    J-->>V: HTML
    V-->>F: HTML
    F->>S: request ends: teardown_appcontext calls db.remove()
    F-->>B: 200 OK with the HTML
```

## 11. From a posted form to error messages

A browser sends every form value as a string. Pydantic checks the values and
converts them. When something is wrong, `form_errors()` turns Pydantic's
error list into a dictionary: field name to messages. The template shows each
message under its field.

```mermaid
flowchart TB
    FORM["request.form, all strings<br/>serial_number='  ', category_id='3', holder='location:2'"]
    DROP["Drop the empty values<br/>so a blank field counts as not sent"]
    VALIDATE["AssetForm.model_validate(data)"]
    OK["An AssetForm object<br/>category_id is now the int 3<br/>the text is stripped"]
    ERR["ValidationError<br/>exc.errors() is a list of dicts<br/>with loc, type and msg"]
    MAP["form_errors(exc)<br/>missing or string_too_short becomes<br/>'This field is required.'"]
    DICT["errors = {'serial_number': ['This field is required.']}"]
    TPL["assets/form.html<br/>f.field_errors('serial_number') shows the message<br/>f.invalid('serial_number') marks the input invalid"]

    FORM --> DROP --> VALIDATE
    VALIDATE -- valid --> OK
    VALIDATE -- invalid --> ERR --> MAP --> DICT --> TPL
```

## 12. Saving an asset

`save_asset()` saves both new and edited assets. It runs the checks in this
order and stops at the first one that fails. A failed check shows the form
again, keeping what the user typed. The database also refuses a duplicate
serial number, and a category or holder that someone deleted after the
`db.get()` check, so `commit()` can fail too. The SQLite error code
(`exc.orig.sqlite_errorcode`) says which constraint failed, and
`TriggerError.from_exc()` says which trigger. Any other `IntegrityError`, such
as a T101 bad holder_type, is raised again, so it shows as a 500 error with
its real message.

```mermaid
flowchart TB
    START(["POST /assets/new or /assets/7/edit"]) --> V{"AssetForm.model_validate<br/>passes?"}
    V -- no --> E422a["422: the form again,<br/>a message under each bad field"]
    V -- yes --> EDIT{"editing?"}
    EDIT -- yes --> VER{"the form's hidden version<br/>equals asset.version?"}
    VER -- no --> E409a["409: 'Someone else changed this asset'<br/>with a link to load the latest version"]
    VER -- yes --> REFS
    EDIT -- "no, a new asset" --> REFS{"db.get() finds the category<br/>and the holder, if one was picked?"}
    REFS -- no --> E422b["422: 'Category 9 does not exist'<br/>or 'Location 9 does not exist'"]
    REFS -- yes --> COPY["copy the fields into the Asset object<br/>db.add(asset)"]
    COPY --> COMMIT{"db.commit()"}
    COMMIT -- IntegrityError --> CODE{"db.rollback()<br/>which error?"}
    CODE -- "SQLITE_CONSTRAINT_FOREIGNKEY" --> E409b["409: 'Category 9 does not exist'"]
    CODE -- "TriggerError.HOLDER_MISSING, T102" --> E409d["409: 'Location 9 does not exist'"]
    CODE -- "SQLITE_CONSTRAINT_UNIQUE" --> E409e["409: the serial number is already in use"]
    CODE -- "anything else" --> E500["raise it again: 500"]
    COMMIT -- StaleDataError --> E409c["db.rollback()<br/>409: someone else changed this asset"]
    COMMIT -- ok --> DONE(["flash a message<br/>redirect to /"])
```

## 13. Adding an asset: Post/Redirect/Get

After a successful save, the view does not render a page. It redirects, and
the browser then loads the table with a GET. So refreshing the page repeats
the GET, and does not add the asset a second time. `flash()` keeps the
message in Flask's session cookie until the next page shows it.

```mermaid
sequenceDiagram
    actor U as User
    participant B as Browser
    participant F as Flask (app.py)
    participant S as db session
    participant D as SQLite

    U->>B: Fill in the form, click Save
    B->>F: POST /assets/new
    F->>F: save_asset(Asset()): validate with AssetForm
    F->>S: db.get(Category, 1), db.get(Location, 2)
    S->>D: SELECT ... (only rows not already in the session)
    F->>S: db.add(asset), db.commit()
    S->>D: INSERT INTO assets (..., version) VALUES (..., 1)
    F->>F: flash("Asset SN-1 added.", "success")
    Note over F: the message goes into the session cookie
    F-->>B: 302 Found, Location: /
    B->>F: GET /
    F->>F: list_assets(), base.html calls get_flashed_messages()
    F-->>B: 200 OK, the table with "Asset SN-1 added."
    Note over B: Refresh now repeats GET /, not the POST
```

## 14. Two people edit one asset: optimistic locking

Each asset has a `version` number. The edit form keeps it in a hidden field.
`version_id_col` in `models.py` makes SQLAlchemy add `AND version = <old>` to
every UPDATE and DELETE, and raise the version by 1. A save based on an old
version is refused, instead of silently overwriting the other person's change.

```mermaid
sequenceDiagram
    actor A as Alice
    actor Bo as Bob
    participant F as Flask
    participant D as SQLite

    A->>F: GET /assets/7/edit
    F-->>A: form with hidden version 1
    Bo->>F: GET /assets/7/edit
    F-->>Bo: form with hidden version 1
    A->>F: POST /assets/7/edit, version 1, brand HP
    F->>D: SELECT asset 7: version 1, it matches
    F->>D: UPDATE assets SET brand='HP', version=2 WHERE id=7 AND version=1
    D-->>F: 1 row changed
    F-->>A: 302 to /, "Asset ... saved."
    Bo->>F: POST /assets/7/edit, version 1, brand Dell
    F->>D: SELECT asset 7: version is now 2
    F-->>Bo: 409, the form with "Someone else changed this asset"<br/>and a link to load the latest version
    Note over F,D: If Alice's UPDATE lands between Bob's SELECT and his UPDATE,<br/>Bob's UPDATE ... WHERE version=1 changes 0 rows.<br/>SQLAlchemy raises StaleDataError, and Bob sees the same 409 page.
```

## 15. Life of an object in the session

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

## 16. Sorting and paging the asset table

Clicking the Brand or Category header cycles through three sort orders.
Clicking a header always goes back to page 1. `list_params()` leaves default
values out of the URL, so the default table is just `/`.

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

The URL becomes a `ListQuery`, and the `ListQuery` becomes one SQL query.
Rows with the same brand or category stay in ID order, so no row shows up on
two pages.

```mermaid
flowchart LR
    URL["/?sort=category&order=desc&page=2&page_size=10"] --> LQ["ListQuery<br/>sort='category', order='desc'<br/>page=2, page_size=10"]
    LQ --> SQL["SELECT assets.* FROM assets<br/>JOIN categories ON categories.id = assets.category_id<br/>ORDER BY categories.name DESC, assets.id<br/>LIMIT 10 OFFSET 10"]
    BAD["/?page=abc"] --> DEF["validation fails, so parse_query()<br/>returns the defaults: ListQuery()"]
    BIG["/?page=99"] --> LAST["page is past the last page:<br/>redirect to the last page"]
```

## 17. Admin pages

The categories, employees and locations pages share one set of views. The
`LISTS` dictionary in `app.py` holds what differs between them: the
SQLAlchemy model, the Pydantic form, the labels and the maximum length. A
duplicate category or location name makes `commit()` raise `IntegrityError`,
which shows "already exists" under the field.

```mermaid
flowchart TB
    URL["/admin/#lt;list_name#gt;"] --> SPEC{"get_spec(list_name):<br/>a key in LISTS?"}
    SPEC -- no --> NF["404"]
    SPEC -- categories --> C["ListSpec<br/>model Category, form CategoryForm<br/>up to 50 characters"]
    SPEC -- employees --> E["ListSpec<br/>model Employee, form NameForm<br/>up to 100 characters"]
    SPEC -- locations --> L["ListSpec<br/>model Location, form NameForm<br/>up to 100 characters"]
    C --> VIEWS
    E --> VIEWS
    L --> VIEWS
    VIEWS["The same three views for every list<br/>admin_list: the table and the Add form<br/>admin_rename: the rename form<br/>admin_delete: delete"]
```

An item that an asset still uses cannot be deleted. `assets_using()` counts
those assets first. If another request adds an asset between the count and
the commit, the database refuses the DELETE: the foreign key for a category,
a trigger for an employee or a location.

```mermaid
flowchart LR
    DEL["POST /admin/locations/3/delete"] --> GET{"db.get(Location, 3)"}
    GET -- None --> NF["flash: Location 3 not found"]
    GET -- found --> COUNT{"assets_using(item)<br/>SELECT count(*) FROM assets<br/>WHERE holder_type='location'<br/>AND holder_id=3"}
    COUNT -- "1 or more" --> REFUSE["flash: Location 'Warehouse' still has 4 assets.<br/>Move or delete them first."]
    COUNT -- 0 --> COMMIT{"db.delete(item)<br/>db.commit()"}
    COMMIT -- ok --> GO["flash: Location 'Warehouse' deleted."]
    COMMIT -- "IntegrityError<br/>location_delete_unused" --> RACE["db.rollback()<br/>flash: Location 'Warehouse' was not deleted:<br/>an asset now uses it."]
    NF --> BACK["redirect to /admin/locations"]
    REFUSE --> BACK
    GO --> BACK
    RACE --> BACK
```

## 18. Brand autocomplete

The server decides the order of the suggestions: the most used brands first,
then A to Z. The JavaScript then completes what you type with the first
suggestion that starts with it. Any other brand can still be typed and saved.

```mermaid
flowchart LR
    Q["SELECT brand, count(*)<br/>FROM assets GROUP BY brand"] --> R["ranked_brands(usage)<br/>in brands.py"]
    B["BRANDS in brands.py<br/>117 names"] --> R
    R --> O["one list: most used first,<br/>then A to Z ignoring case"]
    O --> DL["#lt;datalist#gt; options<br/>in assets/form.html"]
    DL --> JS["autocomplete.js bestMatch():<br/>an exact match ignoring case,<br/>else the first option that starts with the text"]
```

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
    Completing --> Typing : Escape puts back what was typed
    Completing --> Typing : Tab, Right arrow or Enter keeps the completion
```

## 19. Sample data: seed.py

`seed.py` is a script that you run yourself, like `init_db.py`. The web
server is not involved: the script uses the SQLAlchemy session from
`models.py` directly. Its `if __name__ == "__main__":` block reads the
options with `argparse`, then calls `add_sample_data()`. Running it again
adds more assets, but no duplicate locations or employees. With
`--random-seed`, it makes the same data each time.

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
