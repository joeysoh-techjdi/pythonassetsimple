"""The JSON API: what the web pages call."""

from sqlalchemy import select, text

from database import db, engine
from models import Asset


def post_asset(client, **overrides):
    body = {"serial_number": "SN1", "category_id": "1", "brand": "Dell",
            "holder": "", "description": ""}
    body.update(overrides)
    return client.post("/api/assets", json=body)


def test_add_asset(client):
    r = post_asset(client)
    assert r.status_code == 201
    assert r.json["serial_number"] == "SN1"
    assert db.scalar(select(Asset.serial_number)) == "SN1"


def test_add_asset_with_holder(client, holders):
    r = post_asset(client, holder="employee:1")
    assert r.status_code == 201
    assert (r.json["holder_type"], r.json["holder_name"]) == ("employee", "Ann")


def test_missing_field_is_422(client):
    r = post_asset(client, brand="")
    assert r.status_code == 422
    assert r.json["errors"]["brand"] == ["This field is required."]


def test_duplicate_serial_is_409(client):
    post_asset(client)
    r = post_asset(client, serial_number="sn1")  # NOCASE collation
    assert r.status_code == 409
    assert "already in use" in r.json["errors"]["serial_number"][0]


def test_unknown_holder_is_422(client, holders):
    r = post_asset(client, holder="employee:999")
    assert r.status_code == 422
    assert r.json["errors"]["holder"] == ["Employee 999 does not exist"]


def test_list_assets_pages_and_sorts(client):
    for n, brand in enumerate(["b", "a", "c"]):
        post_asset(client, serial_number=f"SN{n}", brand=brand)
    r = client.get("/api/assets?sort=brand&order=desc&page_size=2&page=9")
    assert (r.json["total"], r.json["pages"], r.json["page"]) == (3, 2, 2)  # page 9 gives the last
    assert [a["brand"] for a in r.json["items"]] == ["a"]


def test_bad_query_value_keeps_the_good_ones(client):
    r = client.get("/api/assets?sort=brand&order=desc&page=abc")
    assert (r.json["sort"], r.json["order"], r.json["page"]) == ("brand", "desc", 1)


def test_list_shows_holder_and_category(client, holders):
    post_asset(client, serial_number="SN1", holder="employee:1")
    post_asset(client, serial_number="SN2", holder="location:1")
    post_asset(client, serial_number="SN3")
    rows = client.get("/api/assets").json["items"]
    assert [(a["category"], a["holder_name"]) for a in rows] == [
        ("Laptop", "Ann"), ("Laptop", "HQ"), ("Laptop", None)]


def serials(client, query):
    """The serial numbers GET /api/assets?<query> finds."""
    return [a["serial_number"] for a in client.get(f"/api/assets?{query}").json["items"]]


def test_filters_find_text_anywhere_ignoring_case(client, holders):
    post_asset(client, serial_number="AB-100", brand="Dell", holder="employee:1",
               description="Spare for the 50% team")
    post_asset(client, serial_number="CD-200", category_id="3", brand="HP",
               holder="location:1")
    assert serials(client, "serial_number=b-1") == ["AB-100"]
    assert serials(client, "category=MONI") == ["CD-200"]  # Monitor
    assert serials(client, "brand=d") == ["AB-100"]
    assert serials(client, "holder_name=an") == ["AB-100"]  # employee Ann
    assert serials(client, "holder_name=hq") == ["CD-200"]  # location HQ
    assert serials(client, "description=SPARE") == ["AB-100"]  # NULL descriptions never match
    # % and _ are LIKE's wildcards: escaped, they only find themselves.
    assert serials(client, "description=0%25") == ["AB-100"]
    assert serials(client, "serial_number=_") == []
    # Two filters: an asset must match both. The total counts the matches.
    r = client.get("/api/assets?brand=d&category=laptop")
    assert (r.json["total"], r.json["brand"], r.json["category"]) == (1, "d", "laptop")


def test_exact_filter_is_the_whole_text_ignoring_case(client, holders):
    post_asset(client, serial_number="SN1", brand="Dell", holder="employee:1")
    post_asset(client, serial_number="SN10", brand="Dell XPS")
    assert serials(client, "serial_number=sn1&exact=true") == ["SN1"]
    assert serials(client, "brand=%20%20DELL%20&exact=true") == ["SN1"]  # stripped first
    assert serials(client, "holder_name=ann&exact=1") == ["SN1"]
    assert serials(client, "holder_name=an&exact=true") == []
    assert serials(client, "serial_number=sn1&exact=false") == ["SN1", "SN10"]
    # A bad exact is dropped, as other bad values are: contains, the default.
    r = client.get("/api/assets?serial_number=sn1&exact=maybe")
    assert (r.json["exact"], r.json["total"]) == (False, 2)


