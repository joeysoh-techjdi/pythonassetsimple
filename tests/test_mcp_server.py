"""The MCP server, tested the way an agent such as Claude Desktop uses it.

Every test talks to the server through an MCP client session, never by
calling the tool functions directly. So each call goes through the same
steps as a real agent's call:

    agent ─ tools/call (JSON-RPC) ─▶ MCPServer ─ checks the arguments against
    the tool's input schema ─▶ tool function ─ HTTP ─▶ Flask API ─▶ the tool's
    result (or error) turned into MCP content ─▶ agent

The agent only sees what MCP gives it: the server's instructions, the tool
list (names, descriptions, input schemas, annotations), and for each call a
result that is either JSON text or an error message (is_error). The tests
check that this is enough for the agent to do its work.

Most tests connect to the server in-process (Client(mcp_server.server)) and
send the tools' HTTP requests straight to the Flask app with
httpx.WSGITransport, so no server needs to be running. The last test starts
mcp_server.py as a child process over stdio and the Flask app on a real port:
exactly how Claude Desktop runs it.

The tests are async because the MCP client is. anyio's pytest plugin (anyio
comes with mcp) runs every test marked anyio in an event loop.
"""

import json
import sys
import threading
from pathlib import Path

import httpx
import pytest
from mcp import Client, StdioServerParameters, stdio_client
from werkzeug.serving import make_server

import mcp_server
from app import app

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Agent:
    """Calls tools and reads their results as an agent does.

    A tool that returns a dict comes back as one text block holding the JSON,
    so the agent parses that text. A failed call comes back with is_error set
    and the reason as text: the agent reads it and decides what to do next.
    """

    def __init__(self, session):
        self.session = session

    async def use(self, tool, **arguments):
        """Calls a tool that should work and returns its JSON result."""
        result = await self.session.call_tool(tool, arguments)
        assert not result.is_error, result.content[0].text
        return json.loads(result.content[0].text)

    async def fails(self, tool, **arguments):
        """Calls a tool that should fail and returns the error text."""
        result = await self.session.call_tool(tool, arguments)
        assert result.is_error, result.content[0].text
        return result.content[0].text


@pytest.fixture
async def agent(fresh_db, monkeypatch):
    """An MCP client session with the server, whose API calls reach the test app."""
    test_client = httpx.Client(transport=httpx.WSGITransport(app=app), base_url="http://test/api")
    monkeypatch.setattr(mcp_server, "client", test_client)
    async with Client(mcp_server.server) as session:
        yield Agent(session)


# --- What the agent learns before it calls anything -------------------------


async def test_agent_sees_instructions_and_tools(agent):
    session = agent.session
    assert "get_asset" in session.instructions  # it is told to read before editing

    tools = {t.name: t for t in (await session.list_tools()).tools}
    assert len(tools) == 11

    # The annotations say which calls only read and which change data.
    assert tools["get_asset"].annotations.read_only_hint
    assert tools["add_item"].annotations.destructive_hint is False
    assert tools["delete_asset"].annotations.destructive_hint

    # The input schema, built from the function's type hints, tells the agent
    # which arguments it must give and which values are allowed.
    create = tools["create_asset"].input_schema
    assert set(create["required"]) == {"serial_number", "category_id", "brand"}
    assert create["properties"]["category_id"]["type"] == "integer"
    list_name = tools["list_items"].input_schema["properties"]["list_name"]
    assert list_name["enum"] == ["categories", "employees", "locations"]


# --- Tasks an agent does -----------------------------------------------------


async def test_add_an_asset_by_name(agent, holders):
    """'Give Ann a Dell laptop': the agent looks up the ids by name first."""
    options = await agent.use("asset_options")
    laptop = next(c["id"] for c in options["categories"] if c["name"] == "Laptop")
    ann = next(e["id"] for e in options["employees"] if e["name"] == "Ann")

    created = await agent.use("create_asset", serial_number="SN1", category_id=laptop,
                              brand="Dell", holder=f"employee:{ann}")
    assert (created["category"], created["holder_name"]) == ("Laptop", "Ann")


async def test_read_edit_delete(agent, holders):
    created = await agent.use("create_asset", serial_number="SN1", category_id=1, brand="Dell")

    # Read first, copy the fields it is not changing, pass the version it read.
    asset = await agent.use("get_asset", asset_id=created["id"])
    updated = await agent.use(
        "update_asset", asset_id=asset["id"], version=asset["version"],
        serial_number=asset["serial_number"], category_id=asset["category_id"],
        brand="Lenovo", holder="location:1", description=asset["description"])
    assert (updated["brand"], updated["holder_name"]) == ("Lenovo", "HQ")
    assert updated["version"] == asset["version"] + 1

    await agent.use("delete_asset", asset_id=asset["id"], version=updated["version"])
    assert (await agent.use("list_assets"))["total"] == 0


