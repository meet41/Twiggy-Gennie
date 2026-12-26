from fastapi.testclient import TestClient
from google.genai.errors import APIError

from app.main import app

client = TestClient(app)


def test_genie_page_renders_chat_trace_and_cart_panels() -> None:
    response = client.get("/genie")

    assert response.status_code == 200
    assert "Order with Genie" in response.text
    assert 'id="tool-trace"' in response.text
    assert 'id="cart-items"' in response.text
    assert 'id="chat-form"' in response.text
    assert 'id="order-preview"' in response.text
    assert "wait for your" in response.text


def test_genie_assets_are_served_from_the_app() -> None:
    css_response = client.get("/static/genie.css")
    js_response = client.get("/static/genie.js")

    assert css_response.status_code == 200
    assert "workspace" in css_response.text
    assert js_response.status_code == 200
    assert "/api/genie/chat" in js_response.text
    assert "/api/genie/confirm-order" in js_response.text


def create_eval_token(monkeypatch, tmp_path) -> str:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "genie-users.db"))
    response = client.post(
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


def test_genie_chat_requires_a_bearer_token() -> None:
    response = client.post(
        "/api/genie/chat",
        json={"message": "Find something spicy."},
    )

    assert response.status_code == 401


def test_genie_chat_reports_missing_key_without_starting_a_stream(
    monkeypatch, tmp_path
) -> None:
    token = create_eval_token(monkeypatch, tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "")

    response = client.post(
        "/api/genie/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": "Hello."},
    )

    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]


def test_genie_chat_streams_events_without_calling_google(
    monkeypatch, tmp_path
) -> None:
    token = create_eval_token(monkeypatch, tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-used")

    async def fake_stream(request, profile, tool_declarations, execute_tool):
        assert request.message == "Find something spicy."
        assert profile.city == "Bengaluru"
        assert tool_declarations
        assert callable(execute_tool)
        yield {"event": "text", "text": "I found a few options."}

    monkeypatch.setattr("app.main.stream_genie_turn", fake_stream)
    response = client.post(
        "/api/genie/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": "Find something spicy.", "history": []},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: text" in response.text
    assert "I found a few options." in response.text
    assert "event: done" in response.text


def test_genie_chat_streams_provider_errors_without_aborting_sse(
    monkeypatch, tmp_path
) -> None:
    token = create_eval_token(monkeypatch, tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-used")

    async def failing_stream(request, profile, tool_declarations, execute_tool):
        if request.message:
            raise APIError(400, {"error": {"message": "invalid test request"}})
        yield {"event": "text", "text": "unreachable"}

    monkeypatch.setattr("app.main.stream_genie_turn", failing_stream)
    response = client.post(
        "/api/genie/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": "Cause a provider error.", "history": []},
    )

    assert response.status_code == 200
    assert "event: error" in response.text
    assert "Gemini could not complete this request." in response.text
    assert "event: done" not in response.text


def test_genie_confirmation_preserves_the_high_value_gate(
    monkeypatch, tmp_path
) -> None:
    token = create_eval_token(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {token}"}
    cart_response = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 6},
    )
    assert cart_response.status_code == 200

    preview_response = client.post("/api/orders/preview", headers=headers)
    assert preview_response.status_code == 200
    preview = preview_response.json()
    assert preview["requires_additional_confirmation"] is True

    denied = client.post(
        "/api/genie/confirm-order",
        headers=headers,
        json={
            "confirmation_id": preview["confirmation_id"],
            "high_value_confirmed": False,
        },
    )
    assert denied.status_code == 409

    confirmed = client.post(
        "/api/genie/confirm-order",
        headers=headers,
        json={
            "confirmation_id": preview["confirmation_id"],
            "high_value_confirmed": True,
        },
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "PLACED"


def test_genie_page_has_no_duplicate_profile_city_id() -> None:
    response = client.get("/genie")

    assert response.status_code == 200
    assert response.text.count('id="header-user-name"') == 1
    assert 'id="header-user-avatar"' in response.text


def test_login_page_renders_with_password_toggle_and_name_field() -> None:
    login_response = client.get("/login")
    js_response = client.get("/static/login.js")

    assert login_response.status_code == 200
    assert 'id="toggle-password"' in login_response.text
    assert 'id="profile-name"' in login_response.text
    assert js_response.status_code == 200
    assert "/api/auth/login" in js_response.text
    assert "/api/auth/signup" in js_response.text


def test_order_history_returns_usual_dishes_and_events_stream_completes(
    monkeypatch, tmp_path
) -> None:
    token = create_eval_token(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {token}"}

    # Place one order so history and usual_dishes are populated.
    assert client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 2},
    ).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers).json()
    placed = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert placed.status_code == 201
    order_id = placed.json()["order_id"]

    history_response = client.get("/api/orders/history", headers=headers)
    assert history_response.status_code == 200
    history = history_response.json()
    assert len(history["orders"]) == 1
    assert history["usual_dishes"][0]["dish_id"] == "D0001"
    assert history["usual_dishes"][0]["order_count"] == 1
    assert history["usual_dishes"][0]["total_quantity"] == 2

    # Cancel so the SSE tracking stream terminates immediately after emitting status.
    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    events_response = client.get(
        f"/api/orders/{order_id}/events",
        headers=headers,
    )
    assert events_response.status_code == 200
    assert events_response.headers["content-type"].startswith("text/event-stream")
    assert "event: status" in events_response.text
    assert "CANCELLED" in events_response.text
    assert "event: done" in events_response.text


def test_genie_chat_history_persists_per_user_and_can_be_cleared(
    monkeypatch, tmp_path
) -> None:
    token = create_eval_token(monkeypatch, tmp_path)
    other_token = create_eval_token(monkeypatch, tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-used")

    async def fake_stream(request, profile, tool_declarations, execute_tool):
        yield {"event": "text", "text": "Here is a spicy veg option."}

    monkeypatch.setattr("app.main.stream_genie_turn", fake_stream)
    headers = {"Authorization": f"Bearer {token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    chat_response = client.post(
        "/api/genie/chat",
        headers=headers,
        json={"message": "Find something spicy.", "history": []},
    )
    assert chat_response.status_code == 200

    history = client.get("/api/genie/history", headers=headers).json()["messages"]
    assert [(m["role"], m["content"]) for m in history] == [
        ("user", "Find something spicy."),
        ("assistant", "Here is a spicy veg option."),
    ]
    assert client.get("/api/genie/history", headers=other_headers).json()["messages"] == []

    assert client.delete("/api/genie/history", headers=headers).status_code == 200
    assert client.get("/api/genie/history", headers=headers).json()["messages"] == []
