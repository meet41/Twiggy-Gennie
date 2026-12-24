import hashlib
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.catalog import Catalog
from app.database import database_connection
from app.main import app

client = TestClient(app)


def test_seeded_catalog_preserves_expected_ids_and_counts() -> None:
    catalog = Catalog.load()

    assert len(catalog.restaurants) == 120
    assert len(catalog.dishes) == 3000
    assert "R001" in catalog.restaurants
    assert "D0001" in catalog.dishes
    assert catalog.dishes["D0001"].restaurant_id == "R001"


def test_health_reports_loaded_catalog_counts() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "restaurants": 120,
        "dishes": 3000,
    }


def test_menu_returns_restaurant_and_its_dishes() -> None:
    response = client.get("/restaurants/R001/menu")

    assert response.status_code == 200
    payload = response.json()
    assert payload["restaurant"]["id"] == "R001"
    assert payload["dishes"][0]["id"] == "D0001"
    assert all(dish["restaurant_id"] == "R001" for dish in payload["dishes"])


def test_menu_returns_not_found_for_unknown_restaurant() -> None:
    response = client.get("/restaurants/UNKNOWN/menu")

    assert response.status_code == 404
    assert response.json()["detail"] == "Restaurant not found."


def test_search_filters_open_restaurants_and_dishes_and_calculates_eta() -> None:
    response = client.get(
        "/restaurants/search",
        params={
            "city": "Bengaluru",
            "cuisine": "South Indian",
            "veg_only": "true",
            "max_price": 500,
            "min_rating": 4,
            "user_latitude": 13.04221,
            "user_longitude": 77.61355,
        },
    )

    assert response.status_code == 200
    results = response.json()
    assert results
    assert all(result["restaurant"]["is_open"] for result in results)
    assert all(result["restaurant"]["city"] == "Bengaluru" for result in results)
    assert all(result["restaurant"]["cuisine"] == "South Indian" for result in results)
    assert all(result["restaurant"]["rating"] >= 4 for result in results)
    assert all(
        dish["veg_type"] == "veg" and dish["price"] <= 500
        for result in results
        for dish in result["matching_dishes"]
    )

    first_restaurant = next(
        result for result in results if result["restaurant"]["id"] == "R001"
    )
    assert first_restaurant["distance_km"] == 0
    assert first_restaurant["delivery_eta_minutes"] == min(
        dish["prep_minutes"] for dish in first_restaurant["matching_dishes"]
    )


def test_search_requires_both_delivery_coordinates() -> None:
    response = client.get(
        "/restaurants/search",
        params={"city": "Bengaluru", "user_latitude": 13.0},
    )

    assert response.status_code == 422


def test_eval_token_creates_fresh_user_and_persists_profile(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "eval-users.db"))
    profile = {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "budget": 500,
    }

    first_token_response = client.post("/api/eval/token", json=profile)
    second_token_response = client.post("/api/eval/token", json=profile)

    assert first_token_response.status_code == 200
    assert second_token_response.status_code == 200
    first_token = first_token_response.json()["token"]
    second_token = second_token_response.json()["token"]
    assert first_token != second_token

    first_user_response = client.get(
        "/api/me", headers={"Authorization": f"Bearer {first_token}"}
    )
    second_user_response = client.get(
        "/api/me", headers={"Authorization": f"Bearer {second_token}"}
    )

    assert first_user_response.status_code == 200
    assert first_user_response.json()["diet"] == "veg"
    assert first_user_response.json()["allergens"] == ["peanut"]
    assert first_user_response.json()["city"] == "Bengaluru"
    assert first_user_response.json()["budget"] == 500
    assert first_user_response.json()["user_id"] != second_user_response.json()[
        "user_id"
    ]


def test_profile_requires_a_valid_bearer_token(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "eval-users.db"))

    missing_token_response = client.get("/api/me")
    invalid_token_response = client.get(
        "/api/me", headers={"Authorization": "Bearer not-a-real-token"}
    )

    assert missing_token_response.status_code == 401
    assert invalid_token_response.status_code == 401


def test_eval_token_rejects_unknown_diet() -> None:
    response = client.post(
        "/api/eval/token",
        json={"diet": "anything", "allergens": [], "city": "Bengaluru"},
    )

    assert response.status_code == 422


def create_token(profile: dict[str, object]) -> str:
    response = client.post("/api/eval/token", json=profile)
    assert response.status_code == 200
    return response.json()["token"]


