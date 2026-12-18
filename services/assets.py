"""Assets: the paged table, and add, edit and delete."""

import math

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.exc import StaleDataError

from brands import ranked_brands
from database import DBError, db, get_error
from models import HOLDERS, Asset, Category, Employee, Location
from schemas import AssetForm
from services.errors import Conflict, Invalid, NotFound, validate
from services.filters import text_filter
from services.lists import all_rows, item_dict

CHANGED = "Someone else changed this asset after you opened it."


def load_holders(assets):
    """The Employee or Location of each asset that has one, by (holder_type, id).

    One query per table, however many assets: for building a page of rows.
    """
    holders = {}
    for holder_type, model in HOLDERS.items():
        ids = {a.holder_id for a in assets if a.holder_type == holder_type}
        if ids:
            for holder in db.scalars(select(model).where(model.id.in_(ids))):
                holders[holder_type, holder.id] = holder
    return holders


def asset_dict(asset, holders=None):
    """The asset as JSON. holders comes from load_holders() when building many
    rows; without it, asset.holder loads this asset's holder on its own."""
    if holders is None:
        holder = asset.holder
    else:
        holder = holders.get((asset.holder_type, asset.holder_id))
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


def filter_conditions(query):
    """The WHERE conditions for the filter boxes the query fills in.

    Serial number, brand and description are columns of assets. Category and
    holder are names in other tables, so those filters ask a subquery for the
    ids whose name matches: category_id IN (SELECT id FROM categories WHERE
    ...). A holder is an employee or a location (models.py), so its filter
    looks in both tables, each for the assets with its holder_type.

    Each filter is exact when its own flag (brand_exact) or exact says so.
    """

    def ids_named(model, text, exact):
        return select(model.id).where(text_filter(model.name, text, exact))

    def held_by(text, exact):
        return or_(*(
            (Asset.holder_type == holder_type) & Asset.holder_id.in_(ids_named(model, text, exact))
            for holder_type, model in HOLDERS.items()
        ))

    filters = {
        "serial_number": lambda text, exact: text_filter(Asset.serial_number, text, exact),
        "category": lambda text, exact: Asset.category_id.in_(ids_named(Category, text, exact)),
        "brand": lambda text, exact: text_filter(Asset.brand, text, exact),
        "holder_name": held_by,
        # A NULL description contains nothing, so a description filter skips it.
        "description": lambda text, exact: text_filter(Asset.description, text, exact),
    }
    return [
        condition(text, query.exact or getattr(query, f"{name}_exact"))
        for name, condition in filters.items()
        if (text := getattr(query, name))
    ]


def list_assets(query):
    """One page of the table, filtered and sorted as query (a schemas.ListQuery) says.

    A page past the end gives the last page; the result says which page it is,
    and repeats the rest of the query, filters too, as the API understood it.
    """
    conditions = filter_conditions(query)
    # where() with no conditions adds no WHERE: no filter, every asset.
    total = db.scalar(select(func.count()).select_from(Asset).where(*conditions))
    pages = max(1, math.ceil(total / query.page_size))
    page = min(query.page, pages)

    # selectinload: every row's category in one more query, not one per category.
    stmt = select(Asset).where(*conditions).options(selectinload(Asset.category))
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
    holders = load_holders(assets)

    return {
        **query.model_dump(),  # sort, order, page_size, the filters and their flags
        "items": [asset_dict(a, holders) for a in assets],
        "total": total,
        "page": page,
        "pages": pages,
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
        # above and this commit. The database then refuses the asset, and the
        # user gets the same 422 as from the checks.
        error = get_error(exc)  # SQLite and PostgreSQL report it differently
        if error == DBError.FOREIGN_KEY:  # assets.category_id
            raise Invalid({"category_id": [f"Category {data.category_id} does not exist"]}) from None
        if error == DBError.HOLDER_MISSING:  # a trigger (database/sqlite.py, pg.py)
            raise Invalid(
                {"holder": [f"{data.holder_type.title()} {data.holder_id} does not exist"]}
            ) from None
        if error == DBError.UNIQUE:  # serial numbers are unique
            raise Conflict(
                {"serial_number": [f"Serial number '{data.serial_number}' is already in use"]}
            ) from None
        raise  # an error we did not expect: let it through as it is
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
