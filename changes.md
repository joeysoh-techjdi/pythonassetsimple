# Changes

Every change to this project, with the code that changed, why it changed and
how it works now. Each section is a commit. A change is listed under the
commit that was current just before the change was made. `CLAUDE.md` says how
to keep this file up to date.

## fd4054e updated mermaid for the API and Alpine architecture, added a section on every file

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
