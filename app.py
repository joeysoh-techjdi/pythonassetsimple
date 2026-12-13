"""Asset management: a minimal Flask app for tracking company assets.

    python init_db.py      create the database (once)
    python seed.py         add sample locations, employees and assets (optional)
    flask run --debug      start the site
"""

import math
import sqlite3
from collections import namedtuple

from flask import Flask, abort, flash, redirect, render_template, request, url_for
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from brands import ranked_brands
from db_messages import TriggerError
from models import HOLDERS, Asset, Category, Employee, Location, db
from schemas import AssetForm, CategoryForm, ListQuery, NameForm

app = Flask(__name__)
app.secret_key = "dev"  # flash() keeps its messages in a cookie that Flask signs with this


@app.teardown_appcontext#every time a page finishes loading.
def remove_db_session(exc=None):
    db.remove()#every time a page finishes, this throws away that page's session


# ------------------------------------------------------------------- helpers


def form_errors(exc):
    """Pydantic's errors as {field: [messages]}, which the templates show by each field."""
    errors = {}
    for error in exc.errors():
        field = str(error["loc"][0]) if error["loc"] else "_form"
        if error["type"] in ("missing", "string_too_short"):
            message = "This field is required."
        else:
            message = error["msg"]
        errors.setdefault(field, []).append(message)
    return errors


def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def all_rows(model):
    """Every category, employee or location, A to Z."""
    return db.scalars(select(model).order_by(func.lower(model.name), model.id)).all()


# ------------------------------------------------------------ the asset table


def parse_query(values):
    """The table's sort and page from a query string or form. Bad values give the defaults."""
    try:
        return ListQuery.model_validate(values.to_dict())
    except ValidationError:
        return ListQuery()


def list_params(query, **changes):
    """The table's query string values, leaving out the defaults."""
    params = query.model_copy(update=changes).model_dump()
    defaults = ListQuery().model_dump()
    return {key: value for key, value in params.items() if value != defaults[key]}


def list_url(query, **changes):
    return url_for("list_assets", **list_params(query, **changes))


def sort_url(query, column):
    """A column header cycles: A to Z, then Z to A, then back to ID order."""
    if query.sort != column:
        return list_url(query, sort=column, order="asc", page=1)
    if query.order == "asc":
        return list_url(query, sort=column, order="desc", page=1)
    return list_url(query, sort="id", order="asc", page=1)


@app.get("/")
def list_assets():
    query = parse_query(request.args)
    total = db.scalar(select(func.count()).select_from(Asset))
    pages = max(1, math.ceil(total / query.page_size))
    if query.page > pages:
        return redirect(list_url(query, page=pages))

    stmt = select(Asset)
    if query.sort == "category":
        stmt = stmt.join(Asset.category)
    column = {"id": Asset.id, "brand": Asset.brand, "category": Category.name}[query.sort]
    column = column.desc() if query.order == "desc" else column.asc()
    stmt = (
        stmt.order_by(column, Asset.id)  # ties fall back to ID, so pages never overlap
        .limit(query.page_size)
        .offset((query.page - 1) * query.page_size)
    )
    assets = db.scalars(stmt).all()
    eid = [a.holder_id for a in assets if a.holder_type == "employee"]
    lid = [a.holder_id for a in assets if a.holder_type == "location"]

    #keep every holder alive until list_assets returns
    employees = db.scalars(select(Employee).where(Employee.id.in_(eid))).all()
    locations = db.scalars(select(Location).where(Location.id.in_(lid))).all()

    first = (query.page - 1) * query.page_size + 1
    return render_template(
        "assets/list.html",
        assets=assets,
        query=query,
        total=total,
        pages=pages,
        first=first,
        last=first + len(assets) - 1,
        return_fields=list_params(query),
        list_url=lambda **changes: list_url(query, **changes),
        sort_url=lambda column: sort_url(query, column),
    )


# ------------------------------------------------------- add and edit assets

CONFLICT = {"_form": ["Someone else changed this asset after you opened it."]}


def asset_form(values, errors=None, asset_id=None, conflict=False, status=200):
    brand_counts = db.execute(select(Asset.brand, func.count()).group_by(Asset.brand))
    page = render_template(
        "assets/form.html",
        values=values,
        errors=errors or {},
        asset_id=asset_id,
        conflict=conflict,
        categories=all_rows(Category),
        locations=all_rows(Location),
        employees=all_rows(Employee),
        brands=ranked_brands(dict(brand_counts.all())),
    )
    return page, status


