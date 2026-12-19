# Changes

Every change to this project, with the code that changed, why it changed and
how it works now. Each section is a commit, and holds the changes that commit
contains: `git show <hash>` shows the same changes. Changes that are not
committed yet are in a last section, `Not committed yet`, which gets the
commit's hash after the commit. `~/.claude/CLAUDE.md` says how to keep this
file up to date.

The log starts after commit `fd4054e`, so the commits before `b9e0c37` have no
section. Commit `f3efa1e` has none either: no logged change went into it.

## Contents

Each link goes to the changes in that commit, oldest first.

- [b9e0c37 handle server-down and failed loads in the UI, JSON errors under /api, fewer queries for the asset table](#b9e0c37)
- [2b91456 added mcp server for claude desktop that calls the json api, fixed asset form options import, changes.md contents links, moved changes.md rules to global claude.md](#2b91456)
- [6ca9098 MCP tests call the tools through an MCP client like an agent, update_asset requires holder](#6ca9098)
- [13de147 update_asset requires description](#13de147)
- [297e96e moved engine and session to database.py, one DBError enum for sqlite error codes and trigger texts](#297e96e)
- [0dc4392 added mermaid section on MCP start, handshake, discovery and calls, documented the 10-second timeout](#0dc4392)
- [2f9f353 added asgi.py to serve Flask and the MCP server in one process on a web host, moved settings to config.py and .env](#2f9f353)
- [08d9c27 seed adds 1000 employees and 10000 assets with a bulk insert, 20 locations, --employees option](#08d9c27)
- [0970ddc database folder with sqlite.py and pg.py, picked from DATABASE_URL, postgres triggers and NOCASE collation, tests on either database](#0970ddc)
- [51bc215 seed.py resets the database first: drops every table and runs init_db(), then adds the sample data](#51bc215)
- [ac1984a mermaid.md section 26: one MCP tool call from Claude's POST to a Flask route, asgi.py and mcp_server.py docstrings name the path](#ac1984a)
- [db6b95d filters for every column of the asset table and the admin lists: contains ignoring case, exact=true in the API, MCP list tools take the filters](#db6b95d)
- [2caefe6 mermaid.md section 22 on filtering, exact toggle beside each filter (<filter>_exact in the API), popover lists for category, brand and held by, a clear button inside each filter box](#2caefe6)
- [Not committed yet](#not-committed)

<a id="b9e0c37"></a>

## b9e0c37 handle server-down and failed loads in the UI, JSON errors under /api, fewer queries for the asset table

### API calls no longer fail silently when the server is down

**Files:** `static/js/api.js`

**Why:** `fetch()` does not return a response when the server cannot be
reached. It throws an error. Nothing caught that error, so when the server was
down, clicking Save or Delete did nothing at all, and the user saw no message.

**How:** `api()` catches the error and returns a normal failed result with
status 0. Every caller already handles `ok: false`, so every page now shows
an error message. `errorsOf()` turns status 0 into a message (see "Error
messages say what happened, why, and who to ask" below).

```diff
 export async function api(method, url, body) {
   ...
-  const response = await fetch(url, options);
+  let response;
+  try {
+    response = await fetch(url, options);
+  } catch {
+    return { ok: false, status: 0, data: null }; // offline, or the server is down
+  }
   const data = await response.json().catch(() => null);
   return { ok: response.ok, status: response.status, data };
 }
```

### The asset form handles a failed load of its choices

**Files:** `static/js/assets.js`, `templates/assets/form.html`,
`templates/admin/form.html`, `static/js/admin.js`

**Why:** `init()` read `.data` from `GET /api/assets/options` without checking
whether the call worked. If it failed, `options` became `null`, and the
template broke on `options.categories`.

**How:** `init()` checks `result.ok`. When it is false, the new `fail()`
method shows the error and hides the form. `loadAsset()` uses `fail()` too,
and returns `false`, so `init()` stops and does not mark the form ready. The
flag that hides the form was called `missing`. It now also covers a load that
failed, so it is called `failed` in both forms.

```diff
-    missing: false, // the asset does not exist
+    failed: false, // the form cannot be shown: the asset does not exist, or a load failed

     async init() {
-      this.options = (await api("GET", "/api/assets/options")).data;
+      const result = await api("GET", "/api/assets/options");
+      if (!result.ok) return this.fail(result);
+      this.options = result.data;
       await this.$nextTick();
-      if (assetId) await this.loadAsset();
+      if (assetId && !(await this.loadAsset())) return;
       this.ready = true;
     },

+    fail(result) {
+      this.errors = errorsOf(result);
+      this.failed = true;
+    },
```

```diff
-    <form @submit.prevent="save" x-show="!missing" novalidate>
+    <form @submit.prevent="save" x-show="!failed" novalidate>
```

### Forms send one request for each save, even after a double click

**Files:** `static/js/assets.js`, `static/js/admin.js`,
`templates/assets/form.html`, `templates/admin/form.html`,
`templates/admin/list.html`

**Why:** nothing stopped a second click while the first save was still on its
way. A double click on Save sent the request twice. The second request then
failed with 409 (a duplicate serial number, or an old version), and its error
showed for a moment before the page moved on.

**How:** each form has a `saving` flag. `save()` or `add()` returns at once if
the flag is set, sets it before calling the API, and clears it when the call
fails. The button binds `:disabled` to the flag. On success the flag stays
set, because the page is about to move to another URL, so the button stays
disabled until it does.

```diff
+    saving: false, // true while a save is on its way, so a double click sends one

     async save() {
+      if (this.saving) return;
+      this.saving = true;
       const result = assetId ? await api("PUT", ...) : await api("POST", ...);
       if (result.ok) {
+        // saving stays true: the button stays disabled while the table loads.
         ...
         location.href = "/";
         return;
       }
+      this.saving = false;
       this.errors = errorsOf(result);
```

```diff
-        <button type="submit" class="btn btn-primary" :disabled="!ready">Save</button>
+        <button type="submit" class="btn btn-primary" :disabled="!ready || saving">Save</button>
```

### The rename form waits for the item before it can be saved

**Files:** `static/js/admin.js`, `templates/admin/form.html`

**Why:** the asset form disabled Save until its data had loaded, but the
rename form did not. Saving before the item loaded sent an empty name.

**How:** `renameForm` has a `ready` flag, set at the end of `init()`, and Save
is disabled until it is true.

```diff
+    ready: false, // false until the item has loaded
     ...
       this.oldName = this.name = result.data.name;
+      this.ready = true;
```

### Flask's own errors under /api come back as JSON

**Files:** `api/__init__.py`, `tests/test_assets.py`

**Why:** only a `ServiceError` became JSON. A URL under `/api` with no route
(404), a wrong method (405) or a crash (500) came back as Flask's HTML error
page. The pages coped, but any other client of the API got HTML when it
expected JSON.

**How:** a second error handler catches every `HTTPException`. It is
registered with `app_errorhandler`, not `errorhandler`, because a URL that
matches no route belongs to no blueprint. Only an app-wide handler sees its
404. For a path outside `/api`, the handler returns the exception unchanged,
so the pages keep Flask's HTML error pages. Flask hands an unhandled crash to
this handler as an `InternalServerError`, which is an `HTTPException`, so 500
is covered as well.

```diff
+from werkzeug.exceptions import HTTPException
 ...
+# app_errorhandler, not errorhandler: a URL that matches no route belongs to no
+# blueprint, so only an app-wide handler sees its 404.
+@bp.app_errorhandler(HTTPException)
+def http_error(exc):
+    if not request.path.startswith(bp.url_prefix + "/"):
+        return exc  # a page: Flask's usual HTML error page
+    return {"errors": {"_form": http_error_messages(exc)}, "conflict": False}, exc.code
```

```diff
+def test_api_http_errors_are_json(client):
+    r = client.get("/api/nope")
+    assert r.status_code == 404
+    ...
+def test_page_errors_stay_html(client):
+    r = client.get("/nope")
+    assert r.status_code == 404
+    assert r.mimetype == "text/html"
```

### A missing category or holder always gives 422

**Files:** `services/assets.py`

**Why:** `_save()` checks that the category and holder exist and answers 422
if one does not. If someone deleted the category between that check and the
commit, the database refused the row, and the same message came back as 409.
For the user it is the same problem, so it should have the same status.

**How:** the `IntegrityError` branches raise `Invalid` (422) for a foreign key
or a T102 trigger error, and `Conflict` (409) only for a duplicate serial
number. Each branch raises its own error, so the shared `errors` variable is
gone.

```diff
         code = exc.orig.sqlite_errorcode
         if code == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:  # assets.category_id
-            errors = {"category_id": [f"Category {data.category_id} does not exist"]}
-        elif TriggerError.from_exc(exc) is TriggerError.HOLDER_MISSING:
-            errors = {"holder": [...]}
-        elif code == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
-            errors = {"serial_number": [...]}
-        else:
-            raise
-        raise Conflict(errors) from None
+            raise Invalid({"category_id": [f"Category {data.category_id} does not exist"]}) from None
+        if TriggerError.from_exc(exc) is TriggerError.HOLDER_MISSING:  # a trigger from init_db.py
+            raise Invalid({"holder": [...]}) from None
+        if code == sqlite3.SQLITE_CONSTRAINT_UNIQUE:  # serial numbers are unique
+            raise Conflict({"serial_number": [...]}) from None
+        raise  # an error we did not expect: let it through as it is
```

### The asset table loads holders and categories in a fixed number of queries

**Files:** `services/assets.py`, `tests/test_assets.py`

**Why:** `list_assets()` loaded the page's employees and locations into two
variables that it never used (`# noqa: F841`). They only existed to keep
the objects alive in the session, so that `asset.holder` would find them
there without a query. That worked, but it was hidden. Deleting the "unused"
variables would have quietly brought back one query per row. The category of
each row was also loaded lazily, with one query for each new category.

**How:** `load_holders()` returns a dict of holders by `(holder_type, id)`,
with one query per holder table. `list_assets()` passes the dict to
`asset_dict()`, which looks each holder up in it. When it gets no dict (for a
single asset), `asset_dict()` still uses `asset.holder`. The rows'
categories are loaded with `selectinload(Asset.category)`: one more query for
all of them.

```diff
+def load_holders(assets):
+    holders = {}
+    for holder_type, model in HOLDERS.items():
+        ids = {a.holder_id for a in assets if a.holder_type == holder_type}
+        if ids:
+            for holder in db.scalars(select(model).where(model.id.in_(ids))):
+                holders[holder_type, holder.id] = holder
+    return holders

-def asset_dict(asset):
-    holder = asset.holder
+def asset_dict(asset, holders=None):
+    if holders is None:
+        holder = asset.holder
+    else:
+        holder = holders.get((asset.holder_type, asset.holder_id))
```

```diff
-    stmt = select(Asset)
+    # selectinload: every row's category in one more query, not one per category.
+    stmt = select(Asset).options(selectinload(Asset.category))
     ...
     assets = db.scalars(stmt).all()
-    eid = [a.holder_id for a in assets if a.holder_type == "employee"]
-    lid = [a.holder_id for a in assets if a.holder_type == "location"]
-    employees = db.scalars(select(Employee).where(Employee.id.in_(eid))).all()  # noqa: F841
-    locations = db.scalars(select(Location).where(Location.id.in_(lid))).all()  # noqa: F841
+    holders = load_holders(assets)
     return {
-        "items": [asset_dict(a) for a in assets],
+        "items": [asset_dict(a, holders) for a in assets],
```

### A bad value in the table's address keeps the good ones

**Files:** `api/assets.py`, `tests/test_assets.py`

**Why:** if any value in the query string was invalid, `parse_query()`
returned all the defaults. So `?sort=brand&page=abc` lost the brand sort as
well as the bad page.

**How:** when validation fails, `parse_query()` reads the names of the bad
fields from `exc.errors()`, drops only those, and validates again. The fields
that were dropped get their defaults.

```diff
 def parse_query(values):
+    values = values.to_dict()
     try:
-        return ListQuery.model_validate(values.to_dict())
-    except ValidationError:
-        return ListQuery()
+        return ListQuery.model_validate(values)
+    except ValidationError as exc:
+        bad = {error["loc"][0] for error in exc.errors()}
+        return ListQuery.model_validate({k: v for k, v in values.items() if k not in bad})
```

### The architecture is described as layers, not MVC

**Files:** `app.py`, `api/__init__.py`, `services/__init__.py`,
`web/__init__.py`, `README.md`, `mermaid.md`

**Why:** the docs called the app MVC, with `api/` as the controller and
`web/` as the view. That does not fit. In MVC, one request goes to a
controller, which picks a view. Here a page and its data come in two separate
requests, handled by different code. The app is also not a single-page app:
Flask picks the page for each URL, and every link loads a new page.

**How:** the docstrings, the README and `mermaid.md` now describe four
layers: pages, API, services and data. They call the app a multi-page app
whose pages draw their data in the browser. Section 3 of `mermaid.md` was
rewritten. It has a table that compares the app with server-rendered pages
and with a single-page app, and a diagram of the two requests. Its file table
uses the new layer names.

```diff
-The app is split model / view / controller:
+The app is built in layers. Each layer calls only the one below it:
 
-    models.py, services/   model: tables, and the rules for changing them
-    api/                   controller: the JSON API at /api, which calls services
-    web/, templates/,      view: pages whose JavaScript calls the API and
-    static/js/             shows what it returns
+    web/, templates/,      pages: Flask sends each page's HTML with no data in
+    static/js/             it; Alpine.js on the page calls the API and fills it in
+    api/                   the JSON API at /api: reads the request, calls a service
+    services/, schemas.py  the rules: checks, version numbers, database errors
+    models.py              the tables (SQLAlchemy) in one SQLite file
```

### Out-of-date comments about where trigger errors are read

**Files:** `db_messages.py`, `init_db.py`

**Why:** the comments said `app.py` compares trigger errors with
`TriggerError`. That code moved to `services/assets.py` when the app was split
into services.

**How:** the comments now name `services/assets.py`.

```diff
-"""Errors the SQLite triggers raise (init_db.py) and app.py looks for.
+"""Errors the SQLite triggers raise (init_db.py) and services/assets.py looks for.
```

### Error messages say what happened, why, and who to ask

**Files:** `api/__init__.py`, `static/js/api.js`, `tests/test_assets.py`,
`mermaid.md`

**Why:** the general error messages were short and informal, such as "Could
not reach the server. Is it running?" or "Something went wrong (error 500)."
The user asked for a more professional form: what the error is, then its
possible causes, then a line about who to contact.

**How:** each general error is now three messages under `_form`: what
happened, `Possible causes: ...`, and "If the problem continues, please
contact the site administrator." A form shows them as three lines. A message
at the top of the page joins them into one line. On the server, `HTTP_ERRORS`
holds the text for 404, 405 and 500, and any other status gets a general
text. In the browser, `errorsOf()` writes the same three parts for "server
not reached" (status 0) and for an error without JSON. Errors from the
services, such as "Serial number 'SN1' is already in use", say exactly what
to fix, so they are unchanged.

```diff
+HTTP_ERRORS = {
+    404: ("The requested item or address was not found (error 404).",
+          "Possible causes: the address is mistyped, or the item was deleted."),
+    405: ("This address does not accept this kind of request (error 405).",
+          "Possible causes: the page is out of date, or the request went to the wrong address."),
+    500: ("The server ran into an unexpected error (error 500).",
+          "Possible causes: a fault in the application, or a problem with the database."),
+}
+CONTACT = "If the problem continues, please contact the site administrator."
+
+def http_error_messages(exc):
+    what, causes = HTTP_ERRORS.get(exc.code, (
+        f"The request could not be completed: {exc.name} (error {exc.code}).",
+        "Possible causes: the request was not valid for this address.",
+    ))
+    return [what, causes, CONTACT]
```

```diff
+const CONTACT = "If the problem continues, please contact the site administrator.";
+
 export function errorsOf(result) {
-  return result.data?.errors ?? { _form: [`Something went wrong (error ${result.status}).`] };
+  if (result.data?.errors) return result.data.errors;
+  if (result.status === 0) {
+    return { _form: [
+      "The server could not be reached.",
+      "Possible causes: the server is not running, or the network connection is down.",
+      CONTACT,
+    ] };
+  }
+  return { _form: [
+    `The server sent an unexpected response (error ${result.status}).`,
+    "Possible causes: the server is restarting, or a fault in the application.",
+    CONTACT,
+  ] };
 }
```

### CLAUDE.md and changes.md added

**Files:** `CLAUDE.md`, `changes.md`

`CLAUDE.md` tells Claude to log every code change here, under the commit that
was current before the change. This file starts with the changes made on top
of `fd4054e`.

<a id="2b91456"></a>

## 2b91456 added mcp server for claude desktop that calls the json api, fixed asset form options import, changes.md contents links, moved changes.md rules to global claude.md

### Asset form options: import Employee and Location again

**Files:** `services/assets.py`, `tests/test_assets.py`

**Why:** `GET /api/assets/options` answered 500 with `NameError: name
'Location' is not defined`, so the asset form could not load its choices.
The entry "fewer queries for the asset table" in this commit replaced the
holder queries with `load_holders()`, and removed `Employee` and `Location`
from the import, but `form_options()` still uses both. No test called the
endpoint, so the tests still passed.

**How:** the import names them again. A new test, `test_form_options`,
calls the endpoint and checks the employees, the locations and the brand
order, so a missing name now fails a test. In Python, a missing import shows
only when that line runs, not when the module loads.

```diff
-from models import HOLDERS, Asset, Category, db
+from models import HOLDERS, Asset, Category, Employee, Location, db
```

```diff
+def test_form_options(client, holders):
+    post_asset(client)
+    r = client.get("/api/assets/options")
+    assert r.status_code == 200
+    assert r.json["employees"] == [{"id": 1, "name": "Ann"}]
+    assert r.json["locations"] == [{"id": 1, "name": "HQ"}]
+    assert r.json["brands"][0] == "Dell"  # the brand in use comes first
```

### MCP server for Claude Desktop

**Files:** `mcp_server.py`, `tests/test_mcp_server.py`, `pyproject.toml`,
`uv.lock`, `README.md`, `mermaid.md`

**Why:** the user wanted Claude Desktop, on the same Windows computer, to
add, read, edit and delete data in this app, preferably through the API
calls the app already has.

**How:** `mcp_server.py` is an MCP server built with the official `mcp`
package (version 2, where the class is `MCPServer`; version 1 called it
`FastMCP`). MCP is the protocol Claude uses to discover and call tools.
Claude Desktop starts the file as a child process and sends JSON-RPC
messages over its stdin and stdout (the stdio transport).

- `@server.tool()` turns a plain function into a tool. The SDK builds the
  tool's input schema from the type hints, so `Literal["categories",
  "employees", "locations"]` becomes an enum Claude must pick from, and the
  docstring becomes the description Claude reads to choose a tool.
- Each of the 11 tools sends one HTTP request to `/api` with `httpx`, the
  same request the browser sends with `fetch`. The MCP server has no rules
  of its own: the API and the services check everything. README.md explains
  why this is better here than calling `services/` directly.
- `call()` turns every failure into a `ToolError`. The SDK shows a
  `ToolError`'s message to Claude, but shows any other exception only as
  "Error executing tool". So the API's `{"errors": ..., "conflict": ...}`
  becomes plain lines, such as `category_id: Category 99 does not exist`, and
  a refused connection becomes "Start it with: uv run flask run".
- `ToolAnnotations` tell Claude Desktop which tools only read
  (`readOnlyHint`), which only add (`destructiveHint=False`), and which can
  overwrite or delete. The client can use them to decide what to ask the
  user before running.
- `update_asset` sends every field, like `PUT /api/assets/<id>`, with the
  version Claude read. So optimistic locking works for Claude as it does
  for the pages: a stale version gets a 409.
- The tests swap the module's `client` for one with `httpx.WSGITransport`,
  which calls the Flask app in the same process: no server, no port. One
  test calls a tool through `mcp.Client`, the way Claude Desktop does, to
  check that an API error arrives as an error result with its message.

```diff
+client = httpx.Client(base_url=API_URL, timeout=10)
+server = MCPServer("assets", instructions=(...))
+
+READ = ToolAnnotations(readOnlyHint=True)
+ADD = ToolAnnotations(readOnlyHint=False, destructiveHint=False)
+CHANGE = ToolAnnotations(readOnlyHint=False, destructiveHint=True)
+
+def call(method, path, **kwargs):
+    try:
+        response = client.request(method, path, **kwargs)
+    except httpx.TransportError:
+        raise ToolError(
+            f"The asset app is not answering at {API_URL}. "
+            "Start it with: uv run flask run"
+        ) from None
+    try:
+        body = response.json()
+    except ValueError:
+        raise ToolError(...) from None
+    if response.is_error:
+        raise ToolError(error_text(response.status_code, body))
+    return body
+
+@server.tool(annotations=CHANGE)
+def update_asset(asset_id: int, version: int, serial_number: str,
+                 category_id: int, brand: str, holder: str | None = None,
+                 description: str = "") -> dict:
+    body = {"version": version, "serial_number": serial_number, ...}
+    return call("PUT", f"/assets/{asset_id}", json=body)
+
+if __name__ == "__main__":
+    server.run()  # stdio
```

```diff
 dependencies = [
     "flask>=3.1",
+    "httpx>=0.29.0",
+    "mcp>=2.3.0",
     "pydantic>=2.12",
```

```diff
+@pytest.fixture
+def api(fresh_db, monkeypatch):
+    test_client = httpx.Client(transport=httpx.WSGITransport(app=app), base_url="http://test/api")
+    monkeypatch.setattr(mcp_server, "client", test_client)
```

README.md has a new section on setting up Claude Desktop and on why the
server goes through the API. mermaid.md adds the server to the system
overview and to the file tables.

### changes.md gets a contents list, and CLAUDE.md makes logging a hard rule

**Files:** `CLAUDE.md`, `changes.md`

The user asked for two things. First, CLAUDE.md should make it clear that
`changes.md` must always be updated. Its rule is now "Rule 1" at the top,
marked as required, with a check to run before finishing: every file in
`git status` must be named on a `**Files:**` line. Second, the top of
`changes.md` should have a link to each commit's batch of changes. It now has
a `## Contents` list. Each section has an anchor named after its short hash,
such as `<a id="b9e0c37"></a>`, and each link points to one, such as
`(#b9e0c37)`. CLAUDE.md says how to add both for a new section. `CLAUDE.md`
now counts as a doc that needs a short entry, like `README.md` and
`mermaid.md`.

### The changes.md rules move to the global CLAUDE.md, with a hook that checks them

**Files:** `CLAUDE.md`

The user asked for the changes.md hook to apply to every Claude project, and
gave a Google Doc with the rules to use instead of this project's CLAUDE.md.
The doc's rules are now `~/.claude/CLAUDE.md`, which Claude reads in every
project. They are the rules this file had, made general: any file counts, any
`*.md` change needs a short entry, a project can opt out with a
`.no-changes-log` file, and a repository with no commits uses a `no-commits`
section. This project's `CLAUDE.md` keeps only what is its own: the
instruction to explain the Flask, SQLAlchemy, Pydantic and Alpine.js ideas
behind each change.

The hook, `~/.claude/hooks/changes_log.py`, is outside this repository and
runs twice in every turn. When the user sends a prompt, it records a
fingerprint of every uncommitted file. When Claude tries to finish, it
compares the files with those fingerprints, so only the files changed in that
turn count, and not the user's own edits. Each one must be named on a
`**Files:**` line in the current commit's section, `changes.md` must have
changed in the turn, and the Contents links, anchors and headings must match.
If not, Claude is told what is missing and must carry on. A second failure
ends the turn with a warning to the user instead, so the hook cannot loop.

<a id="6ca9098"></a>

## 6ca9098 MCP tests call the tools through an MCP client like an agent, update_asset requires holder

### update_asset requires the holder (your own edit)

**Files:** `mcp_server.py`

**Why:** this is your edit, logged here so that every changed file has an
entry. `update_asset` replaces every field of an asset, so a holder the agent
leaves out would be cleared without the agent meaning to. Now the agent must
send `holder` on every update: the current one to keep it, or `null` to clear
it.

**How:** MCPServer builds each tool's input schema from the function's type
hints. A parameter with no default goes into the schema's `required` list, so
the client (and Claude) sees that it must send it. `str | None` keeps `null`
as an allowed value, so "a null holder clears it" in the docstring is still
true. `description` keeps its `""` default. The `list_assets` docstring also
says that the API drops invalid parameters, so the agent knows a bad `sort`
is ignored and not an error.

```diff
 def list_assets(
-    total, page and pages: call again with the next page to see more."""
+    total, page and pages: call again with the next page to see more. Invalid parameters are dropped by the API."""
 def update_asset(
-    holder: str | None = None,
+    holder: str | None,
     description: str = "",
```

### The MCP tests call the tools through an MCP client, as an agent does

**Files:** `tests/test_mcp_server.py`

**Why:** you asked for the MCP server tests to use an MCP client to simulate
an actual agent calling the tools. Most of the old tests called the Python
functions directly (`mcp_server.create_asset(...)`). That skips everything
MCP adds between Claude and the function: the JSON-RPC `tools/call` message,
the check of the arguments against the tool's input schema, and the
conversion of the result or `ToolError` into MCP content. Two of them also
broke when `holder` in `update_asset` stopped having a default.

**How:** every test now goes through an `mcp.Client` session. An `Agent`
helper does what Claude does with a result. `use()` checks that `is_error` is
false and parses the JSON text in `content[0]`: a tool that returns a `dict`
has no structured content, so the agent reads text. `fails()` checks that
`is_error` is true and returns the message the agent would read. The tests
are now `async` because the client is. anyio's pytest plugin, installed with
`mcp`, runs every test marked `pytest.mark.anyio`, and the `anyio_backend`
fixture picks asyncio. The `agent` fixture is an async generator fixture: it
opens the session, yields the `Agent`, and closes the session after the test.

The tests read as an agent's tasks:

- What the agent learns before it calls anything: the server's instructions,
  11 tools, their read-only and destructive annotations, and the input
  schemas built from the type hints (`required`, `"type": "integer"`, the
  `Literal` as an `enum`).
- "Give Ann a Dell laptop": look up the category and employee ids by name
  with `asset_options`, then `create_asset`.
- Read, edit and delete with the version from `get_asset`.
- A stale version: the error says "Read the item again", the agent does,
  and the retry works.
- Paging with `page` and `page_size`. Managing locations, including the
  refusal to delete one that an asset still uses.
- Bad arguments (`list_name="printers"`, `asset_id="the Dell one"`) are
  refused by Pydantic's schema check before the tool function runs.
- API errors and "the app is not running" reach the agent as error text.

Most tests connect in-process (`Client(mcp_server.server)`), and
`httpx.WSGITransport` sends the tools' HTTP requests straight to the Flask
app. `test_over_stdio` runs the whole path the way Claude Desktop runs it.
Werkzeug's `make_server` serves the Flask app on a free port in a thread.
`StdioServerParameters` starts `mcp_server.py` as a child process with
`ASSET_API_URL` pointing at that port. The client then talks to it over its
stdin and stdout. The child's stderr log goes to a temporary file through
`stdio_client(params, errlog=...)`.

```diff
+pytestmark = pytest.mark.anyio
+
+class Agent:
+    async def use(self, tool, **arguments):
+        result = await self.session.call_tool(tool, arguments)
+        assert not result.is_error, result.content[0].text
+        return json.loads(result.content[0].text)
+
+    async def fails(self, tool, **arguments):
+        result = await self.session.call_tool(tool, arguments)
+        assert result.is_error, result.content[0].text
+        return result.content[0].text
+
+@pytest.fixture
+async def agent(fresh_db, monkeypatch):
+    test_client = httpx.Client(transport=httpx.WSGITransport(app=app), base_url="http://test/api")
+    monkeypatch.setattr(mcp_server, "client", test_client)
+    async with Client(mcp_server.server) as session:
+        yield Agent(session)
+
+async def test_stale_version_tells_the_agent_how_to_recover(agent, holders):
+    ...
+    error = await agent.fails("delete_asset", asset_id=created["id"], version=created["version"])
+    assert "Read the item again" in error
+    fresh = await agent.use("get_asset", asset_id=created["id"])
+    await agent.use("delete_asset", asset_id=fresh["id"], version=fresh["version"])
+
+async def test_over_stdio(api_url, tmp_path):
+    params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"],
+                                   env={"ASSET_API_URL": api_url}, cwd=ROOT)
+    with open(tmp_path / "stderr.txt", "w") as errlog:
+        async with Client(stdio_client(params, errlog=errlog)) as session:
-def test_asset_crud(api, holders):
-    created = mcp_server.create_asset("SN1", 1, "Dell", holder="employee:1")
-    asset = mcp_server.get_asset(created["id"])
-    updated = mcp_server.update_asset(asset["id"], asset["version"], "SN1", 1, "Lenovo",
-                                      holder=asset["holder"])
```

<a id="13de147"></a>

## 13de147 update_asset requires description

### update_asset requires the description too (your own edit)

**Files:** `mcp_server.py`

**Why:** `update_asset` replaces every field of an asset. With a `""`
default, an agent that left out `description` would wipe the description
without meaning to. This finishes the change from the previous commit's entry
"update_asset requires the holder": now every field the update replaces must
be sent.

**How:** MCPServer builds the tool's input schema from the type hints. With no
default, `description` goes into the schema's `required` list, so the client
(and Claude) sees that it must send it. To keep it, the agent copies the
description it read with `get_asset`, as the docstring says. The tests already
pass `description` on every `update_asset` call, so they did not change.

```diff
 def update_asset(
     holder: str | None,
-    description: str = "",
+    description: str,
```

<a id="297e96e"></a>

## 297e96e moved engine and session to database.py, one DBError enum for sqlite error codes and trigger texts

### db_messages.py becomes database.py, and holds the engine and the session

**Files:** `db_messages.py` (renamed to `database.py`), `database.py`,
`models.py`, `app.py`, `init_db.py`, `seed.py`, `services/assets.py`,
`services/lists.py`, `tests/conftest.py`, `tests/test_assets.py`,
`tests/test_triggers.py`, `README.md`, `mermaid.md`

**Why:** `models.py` did two jobs: it described the tables and it opened the
connection. Now `database.py` is about the connection and its errors, and
`models.py` is only about the tables.

**How:** SQLAlchemy does not need the two together. A model class inherits
from `Base`, which only records the tables in `Base.metadata`. It does not
know about any database. The engine knows how to connect, and the session
(`db`) sends the models' SQL through the engine it is bound to. They meet only
when used, as in `Base.metadata.create_all(engine)` or `db.get(Asset, 1)`.

`db` is bound to `engine`, so the engine moved with it, and so did `DATABASE`
(the file path) and the listener that turns on foreign keys for each new
connection. If they had stayed in `models.py`, `database.py` would have to
import from it. Now neither file imports the other. Every file that used
`db`, `engine` or `DATABASE` imports it from `database`. `TriggerError`, which
was in `db_messages.py`, became `DBError`: see the next entry.

```diff
 # database.py
+DATABASE = os.environ.get(
+    "DATABASE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets.sqlite")
+)
+
+engine = create_engine(f"sqlite:///{DATABASE}")
+
+# One session per request; app.py removes it when the request ends.
+db = scoped_session(sessionmaker(bind=engine))
+
+
+@event.listens_for(engine, "connect")
+def enable_foreign_keys(dbapi_connection, connection_record):
+    dbapi_connection.execute("PRAGMA foreign_keys = ON")

 # models.py: the same lines removed

 # app.py
-from models import db
+from database import db

 # init_db.py
-from db_messages import TriggerError
-from models import DATABASE, Base, Category, engine
+from database import DATABASE, DBError, engine
+from models import Base, Category

 # services/lists.py and seed.py
-from models import Asset, Category, Employee, Location, db
+from database import db
+from models import Asset, Category, Employee, Location
```

### DBError: one enum for the SQLite error codes and the trigger texts

**Files:** `database.py`, `init_db.py`, `services/assets.py`,
`tests/test_triggers.py`, `mermaid.md`

**Why:** the codes the app looks for were `sqlite3` constants written where
they were used, and the trigger errors were in a separate enum,
`TriggerError`. To find out what went wrong, `_save()` had to check the code
for some errors and the text for others. Now one enum lists them all, and one
method finds the right one.

**How:** when SQLite refuses a write, SQLAlchemy raises its own
`IntegrityError` and keeps the `sqlite3` exception in `exc.orig`. Its
`sqlite_errorcode` is a plain number that says which kind of constraint
failed. That is enough for a foreign key or a unique column. All four triggers
share the one code `SQLITE_CONSTRAINT_TRIGGER`, so for that code
`DBError.get_error()` looks up the text from `RAISE(ABORT, ...)` instead. It
returns `None` for any other error, and `_save()` then raises the error again.

`DBError` is a plain `Enum`, because its values are numbers and texts. A
member of a plain `Enum` never equals its value: `1811 == DBError.TRIGGER` is
false, and `1811 == DBError.TRIGGER.value` is true. So compare a number from
SQLite with `.value`, and compare the result of `get_error()` with the member.

The texts no longer start with T101 to T104, since the whole text is compared
and each one is different. `init_db.py` keeps triggers that already exist, so
an older database still raises `"T102: asset holder does not exist"`, which no
`DBError` matches: the user would get a 500 error instead of a 422. After this
change, delete `assets.sqlite`, then run `init_db.py` and `seed.py` again.

```diff
 # database.py
+class DBError(Enum):
+    FOREIGN_KEY = sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY
+    UNIQUE = sqlite3.SQLITE_CONSTRAINT_UNIQUE
+    TRIGGER = sqlite3.SQLITE_CONSTRAINT_TRIGGER
+    BAD_HOLDER_TYPE = "asset holder_type must be employee or location"
+    HOLDER_MISSING = "asset holder does not exist"
+    EMPLOYEE_HAS_ASSETS = "employee still has assets"
+    LOCATION_HAS_ASSETS = "location still has assets"
+
+    @classmethod
+    def get_error(cls, exc):
+        """The DBError an IntegrityError came from, or None."""
+        code = exc.orig.sqlite_errorcode
+        key = str(exc.orig) if code == cls.TRIGGER.value else code
+        return next((e for e in cls if e.value == key), None)

 # init_db.py: the same change in each trigger
-        SELECT RAISE(ABORT, '{TriggerError.HOLDER_MISSING.text}')
+        SELECT RAISE(ABORT, '{DBError.HOLDER_MISSING.value}')

 # services/assets.py
 def _save(asset, values):
-        code = exc.orig.sqlite_errorcode
-        if code == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:  # assets.category_id
+        error = DBError.get_error(exc)
+        if error == DBError.FOREIGN_KEY:  # assets.category_id
-        if TriggerError.from_exc(exc) is TriggerError.HOLDER_MISSING:  # a trigger from init_db.py
+        if error == DBError.HOLDER_MISSING:  # a trigger from init_db.py
-        if code == sqlite3.SQLITE_CONSTRAINT_UNIQUE:  # serial numbers are unique
+        if error == DBError.UNIQUE:  # serial numbers are unique

 # tests/test_triggers.py
 def raises(error):
-    assert info.value.orig.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_TRIGGER
-    assert TriggerError.from_exc(info.value) is error
+    assert info.value.orig.sqlite_errorcode == DBError.TRIGGER.value
+    assert DBError.get_error(info.value) is error
```

<a id="0dc4392"></a>

## 0dc4392 added mermaid section on MCP start, handshake, discovery and calls, documented the 10-second timeout

### mermaid.md: how MCP discovery and a tool call work

**Files:** `mermaid.md`

**Why:** the diagrams showed `mcp_server.py` only as a box between Claude
Desktop and the API. They did not say how Claude learns which tools exist, or
where the tool schemas come from.

**How:** the new section 25 follows the steps in order: start, handshake,
discovery (`tools/list`), inference and call. It explains two ideas.

- **The SDK uses Pydantic for three jobs.** At start, `create_model()` makes a
  class from each function's type hints, and `model_json_schema()` turns it into
  the schema Claude reads. For `tools/list`, the tools are Pydantic objects, and
  `model_dump()` and `model_dump_json()` turn them into JSON, with
  `input_schema` renamed to `inputSchema` by an alias. For `tools/call`,
  `model_validate()` checks the arguments with the class made at start.
- **The harness keeps a copy.** It asks for the `instructions` and the tool list
  (with the docstrings) once, and builds every request to the model from that
  copy. The Claude API's prompt cache is a separate, second cache.

The JSON examples were recorded from `mcp_server.py` running with `mcp` 2.3.0.

### README.md and mermaid.md: the 10-second timeout of the MCP server

**Files:** `README.md`, `mermaid.md`

**Why:** `mcp_server.py` waits at most 10 seconds for Flask, but only the code
said so. The error text says to start Flask, which is confusing when Flask is
running but slow.

**How:** `mermaid.md` has a new part at the end of section 25, and a note in its
sequence diagram. The README has a short paragraph that links to it. The main
idea is how httpx counts: `timeout=10` limits each wait for data, not the whole
request. A timeout also stops only the waiting, so Flask can still save the
change. The times were measured with a slow test server. No code changed.

<a id="2f9f353"></a>

## 2f9f353 added asgi.py to serve Flask and the MCP server in one process on a web host, moved settings to config.py and .env

### All settings come from config.py and a .env file

**Files:** `config.py`, `.env.example`, `.gitignore`, `database.py`, `mcp_server.py`, `pyproject.toml`, `uv.lock`, `README.md`, `mermaid.md`

**Why:** the user will put the site on a web host, and asked for every
environment variable to be in one `.env` file in the root folder, with names that
do not belong to one host. Before, `database.py` and `mcp_server.py` each read
their own variable.

**How:** `config.py` is now the only file that reads `os.environ`. It calls
`load_dotenv()` from python-dotenv first, which copies the lines of `.env` into
`os.environ`. Two ideas matter here.

- **`load_dotenv()` does not replace a variable that is already set.** So a value
  from a host's dashboard wins over `.env`, and so do the values the tests set.
- **It must run before SQLAlchemy needs the value.** `create_engine()` runs when
  `database.py` is imported, so the file path must be known by then. Importing
  `config.py` at the top of `database.py` makes sure of that. `flask run` can load
  `.env` by itself, but `python init_db.py` and `python mcp_server.py` do not go
  through Flask's command line.

A relative `DATABASE` starts at the project folder, not at the folder the command
was run from. `ROOT / path` does this: if `path` is absolute, `pathlib` drops
`ROOT`. Git ignores `.env`; `.env.example` is the copy in git. The defaults in
`config.py` are the old ones, so the app works without a `.env` too.

```diff
 # config.py (new)
+ROOT = Path(__file__).resolve().parent
+load_dotenv(ROOT / ".env")
+DATABASE = str(ROOT / os.environ.get("DATABASE", "assets.sqlite"))
+ASSET_API_URL = os.environ.get("ASSET_API_URL", "http://127.0.0.1:5000/api")
+PUBLIC_HOST = os.environ.get("PUBLIC_HOST", "127.0.0.1")

 # .env.example (new)
+DATABASE=assets.sqlite
+ASSET_API_URL=http://127.0.0.1:5000/api
+PUBLIC_HOST=127.0.0.1

 # .gitignore
+.env

 # database.py
-DATABASE = os.environ.get(
-    "DATABASE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets.sqlite")
-)
+from config import DATABASE

 # mcp_server.py
-API_URL = os.environ.get("ASSET_API_URL", "http://127.0.0.1:5000/api")
+from config import ASSET_API_URL
-client = httpx.Client(base_url=API_URL, timeout=10)
+client = httpx.Client(base_url=ASSET_API_URL, timeout=10)

 # pyproject.toml
+    "python-dotenv>=1.2.4",
```

### asgi.py: the Flask app and the MCP server in one process

**Files:** `asgi.py`, `tests/test_asgi.py`, `pyproject.toml`, `uv.lock`, `README.md`, `mermaid.md`

**Why:** a web host such as Render gives the app one port. The site and the MCP
server must share it, and an MCP client on another computer cannot use stdio.

**How:** Flask is a WSGI app: one plain function call for each request. The MCP
library's HTTP server is an ASGI app: async, so it can keep a connection open.
uvicorn runs ASGI apps, so `a2wsgi` wraps the Flask app and runs each of its
requests in a thread. The session in `database.py` is a `scoped_session`, which
keeps one session per thread, so this is safe: Flask's
`teardown_appcontext` still removes it at the end of each request.

- **The MCP app is the outer one.** It has a start-up step that runs its session
  manager. The Flask app is mounted at `/` as its last route, so it gets every
  path except `/mcp`.
- **The tools call Flask in-process.** With the usual client they would call
  `127.0.0.1:5000`, where nothing listens on a web host. `httpx.WSGITransport`
  passes each request straight to the Flask app. The same routes, Pydantic checks
  and errors run, with no network.
- **`PUBLIC_HOST` is the allowed host name.** The MCP library refuses other `Host`
  headers with status 421. `127.0.0.1` and `localhost` are allowed on any port,
  so the code does not need to know `PORT`; only the start command does.

The tests run the app with uvicorn on a real port.

```diff
 # asgi.py (new)
+mcp_server.client = httpx.Client(
+    transport=httpx.WSGITransport(app=flask_app), base_url="http://flask/api"
+)
+app = mcp_server.server.streamable_http_app(
+    transport_security=TransportSecuritySettings(
+        allowed_hosts=[PUBLIC_HOST, "127.0.0.1:*", "localhost:*"],
+        allowed_origins=[f"https://{PUBLIC_HOST}", "http://127.0.0.1:*", "http://localhost:*"],
+    )
+)
+app.router.routes.append(Mount("/", WSGIMiddleware(flask_app)))

 # tests/test_asgi.py (new)
+def test_flask_answers_every_other_path(site, fresh_db):
+async def test_mcp_and_the_web_api_share_the_data(site, fresh_db):
+def test_mcp_checks_the_host_name(site, host, allowed):

 # pyproject.toml
+    "a2wsgi>=1.10.11",
+    "starlette>=1.10.0",
+    "uvicorn>=0.57.0",
```

<a id="08d9c27"></a>

## 08d9c27 seed adds 1000 employees and 10000 assets with a bulk insert, 20 locations, --employees option

### Seed data: 1000 employees and 10000 assets, inserted in bulk

**Files:** `seed.py`, `README.md`, `mermaid.md`

**Why:** the user asked for much more sample data, about 1000 employees and
10000 assets, so the paged table, sorting and the holder lists can be tried
with a realistic volume.

**How:**

- **Employees.** A list of 1000 typed-out names would be long, so
  `employee_names(count)` builds every pairing of 50 `FIRST_NAMES` and 50
  `LAST_NAMES` (2500 names), shuffles them, and takes the first `count`. The
  shuffle uses its own `random.Random("employee names")`, a fixed seed, not
  `--random-seed`. So the list is the same on every run, and `add_missing()`
  still finds the names that are already there: running the script again adds
  no duplicate employees. Asking for more than 2500 is a `ValueError`.
- **Locations.** `LOCATIONS` grows from 10 to 20, so the two thirds of assets
  held by a location are spread more thinly.
- **Bulk insert.** Before, each asset was an `Asset(...)` object passed to
  `db.add()`. The session tracks each object (identity map, change history)
  and, on flush, works out each INSERT and reads back the new id. Now each
  asset is a plain dict, and `db.execute(insert(Asset), rows)` sends them all
  at once. This is SQLAlchemy 2.0's "ORM bulk INSERT": given a list of dicts,
  it runs one INSERT statement with every row (an executemany) and builds no
  objects. Bulk mode skips the mapper's `version_id_col` handling, so each
  dict sets `"version": 1` itself; without it the NOT NULL column would fail.
  The holder triggers in `init_db.py` still run for every row, because they
  are in SQLite, not in SQLAlchemy. 10000 assets take about half a second.
- **Options.** New `--employees N` (default 1000). `--assets` now defaults to
  10000. `add_sample_data()` takes `employee_count` first.
- `README.md` and `mermaid.md` (sections 6 and 24, and the file table) give
  the new defaults and the bulk insert step.

```diff
-from sqlalchemy import select
+from sqlalchemy import insert, select

+# Employee names are every first name with every last name: 50 x 50 = 2500.
+FIRST_NAMES = (
+    "Aisha", "Amir", "Ana", "Arjun", "Ben", "Carlos", "Chloe", "Daniel", "David", "Elena",
+    ...
+)
+LAST_NAMES = (
+    "Abdullah", "Ahmed", "Ali", "Brown", "Chen", "Costa", "Das", "Dubois", "Fernandes", "Garcia",
+    ...
+)

+def employee_names(count):
+    """The first count sample employee names, the same ones on every run."""
+    names = [f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES]
+    if count > len(names):
+        raise ValueError(f"There are only {len(names)} sample employee names.")
+    random.Random("employee names").shuffle(names)
+    return names[:count]

-def add_sample_data(asset_count=100, random_seed=None):
+def add_sample_data(employee_count=1000, asset_count=10000, random_seed=None):
     rng = random.Random(random_seed)
     locations_added = add_missing(Location, LOCATIONS)
-    employees_added = add_missing(Employee, EMPLOYEES)
+    employees_added = add_missing(Employee, employee_names(employee_count))
     ...
+    rows = []
     for _ in range(asset_count):
         ...
-        if rng.random() < 1 / 3:  # about a third are on loan to an employee
+        if employee_ids and rng.random() < 1 / 3:  # about a third are on loan to an employee
         ...
-        db.add(
-            Asset(
-                serial_number=serial,
-                ...
-            )
-        )
+        rows.append(
+            {
+                "serial_number": serial,
+                ...
+                "version": 1,  # a bulk insert does not set the version column itself
+            }
+        )
+
+    # One INSERT statement run with every row (executemany), instead of
+    # building 10000 Asset objects that the session must track.
+    if rows:
+        db.execute(insert(Asset), rows)
     db.commit()

+    parser.add_argument(
+        "--employees", type=int, default=1000, help="how many sample employees (default 1000)"
+    )
-    parser.add_argument("--assets", type=int, default=100, help="how many assets (default 100)")
+    parser.add_argument("--assets", type=int, default=10000, help="how many assets (default 10000)")
```

<a id="0970ddc"></a>

## 0970ddc database folder with sqlite.py and pg.py, picked from DATABASE_URL, postgres triggers and NOCASE collation, tests on either database

### database/ package: SQLite or PostgreSQL, picked from DATABASE_URL

**Files:** `database.py` (now `database/sqlite.py`), `database/__init__.py`, `database/errors.py`, `database/pg.py`, `init_db.py`, `services/assets.py`, `pyproject.toml`, `uv.lock`

**Why:** the app should run on PostgreSQL as well as SQLite. The user asked
for a `database/` folder, with `database.py` renamed to `sqlite.py` and a new
`pg.py`, and asked whether a separate database-type setting was needed. It is
not: the URL's scheme (`sqlite://` or `postgresql://`) already says which
database, SQLAlchemy reads it with `make_url().get_backend_name()`, and web
hosts give one `DATABASE_URL` only. A second setting could disagree with the
URL.

**How:** everything that differs between the two databases moved into one
module per database, and both modules give the same names: `engine`,
`get_error()`, `BEFORE_TABLES` and `TRIGGERS`.

- `database/__init__.py` reads the backend name from `DATABASE_URL` and
  imports only that module, so SQLite never imports psycopg. It makes the
  `scoped_session` `db` once, for whichever engine it got. The rest of the
  app still imports from `database`, so it does not know which database it
  has. Any other scheme raises a clear `RuntimeError`.
- `database/errors.py` holds `DBError`, now the same for both databases:
  `FOREIGN_KEY` and `UNIQUE` are plain names, and the four trigger texts are
  the values the triggers raise. `TRIGGER_ERRORS` maps a text back to its
  member. The old `DBError.TRIGGER` member and `DBError.get_error()` are gone:
  the code numbers differ per database, so each module maps its own codes.
- `database/sqlite.py` is the old `database.py`: the engine with
  `PRAGMA foreign_keys = ON`, and `get_error()` reading
  `exc.orig.sqlite_errorcode`. The SQLite triggers moved here from
  `init_db.py`, because their SQL is SQLite's own.
- `database/pg.py` is new:
  - `get_error()` reads PostgreSQL's SQLSTATE code `exc.orig.sqlstate`
    (`23503` foreign key, `23505` unique). For a trigger's error it reads
    `exc.orig.diag.message_primary`, the text without the CONTEXT line that
    `str()` adds.
  - The triggers are PL/pgSQL functions that `CREATE TRIGGER ... EXECUTE
    FUNCTION` runs for each row. They raise with `USING ERRCODE = '23000'`.
    A class-23 code makes psycopg raise `IntegrityError`, which
    `services/assets.py` catches. The default code, `P0001`, would give
    `InternalError`.
  - PostgreSQL lets many connections write at once, unlike SQLite. So the
    holder check locks the holder's row with `FOR KEY SHARE`, as a foreign
    key does. A concurrent `DELETE` of that employee or location then waits,
    and afterwards its own trigger sees the new asset.
  - `CREATE OR REPLACE` updates the functions and triggers each time
    `init_db.py` runs.
  - `BEFORE_TABLES` creates a collation named `"NOCASE"`, which `models.py`
    asks for and only SQLite has built in. It is an ICU collation that
    ignores case (`und-u-ks-level2`, `deterministic = false`), so `UNIQUE`
    and `ORDER BY` treat "SN1" and "sn1" as SQLite's NOCASE does.
    `models.py` is unchanged.
  - Needs PostgreSQL 14+ with ICU.
- `init_db.py` keeps only the order of the steps: `BEFORE_TABLES`, then
  `create_all()`, then `TRIGGERS`, all from `database`. It prints the file
  path for SQLite, and the URL with the password hidden for PostgreSQL.
- `services/assets.py` calls `get_error(exc)` instead of
  `DBError.get_error(exc)`.
- Added `psycopg[binary]` (psycopg 3) with `uv add`.

```diff
+# database/__init__.py
+BACKEND = DATABASE_URL.get_backend_name()
+if BACKEND == "sqlite":
+    from database.sqlite import BEFORE_TABLES, TRIGGERS, engine, get_error
+elif BACKEND == "postgresql":
+    from database.pg import BEFORE_TABLES, TRIGGERS, engine, get_error
+else:
+    raise RuntimeError(f"DATABASE_URL: use sqlite:// or postgresql://, not {BACKEND}://")
+db = scoped_session(sessionmaker(bind=engine))

+# database/errors.py
+class DBError(Enum):
+    FOREIGN_KEY = "foreign key"
+    UNIQUE = "unique"
+    BAD_HOLDER_TYPE = "asset holder_type must be employee or location"
+    HOLDER_MISSING = "asset holder does not exist"
+    EMPLOYEE_HAS_ASSETS = "employee still has assets"
+    LOCATION_HAS_ASSETS = "location still has assets"

 # database/sqlite.py (was database.py)
-engine = create_engine(f"sqlite:///{DATABASE}")
+engine = create_engine(DATABASE_URL)
+CODES = {
+    sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY: DBError.FOREIGN_KEY,
+    sqlite3.SQLITE_CONSTRAINT_UNIQUE: DBError.UNIQUE,
+}
+def get_error(exc):
+    code = exc.orig.sqlite_errorcode
+    if code == sqlite3.SQLITE_CONSTRAINT_TRIGGER:
+        return TRIGGER_ERRORS.get(str(exc.orig))
+    return CODES.get(code)
+BEFORE_TABLES = ()
+TRIGGERS = (...)  # moved unchanged from init_db.py

+# database/pg.py
+engine = create_engine(DATABASE_URL, pool_pre_ping=True)
+CODES = {"23503": DBError.FOREIGN_KEY, "23505": DBError.UNIQUE}
+TRIGGER_CODE = "23000"
+def get_error(exc):
+    code = exc.orig.sqlstate
+    if code == TRIGGER_CODE:
+        return TRIGGER_ERRORS.get(exc.orig.diag.message_primary)
+    return CODES.get(code)
+BEFORE_TABLES = ("""CREATE COLLATION IF NOT EXISTS "NOCASE"
+    (provider = icu, locale = 'und-u-ks-level2', deterministic = false)""",)
+    CREATE OR REPLACE FUNCTION asset_holder_valid() RETURNS trigger
+    LANGUAGE plpgsql AS $$
+    BEGIN
+        IF NEW.holder_type NOT IN ('employee', 'location') THEN
+            RAISE EXCEPTION '{BAD_HOLDER_TYPE}' USING ERRCODE = '23000';
+        END IF;
+        IF NEW.holder_type = 'employee' THEN
+            PERFORM 1 FROM employees WHERE id = NEW.holder_id FOR KEY SHARE;
+        ELSIF NEW.holder_type = 'location' THEN
+            PERFORM 1 FROM locations WHERE id = NEW.holder_id FOR KEY SHARE;
+        ELSE
+            PERFORM 1 WHERE NEW.holder_id IS NULL;
+        END IF;
+        IF NOT FOUND THEN
+            RAISE EXCEPTION '{HOLDER_MISSING}' USING ERRCODE = '23000';
+        END IF;
+        RETURN NEW;
+    END
+    $$
+    CREATE OR REPLACE TRIGGER asset_insert_holder_valid
+    BEFORE INSERT ON assets
+    FOR EACH ROW EXECUTE FUNCTION asset_holder_valid()

 # init_db.py
-from database import DATABASE, DBError, engine
+from database import BACKEND, BEFORE_TABLES, TRIGGERS, engine
-TRIGGERS = (...)
     is_new = not inspect(engine).has_table(Category.__tablename__)
+    with engine.begin() as connection:
+        for sql in BEFORE_TABLES:  # what the tables need, such as a collation
+            connection.execute(text(sql))
     Base.metadata.create_all(engine)

 # services/assets.py
-from database import DBError, db
+from database import DBError, db, get_error
-        error = DBError.get_error(exc)
+        error = get_error(exc)  # SQLite and PostgreSQL report it differently

 # pyproject.toml
+    "psycopg[binary]>=3.3.10",
```

### DATABASE_URL replaces DATABASE

**Files:** `config.py`, `.env.example`

**Why:** `DATABASE` held a SQLite file path, which cannot name a PostgreSQL
server. One URL can name either.

**How:** `config.py` reads `DATABASE_URL` (default
`sqlite:///assets.sqlite`) and turns it into a SQLAlchemy `URL` object with
`make_url()`. `database_url()` then adjusts two things with `url.set()`:

- A SQLite file path is joined to the project folder, as `DATABASE` was, so
  a relative path does not depend on where the command runs.
- `postgres://` and `postgresql://` get the driver `postgresql+psycopg`.
  SQLAlchemy reads `postgresql` alone as psycopg2, and does not know
  `postgres`, which many web hosts give.

`create_engine()` takes the URL object directly. The local `.env` (which git
ignores) was changed from `DATABASE=assets.sqlite` to
`DATABASE_URL=sqlite:///assets.sqlite`.

```diff
 # config.py
-DATABASE = str(ROOT / os.environ.get("DATABASE", "assets.sqlite"))
+def database_url(value):
+    url = make_url(value)
+    if url.drivername == "sqlite" and url.database:
+        url = url.set(database=str(ROOT / url.database))
+    elif url.drivername in ("postgres", "postgresql"):
+        url = url.set(drivername="postgresql+psycopg")
+    return url
+DATABASE_URL = database_url(os.environ.get("DATABASE_URL", "sqlite:///assets.sqlite"))

 # .env.example
-DATABASE=assets.sqlite
+DATABASE_URL=sqlite:///assets.sqlite
```

### Tests run on either database

**Files:** `tests/conftest.py`, `tests/test_triggers.py`

**Why:** the trigger tests read SQLite's error code and wrote an SQLite
trigger by hand, so they could not run on PostgreSQL. The tests also must
never use the `DATABASE_URL` from `.env`, because `fresh_db` drops every
table.

**How:** `conftest.py` sets `DATABASE_URL` before anything imports
`database`. It uses `TEST_DATABASE_URL` if set, or else a new SQLite file.
`load_dotenv()` never replaces a variable that is already set, so `.env`
cannot win. `raises()` now checks only `get_error()`: that function returns a
trigger's `DBError` only for the trigger code, so the code is still checked.
The "UPDATE OF" test drops the trigger (`DROP TRIGGER ... ON assets` in
PostgreSQL), then puts the real triggers back by running `TRIGGERS` again.
If the trigger fired, it would refuse employee 99.

All 53 tests pass on SQLite. On a scratch PostgreSQL 16 server, 51 pass. The
2 that fail need the ICU collation, which that build lacks (it got a
case-sensitive stand-in), so they could not be run there.

```diff
 # tests/conftest.py
-os.environ["DATABASE"] = os.path.join(tempfile.mkdtemp(), "test.sqlite")
+os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or (
+    "sqlite:///" + Path(tempfile.mkdtemp(), "test.sqlite").as_posix()
+)

 # tests/test_triggers.py
-from database import DBError, engine
+from database import BACKEND, TRIGGERS, DBError, engine, get_error
-    assert info.value.orig.sqlite_errorcode == DBError.TRIGGER.value
-    assert DBError.get_error(info.value) is error
+    assert get_error(info.value) is error
-    run("DROP TRIGGER asset_update_holder_valid")
+    on_table = " ON assets" if BACKEND == "postgresql" else ""  # PostgreSQL names the table
+    run(f"DROP TRIGGER asset_update_holder_valid{on_table}")
-    run(f"CREATE TRIGGER asset_update_holder_valid BEFORE UPDATE OF holder_type, holder_id "
-        f"ON assets BEGIN SELECT RAISE(ABORT, '{DBError.HOLDER_MISSING.value}'); END")
+    for sql in TRIGGERS:  # the ones that exist are kept or replaced
+        run(sql)
```

### Docs and docstrings for the database folder

**Files:** `README.md`, `mermaid.md`, `app.py`, `models.py`

**Why:** they named `database.py`, `DATABASE` and "one SQLite file".

**How:**

- The README has a new "SQLite or PostgreSQL" section: `DATABASE_URL`, how
  to create the PostgreSQL database, and `TEST_DATABASE_URL`. The settings
  table, the web host steps and the file list now cover both databases.
- `mermaid.md` has a row for each file in `database/`. Its sections on
  triggers, error codes, the `FOR KEY SHARE` lock and the NOCASE collation
  now cover PostgreSQL. The import graph names `database/`.
- In `app.py` and `models.py`, only comments and docstrings changed.

```diff
 # app.py
-    models.py, database.py the tables and the session (SQLAlchemy), one SQLite file
+    models.py, database/   the tables and the session (SQLAlchemy), SQLite or PostgreSQL
 # models.py
-only one table, so triggers in init_db.py check holder_id instead.
+only one table, so triggers (database/sqlite.py, pg.py) check holder_id instead.
+# SQLite has this collation built in; database/pg.py makes one for PostgreSQL.
```

<a id="51bc215"></a>

## 51bc215 seed.py resets the database first: drops every table and runs init_db(), then adds the sample data

**Commits:** 51bc215 seed.py resets the database first: drops every table and runs init_db(), then adds the sample data, a6d15fd changes.md sections named after the commit that holds their changes, Not committed yet section for new changes

### seed.py resets the database before it adds sample data

**Files:** `seed.py`, `README.md`

**Why:** the user asked for `seed.py` to reset the database instead of
adding to it: drop or truncate, then seed again.

**How:** a new `reset_database()` drops every table with
`Base.metadata.drop_all(engine)`, then calls `init_db()` to make them again.
SQLAlchemy's `MetaData` knows every table that the models declare and their
foreign keys, so `drop_all()` drops them in a safe order (`assets` before
`categories`). It works on SQLite and PostgreSQL, which have no shared
TRUNCATE. Dropping is better than `DELETE` because:

- A table's triggers are dropped with it, and `init_db()` makes them again.
- The ids start again at 1. SQLite and a PostgreSQL sequence do not reuse
  ids after a `DELETE`.
- `init_db()` adds the default categories again, so the script no longer
  needs `python init_db.py` first.

On PostgreSQL the `NOCASE` collation and the trigger functions are not part
of any table, so they stay. `init_db()` uses `IF NOT EXISTS` and `CREATE OR
REPLACE` for them, so running them again is safe.

First, `db.remove()` closes the scoped session, so that no open transaction
holds a table while it is dropped. The tables are empty after the reset, so
the old "add only the missing names" code (`add_missing()`) and the query for
serial numbers already in use are gone. The script reads the employee names
before the reset, so a `--employees` value that is too big stops the script
before any data is deleted. The README's commands and file list now say that
the script deletes all data.

Tried on a scratch SQLite file. Running it twice left only the second run's
rows, starting at id 1. `--employees 9999` stopped with the error and kept
the data. All 53 tests pass.

```diff
-from database import db
-from models import Asset, Category, Employee, Location
+from database import db, engine
+from init_db import init_db
+from models import Asset, Base, Category, Employee, Location

-def add_missing(model, names):
-    """Add the names that are not in the table yet. Returns how many were added."""
-    existing = {name.casefold() for name in db.scalars(select(model.name))}
-    missing = [name for name in names if name.casefold() not in existing]
-    db.add_all([model(name=name) for name in missing])
-    return len(missing)
+def reset_database():
+    """Drop every table, then make them again, empty but for the default categories."""
+    db.remove()  # give back the session's connection, so no open transaction holds a table
+    Base.metadata.drop_all(engine)
+    init_db()

 def add_sample_data(employee_count=1000, asset_count=10000, random_seed=None):
     rng = random.Random(random_seed)
-    locations_added = add_missing(Location, LOCATIONS)
-    employees_added = add_missing(Employee, employee_names(employee_count))
+    names = employee_names(employee_count)  # before the reset: it raises if count is too big
+    reset_database()
+    db.add_all([Location(name=name) for name in LOCATIONS])
+    db.add_all([Employee(name=name) for name in names])
     db.flush()
-    categories = db.scalars(select(Category)).all()
-    if not categories:
-        raise ValueError("There are no categories. Add one first.")
+    categories = db.scalars(select(Category)).all()  # init_db() added the defaults
-    taken = {serial.casefold() for serial in db.scalars(select(Asset.serial_number))}
+    taken = set()  # the serial numbers used so far: they must be unique
 ...
-    return locations_added, employees_added, asset_count
+    return len(LOCATIONS), employee_count, asset_count

 # README.md
-uv run python seed.py           # optional: sample data (--employees 1000 ...)
+uv run python seed.py           # optional: deletes all data, adds sample data (--employees 1000 ...)
-seed.py         script: adds sample locations, employees and assets
+seed.py         script: deletes all data, then adds sample locations, employees and assets
```

<a id="ac1984a"></a>

## ac1984a mermaid.md section 26: one MCP tool call from Claude's POST to a Flask route, asgi.py and mcp_server.py docstrings name the path

### mermaid.md section 26: one tool call, from Claude's POST to a Flask route

**Files:** `mermaid.md`

**Why:** the user asked for the full path of an MCP tool call on the web host:
Claude's HTTP POST with a JSON-RPC message, uvicorn passing it to Starlette,
why `/mcp` wins over `/`, and how the replaced `httpx` client in
`mcp_server.py` turns the request into a WSGI environ dict and calls Flask as a
function, yet still ends in a Flask route. They then asked for each step to
link to the code that does it, as links to click and not as code copied into
the file.

**How:** a new subsection, "A tool call, from Claude to a Flask route", linked
from the contents list under section 26. It has a table of steps with the file
and line of each, a sequence diagram whose messages carry the step numbers,
and steps 0 to 9. Each step explains what happens in prose, then lists
links such as ``[`starlette/routing.py:697`](.venv/Lib/site-packages/starlette/routing.py#L697)``
that open the file at the line that does it. No source code is copied into
the file; the only text blocks left are the HTTP request, the SSE event and
the diagram. The library links go to `.venv/Lib/site-packages` (uvicorn 0.57,
Starlette 1.10, mcp 2.3, httpx 0.29, Flask 3.1, Werkzeug 3.1), so they work
on this computer and their line numbers hold for those versions. The steps:

- Step 0: `uvicorn asgi:app` imports `asgi.py` once. That replaces
  `mcp_server.client`, and builds the Starlette app with `Route("/mcp")` from
  `streamable_http_app()` and then `Mount("/")` with `append()`. The lifespan
  event starts the MCP session manager's task group.
- Step 2: uvicorn's h11 protocol builds the ASGI `scope` and calls
  `await app(scope, receive, send)`.
- Step 3: `Router.app()` tries the routes in list order and takes the first
  full match. `/mcp` wins only because it comes first. With
  `insert(0, ...)` Flask would take `/mcp`, and `/mcp/` goes to Flask. The
  `Route` endpoint is an object, so Starlette treats it as an ASGI app that
  takes every method.
- Step 4: the session manager finds the transport by `Mcp-Session-Id`;
  `validate_request()` checks Content-Type (400), Host (421) and Origin (403);
  Pydantic turns the body into a `JSONRPCRequest`; an SSE answer starts.
- Step 5: the session's task calls `_handle_call_tool`, `ToolManager.call_tool`
  and `Tool.run()`, which validates the arguments with the Pydantic model made
  from the signature and runs the plain `def` in a worker thread with
  `anyio.to_thread.run_sync`, so the event loop is not blocked.
- Step 6: `call()` finds the module global `client` at run time, so it uses
  the client that `asgi.py` assigned.
- Step 7: `WSGITransport.handle_request()` copies the `httpx.Request` into a
  WSGI `environ` (`PATH_INFO` `/api/assets`, the body in a `BytesIO`) and calls
  `flask_app(environ, start_response)`: the same call a WSGI server makes
  after it parses bytes.
- Step 8: `Flask.wsgi_app()` makes the request context, matches the URL in
  `push()`, runs the view `api.create_asset` and the service, calls
  `start_response()` through `Response.__call__`, then runs the teardown that
  calls `db.remove()`.
- Step 9: the answer goes back as an `httpx.Response`, a dict, a
  `CallToolResult`, a `JSONRPCResponse`, and one SSE event, after which
  `_run_sse_writer()` stops.
- A table compares the outside HTTP (socket, ASGI, event loop, Host check,
  harness timeout) with the inside HTTP (function call, WSGI, worker thread,
  no DNS, no timeout, no `TransportError`).

### asgi.py docstring: the tool-call path in one line

**Files:** `asgi.py`

**Why:** the user's own edit: a note of the path a tool call takes, in their
words, in place of the old `Claude ──HTTP─▶ /mcp` line.

**How:** only the module docstring changed. The note says the same as the new
subsection in `mermaid.md` section 26: the POST goes to uvicorn and
Starlette, `/mcp` comes before `/`, and `mcp_server.py` calls the Flask app
through its replaced `client`, where the route under `api/` matches.

```diff
     browser ─HTTP─▶ /      ─▶ a2wsgi ─▶ Flask: web/ and api/
-    Claude ──HTTP─▶ /mcp   ─▶ mcp_server.py ─in-process (httpx)─▶ Flask: api/
+    
+    Claude HTTP POST(JSON-RPC message, https://<PUBLIC_HOST>/mcp) ───▶ uvicorn.app(starlette), priority 1: "/mcp" 2: "/", 1:mcp_server.py(replaced .client) calls flask_app which is matched via route api/
```

### mcp_server.py docstring: the streamable HTTP path next to stdio

**Files:** `mcp_server.py`

**Why:** the user asked for one more line in the module docstring's diagram,
for the streamable HTTP transport, under the stdio line.

**How:** only the docstring changed. The same `server` object (an
`MCPServer`) and the same tools serve both transports. With stdio, Claude
Desktop starts `mcp_server.py` as a child process, and the tools reach Flask
over real HTTP at `ASSET_API_URL`. With streamable HTTP, Claude sends
JSON-RPC messages as HTTP POSTs to `/mcp`; `asgi.py` serves them with
`server.streamable_http_app()`, and it has swapped `mcp_server.client` for an
`httpx.Client` with a `WSGITransport`, so each tool's request goes straight
into the Flask app in the same process, with no network and no port.

```diff
     Claude ─stdio─▶ mcp_server.py ─HTTP (httpx)─▶ api/
+    Claude ─streamable HTTP /mcp─▶ asgi.py ─▶ mcp_server.py ─in-process (httpx WSGITransport)─▶ api/
```

<a id="db6b95d"></a>

## db6b95d filters for every column of the asset table and the admin lists: contains ignoring case, exact=true in the API, MCP list tools take the filters

### Filters for the asset table and the admin lists in the API: contains, or exact, ignoring case

**Files:** `schemas.py`, `services/filters.py`, `services/assets.py`, `services/lists.py`, `api/__init__.py`, `api/assets.py`, `api/lists.py`, `database/__init__.py`, `database/sqlite.py`, `database/pg.py`, `tests/test_assets.py`

**Why:** asked for a filter for every column the asset table and the admin
lists show, except ID. Every filter finds the rows whose value contains the
text, ignoring case. The API also takes `exact` (a bool, default false): then
the value must be the whole text, still ignoring case, after the text is
trimmed.

**How:**

- **Pydantic.** `ListQuery` gets five filter fields, each named after the
  field of the asset's JSON that it looks at: `serial_number`, `category`,
  `brand`, `holder_name` and `description`, and `exact: bool = False`. A new
  `NameQuery` has `name` and `exact` for `GET /api/lists/<list>`. The filters
  share one `Annotated` type, `Filter`, with `strip_whitespace=True`: Pydantic
  trims the text before the service sees it, which is the "after trim" for
  exact, and "   " becomes "", which means no filter. Pydantic also turns the
  query string's `"true"`, `"1"` or `"yes"` into the bool `True`.
- **One query-string parser.** `parse_query()` moved from `api/assets.py` to
  `api/__init__.py` as `query_args(model)`, which takes the Pydantic model to
  build, so both list routes use it. A bad value is still dropped field by
  field: `?exact=maybe` gives contains, and keeps the other filters.
- **SQLAlchemy, one condition per filter box** (`services/filters.py`,
  `text_filter()`). Contains uses `column.icontains(text, autoescape=True)`:
  SQLAlchemy writes `lower(column) LIKE '%' || lower(text) || '%'` on SQLite
  and `column ILIKE '%' || text || '%'` on PostgreSQL. `autoescape=True`
  escapes `%` and `_` in the text, so "50%" finds "50%" and not "50"
  followed by anything. Exact is `lower(column) = lower(text)`.
- **The NOCASE collation and LIKE.** PostgreSQL refuses ILIKE on a
  nondeterministic collation such as the `NOCASE` that `database/pg.py`
  makes. So contains first switches the column to `LIKE_COLLATION`:
  `"default"` (the database's own collation) on PostgreSQL, and `"BINARY"` on
  SQLite, where LIKE ignores the collation anyway. Each database module
  defines the name, like the other names that differ between the two.
- **Category and holder are names in other tables.** `filter_conditions()`
  in `services/assets.py` gives them a subquery instead of a join:
  `category_id IN (SELECT id FROM categories WHERE <name matches>)`. A holder
  is an employee or a location, so the holder filter is an OR of two such
  subqueries, each with its own `holder_type`. A subquery leaves the sort's
  join on categories alone.
- **`where(*conditions)`** with an empty list adds no WHERE, so the same code
  serves the unfiltered table. The count uses the same conditions, so
  `total` and `pages` count the matching assets.
- **The answer repeats the query** with `**query.model_dump()`: sort, order,
  page_size, each filter (trimmed) and exact, under the same names as the
  query string. The page JavaScript reads them back from there.
- `all_rows(model, *conditions)` in `services/lists.py` takes conditions, so
  the admin list and the asset form's options share it.

```diff
# schemas.py
+Filter = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
 class ListQuery(BaseModel):
     ...
     page_size: int = Field(20, ge=1, le=100)
+    serial_number: Filter = ""
+    category: Filter = ""
+    brand: Filter = ""
+    holder_name: Filter = ""
+    description: Filter = ""
+    exact: bool = False  # Pydantic reads "true", "false", "1", "0", "yes", "no"
+
+class NameQuery(BaseModel):
+    name: Filter = ""
+    exact: bool = False

# services/filters.py (new)
+def text_filter(column, text, exact=False):
+    if exact:
+        return func.lower(column) == func.lower(text)
+    return column.collate(LIKE_COLLATION).icontains(text, autoescape=True)

# database/sqlite.py, database/pg.py
+LIKE_COLLATION = "BINARY"
+LIKE_COLLATION = "default"

# services/assets.py
+def filter_conditions(query):
+    def matches(column, text):
+        return text_filter(column, text, query.exact)
+
+    def ids_named(model, text):
+        return select(model.id).where(matches(model.name, text))
+
+    def held_by(text):
+        return or_(*(
+            (Asset.holder_type == holder_type) & Asset.holder_id.in_(ids_named(model, text))
+            for holder_type, model in HOLDERS.items()
+        ))
+
+    filters = {
+        "serial_number": lambda text: matches(Asset.serial_number, text),
+        "category": lambda text: Asset.category_id.in_(ids_named(Category, text)),
+        "brand": lambda text: matches(Asset.brand, text),
+        "holder_name": held_by,
+        "description": lambda text: matches(Asset.description, text),
+    }
+    return [condition(text) for name, condition in filters.items() if (text := getattr(query, name))]

 def list_assets(query):
-    total = db.scalar(select(func.count()).select_from(Asset))
+    conditions = filter_conditions(query)
+    total = db.scalar(select(func.count()).select_from(Asset).where(*conditions))
 ...
-    stmt = select(Asset).options(selectinload(Asset.category))
+    stmt = select(Asset).where(*conditions).options(selectinload(Asset.category))
 ...
     return {
+        **query.model_dump(),  # sort, order, page_size, the filters and exact
         "items": [asset_dict(a, holders) for a in assets],
         "total": total,
         "page": page,
         "pages": pages,
-        "page_size": query.page_size,
-        "sort": query.sort,
-        "order": query.order,
     }

# services/lists.py
-def all_rows(model):
-    return db.scalars(select(model).order_by(func.lower(model.name), model.id)).all()
+def all_rows(model, *conditions):
+    stmt = select(model).where(*conditions).order_by(func.lower(model.name), model.id)
+    return db.scalars(stmt).all()

-def list_items(list_name):
+def list_items(list_name, query=None):
     spec = get_spec(list_name)
-    return {"list": spec_dict(spec), "items": [item_dict(i) for i in all_rows(spec.model)]}
+    query = query or NameQuery()
+    conditions = [text_filter(spec.model.name, query.name, query.exact)] if query.name else []
+    return {
+        **query.model_dump(),  # name and exact, as the API understood them
+        "list": spec_dict(spec),
+        "items": [item_dict(i) for i in all_rows(spec.model, *conditions)],
+    }

# api/__init__.py (was parse_query() in api/assets.py)
+def query_args(model):
+    values = request.args.to_dict()
+    try:
+        return model.model_validate(values)
+    except ValidationError as exc:
+        bad = {error["loc"][0] for error in exc.errors()}
+        return model.model_validate({k: v for k, v in values.items() if k not in bad})

# api/assets.py, api/lists.py
-    return assets.list_assets(parse_query(request.args))
+    return assets.list_assets(query_args(ListQuery))
-    return lists.list_items(list_name)
+    return lists.list_items(list_name, query_args(NameQuery))
```

The tests check contains and exact on every column, `%` and `_` as plain
characters, two filters at once, a trimmed exact, a bad `exact`, and the
admin list's name filter: `test_filters_find_text_anywhere_ignoring_case`,
`test_exact_filter_is_the_whole_text_ignoring_case`, `test_admin_list_filter`.
They ran on SQLite. No PostgreSQL server was at hand, so the PostgreSQL SQL
was only compiled and read (`(assets.brand COLLATE "default") ILIKE ...`),
not run.

### Filter boxes under the column headers of the asset table and the admin lists

**Files:** `templates/assets/list.html`, `templates/admin/list.html`, `static/js/assets.js`, `static/js/admin.js`, `static/styles.css`

**Why:** the filters from the entry above, on the pages. The pages always
use contains; `exact` is for API callers only.

**How:**

- **A second header row** holds a search box under each column but ID, and
  a Clear button under Actions that shows while a box holds text.
  `x-model` keeps `filters.<name>` in step with the box at every key, and
  `@input.debounce.300ms` calls `applyFilters()` only after the user stops
  typing for 300 ms, so typing "dell" sends one request, not four.
- **The asset table keeps its filters in the address**, as it does sort and
  page: they are in `DEFAULTS`, so `url()` writes the ones that are not
  empty. `applyFilters()` writes the new address with
  `history.replaceState()` and calls `load()`, which sends `location.search`
  to the API. The page is not loaded again, so the box keeps the focus, and
  Back does not step through every letter. Every filter change goes back to
  page 1.
- **Two copies of the filters.** `query` is what the API last answered
  (trimmed); `filters` is what the boxes hold. The boxes are filled from the
  API's answer only on the first load, so the answer to "dell " does not take
  the space away while the user is still typing. `url()` uses the boxes, so
  the sort and page links keep the filters.
- **Out-of-order answers.** `load()` numbers each request (`requests`) and
  drops an answer that is not the newest, so a slow answer for "de" cannot
  replace the table for "dell".
- **The admin list** has one box, `filter`, sent as `?name=` with
  `URLSearchParams`, which encodes spaces and `&`. It is not kept in the
  address. Its rows are not paged, and Add and Delete keep the filter.
- "No assets match the filters." replaces "No assets yet." while the table
  is filtered, and the same for the admin lists.
- **Sticky head.** `position: sticky` moved from `thead th` to `thead`: two
  rows that each stick at `top: 0` would sit on each other.

```diff
# templates/assets/list.html
+          <tr class="filter-row">
+            <th class="col-id"></th>
+            {% for name, label in [("serial_number", "Serial number"), ("category", "Category"),
+                                   ("brand", "Brand"), ("holder_name", "Held by"),
+                                   ("description", "Description")] %}
+              <th>
+                <input type="search" x-model="filters.{{ name }}" @input.debounce.300ms="applyFilters()"
+                  placeholder="Filter" aria-label="Filter by {{ label | lower }}" autocomplete="off">
+              </th>
+            {% endfor %}
+            <th class="col-actions">
+              <button type="button" class="btn btn-small" x-show="hasFilters" x-cloak @click="clearFilters()">Clear</button>
+            </th>
+          </tr>
-            <td colspan="7" class="message-row">No assets yet.</td>
+            <td colspan="7" class="message-row"
+              x-text="filtered ? 'No assets match the filters.' : 'No assets yet.'"></td>

# static/js/assets.js
-const DEFAULTS = { sort: "id", order: "asc", page: 1, page_size: 20 };
+const FILTERS = { serial_number: "", category: "", brand: "", holder_name: "", description: "" };
+const DEFAULTS = { sort: "id", order: "asc", page: 1, page_size: 20, ...FILTERS };
+function pick(object, keys) {
+  return Object.fromEntries(Object.keys(keys).map((key) => [key, object[key]]));
+}
 ...
+    filters: { ...FILTERS }, // what the filter boxes hold, as the user types
+    requests: 0, // counts the loads, so an answer to an older one is ignored
     async load() {
+      const request = ++this.requests;
       const result = await api("GET", `/api/assets${location.search}`);
+      if (request !== this.requests) return;
 ...
-      const { items, total, pages, sort, order, page, page_size } = result.data;
+      const { items, total, pages } = result.data;
+      if (!this.loaded) this.filters = pick(result.data, FILTERS);
       Object.assign(this, { items, total, pages, loaded: true });
-      this.query = { sort, order, page, page_size };
+      this.query = pick(result.data, DEFAULTS);
 ...
+    applyFilters() {
+      history.replaceState(null, "", this.url({ page: 1 }));
+      this.load();
+    },
+    clearFilters() {
+      this.filters = { ...FILTERS };
+      this.applyFilters();
+    },
+    get hasFilters() {
+      return Object.values(this.filters).some((text) => text.trim());
+    },
+    get filtered() {
+      return Object.keys(FILTERS).some((name) => this.query[name]);
+    },
     url(changes = {}) {
-      const values = { ...this.query, ...changes };
+      const values = { ...this.query, ...this.filters, ...changes };

# templates/admin/list.html
+              <input type="search" x-model="filter" @input.debounce.300ms="load()"
+                placeholder="Filter" aria-label="Filter by name" autocomplete="off">
+              <button type="button" class="btn btn-small" x-show="filter" x-cloak @click="filter = ''; load()">Clear</button>

# static/js/admin.js
+    filter: "", // the Name filter box
+    filtered: false, // true when the table on screen is filtered
+    requests: 0,
     async load() {
-      const result = await api("GET", `/api/lists/${slug}`);
+      const request = ++this.requests;
+      const query = new URLSearchParams({ name: this.filter });
+      const result = await api("GET", `/api/lists/${slug}?${query}`);
+      if (request !== this.requests) return; // a newer load is on its way
 ...
+      this.filtered = Boolean(result.data.name); // the API's name is stripped

# static/styles.css
-thead th {
+thead {
   position: sticky;
   top: 0;
   z-index: 1;
+}
+
+thead th {
   background: var(--header-bg);
+.filter-row input {
+  width: 100%;
+  min-width: 6rem;
+  ...
+}
```

### MCP tools list_assets and list_items take the filters

**Files:** `mcp_server.py`, `tests/test_mcp_server.py`

**Why:** the MCP server is one more client of the API, so Claude can find
assets the way the table does: "which laptops does Ann have?" is one call.

**How:** `list_assets` takes the five filters and `exact`, `list_items` takes
`name` and `exact`, each with a default, so the input schema the MCP SDK
builds from the type hints marks them optional. They go to the API as query
parameters; httpx writes `True` as `true`, which Pydantic reads back as a
bool. An empty filter goes as `name=`, which the API treats as no filter.

```diff
 def list_assets(
     ...
     page_size: int = 20,
+    serial_number: str = "",
+    category: str = "",
+    brand: str = "",
+    holder_name: str = "",
+    description: str = "",
+    exact: bool = False,
 ) -> dict:
-    params = {"sort": sort, "order": order, "page": page, "page_size": page_size}
+    params = {"sort": sort, "order": order, "page": page, "page_size": page_size,
+              "serial_number": serial_number, "category": category, "brand": brand,
+              "holder_name": holder_name, "description": description, "exact": exact}

-def list_items(list_name: ListName) -> dict:
-    return call("GET", f"/lists/{list_name}")
+def list_items(list_name: ListName, name: str = "", exact: bool = False) -> dict:
+    return call("GET", f"/lists/{list_name}", params={"name": name, "exact": exact})
```

`test_find_assets_with_filters` calls both tools through an MCP client.

### README and mermaid.md describe the filters

**Files:** `README.md`, `mermaid.md`

The README's API table lists the filter parameters. mermaid.md names
`query_args()` in place of `parse_query()`, adds `NameQuery`, the filter
fields and the `Filter` type to the Pydantic diagram, and `LIKE_COLLATION`
and `filter_conditions()` to the file table.

<a id="2caefe6"></a>

## 2caefe6 mermaid.md section 22 on filtering, exact toggle beside each filter (<filter>_exact in the API), popover lists for category, brand and held by, a clear button inside each filter box

### mermaid.md section 22: filtering the tables, and the filters in the other sections

**Files:** `mermaid.md`, `README.md`

**Why:** mermaid.md named the filter code in a few tables but did not show
how a filter works, and some sections still described the table without
filters.

**How:** a new section 22, "Filtering the tables", after sorting and paging.
It has a table of each filter box, its query-string name and what it looks
at; a sequence diagram from a key press to the table, with the 300 ms
debounce, `history.replaceState()` and the request number; a flowchart from
`ListQuery` through `filter_conditions()` and `text_filter()` to the SQL of
each database, with the real SQL SQLAlchemy writes for one example; why it
uses `icontains()`, `autoescape`, `COLLATE`, `lower()` on both sides for
exact, and subqueries for category and holder; a sequence diagram of an
answer that comes back late and is ignored; the `filters` and `query` fields
side by side; and the admin list's filter. The old sections 22 to 26 are now
23 to 27, with the links and the "section N" mentions that point to them,
including the one in README.md. The other sections now mention the filters:
section 1 (SQLAlchemy and Alpine features), 4 (`services/filters.py`), 5
(its imports), 11 (the filter parameters of both list routes), 13 (the
component's new fields and methods, and the `.debounce` modifier), 21 and
23 (pointers to section 22). All 37 diagrams pass Mermaid's parser.

### An exact toggle beside each filter: `<filter>_exact` in the API

**Files:** `schemas.py`, `services/assets.py`, `api/assets.py`, `templates/assets/list.html`, `templates/admin/list.html`, `static/js/assets.js`, `static/js/admin.js`, `static/styles.css`, `tests/test_assets.py`

**Why:** asked for a toggle beside each filter, labelled "exact": grey while
off (contains), blue while on (the whole text, still ignoring case). Until
now `exact` was one setting for the whole request, and the pages could not
set it.

**How:**

- **Pydantic.** `ListQuery` gets one bool per filter: `serial_number_exact`,
  `category_exact`, `brand_exact`, `holder_name_exact`,
  `description_exact`. `exact` stays, and still makes every filter exact, so
  the MCP tool and the earlier calls work as before. The answer repeats every
  flag through `model_dump()`, as it does the filters.
- **SQLAlchemy.** `filter_conditions()` passes each condition its own
  `exact`: `query.exact or getattr(query, f"{name}_exact")`. The `matches()`
  helper, which read the single `query.exact`, is gone; the lambdas call
  `text_filter()` with the `exact` they are given.
- **The admin lists** need no API change: `NameQuery` already had `exact`,
  and the toggle sends it with the name.
- **The toggle** is a `<button>` with `aria-pressed`. That attribute tells a
  screen reader the button is on or off, and the CSS colours it blue by the
  same attribute (`.exact-toggle[aria-pressed='true']`), so the state lives
  in one place. `String(...)` makes Alpine write `"false"` rather than leave
  the attribute out.
- **The asset table** keeps the toggles in `filters` next to the text
  (`brand_exact: false`), so `url()` puts a toggle in the address only while
  it is on, and a reload or a shared link keeps it. `toggleExact()` flips one
  and filters at once. Clear turns the toggles off too. `filtered`, which
  picks the "no match" message, looks only at the text (`TEXT_FILTERS`): a
  toggle with an empty box filters nothing.
- **Layout.** Each filter cell is a `.filter` flex row: the box, then the
  small buttons, stretched to the box's height.

```diff
# schemas.py
-    exact: bool = False  # Pydantic reads "true", "false", "1", "0", "yes", "no"
+    serial_number_exact: bool = False
+    category_exact: bool = False
+    brand_exact: bool = False
+    holder_name_exact: bool = False
+    description_exact: bool = False
+    exact: bool = False  # every filter exact, whatever its own flag says

# services/assets.py, filter_conditions()
-    def matches(column, text):
-        return text_filter(column, text, query.exact)
-    def ids_named(model, text):
-        return select(model.id).where(matches(model.name, text))
+    def ids_named(model, text, exact):
+        return select(model.id).where(text_filter(model.name, text, exact))
-        "brand": lambda text: matches(Asset.brand, text),
+        "brand": lambda text, exact: text_filter(Asset.brand, text, exact),
-    return [condition(text) for name, condition in filters.items() if (text := getattr(query, name))]
+    return [
+        condition(text, query.exact or getattr(query, f"{name}_exact"))
+        for name, condition in filters.items()
+        if (text := getattr(query, name))
+    ]

# templates/assets/list.html, filter_cell()
+      <button type="button" class="filter-button exact-toggle" :aria-pressed="String(filters.{{ name }}_exact)"
+        @click="toggleExact('{{ name }}')" title="Match the whole text, not part of it">exact</button>

# static/js/assets.js
-const FILTERS = { serial_number: "", category: "", brand: "", holder_name: "", description: "" };
+const FILTERS = {
+  serial_number: "", serial_number_exact: false,
+  category: "", category_exact: false,
+  brand: "", brand_exact: false,
+  holder_name: "", holder_name_exact: false,
+  description: "", description_exact: false,
+};
+const TEXT_FILTERS = Object.keys(FILTERS).filter((name) => !name.endsWith("_exact"));
+    toggleExact(name) {
+      this.filters[`${name}_exact`] = !this.filters[`${name}_exact`];
+      this.applyFilters();
+    },
     get filtered() {
-      return Object.keys(FILTERS).some((name) => this.query[name]);
+      return TEXT_FILTERS.some((name) => this.query[name]);
     },

# templates/admin/list.html
+                <button type="button" class="filter-button exact-toggle" :aria-pressed="String(exact)"
+                  @click="exact = !exact; load()" title="Match the whole name, not part of it">exact</button>
-              <button type="button" class="btn btn-small" x-show="filter" x-cloak @click="filter = ''; load()">Clear</button>
+              <button type="button" class="btn btn-small" x-show="filter || exact" x-cloak
+                @click="filter = ''; exact = false; load()">Clear</button>

# static/js/admin.js
+    exact: false, // its exact toggle: the whole name, not part of it
-      const query = new URLSearchParams({ name: this.filter });
+      const query = new URLSearchParams({ name: this.filter, exact: this.exact });

# static/styles.css
+.filter {
+  display: flex;
+  align-items: stretch; /* the buttons as tall as the box */
+  gap: 0.25rem;
+}
+.exact-toggle[aria-pressed='true'] {
+  background: var(--primary);
+  border-color: var(--primary);
+  color: var(--primary-text);
+}
```

`test_exact_flag_for_one_filter` checks that `brand_exact` makes only the
brand filter exact, that `exact` still makes every filter exact, and that the
answer repeats the flags.

### A ▾ list beside the Category, Brand and Held by filters

**Files:** `templates/assets/list.html`, `static/js/assets.js`, `static/styles.css`

**Why:** asked for a way to choose from a list as well as type: a button
beside the box opens a list narrowed to what is typed, and choosing a name
puts it in the box and filters. Chosen over a datalist (no arrow in Firefox,
cannot be styled), a full combobox (much more code) and a dialog (hides the
table).

**How:**

- **The Popover API.** The list is a `<div popover>`, and the ▾ button has
  `popovertarget` naming it, so the browser opens and closes it with no
  JavaScript, and closes it on Escape or a click outside. A popover is drawn
  in the top layer, above the whole page. That is why it is used here: the
  table sits in `.table-wrap`, which scrolls and cuts off anything that sticks
  out, so a list placed in the header cell would be cut off.
- **`placePicker()`** runs on the popover's `beforetoggle` event, just before
  it opens. The browser centres a popover in the window, so this sets `top`,
  `left` and `width` from the filter's `getBoundingClientRect()`, which
  measures from the window as `position: fixed` does, and keeps the list
  inside the window's right edge.
- **The names** come from `GET /api/assets/options`, which `loadPickLists()`
  fetches when the page opens, next to the table's own request. Held by has
  two groups, Locations and Employees, and lists a name two employees share
  once. The lists list every known name, as the asset form does, so a name
  no asset uses finds nothing.
- **`choices(name)`** keeps the names that contain the box's text, ignoring
  case, at most `PICKER_LIMIT` (50), and counts the rest for a "N more: type
  to narrow the list." line. Alpine calls it again whenever the box changes.
- **`choose(name, choice)`** sets the box, closes the list with
  `hidePopover()`, puts the focus back in the box, and calls
  `applyFilters()`. The exact toggle stays as it is.
- **One Jinja macro, `filter_cell(name, label, pick)`**, writes each filter
  cell, with the ▾ list only where `pick` is true.
- The ▾ is drawn with borders in CSS, like the sort arrows; the character
  "▾" was a dot at that size.

```diff
# templates/assets/list.html
+{% macro filter_cell(name, label, pick=False) -%}
+  <th>
+    <div class="filter">
+      <input type="search" id="filter-{{ name }}" x-model="filters.{{ name }}" ...>
+      {% if pick %}
+        <button type="button" class="filter-button pick-button" popovertarget="pick-{{ name }}"
+          aria-label="{{ label }}: choose from a list" title="Choose from a list"></button>
+        <div popover id="pick-{{ name }}" class="picker" @beforetoggle="placePicker($event)">
+          <template x-for="group in choices('{{ name }}').groups" :key="group.label">
+            <div role="group" :aria-label="group.label || '{{ label }}'">
+              <p class="picker-group" x-show="group.label" x-text="group.label"></p>
+              <template x-for="choice in group.names" :key="choice">
+                <button type="button" class="picker-choice" x-text="choice"
+                  @click="choose('{{ name }}', choice)"></button>
+              </template>
+            </div>
+          </template>
+          <p class="picker-note" x-show="!choices('{{ name }}').groups.length">No matches.</p>
+          <p class="picker-note" x-show="choices('{{ name }}').hidden" ...></p>
+        </div>
+      {% endif %}
+      ...the exact toggle...
+{%- endmacro %}
-            {% for name, label in [("serial_number", "Serial number"), ...] %}
-              <th><input type="search" ...></th>
-            {% endfor %}
+            {{ filter_cell("serial_number", "Serial number") }}
+            {{ filter_cell("category", "Category", pick=True) }}
+            {{ filter_cell("brand", "Brand", pick=True) }}
+            {{ filter_cell("holder_name", "Held by", pick=True) }}
+            {{ filter_cell("description", "Description") }}

# static/js/assets.js
+const PICKER_LIMIT = 50;
+const PICKER_WIDTH = 240;
+    pickLists: { category: [], brand: [], holder_name: [] },
     init() {
       this.load();
+      this.loadPickLists();
     },
+    async loadPickLists() {
+      const result = await api("GET", "/api/assets/options");
+      if (!result.ok) return;
+      const { categories, brands, locations, employees } = result.data;
+      const names = (items) => [...new Set(items.map((item) => item.name))];
+      this.pickLists = {
+        category: [{ label: "", names: names(categories) }],
+        brand: [{ label: "", names: brands }],
+        holder_name: [
+          { label: "Locations", names: names(locations) },
+          { label: "Employees", names: names(employees) },
+        ],
+      };
+    },
+    choices(name) {
+      const text = this.filters[name].trim().toLowerCase();
+      let room = PICKER_LIMIT;
+      let hidden = 0;
+      const groups = [];
+      for (const { label, names } of this.pickLists[name]) {
+        const found = names.filter((choice) => choice.toLowerCase().includes(text));
+        const shown = found.slice(0, room);
+        room -= shown.length;
+        hidden += found.length - shown.length;
+        if (shown.length) groups.push({ label, names: shown });
+      }
+      return { groups, hidden };
+    },
+    placePicker(event) {
+      if (event.newState !== "open") return;
+      const picker = event.target;
+      const box = picker.closest(".filter").getBoundingClientRect();
+      const width = Math.max(box.width, PICKER_WIDTH);
+      picker.style.width = `${width}px`;
+      picker.style.top = `${box.bottom + 4}px`;
+      picker.style.left = `${Math.max(8, Math.min(box.left, innerWidth - width - 8))}px`;
+    },
+    choose(name, choice) {
+      this.filters[name] = choice;
+      document.getElementById(`pick-${name}`).hidePopover();
+      document.getElementById(`filter-${name}`).focus();
+      this.applyFilters();
+    },

# static/styles.css
+.picker {
+  position: fixed;
+  inset: auto;
+  margin: 0;
+  max-height: 18rem;
+  overflow: auto;
+  ...
+}
+.pick-button::after {
+  content: '';
+  border-left: 0.3rem solid transparent;
+  border-right: 0.3rem solid transparent;
+  border-top: 0.4rem solid currentColor;
+}
```

Checked in Chrome with Playwright: the list opens 4 px under its filter,
narrows to the typed text, shows 50 names and "970 more" with an empty Held
by box, closes on choosing (focus back in the box) and on Escape (focus back
on ▾). The toggle turns blue, goes in the address as
`holder_name_exact=true`, and survives a reload. No console errors.

### README and mermaid.md describe the exact toggles and the ▾ lists

**Files:** `README.md`, `mermaid.md`

The README's API table names `<filter>_exact`. In mermaid.md, section 22
gets two new parts, "The exact toggle" and "The ▾ lists" (with a flowchart
from ▾ to the filtered table), and its table, answer example and admin
diagram show the flags. Sections 1, 9, 11, 12 and 13 name the Popover API,
the `_exact` fields, `filter_cell()`, and the component's new fields and
methods. All 38 diagrams pass Mermaid's parser.

### A × button inside each filter box

**Files:** `templates/assets/list.html`, `templates/admin/list.html`, `static/js/assets.js`, `static/styles.css`, `mermaid.md`

**Why:** asked for a clear button inside the text box, as "clear" or an "x".
The boxes are `type="search"`, so Chrome already drew a small × of its own,
but only on hover, and Firefox draws none.

**How:**

- **The button sits inside the box.** The box and the button are wrapped in
  a `.filter-box` span with `position: relative`; the button is
  `position: absolute` at the right end, centred with `top: 50%` and
  `transform: translateY(-50%)`. The box's right padding (1.6rem) keeps
  long text from running under the ×. The span, not the box, now takes the
  flex space in the `.filter` row.
- **Shown only while the box holds text:** `x-show="filters.brand"`. An
  empty string is false in JavaScript, so the × disappears with the text.
  `x-cloak` keeps it hidden until Alpine has started.
- **`clearBox(name)`** empties that one box, leaves its exact toggle as it is,
  puts the focus back in the box (the × the user clicked has just
  disappeared, and the focus would otherwise drop to the page), and calls
  `applyFilters()` at once, without the 300 ms wait.
- **The admin list** does the same inline. It finds its box with Alpine's
  `x-ref="filterBox"` and `$refs.filterBox`, which name an element inside
  the component without an id.
- **One × in every browser.** `::-webkit-search-cancel-button` with
  `appearance: none` hides the × that Chrome and Safari add to search
  boxes. Escape still empties a search box in Chrome.
- mermaid.md section 22 gets a part "The × inside a box"; section 13 names
  `clearBox()` and adds `x-ref` and `$refs` to its table of Alpine features.

```diff
# templates/assets/list.html, filter_cell()
-      <input type="search" id="filter-{{ name }}" x-model="filters.{{ name }}" ...>
+      <span class="filter-box">
+        <input type="search" id="filter-{{ name }}" x-model="filters.{{ name }}" ...>
+        <button type="button" class="clear-button" x-show="filters.{{ name }}" x-cloak
+          @click="clearBox('{{ name }}')" aria-label="Clear the {{ label | lower }} filter"
+          title="Clear">×</button>
+      </span>

# templates/admin/list.html
+                <span class="filter-box">
+                  <input type="search" x-model="filter" x-ref="filterBox" ...>
+                  <button type="button" class="clear-button" x-show="filter" x-cloak
+                    @click="filter = ''; load(); $refs.filterBox.focus()"
+                    aria-label="Clear the name filter" title="Clear">×</button>
+                </span>

# static/js/assets.js
+    clearBox(name) {
+      this.filters[name] = "";
+      document.getElementById(`filter-${name}`).focus();
+      this.applyFilters();
+    },

# static/styles.css
+.filter-box {
+  position: relative;
+  display: flex;
+  flex: 1 1 auto;
+  min-width: 5rem;
+}
 .filter input {
-  flex: 1 1 auto;
-  min-width: 5rem;
-  padding: 0.25rem 0.45rem;
+  min-width: 0;
+  padding: 0.25rem 1.6rem 0.25rem 0.45rem;
+.filter input::-webkit-search-cancel-button {
+  -webkit-appearance: none;
+  appearance: none;
+}
+.clear-button {
+  position: absolute;
+  top: 50%;
+  right: 0.25rem;
+  transform: translateY(-50%);
+  ...
+  color: var(--muted);
+  font-size: 1rem;
+}
```

Checked in Chrome with Playwright: the × shows only in boxes with text;
clicking the Brand × empties that box, keeps the Held by filter
(`/?holder_name=hq`), and leaves the focus in the box; the admin × brings
back the whole list.

<a id="not-committed"></a>

## Not committed yet

### Look-alike sample data: values that contain other values of the same column

**Files:** `seed.py`, `README.md`, `mermaid.md`

**Why:** asked for sample data where one value is part of another, such as
"HQ Floor 10" and "HQ Floor 1", so that a filter that contains a term finds
more than an exact one. That makes the exact toggles, and an AI agent's use
of `exact` through the MCP tools, testable on every column.

**How:**

- **Each column gets look-alikes:**
  - serial numbers: 10 assets get a twin with `-B` after the serial number
    (`SERIAL_TWINS`);
  - categories: `SAMPLE_CATEGORIES` adds Laptop Bag, Desk Phone and Monitor
    Arm, which contain Laptop, Phone and Monitor, each with a `CATALOG` of
    brands and models;
  - brands: the desk phones include Poly and Polycom;
  - held by: the locations HQ Floor 10 and 11 (next to HQ Floor 1, and the
    Warehouse and Warehouse Annex that were already there), and the
    employees Ana Lee, Hana Lee, Ana Leeson, Sam Tan and Sam Tanaka
    (`LOOKALIKE_EMPLOYEES`);
  - descriptions: XPS 13 Plus, iPhone 15 Pro and Galaxy S24 Ultra.
- **Two kinds are not left to chance** (`add_lookalikes()`). A given employee
  among 1000 holds about 3 of the random assets, and may hold none, so the
  first rows go to the look-alike employees and locations, one each. And no
  random serial number contains another, since all have the same length, so
  the last `SERIAL_TWINS` rows are replaced by copies of the first ones with
  `-B` added. The random serial numbers never have a suffix, so the twins'
  numbers are free. The asset count stays as asked.
- **The look-alike employees come first** in `employee_names()`, and are
  taken out of the 2500 first-and-last-name pairs, where "Ana Lee", "Hana
  Lee" and "Sam Tan" already were, so no name is added twice. That changes
  which 1000 of the others are picked.
- **`serial_prefix()`** takes a word's first letter from each word of a
  multi-word category, so Laptop Bag gives `LBA`, Desk Phone `DPH` and
  Monitor Arm `MAR`, not the `LAP`, `DES` and `MON` of Laptop, Desktop and
  Monitor.
- `add_sample_data()` returns the number of categories added too, and the
  script prints it.
- The seed section of mermaid.md (25) was still describing the seed from
  before `51bc215`, when it added to the data instead of deleting it first.
  It now describes the reset, and has a part "Look-alikes, for testing the
  filters" with a table of them. The README lists them in a paragraph.

```diff
+SAMPLE_CATEGORIES = ("Laptop Bag", "Desk Phone", "Monitor Arm")
 LOCATIONS = (
     "HQ Floor 6",
+    "HQ Floor 10",  # look-alikes: both contain "HQ Floor 1"
+    "HQ Floor 11",
+LOOKALIKE_EMPLOYEES = ("Ana Lee", "Hana Lee", "Ana Leeson", "Sam Tan", "Sam Tanaka")
+LOOKALIKE_LOCATIONS = ("HQ Floor 1", "HQ Floor 10", "HQ Floor 11", "Warehouse", "Warehouse Annex")
+SERIAL_TWINS = 10

 CATALOG = {
         ("Dell", "XPS 13"),
+        ("Dell", "XPS 13 Plus"),  # contains "XPS 13"
         ("Apple", "iPhone 15"),
+        ("Apple", "iPhone 15 Pro"),  # contains "iPhone 15"
         ("Samsung", "Galaxy S24"),
+        ("Samsung", "Galaxy S24 Ultra"),  # contains "Galaxy S24"
+    "laptop bag": (("Targus", "CityLite Pro 15.6"), ...),
+    "desk phone": (
+        ("Poly", "CCX 500"),  # "Poly" is part of "Polycom"
+        ("Polycom", "VVX 450"),
+        ...
+    ),
+    "monitor arm": (("Ergotron", "LX Desk Monitor Arm"), ...),

 def employee_names(count):
-    names = [f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES]
+    others = [
+        name
+        for name in (f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES)
+        if name not in LOOKALIKE_EMPLOYEES  # "Ana Lee" is one of the 2500: no second one
+    ]
+    random.Random("employee names").shuffle(others)
+    names = [*LOOKALIKE_EMPLOYEES, *others]
-    random.Random("employee names").shuffle(names)

 def serial_prefix(category_name):
-    letters = re.sub(r"[^A-Za-z]", "", category_name).upper()
-    return (letters[:3] or "AST").ljust(3, "X")
+    words = re.findall(r"[A-Za-z]+", category_name)
+    if len(words) > 1:
+        letters = "".join(word[0] for word in words) + words[-1][1:]
+    else:
+        letters = "".join(words)
+    return (letters.upper()[:3] or "AST").ljust(3, "X")

+def add_lookalikes(rows, lookalike_holders):
+    for row, (holder_type, holder_id) in zip(rows, lookalike_holders):
+        row["holder_type"], row["holder_id"] = holder_type, holder_id
+    for i in range(min(SERIAL_TWINS, len(rows) // 2)):
+        rows[-1 - i] = {**rows[i], "serial_number": rows[i]["serial_number"] + "-B"}

 def add_sample_data(employee_count=1000, asset_count=10000, random_seed=None):
+    db.add_all([Category(name=name) for name in SAMPLE_CATEGORIES])
     ...
+    employee_by_name = dict(db.execute(select(Employee.name, Employee.id)).all())
+    location_by_name = dict(db.execute(select(Location.name, Location.id)).all())
+    holders = [("employee", employee_by_name[name])
+               for name in LOOKALIKE_EMPLOYEES if name in employee_by_name]
+    holders += [("location", location_by_name[name]) for name in LOOKALIKE_LOCATIONS]
+    add_lookalikes(rows, holders)
-    return len(LOCATIONS), employee_count, asset_count
+    return len(SAMPLE_CATEGORIES), len(LOCATIONS), employee_count, asset_count
```

Checked through the API on one seeded database (the assets are random, so
the counts differ on each run): each pair finds more with contains than with
exact, for example `holder_name=HQ Floor 1` 926 against
303, `category=Phone` 2481 against 1219, `brand=Poly` 618 against 286,
`description=XPS 13` 262 against 118, and a twin's serial number 2 against
1. Each look-alike employee holds assets (Ana Lee 4, Hana Lee 5). The seed
also runs with `--employees 2 --assets 5`.