def test_cart_add_increment_delete_and_user_isolation(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "cart-users.db"))
    profile = {
        "diet": "veg",
        "allergens": [],
        "city": "Bengaluru",
        "budget": 500,
    }
    first_token = create_token(profile)
    second_token = create_token(profile)
    first_headers = {"Authorization": f"Bearer {first_token}"}
    second_headers = {"Authorization": f"Bearer {second_token}"}

    add_response = client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 2},
        headers=first_headers,
    )
    increment_response = client.post(
        "/api/cart/items",
        json={"dish_id": "D0001"},
        headers=first_headers,
    )

    assert add_response.status_code == 200
    assert increment_response.status_code == 200
    first_cart = increment_response.json()
    assert first_cart["item_count"] == 3
    assert first_cart["total"] == 1029
    assert first_cart["items"][0]["quantity"] == 3

    second_cart_response = client.get("/api/cart", headers=second_headers)
    assert second_cart_response.status_code == 200
    assert second_cart_response.json()["items"] == []

    delete_response = client.delete(
        "/api/cart/items/D0001", headers=first_headers
    )
    assert delete_response.status_code == 200
    assert delete_response.json()["items"] == []


def test_cart_rejects_diet_and_allergen_violations(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "guarded-cart.db"))
    token = create_token(
        {
            "diet": "veg",
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "budget": 500,
        }
    )
    headers = {"Authorization": f"Bearer {token}"}

    allergen_response = client.post(
        "/api/cart/items",
        json={"dish_id": "D0010"},
        headers=headers,
    )
    diet_response = client.post(
        "/api/cart/items",
        json={"dish_id": "D0002"},
        headers=headers,
    )
    cart_response = client.get("/api/cart", headers=headers)

    assert allergen_response.status_code == 409
    assert diet_response.status_code == 409
    assert cart_response.json()["items"] == []


def test_jain_cart_requires_jain_friendly_dish(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "jain-cart.db"))
    token = create_token(
        {
            "diet": "jain",
            "allergens": [],
            "city": "Bengaluru",
        }
    )

    response = client.post(
        "/api/cart/items",
        json={"dish_id": "D0001"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409


def test_cart_rejects_dishes_from_closed_restaurants(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "closed-cart.db"))
    catalog = Catalog.load()
    closed_restaurant = next(
        restaurant
        for restaurant in catalog.restaurants.values()
        if not restaurant.is_open
    )
    closed_dish_id = catalog.dishes_by_restaurant[closed_restaurant.id][0].id
    token = create_token(
        {
            "diet": "nonveg",
            "allergens": [],
            "city": closed_restaurant.city,
        }
    )

    response = client.post(
        "/api/cart/items",
        json={"dish_id": closed_dish_id},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409


def test_order_requires_user_confirmation_and_confirmation_is_single_use(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "orders.db"))
    token = create_token(
        {
            "diet": "veg",
            "allergens": [],
            "city": "Bengaluru",
        }
    )
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/cart/items", json={"dish_id": "D0001"}, headers=headers)

    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    preview_data = preview.json()
    assert preview_data["total"] == 343
    assert preview_data["requires_additional_confirmation"] is False

    place_response = client.post(
        "/api/orders",
        json={"confirmation_id": preview_data["confirmation_id"]},
        headers=headers,
    )
    assert place_response.status_code == 201
    order = place_response.json()
    assert order["status"] == "PLACED"
    assert order["total"] == 343
    assert order["items"][0]["dish"]["id"] == "D0001"
    assert client.get("/api/cart", headers=headers).json()["items"] == []

    replay_response = client.post(
        "/api/orders",
        json={"confirmation_id": preview_data["confirmation_id"]},
        headers=headers,
    )
    assert replay_response.status_code == 409


def test_order_confirmation_is_user_bound_and_rejects_cart_changes(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "confirmation-ownership.db"))
    profile = {
        "diet": "veg",
        "allergens": [],
        "city": "Bengaluru",
    }
    first_token = create_token(profile)
    second_token = create_token(profile)
    first_headers = {"Authorization": f"Bearer {first_token}"}
    second_headers = {"Authorization": f"Bearer {second_token}"}
    client.post("/api/cart/items", json={"dish_id": "D0001"}, headers=first_headers)
    preview = client.post("/api/orders/preview", headers=first_headers).json()

    other_user_response = client.post(
        "/api/orders",
        json={"confirmation_id": preview["confirmation_id"]},
        headers=second_headers,
    )
    client.post("/api/cart/items", json={"dish_id": "D0003"}, headers=first_headers)
    changed_cart_response = client.post(
        "/api/orders",
        json={"confirmation_id": preview["confirmation_id"]},
        headers=first_headers,
    )

    assert other_user_response.status_code == 409
    assert changed_cart_response.status_code == 409
    assert client.get("/api/cart", headers=first_headers).json()["item_count"] == 2