def save_asset(asset):
    """Check the posted form, copy it into asset and save it.

    Returns the form page again with its errors, or None once the asset is saved.
    """
    asset_id = asset.id  # None for a new asset
    values = request.form.to_dict()
    try:
        # An empty field counts as not sent, so it reads "This field is required."
        data = AssetForm.model_validate({k: v for k, v in values.items() if v.strip()})
    except ValidationError as exc:
        return asset_form(values, form_errors(exc), asset_id, status=422)

    if asset_id and values.get("version") != str(asset.version):
        return asset_form(values, CONFLICT, asset_id, conflict=True, status=409)

    errors = {}
    if db.get(Category, data.category_id) is None:
        errors["category_id"] = [f"Category {data.category_id} does not exist"]
    if data.holder and db.get(HOLDERS[data.holder_type], data.holder_id) is None:
        errors["holder"] = [f"{data.holder_type.title()} {data.holder_id} does not exist"]
    if errors:
        return asset_form(values, errors, asset_id, status=422)

    asset.serial_number = data.serial_number
    asset.category_id = data.category_id
    asset.brand = data.brand
    asset.description = data.description or None
    asset.holder_type = data.holder_type
    asset.holder_id = data.holder_id
    db.add(asset)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Someone can delete the category or the holder between the checks
        # above and this commit. The database then refuses the asset.
        code = exc.orig.sqlite_errorcode
        if code == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:  # assets.category_id
            errors = {"category_id": [f"Category {data.category_id} does not exist"]}
        elif TriggerError.from_exc(exc) is TriggerError.HOLDER_MISSING:  # a trigger from init_db.py
            errors = {"holder": [f"{data.holder_type.title()} {data.holder_id} does not exist"]}
        elif code == sqlite3.SQLITE_CONSTRAINT_UNIQUE:  # serial numbers are unique
            errors = {"serial_number": [f"Serial number '{data.serial_number}' is already in use"]}
        else:  # an error we did not expect: show it as it is, not as one of the above
            raise
        return asset_form(values, errors, asset_id, status=409)
    except StaleDataError:  # someone saved this asset between our read and our write
        db.rollback()
        return asset_form(values, CONFLICT, asset_id, conflict=True, status=409)
    return None


@app.route("/assets/new", methods=["GET", "POST"])
def new_asset():
    if request.method == "GET":
        return asset_form({})
    asset = Asset()
    error_page = save_asset(asset)
    if error_page:
        return error_page
    flash(f"Asset {asset.serial_number} added.", "success")
    return redirect(url_for("list_assets"))


@app.route("/assets/<int:asset_id>/edit", methods=["GET", "POST"])
def edit_asset(asset_id):
    asset = db.get(Asset, asset_id)
    if asset is None:
        if request.method == "GET":
            abort(404)
        flash(f"Asset {asset_id} not found", "error")
        return redirect(url_for("list_assets"))

    if request.method == "GET":
        values = {
            "serial_number": asset.serial_number,
            "category_id": str(asset.category_id),
            "brand": asset.brand,
            "holder": f"{asset.holder_type}:{asset.holder_id}" if asset.holder_type else "",
            "description": asset.description or "",
            "version": str(asset.version),
        }
        return asset_form(values, asset_id=asset_id)

    error_page = save_asset(asset)
    if error_page:
        return error_page
    flash(f"Asset {asset.serial_number} saved.", "success")
    return redirect(url_for("list_assets"))


@app.post("/assets/<int:asset_id>/delete")
def delete_asset(asset_id):
    """Deletes, then goes back to the table on the same page and sort."""
    asset = db.get(Asset, asset_id)
    if asset is None:
        flash(f"Asset {asset_id} not found", "error")
    elif request.form.get("version") != str(asset.version):  # the table showed an older version
        flash(f"Asset {asset.serial_number} was not deleted: someone else changed it.", "error")
    else:
        serial_number = asset.serial_number
        db.delete(asset)
        try:
            db.commit()
            flash(f"Asset {serial_number} deleted.", "success")
        except StaleDataError:  # someone saved this asset between our read and our delete
            db.rollback()
            flash(f"Asset {serial_number} was not deleted: someone else changed it.", "error")
    return redirect(list_url(parse_query(request.form)))


