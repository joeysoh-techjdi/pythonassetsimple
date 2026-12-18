"""Categories, employees and locations: the admin lists."""

from collections import namedtuple

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from database import db
from models import Asset, Category, Employee, Location
from schemas import CategoryForm, NameForm, NameQuery
from services.errors import Conflict, NotFound, validate
from services.filters import text_filter

ListSpec = namedtuple("ListSpec", "slug model form label title max_length")

LISTS = {
    "categories": ListSpec("categories", Category, CategoryForm, "Category", "Categories", 50),
    "employees": ListSpec("employees", Employee, NameForm, "Employee", "Employees", 100),
    "locations": ListSpec("locations", Location, NameForm, "Location", "Locations", 100),
}


def get_spec(list_name):
    if list_name not in LISTS:
        raise NotFound(f"There is no list called '{list_name}'")
    return LISTS[list_name]


def spec_dict(spec):
    return {"slug": spec.slug, "label": spec.label, "title": spec.title,
            "max_length": spec.max_length}


def item_dict(item):
    return {"id": item.id, "name": item.name}


def all_rows(model, *conditions):
    """Every category, employee or location that meets the conditions, A to Z."""
    stmt = select(model).where(*conditions).order_by(func.lower(model.name), model.id)
    return db.scalars(stmt).all()


def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _get(spec, item_id):
    item = db.get(spec.model, item_id)
    if item is None:
        raise NotFound(f"{spec.label} {item_id} not found")
    return item


def _save_name(spec, item, values):
    data = validate(spec.form, values)
    item.name = data.name
    db.add(item)
    try:
        db.commit()
    except IntegrityError:  # category and location names are unique
        db.rollback()
        raise Conflict({"name": [f"{spec.label} '{data.name}' already exists"]}) from None
    return item_dict(item)


def list_items(list_name, query=None):
    """The list's items, filtered by name if query (a schemas.NameQuery) says so."""
    spec = get_spec(list_name)
    query = query or NameQuery()
    conditions = [text_filter(spec.model.name, query.name, query.exact)] if query.name else []
    return {
        **query.model_dump(),  # name and exact, as the API understood them
        "list": spec_dict(spec),
        "items": [item_dict(i) for i in all_rows(spec.model, *conditions)],
    }


def get_item(list_name, item_id):
    return item_dict(_get(get_spec(list_name), item_id))


def add_item(list_name, values):
    spec = get_spec(list_name)
    return _save_name(spec, spec.model(), values)


def rename_item(list_name, item_id, values):
    spec = get_spec(list_name)
    return _save_name(spec, _get(spec, item_id), values)


def assets_using(item):
    """How many assets use this category, or are held by this employee or location."""
    if isinstance(item, Category):
        condition = Asset.category_id == item.id
    else:
        condition = (Asset.holder_type == item.holder_type) & (Asset.holder_id == item.id)
    return db.scalar(select(func.count()).select_from(Asset).where(condition))


def delete_item(list_name, item_id):
    """Deletes the item, unless an asset still uses it. Returns the deleted item."""
    spec = get_spec(list_name)
    item = _get(spec, item_id)
    deleted = item_dict(item)
    if count := assets_using(item):
        verb = "is used by" if spec.model is Category else "still has"
        raise Conflict(
            f"{spec.label} '{item.name}' {verb} {plural(count, 'asset')}. "
            f"Move or delete {'it' if count == 1 else 'them'} first."
        )
    db.delete(item)
    try:
        db.commit()
    except IntegrityError:
        # An asset started using it between our count and our delete. The
        # foreign key (categories) or a trigger from init_db.py refused it.
        db.rollback()
        raise Conflict(f"{spec.label} '{item.name}' was not deleted: an asset now uses it.") from None
    return deleted
