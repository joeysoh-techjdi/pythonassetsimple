"""/api/assets: the asset table, and add, edit and delete."""

from flask import request

from api import bp, json_body, query_args
from schemas import ListQuery
from services import assets


@bp.get("/assets")
def list_assets():
    """?sort, order, page, page_size; the filters serial_number, category,
    brand, holder_name, description (contains, ignoring case); <filter>_exact=true
    to make that filter match the whole text, or exact=true for every filter."""
    return assets.list_assets(query_args(ListQuery))


@bp.get("/assets/options")
def asset_options():
    return assets.form_options()


@bp.post("/assets")
def create_asset():
    return assets.create_asset(json_body()), 201


@bp.get("/assets/<int:asset_id>")
def get_asset(asset_id):
    return assets.get_asset(asset_id)


@bp.put("/assets/<int:asset_id>")
def update_asset(asset_id):
    return assets.update_asset(asset_id, json_body())


@bp.delete("/assets/<int:asset_id>")
def delete_asset(asset_id):
    """?version=N: the version the user saw, so a newer change is not deleted."""
    return assets.delete_asset(asset_id, request.args.get("version"))
