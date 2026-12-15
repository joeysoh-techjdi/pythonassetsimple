"""The web pages: the view. Each route sends an HTML page with no data in it;
the page's script (static/js/) then gets the data from the JSON API.
"""

from flask import Blueprint, abort, redirect, render_template, url_for

from services.lists import LISTS

bp = Blueprint("web", __name__)


@bp.get("/")
def list_assets():
    return render_template("assets/list.html")


@bp.get("/assets/new")
def new_asset():
    return render_template("assets/form.html", asset_id=None)


@bp.get("/assets/<int:asset_id>/edit")
def edit_asset(asset_id):
    return render_template("assets/form.html", asset_id=asset_id)


@bp.get("/admin/")
def admin_home():
    return redirect(url_for("web.admin_list", list_name="categories"))


def get_spec(list_name):
    if list_name not in LISTS:
        abort(404)
    return LISTS[list_name]


@bp.get("/admin/<list_name>")
def admin_list(list_name):
    return render_template("admin/list.html", spec=get_spec(list_name), lists=LISTS)


@bp.get("/admin/<list_name>/<int:item_id>/edit")
def admin_rename(list_name, item_id):
    return render_template(
        "admin/form.html", spec=get_spec(list_name), lists=LISTS, item_id=item_id
    )