# ------------------------------------------- admin: categories, employees, locations

ListSpec = namedtuple("ListSpec", "slug model form label title max_length")

LISTS = {
    "categories": ListSpec("categories", Category, CategoryForm, "Category", "Categories", 50),
    "employees": ListSpec("employees", Employee, NameForm, "Employee", "Employees", 100),
    "locations": ListSpec("locations", Location, NameForm, "Location", "Locations", 100),
}


def get_spec(list_name):
    if list_name not in LISTS:
        abort(404)
    return LISTS[list_name]


def save_name(spec, item, name):
    """Set the item's name and save it. Returns form errors; empty once saved."""
    item.name = name
    db.add(item)
    try:
        db.commit()
    except IntegrityError:  # category and location names are unique
        db.rollback()
        return {"name": [f"{spec.label} '{name}' already exists"]}
    return {}


def assets_using(item):
    """How many assets use this category, or are held by this employee or location."""
    if isinstance(item, Category):
        condition = Asset.category_id == item.id
    else:
        condition = (Asset.holder_type == item.holder_type) & (Asset.holder_id == item.id)
    return db.scalar(select(func.count()).select_from(Asset).where(condition))


@app.get("/admin/")
def admin_home():
    return redirect(url_for("admin_list", list_name="categories"))


@app.route("/admin/<list_name>", methods=["GET", "POST"])
def admin_list(list_name):
    """The list's table, with an "Add" form that posts here."""
    spec = get_spec(list_name)
    values = {"name": ""}
    errors = {}
    status = 200
    if request.method == "POST":
        values = {"name": request.form.get("name", "")}
        try:
            data = spec.form.model_validate(values)
        except ValidationError as exc:
            errors, status = form_errors(exc), 422
        else:
            errors = save_name(spec, spec.model(), data.name)
            if not errors:
                flash(f"{spec.label} '{data.name}' added.", "success")
                return redirect(url_for("admin_list", list_name=spec.slug))
            status = 409
    page = render_template(
        "admin/list.html",
        spec=spec,
        lists=LISTS,
        items=all_rows(spec.model),
        values=values,
        errors=errors,
    )
    return page, status


@app.route("/admin/<list_name>/<int:item_id>/edit", methods=["GET", "POST"])
def admin_rename(list_name, item_id):
    spec = get_spec(list_name)
    item = db.get(spec.model, item_id)
    if item is None:
        abort(404)
    old_name = item.name
    values = {"name": item.name}
    errors = {}
    status = 200
    if request.method == "POST":
        values = {"name": request.form.get("name", "")}
        try:
            data = spec.form.model_validate(values)
        except ValidationError as exc:
            errors, status = form_errors(exc), 422
        else:
            errors = save_name(spec, item, data.name)
            if not errors:
                flash(f"{spec.label} '{old_name}' renamed to '{data.name}'.", "success")
                return redirect(url_for("admin_list", list_name=spec.slug))
            status = 409
    page = render_template(
        "admin/form.html", spec=spec, lists=LISTS, item=item, values=values, errors=errors
    )
    return page, status


@app.post("/admin/<list_name>/<int:item_id>/delete")
def admin_delete(list_name, item_id):
    """Deletes the item, unless an asset still uses it."""
    spec = get_spec(list_name)
    item = db.get(spec.model, item_id)
    if item is None:
        flash(f"{spec.label} {item_id} not found", "error")
    elif count := assets_using(item):
        verb = "is used by" if spec.model is Category else "still has"
        flash(
            f"{spec.label} '{item.name}' {verb} {plural(count, 'asset')}. "
            f"Move or delete {'it' if count == 1 else 'them'} first.",
            "error",
        )
    else:
        name = item.name
        db.delete(item)
        try:
            db.commit()
            flash(f"{spec.label} '{name}' deleted.", "success")
        except IntegrityError:
            # An asset started using it between our count and our delete. The
            # foreign key (categories) or a trigger from init_db.py refused it.
            db.rollback()
            flash(f"{spec.label} '{name}' was not deleted: an asset now uses it.", "error")
    return redirect(url_for("admin_list", list_name=spec.slug))
