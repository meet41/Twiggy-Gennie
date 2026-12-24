import hashlib
import sqlite3

from fastapi.testclient import TestClient

from app.database import database_connection
from app.main import app

client = TestClient(app)
PASSWORD = "correct-horse-battery"
PROFILE = {
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500,
    "address": "12 Example Road",
}


def test_signup_and_login_return_working_user_tokens(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "accounts.db"))
    sign_up_response = client.post(
        "/api/auth/signup",
        json={"email": "User@Example.com", "password": PASSWORD, **PROFILE},
    )

    assert sign_up_response.status_code == 201
    sign_up_token = sign_up_response.json()["token"]
    profile_response = client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {sign_up_token}"},
    )
    assert profile_response.status_code == 200
    assert profile_response.json()["email"] == "user@example.com"
    assert "password" not in profile_response.json()

    login_response = client.post(
        "/api/auth/login",
        json={"email": "USER@example.com", "password": PASSWORD},
    )
    assert login_response.status_code == 200
    login_token = login_response.json()["token"]
    login_profile = client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {login_token}"},
    )
    assert login_profile.status_code == 200
    assert login_profile.json()["user_id"] == profile_response.json()["user_id"]

    with database_connection() as connection:
        row = connection.execute(
            "SELECT password_hash FROM users WHERE email = ?",
            ("user@example.com",),
        ).fetchone()
    assert row is not None
    assert row["password_hash"] != PASSWORD
    assert row["password_hash"].startswith("$argon2")


def test_signup_rejects_duplicate_email_and_short_password(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "duplicate-email.db"))
    first = client.post(
        "/api/auth/signup",
        json={"email": "user@example.com", "password": PASSWORD, **PROFILE},
    )
    duplicate = client.post(
        "/api/auth/signup",
        json={"email": "USER@example.com", "password": PASSWORD, **PROFILE},
    )
    short_password = client.post(
        "/api/auth/signup",
        json={"email": "other@example.com", "password": "short", **PROFILE},
    )

    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert short_password.status_code == 422


def test_login_rejects_wrong_password_and_unknown_email(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "invalid-login.db"))
    client.post(
        "/api/auth/signup",
        json={"email": "user@example.com", "password": PASSWORD, **PROFILE},
    )

    wrong_password = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "wrong-password"},
    )
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": "missing@example.com", "password": "wrong-password"},
    )

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_profile_can_be_updated_by_its_authenticated_user(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("TWIGGY_DB_PATH", str(tmp_path / "profile-update.db"))
    token = client.post(
        "/api/auth/signup",
        json={"email": "user@example.com", "password": PASSWORD, **PROFILE},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    updated_profile = {
        "diet": "jain",
        "allergens": ["peanut", "tree_nut"],
        "city": "Pune",
        "budget": 750,
        "address": "New Address",
    }

    response = client.put("/api/me", json=updated_profile, headers=headers)

    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"
    assert response.json()["diet"] == "jain"
    assert response.json()["allergens"] == ["peanut", "tree_nut"]
    assert response.json()["city"] == "Pune"
    assert response.json()["budget"] == 750
    assert response.json()["address"] == "New Address"


def test_existing_eval_token_user_schema_is_migrated_without_losing_user(
    monkeypatch, tmp_path
) -> None:
    database_path = tmp_path / "legacy-users.db"
    token = "existing-eval-token"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                token_hash TEXT NOT NULL UNIQUE,
                diet TEXT NOT NULL,
                allergens_json TEXT NOT NULL,
                city TEXT NOT NULL,
                budget INTEGER NOT NULL,
                address TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            INSERT INTO users (id, token_hash, diet, allergens_json, city, budget)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "existing-user",
                hashlib.sha256(token.encode("utf-8")).hexdigest(),
                "veg",
                "[]",
                "Bengaluru",
                500,
            ),
        )
    monkeypatch.setenv("TWIGGY_DB_PATH", str(database_path))

    response = client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["user_id"] == "existing-user"
    assert response.json()["email"] is None
