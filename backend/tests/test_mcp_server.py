import pytest
from fastapi.testclient import TestClient
from mcp import Client

from app.main import app, mcp_server, mcp_user_context
from app.users import get_user_for_token

api_client = TestClient(app)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def create_test_token(monkeypatch, tmp_path) -> str:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "mcp-users.db"))
    response = api_client.post(
        "/api/eval/token",
        json={
            "diet": "veg",
            "allergens": [],
            "city": "Bengaluru",
            "budget": 500,
        },
    )
    assert response.status_code == 200
    return response.json()["token"]


@pytest.mark.anyio
async def test_mcp_exposes_tools_and_runs_authenticated_order_flow(
    monkeypatch, tmp_path
) -> None:
    token = create_test_token(monkeypatch, tmp_path)
    user = get_user_for_token(token)
    assert user is not None
    context_token = mcp_user_context.set(user)

    try:
        async with Client(mcp_server, raise_exceptions=True) as mcp_client:
            tools = await mcp_client.list_tools()
            tool_names = {tool.name for tool in tools.tools}
            tool_specs = {tool.name: tool for tool in tools.tools}

            assert tool_names == {
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "view_cart",
                "preview_order",
                "place_order",
                "track_order",
                "cancel_order",
                "get_order_history",
            }
            assert all(
                tool_specs[name].input_schema["type"] == "object"
                and tool_specs[name].output_schema is not None
                for name in tool_names
            )
            assert "confirmation_id" in tool_specs[
                "place_order"
            ].input_schema["properties"]

            menu_result = await mcp_client.call_tool(
                "get_menu",
                {"restaurant_id": "R001"},
            )
            assert menu_result.is_error is False
            assert menu_result.structured_content["restaurant"]["id"] == "R001"

            search_result = await mcp_client.call_tool(
                "search_restaurants",
                {"city": "Bengaluru", "veg_only": True, "max_price": 500},
            )
            assert search_result.is_error is False

            add_result = await mcp_client.call_tool(
                "add_to_cart",
                {"dish_id": "D0001", "quantity": 1},
            )
            assert add_result.is_error is False
            cart_result = await mcp_client.call_tool("view_cart", {})
            assert cart_result.structured_content["total"] == 343

            preview_result = await mcp_client.call_tool("preview_order", {})
            assert preview_result.is_error is False
            confirmation_id = preview_result.structured_content["confirmation_id"]
            place_result = await mcp_client.call_tool(
                "place_order",
                {"confirmation_id": confirmation_id},
            )
            assert place_result.is_error is False
            order_id = place_result.structured_content["order_id"]

            track_result = await mcp_client.call_tool(
                "track_order",
                {"order_id": order_id},
            )
            assert track_result.structured_content["status"] == "PLACED"
            cancel_result = await mcp_client.call_tool(
                "cancel_order",
                {"order_id": order_id},
            )
            assert cancel_result.structured_content["status"] == "CANCELLED"
    finally:
        mcp_user_context.reset(context_token)


def test_mcp_endpoint_requires_a_valid_bearer_token() -> None:
    missing_token = api_client.get("/mcp")
    invalid_token = api_client.get(
        "/mcp",
        headers={"Authorization": "Bearer invalid"},
    )

    assert missing_token.status_code == 401
    assert invalid_token.status_code == 401
