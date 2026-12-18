"""MCP server: lets Claude Desktop (or any MCP client) read and change the assets.

MCP (Model Context Protocol) is how Claude finds and calls tools outside
itself. Claude Desktop starts this file as a child process and talks to it
over the process's stdin and stdout (the "stdio" transport), one JSON
message per line. Each tool below sends one HTTP request to the JSON API at
/api: the same API the web pages call. So the Flask app must be running:

    uv run flask run                         # the API, at http://127.0.0.1:5000
    uv run python mcp_server.py              # Claude Desktop runs this itself

The MCP server is one more client of the API, next to the browser. It has no
rules of its own: the API's services check every value, and the API's error
messages come back to Claude word for word.

    browser ──────HTTP (fetch)────────────────▶ api/ ─▶ services/ ─▶ models.py
    Claude ─stdio─▶ mcp_server.py ─HTTP (httpx)─▶ api/
    Claude ─streamable HTTP /mcp─▶ asgi.py ─▶ mcp_server.py ─in-process (httpx WSGITransport)─▶ api/

Set ASSET_API_URL to use an API somewhere else (see config.py). On a web host,
asgi.py serves these same tools over HTTP at /mcp instead of over stdio.
"""

from typing import Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from config import ASSET_API_URL

# One client for the whole process: it keeps the connection to Flask open
# between calls. Tests swap it for one that calls the Flask app in-process.
client = httpx.Client(base_url=ASSET_API_URL, timeout=10)

server = MCPServer(
    "assets",
    instructions=(
        "A register of company assets (laptops, monitors and so on). Each asset "
        "has a category, a brand, and an optional holder: an employee or a "
        "location, written 'employee:<id>' or 'location:<id>'. Use "
        "asset_options to find category and holder ids by name. To edit or "
        "delete an asset, first read it with get_asset and pass its version: "
        "the API refuses the change if someone saved the asset since."
    ),
)

# Hints for the client about what a tool does. Claude Desktop uses them to
# decide which calls need the user's approval. Read-only tools never change
# data; tools that add only add; the rest can overwrite or delete.
READ = ToolAnnotations(readOnlyHint=True)
ADD = ToolAnnotations(readOnlyHint=False, destructiveHint=False)
CHANGE = ToolAnnotations(readOnlyHint=False, destructiveHint=True)

ListName = Literal["categories", "employees", "locations"]


def error_text(status, body):
    """The API's {"errors": {field: [messages]}, "conflict": bool} as plain lines."""
    lines = [f"The asset API refused the request (status {status})."]
    if body.get("conflict"):
        lines.append("Read the item again to get its new version, then retry.")
    for field, messages in body.get("errors", {}).items():
        for message in messages:
            lines.append(message if field == "_form" else f"{field}: {message}")
    return "\n".join(lines)


def call(method, path, **kwargs):
    """Sends one request to the API and returns its JSON.

    Raises ToolError for every failure: the SDK shows a ToolError's message to
    Claude, but any other exception only as "Error executing tool".
    """
    try:
        response = client.request(method, path, **kwargs)
    except httpx.TransportError:
        raise ToolError(
            f"The asset app is not answering at {ASSET_API_URL}. "
            "Start it with: uv run flask run"
        ) from None
    try:
        body = response.json()
    except ValueError:
        raise ToolError(
            f"{ASSET_API_URL} answered with status {response.status_code} but no JSON. "
            "Is something else running on that port?"
        ) from None
    if response.is_error:
        raise ToolError(error_text(response.status_code, body))
    return body


# --- Assets ---------------------------------------------------------------


@server.tool(annotations=READ)
def list_assets(
    sort: Literal["id", "brand", "category"] = "id",
    order: Literal["asc", "desc"] = "asc",
    page: int = 1,
    page_size: int = 20,
    serial_number: str = "",
    category: str = "",
    brand: str = "",
    holder_name: str = "",
    description: str = "",
    exact: bool = False,
) -> dict:
    """One page of the asset table (page_size 1 to 100). The result has items,
    total, page and pages: call again with the next page to see more. Invalid parameters are dropped by the API.

    serial_number, category, brand, holder_name and description filter the
    table: each finds the assets whose field contains the text, ignoring case.
    With exact, the field must be the whole text, still ignoring case. An
    empty filter is no filter."""
    params = {"sort": sort, "order": order, "page": page, "page_size": page_size,
              "serial_number": serial_number, "category": category, "brand": brand,
              "holder_name": holder_name, "description": description, "exact": exact}
    return call("GET", "/assets", params=params)


@server.tool(annotations=READ)
def get_asset(asset_id: int) -> dict:
    """One asset, with its version (needed to edit or delete it)."""
    return call("GET", f"/assets/{asset_id}")


@server.tool(annotations=READ)
def asset_options() -> dict:
    """The categories, employees and locations (each with id and name) an asset
    can use, and the brands in use, most used first."""
    return call("GET", "/assets/options")


@server.tool(annotations=ADD)
def create_asset(
    serial_number: str,
    category_id: int,
    brand: str,
    holder: str | None = None,
    description: str = "",
) -> dict:
    """Adds an asset. holder is 'employee:<id>', 'location:<id>' or null for no
    holder. Serial numbers are unique, ignoring case."""
    body = {"serial_number": serial_number, "category_id": category_id,
            "brand": brand, "holder": holder, "description": description}
    return call("POST", "/assets", json=body)


@server.tool(annotations=CHANGE)
def update_asset(
    asset_id: int,
    version: int,
    serial_number: str,
    category_id: int,
    brand: str,
    holder: str | None,
    description: str,
) -> dict:
    """Replaces every field of an asset. Read it with get_asset first, copy the
    fields you are not changing, and pass the version you read: an empty
    description or a null holder clears it."""
    body = {"version": version, "serial_number": serial_number,
            "category_id": category_id, "brand": brand, "holder": holder,
            "description": description}
    return call("PUT", f"/assets/{asset_id}", json=body)


@server.tool(annotations=CHANGE)
def delete_asset(asset_id: int, version: int) -> dict:
    """Deletes an asset, if it is still at the version you read. Returns it."""
    return call("DELETE", f"/assets/{asset_id}", params={"version": version})


# --- Categories, employees and locations ----------------------------------


@server.tool(annotations=READ)
def list_items(list_name: ListName, name: str = "", exact: bool = False) -> dict:
    """Every category, employee or location, A to Z. name keeps the items whose
    name contains it, ignoring case; with exact, whose name is it."""
    return call("GET", f"/lists/{list_name}", params={"name": name, "exact": exact})


@server.tool(annotations=READ)
def get_item(list_name: ListName, item_id: int) -> dict:
    """One category, employee or location."""
    return call("GET", f"/lists/{list_name}/{item_id}")


@server.tool(annotations=ADD)
def add_item(list_name: ListName, name: str) -> dict:
    """Adds a category (name up to 50 characters), an employee or a location
    (up to 100). Category and location names are unique."""
    return call("POST", f"/lists/{list_name}", json={"name": name})


@server.tool(annotations=CHANGE)
def rename_item(list_name: ListName, item_id: int, name: str) -> dict:
    """Renames a category, employee or location."""
    return call("PUT", f"/lists/{list_name}/{item_id}", json={"name": name})


@server.tool(annotations=CHANGE)
def delete_item(list_name: ListName, item_id: int) -> dict:
    """Deletes a category, employee or location. The API refuses while any
    asset still uses it. Returns the deleted item."""
    return call("DELETE", f"/lists/{list_name}/{item_id}")


if __name__ == "__main__":
    server.run()  # stdio: Claude Desktop talks to this process on stdin and stdout
