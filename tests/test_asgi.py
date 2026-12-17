"""asgi.py, tested as a web host runs it: uvicorn serves one process, with the
Flask app at / and the MCP server at /mcp."""

import json
import threading
import time

import httpx
import pytest
import uvicorn
from mcp import Client

import asgi
from config import PUBLIC_HOST

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def site():
    """The site on a free port, in a thread. Once for the whole file: the MCP
    app's session manager can start only once."""
    web = uvicorn.Server(uvicorn.Config(asgi.app, port=0, log_level="warning"))
    thread = threading.Thread(target=web.run, daemon=True)
    thread.start()
    while not web.started:
        assert thread.is_alive(), "uvicorn did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{web.servers[0].sockets[0].getsockname()[1]}"
    web.should_exit = True
    thread.join()


def test_flask_answers_every_other_path(site, fresh_db):
    for path in ("/", "/admin/employees", "/static/styles.css", "/api/assets"):
        assert httpx.get(site + path).status_code == 200, path
    missing = httpx.get(site + "/api/nothing")
    assert missing.status_code == 404 and "errors" in missing.json()


async def test_mcp_and_the_web_api_share_the_data(site, fresh_db):
    """Nothing listens at ASSET_API_URL here: the tools call Flask in-process."""
    async with Client(site + "/mcp") as session:
        result = await session.call_tool(
            "create_asset", {"serial_number": "SN1", "category_id": 1, "brand": "Dell"})
    created = json.loads(result.content[0].text)
    assert httpx.get(f"{site}/api/assets/{created['id']}").json()["brand"] == "Dell"


@pytest.mark.parametrize("host, allowed", [(PUBLIC_HOST, True), ("evil.example", False)])
def test_mcp_checks_the_host_name(site, host, allowed):
    response = httpx.post(site + "/mcp", headers={"Host": host}, json={})
    assert (response.status_code != 421) is allowed  # 421: wrong host
