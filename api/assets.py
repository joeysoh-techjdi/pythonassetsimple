"""/api/assets: the asset table, and add, edit and delete."""

from flask import request
from pydantic import ValidationError

from api import bp, json_body
from schemas import ListQuery
from services import assets


def parse_query(values):
    """The table's sort and page from a query string. Bad values give the defaults."""
    try:
        return ListQuery.model_validate(values.to_dict())
    except ValidationError:
        return ListQuery()


@bp.get("/assets")
def list_assets():
    return assets.list_assets(parse_query(request.args))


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
