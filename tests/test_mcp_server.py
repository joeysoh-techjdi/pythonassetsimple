"""The MCP server: its tools call the JSON API and turn its errors into ToolErrors.

httpx.WSGITransport sends the tools' HTTP requests straight to the Flask app,
in this process, so no server needs to be running.
"""

import asyncio

import httpx
import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError

import mcp_server
from app import app


@pytest.fixture
def api(fresh_db, monkeypatch):
    test_client = httpx.Client(transport=httpx.WSGITransport(app=app), base_url="http://test/api")
    monkeypatch.setattr(mcp_server, "client", test_client)


def call_tool(name, arguments):
    """Calls a tool the way Claude Desktop does: through an MCP client session."""
    async def run():
        async with Client(mcp_server.server) as client:
            return await client.call_tool(name, arguments)
    return asyncio.run(run())


def test_asset_crud(api, holders):
    created = mcp_server.create_asset("SN1", 1, "Dell", holder="employee:1")
    assert created["holder_name"] == "Ann"

    asset = mcp_server.get_asset(created["id"])
    updated = mcp_server.update_asset(asset["id"], asset["version"], "SN1", 1, "Lenovo",
                                      holder=asset["holder"])
    assert (updated["brand"], updated["version"]) == ("Lenovo", asset["version"] + 1)

    assert mcp_server.list_assets(sort="brand")["total"] == 1
    mcp_server.delete_asset(asset["id"], updated["version"])
    assert mcp_server.list_assets()["total"] == 0


def test_old_version_is_a_conflict(api):
    asset = mcp_server.create_asset("SN1", 1, "Dell")
    mcp_server.update_asset(asset["id"], asset["version"], "SN1", 1, "HP")
    with pytest.raises(ToolError, match="Read the item again"):
        mcp_server.delete_asset(asset["id"], asset["version"])


def test_list_items(api):
    item = mcp_server.add_item("locations", "HQ")
    mcp_server.rename_item("locations", item["id"], "Head office")
    assert mcp_server.get_item("locations", item["id"])["name"] == "Head office"
    assert mcp_server.asset_options()["locations"] == [{"id": item["id"], "name": "Head office"}]
    mcp_server.delete_item("locations", item["id"])
    assert mcp_server.list_items("locations")["items"] == []


def test_api_errors_reach_claude(api):
    result = call_tool("create_asset", {"serial_number": "SN1", "category_id": 99, "brand": "Dell"})
    assert result.is_error
    assert "category_id: Category 99 does not exist" in result.content[0].text


def test_app_not_running(monkeypatch):
    monkeypatch.setattr(mcp_server, "client", httpx.Client(base_url="http://127.0.0.1:9/api"))
    with pytest.raises(ToolError, match="not answering"):
        mcp_server.list_assets()


def test_tools_say_what_they_change():
    async def run():
        async with Client(mcp_server.server) as client:
            return {t.name: t.annotations for t in (await client.list_tools()).tools}
    tools = asyncio.run(run())
    assert len(tools) == 11
    assert tools["get_asset"].read_only_hint
    assert tools["add_item"].destructive_hint is False
    assert tools["delete_asset"].destructive_hint