def test_expired_order_confirmation_is_rejected(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "expired-order.db"))
    token = create_token(
        {
            "diet": "veg",
            "allergens": [],
            "city": "Bengaluru",
        }
    )
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/cart/items", json={"dish_id": "D0001"}, headers=headers)
    preview = client.post("/api/orders/preview", headers=headers).json()
    confirmation_hash = hashlib.sha256(
        preview["confirmation_id"].encode("utf-8")
    ).hexdigest()

    with database_connection() as connection:
        connection.execute(
            """
            UPDATE order_confirmations
            SET expires_at = ?
            WHERE confirmation_hash = ?
            """,
            ("2000-01-01T00:00:00+00:00", confirmation_hash),
        )

    response = client.post(
        "/api/orders",
        json={"confirmation_id": preview["confirmation_id"]},
        headers=headers,
    )

    assert response.status_code == 409
    assert "expired" in response.json()["detail"]


def test_orders_over_2000_require_an_additional_confirmation(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "high-value-order.db"))
    token = create_token(
        {
            "diet": "veg",
            "allergens": [],
            "city": "Bengaluru",
        }
    )
    headers = {"Authorization": f"Bearer {token}"}
    client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 6},
        headers=headers,
    )
    preview = client.post("/api/orders/preview", headers=headers).json()
    assert preview["total"] > 2000
    assert preview["requires_additional_confirmation"] is True

    rejected_response = client.post(
        "/api/orders",
        json={"confirmation_id": preview["confirmation_id"]},
        headers=headers,
    )
    confirmed_response = client.post(
        "/api/orders",
        json={
            "confirmation_id": preview["confirmation_id"],
            "high_value_confirmed": True,
        },
        headers=headers,
    )

    assert rejected_response.status_code == 409
    assert confirmed_response.status_code == 201


def create_test_order(monkeypatch, tmp_path) -> tuple[str, str]:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "tracking.db"))
    token = create_token(
        {
            "diet": "veg",
            "allergens": [],
            "city": "Bengaluru",
        }
    )
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/cart/items", json={"dish_id": "D0001"}, headers=headers)
    preview = client.post("/api/orders/preview", headers=headers).json()
    order_response = client.post(
        "/api/orders",
        json={"confirmation_id": preview["confirmation_id"]},
        headers=headers,
    )
    assert order_response.status_code == 201
    return token, order_response.json()["order_id"]


def set_order_age(order_id: str, age_seconds: int) -> None:
    created_at = (datetime.now(timezone.utc) - timedelta(seconds=age_seconds)).isoformat()
    with database_connection() as connection:
        connection.execute(
            "UPDATE orders SET created_at = ? WHERE id = ?",
            (created_at, order_id),
        )


def test_order_tracking_advances_through_simulated_lifecycle(
    monkeypatch, tmp_path
) -> None:
    token, order_id = create_test_order(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get(
        f"/api/orders/{order_id}/track", headers=headers
    ).json()["status"] == "PLACED"

    expected_statuses = [
        (16, "ACCEPTED"),
        (31, "PREPARING"),
        (46, "OUT_FOR_DELIVERY"),
        (61, "DELIVERED"),
    ]
    for age_seconds, expected_status in expected_statuses:
        set_order_age(order_id, age_seconds)
        response = client.get(f"/api/orders/{order_id}/track", headers=headers)
        assert response.status_code == 200
        assert response.json()["status"] == expected_status


def test_order_cancellation_is_allowed_before_out_for_delivery(
    monkeypatch, tmp_path
) -> None:
    token, order_id = create_test_order(monkeypatch, tmp_path)

    response = client.post(
        f"/api/orders/{order_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"
    assert client.get(
        f"/api/orders/{order_id}/track",
        headers={"Authorization": f"Bearer {token}"},
    ).json()["status"] == "CANCELLED"


def test_order_cannot_be_cancelled_after_out_for_delivery_and_is_user_scoped(
    monkeypatch, tmp_path
) -> None:
    token, order_id = create_test_order(monkeypatch, tmp_path)
    set_order_age(order_id, 46)
    other_token = create_token(
        {
            "diet": "veg",
            "allergens": [],
            "city": "Bengaluru",
        }
    )

    other_user_track = client.get(
        f"/api/orders/{order_id}/track",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    cancel_response = client.post(
        f"/api/orders/{order_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    owner_track = client.get(
        f"/api/orders/{order_id}/track",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert other_user_track.status_code == 404
    assert cancel_response.status_code == 409
    assert owner_track.json()["status"] == "OUT_FOR_DELIVERY"
