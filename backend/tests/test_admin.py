from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_admin_page_renders() -> None:
    response = client.get("/admin")

    assert response.status_code == 200
    assert "Admin overview" in response.text
    assert "/api/admin/overview" in response.text


def test_admin_overview_is_disabled_without_admin_key(monkeypatch) -> None:
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)

    response = client.get("/api/admin/overview")

    assert response.status_code == 503


def test_admin_overview_rejects_missing_or_wrong_key(monkeypatch) -> None:
    monkeypatch.setenv("ADMIN_API_KEY", "secret-admin-key")

    missing = client.get("/api/admin/overview")
    wrong = client.get(
        "/api/admin/overview",
        headers={"X-Admin-Key": "wrong-key"},
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401


def test_admin_overview_returns_data_without_sensitive_hashes(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "admin.db"))
    monkeypatch.setenv("ADMIN_API_KEY", "secret-admin-key")

    signup = client.post(
        "/api/auth/signup",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123!",
            "diet": "veg",
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "budget": 500,
        },
    )
    assert signup.status_code == 201
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}

    assert client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1},
    ).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers).json()
    placed = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert placed.status_code == 201

    response = client.get(
        "/api/admin/overview",
        headers={"X-Admin-Key": "secret-admin-key"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["stats"]["users"] == 1
    assert body["stats"]["registered_users"] == 1
    assert body["stats"]["orders"] == 1
    assert body["users"][0]["email"] == "alice@example.com"
    assert "password_hash" not in response.text
    assert "token_hash" not in response.text
    assert "confirmation_hash" not in response.text
    assert "StrongPassword123!" not in response.text