def test_exact_flag_for_one_filter(client, holders):
    """brand_exact makes the brand filter exact; serial_number stays contains."""
    post_asset(client, serial_number="SN1", brand="Dell")
    post_asset(client, serial_number="SN2", brand="Dell XPS")
    post_asset(client, serial_number="XX3", brand="Dell")
    assert serials(client, "brand=dell&brand_exact=true&serial_number=sn") == ["SN1"]
    assert serials(client, "brand=dell&serial_number=sn") == ["SN1", "SN2"]
    # exact makes every filter exact: no serial number is just "sn".
    assert serials(client, "brand=dell&serial_number=sn&exact=true") == []
    # The answer repeats each flag, as the page's toggles need it.
    r = client.get("/api/assets?brand=dell&brand_exact=1")
    assert (r.json["brand_exact"], r.json["category_exact"]) == (True, False)


def test_admin_list_filter(client, holders):
    client.post("/api/lists/employees", json={"name": "Joanne"})
    names = lambda query: [i["name"] for i in client.get(f"/api/lists/employees?{query}").json["items"]]
    assert names("") == ["Ann", "Joanne"]
    assert names("name=ANN") == ["Ann", "Joanne"]
    assert names("name=ANN&exact=true") == ["Ann"]
    assert names("name=%20ann%20&exact=true") == ["Ann"]
    assert names("name=x") == []


def test_api_http_errors_are_json(client):
    r = client.get("/api/nope")
    assert r.status_code == 404
    what, causes, contact = r.json["errors"]["_form"]
    assert "(error 404)" in what
    assert causes.startswith("Possible causes:")
    assert "site administrator" in contact
    r = client.patch("/api/assets/1")
    assert r.status_code == 405
    assert "(error 405)" in r.json["errors"]["_form"][0]
    assert r.json["conflict"] is False


def test_page_errors_stay_html(client):
    r = client.get("/nope")
    assert r.status_code == 404
    assert r.mimetype == "text/html"


def test_edit_asset(client):
    post_asset(client)
    r = client.put("/api/assets/1", json={
        "serial_number": "SN1", "category_id": 1, "brand": "HP", "version": 1})
    assert r.status_code == 200
    assert (r.json["brand"], r.json["version"]) == ("HP", 2)


def test_stale_edit_is_409(client):
    post_asset(client)
    with engine.begin() as c:  # someone else saves it first
        c.execute(text("UPDATE assets SET version = version + 1"))
    r = client.put("/api/assets/1", json={
        "serial_number": "SN1", "category_id": "1", "brand": "HP", "version": 1})
    assert r.status_code == 409
    assert r.json["conflict"] is True


def test_stale_delete_is_refused(client):
    post_asset(client)
    r = client.delete("/api/assets/1?version=0")
    assert r.status_code == 409
    assert db.scalar(select(Asset.id)) == 1


def test_delete_asset(client):
    post_asset(client)
    assert client.delete("/api/assets/1?version=1").status_code == 200
    assert client.get("/api/assets/1").status_code == 404


def test_cannot_delete_category_in_use(client):
    post_asset(client)
    r = client.delete("/api/lists/categories/1")
    assert r.status_code == 409
    assert "is used by 1 asset" in r.json["errors"]["_form"][0]


def test_admin_duplicate_location_is_409(client, holders):
    r = client.post("/api/lists/locations", json={"name": "hq"})
    assert r.status_code == 409
    assert "already exists" in r.json["errors"]["name"][0]


def test_rename_item(client, holders):
    r = client.put("/api/lists/employees/1", json={"name": "Bea"})
    assert r.json == {"id": 1, "name": "Bea"}


def test_form_options(client, holders):
    post_asset(client)
    r = client.get("/api/assets/options")
    assert r.status_code == 200
    assert r.json["employees"] == [{"id": 1, "name": "Ann"}]
    assert r.json["locations"] == [{"id": 1, "name": "HQ"}]
    assert r.json["brands"][0] == "Dell"  # the brand in use comes first


def test_unknown_list_is_404(client):
    assert client.get("/api/lists/nope").status_code == 404
    assert client.get("/admin/nope").status_code == 404


def test_pages_render(client):
    for url in ["/", "/assets/new", "/assets/1/edit", "/admin/categories",
                "/admin/categories/1/edit"]:
        assert client.get(url).status_code == 200, url
