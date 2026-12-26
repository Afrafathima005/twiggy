import anyio
from mcp.shared.memory import create_connected_server_and_client_session

from backend.mcp_server import mcp


def test_mcp_tool_discovery_and_typed_schemas():
    async def check():
        async with create_connected_server_and_client_session(mcp) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = {item.name for item in tools.tools}
            assert names == {"get_user_profile", "search_restaurants", "search_dishes", "get_delivery_estimate", "manage_cart", "prepare_order", "place_order", "track_order", "get_menu", "add_to_cart", "view_cart", "preview_order", "cancel_order", "get_order_history"}
            schemas = {item.name: item.inputSchema for item in tools.tools}
            assert "action" in schemas["manage_cart"]["properties"]
            assert "confirmation_id" in schemas["place_order"]["properties"]
    anyio.run(check)
