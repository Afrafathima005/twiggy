import anyio
import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from backend.mcp_server import mcp
from backend.mcp_server import JWTVerifier, auth_context_middleware
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from backend.core import settings
from backend import mcp_server
from backend.main import app
from backend.tests.test_core import client as isolated_client
from backend.tests.test_core import seed


def test_actual_streamable_http_mcp_client_discovery_and_authenticated_tool(isolated_client):
    client, Factory = isolated_client
    db = Factory()
    seed(db)
    db.close()
    token_response = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Chennai", "budget": 500})
    token = token_response.json()["token"]
    original_mcp_session = mcp_server.SessionLocal
    mcp_server.SessionLocal = Factory

    test_mcp = FastMCP("Test Twiggy", stateless_http=True, json_response=True, streamable_http_path="/", transport_security=TransportSecuritySettings(allowed_hosts=["testserver"], allowed_origins=[]), token_verifier=JWTVerifier(), auth=mcp.settings.auth)
    test_mcp._tool_manager = mcp._tool_manager.__class__(tools=mcp._tool_manager.list_tools())
    test_app = auth_context_middleware(test_mcp.streamable_http_app())

    # Lifespan is disabled here because the test owns the single-use SDK manager context below.
    transport = httpx.ASGITransport(app=test_app)
    async def protocol():
        async with test_mcp.session_manager.run():
            test_transport = httpx.ASGITransport(app=test_app)
            async with httpx.AsyncClient(transport=test_transport, base_url="http://testserver", headers={"Authorization": f"Bearer {token}"}) as http:
                async with streamable_http_client("http://testserver/", http_client=http) as (read, write, _):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        names = {item.name for item in (await session.list_tools()).tools}
                        assert names == {"get_user_profile", "search_restaurants", "search_dishes", "get_delivery_estimate", "manage_cart", "prepare_order", "place_order", "track_order", "get_menu", "add_to_cart", "view_cart", "preview_order", "cancel_order", "get_order_history"}
                        result = await session.call_tool("get_user_profile", {})
                        assert result.isError is False
                        assert result.structuredContent["city"] == "Chennai"
    anyio.run(protocol)
    mcp_server.SessionLocal = original_mcp_session
