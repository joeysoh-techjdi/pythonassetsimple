"""One process serves both: the Flask app at / and the MCP server at /mcp.

    uv run uvicorn asgi:app                              on this computer
    uvicorn asgi:app --host 0.0.0.0 --port $PORT         on a web host

Set PUBLIC_HOST to the site's public host name (see config.py).

    browser ─HTTP─▶ /      ─▶ a2wsgi ─▶ Flask: web/ and api/

    Claude HTTP POST(JSON-RPC message, https://<PUBLIC_HOST>/mcp) ───▶ uvicorn.app(starlette), priority 1: "/mcp" 2: "/", 1:mcp_server.py(replaced .client) calls flask_app which is matched via route api/
"""

import httpx
from a2wsgi import WSGIMiddleware
from mcp.server.transport_security import TransportSecuritySettings
from starlette.routing import Mount

import mcp_server
from app import app as flask_app
from config import PUBLIC_HOST

# Flask is in this same process, so the tools call it directly: no port, and
# no ASSET_API_URL. The host name in base_url is never looked up.
mcp_server.client = httpx.Client(
    transport=httpx.WSGITransport(app=flask_app), base_url="http://flask/api"
)

# The MCP library refuses a request whose Host header is not on this list. The
# ":*" means any port.
app = mcp_server.server.streamable_http_app(
    streamable_http_path="/mcp",
    transport_security=TransportSecuritySettings(
        allowed_hosts=[PUBLIC_HOST, "127.0.0.1:*", "localhost:*"],
        allowed_origins=[f"https://{PUBLIC_HOST}", "http://127.0.0.1:*", "http://localhost:*"],
    )
)
# Every path the MCP app does not handle goes to Flask.
app.router.routes.append(Mount("/", WSGIMiddleware(flask_app)))
