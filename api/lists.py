"""/api/lists/<categories|employees|locations>: add, rename and delete."""

from api import bp, json_body, query_args
from schemas import NameQuery
from services import lists


@bp.get("/lists/<list_name>")
def list_items(list_name):
    """?name: the items whose name contains it, ignoring case; exact=true for
    the items whose name is it."""
    return lists.list_items(list_name, query_args(NameQuery))


@bp.post("/lists/<list_name>")
def add_item(list_name):
    return lists.add_item(list_name, json_body()), 201


@bp.get("/lists/<list_name>/<int:item_id>")
def get_item(list_name, item_id):
    return lists.get_item(list_name, item_id)


@bp.put("/lists/<list_name>/<int:item_id>")
def rename_item(list_name, item_id):
    return lists.rename_item(list_name, item_id, json_body())


@bp.delete("/lists/<list_name>/<int:item_id>")
def delete_item(list_name, item_id):
    return lists.delete_item(list_name, item_id)