async def test_stale_version_tells_the_agent_how_to_recover(agent, holders):
    created = await agent.use("create_asset", serial_number="SN1", category_id=1, brand="Dell")
    await agent.use("update_asset", asset_id=created["id"], version=created["version"],
                    serial_number="SN1", category_id=1, brand="HP",
                    holder="employee:1", description="")

    # The agent still holds the old version: the API refuses, and says why.
    error = await agent.fails("delete_asset", asset_id=created["id"], version=created["version"])
    assert "Read the item again" in error

    # It follows the advice: read again, retry with the new version.
    fresh = await agent.use("get_asset", asset_id=created["id"])
    await agent.use("delete_asset", asset_id=fresh["id"], version=fresh["version"])


async def test_page_through_the_assets(agent):
    for n in range(3):
        await agent.use("create_asset", serial_number=f"SN{n}", category_id=1, brand="Dell")

    first = await agent.use("list_assets", page_size=2)
    assert (first["total"], first["pages"], len(first["items"])) == (3, 2, 2)
    second = await agent.use("list_assets", page_size=2, page=2)
    assert [a["serial_number"] for a in second["items"]] == ["SN2"]


async def test_find_assets_with_filters(agent, holders):
    """'Which laptops does Ann have?': the filters find them by name."""
    await agent.use("create_asset", serial_number="SN1", category_id=1, brand="Dell",
                    holder="employee:1")
    await agent.use("create_asset", serial_number="SN2", category_id=1, brand="Dell")
    found = await agent.use("list_assets", holder_name="ann", category="laptop")
    assert [a["serial_number"] for a in found["items"]] == ["SN1"]
    assert (await agent.use("list_assets", serial_number="sn", exact=True))["total"] == 0
    found = await agent.use("list_items", list_name="employees", name="ANN", exact=True)
    assert found["items"] == [{"id": 1, "name": "Ann"}]


async def test_manage_list_items(agent):
    item = await agent.use("add_item", list_name="locations", name="HQ")
    await agent.use("rename_item", list_name="locations", item_id=item["id"], name="Head office")
    assert (await agent.use("get_item", list_name="locations", item_id=item["id"]))["name"] == "Head office"
    assert (await agent.use("asset_options"))["locations"] == [{"id": item["id"], "name": "Head office"}]

    # A location in use cannot be deleted; the agent is told so.
    asset = await agent.use("create_asset", serial_number="SN1", category_id=1, brand="Dell",
                            holder=f"location:{item['id']}")
    await agent.fails("delete_item", list_name="locations", item_id=item["id"])
    await agent.use("delete_asset", asset_id=asset["id"], version=asset["version"])

    await agent.use("delete_item", list_name="locations", item_id=item["id"])
    assert (await agent.use("list_items", list_name="locations"))["items"] == []


# --- Mistakes and failures the agent must hear about -------------------------


async def test_api_errors_reach_the_agent(agent):
    error = await agent.fails("create_asset", serial_number="SN1", category_id=99, brand="Dell")
    assert "category_id: Category 99 does not exist" in error


async def test_bad_arguments_are_stopped_by_the_schema(agent):
    """Pydantic checks the arguments against the type hints before the tool runs."""
    error = await agent.fails("list_items", list_name="printers")
    assert "'categories', 'employees' or 'locations'" in error
    error = await agent.fails("get_asset", asset_id="the Dell one")
    assert "valid integer" in error


async def test_app_not_running(fresh_db, monkeypatch):
    monkeypatch.setattr(mcp_server, "client", httpx.Client(base_url="http://127.0.0.1:9/api"))
    async with Client(mcp_server.server) as session:
        error = await Agent(session).fails("list_assets")
    assert "not answering" in error and "uv run flask run" in error


# --- The whole path, as Claude Desktop runs it -------------------------------


@pytest.fixture
def api_url(fresh_db):
    """The Flask app on a free port, in a thread: a real HTTP server."""
    http = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{http.server_port}/api"
    http.shutdown()


async def test_over_stdio(api_url, tmp_path):
    """Starts mcp_server.py as a child process and talks to it over stdin and
    stdout, the way Claude Desktop does. Its tools reach the API over HTTP."""
    params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"],
                                   env={"ASSET_API_URL": api_url}, cwd=ROOT)
    # Client(params) would do, but stdio_client lets the server's own log
    # (its stderr) go to a file instead of the test output.
    with open(tmp_path / "stderr.txt", "w") as errlog:
        async with Client(stdio_client(params, errlog=errlog)) as session:
            agent = Agent(session)
            assert len((await session.list_tools()).tools) == 11
            created = await agent.use("create_asset", serial_number="SN1", category_id=1, brand="Dell")
            assert (await agent.use("get_asset", asset_id=created["id"]))["brand"] == "Dell"
            assert "Category 99" in await agent.fails(
                "create_asset", serial_number="SN2", category_id=99, brand="Dell")
