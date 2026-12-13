from sqlalchemy import select, text

from models import Asset, db, engine


def post_asset(client, **overrides):
    form = {"serial_number": "SN1", "category_id": "1", "brand": "Dell",
            "holder": "", "description": ""}
    form.update(overrides)
    return client.post("/assets/new", data=form)


def test_add_asset(client):
    r = post_asset(client)
    assert r.status_code == 302
    assert db.scalar(select(Asset.serial_number)) == "SN1"


def test_add_asset_with_holder(client, holders):
    r = post_asset(client, holder="employee:1")
    assert r.status_code == 302
    asset = db.scalar(select(Asset))
    assert (asset.holder_type, asset.holder_id) == ("employee", 1)


def test_missing_field_is_422(client):
    r = post_asset(client, brand="")
    assert r.status_code == 422
    assert b"This field is required." in r.data


def test_duplicate_serial_is_409(client):
    post_asset(client)
    r = post_asset(client, serial_number="sn1")  # NOCASE collation
    assert r.status_code == 409
    assert b"already in use" in r.data


def test_unknown_holder_is_422(client, holders):
    r = post_asset(client, holder="employee:999")
    assert r.status_code == 422
    assert b"Employee 999 does not exist" in r.data


def test_stale_edit_is_409(client):
    post_asset(client)
    with engine.begin() as c:  # someone else saves it first
        c.execute(text("UPDATE assets SET version = version + 1"))
    r = client.post("/assets/1/edit", data={
        "serial_number": "SN1", "category_id": "1", "brand": "HP",
        "holder": "", "description": "", "version": "1"})
    assert r.status_code == 409


def test_stale_delete_is_refused(client):
    post_asset(client)
    client.post("/assets/1/delete", data={"version": "0"})
    assert db.scalar(select(Asset.id)) == 1


def test_cannot_delete_category_in_use(client):
    post_asset(client)
    r = client.post("/admin/categories/1/delete", follow_redirects=True)
    assert b"is used by 1 asset" in r.data


def test_admin_duplicate_location_is_409(client, holders):
    r = client.post("/admin/locations", data={"name": "hq"})
    assert r.status_code == 409
    assert b"already exists" in r.data
