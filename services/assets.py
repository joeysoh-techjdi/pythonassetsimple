"""Assets: the paged table, and add, edit and delete."""

import math
import sqlite3

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from brands import ranked_brands
from db_messages import TriggerError
from models import HOLDERS, Asset, Category, Employee, Location, db
from schemas import AssetForm
from services.errors import Conflict, Invalid, NotFound, validate
from services.lists import all_rows, item_dict

CHANGED = "Someone else changed this asset after you opened it."


def asset_dict(asset):
    holder = asset.holder
    return {
        "id": asset.id,
        "serial_number": asset.serial_number,
        "category_id": asset.category_id,
        "category": asset.category.name if asset.category else None,
        "brand": asset.brand,
        "description": asset.description or "",
        "holder": f"{asset.holder_type}:{asset.holder_id}" if asset.holder_type else None,
        "holder_type": asset.holder_type,
        "holder_name": holder.name if holder else None,
        "version": asset.version,
    }


def list_assets(query):
    """One page of the table, sorted as query (a schemas.ListQuery) says.

    A page past the end gives the last page; the result says which page it is.
    """
    total = db.scalar(select(func.count()).select_from(Asset))
    pages = max(1, math.ceil(total / query.page_size))
    page = min(query.page, pages)

    stmt = select(Asset)
    if query.sort == "category":
        stmt = stmt.join(Asset.category)
    column = {"id": Asset.id, "brand": Asset.brand, "category": Category.name}[query.sort]
    column = column.desc() if query.order == "desc" else column.asc()
    stmt = (
        stmt.order_by(column, Asset.id)  # ties fall back to ID, so pages never overlap
        .limit(query.page_size)
        .offset((page - 1) * query.page_size)
    )
    assets = db.scalars(stmt).all()

    # Load every holder in two queries, and keep them alive while asset.holder
    # finds them in the session.
    eid = [a.holder_id for a in assets if a.holder_type == "employee"]
    lid = [a.holder_id for a in assets if a.holder_type == "location"]
    employees = db.scalars(select(Employee).where(Employee.id.in_(eid))).all()  # noqa: F841
    locations = db.scalars(select(Location).where(Location.id.in_(lid))).all()  # noqa: F841

    return {
        "items": [asset_dict(a) for a in assets],
        "total": total,
        "page": page,
        "pages": pages,
        "page_size": query.page_size,
        "sort": query.sort,
        "order": query.order,
    }


def form_options():
    """What the asset form offers: categories, holders and brand suggestions."""
    brand_counts = db.execute(select(Asset.brand, func.count()).group_by(Asset.brand))
    return {
        "categories": [item_dict(c) for c in all_rows(Category)],
        "locations": [item_dict(x) for x in all_rows(Location)],
        "employees": [item_dict(e) for e in all_rows(Employee)],
        "brands": ranked_brands(dict(brand_counts.all())),
    }


def _get(asset_id):
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise NotFound(f"Asset {asset_id} not found")
    return asset


def get_asset(asset_id):
    return asset_dict(_get(asset_id))


def create_asset(values):
    return _save(Asset(), values)


def update_asset(asset_id, values):
    """values must carry the version the user opened, so nobody's change is lost."""
    return _save(_get(asset_id), values)


def _save(asset, values):
    data = validate(AssetForm, values)

    if asset.id and str(values.get("version")) != str(asset.version):
        raise Conflict(CHANGED, conflict=True)

    errors = {}
    if db.get(Category, data.category_id) is None:
        errors["category_id"] = [f"Category {data.category_id} does not exist"]
    if data.holder and db.get(HOLDERS[data.holder_type], data.holder_id) is None:
        errors["holder"] = [f"{data.holder_type.title()} {data.holder_id} does not exist"]
    if errors:
        raise Invalid(errors)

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
        else:  # an error we did not expect: let it through as it is
            raise
        raise Conflict(errors) from None
    except StaleDataError:  # someone saved this asset between our read and our write
        db.rollback()
        raise Conflict(CHANGED, conflict=True) from None
    return asset_dict(asset)


def delete_asset(asset_id, version):
    """Deletes the asset if it is still at version. Returns the deleted asset."""
    asset = _get(asset_id)
    deleted = asset_dict(asset)
    changed = f"Asset {asset.serial_number} was not deleted: someone else changed it."
    if str(version) != str(asset.version):  # the table showed an older version
        raise Conflict(changed, conflict=True)
    db.delete(asset)
    try:
        db.commit()
    except StaleDataError:  # someone saved this asset between our read and our delete
        db.rollback()
        raise Conflict(changed, conflict=True) from None
    return deleted
