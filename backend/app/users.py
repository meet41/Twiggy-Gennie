import hashlib
import json
import secrets
import sqlite3
import uuid
from typing import TypedDict

from app.database import database_connection
from app.models import EvalProfile, ProfileUpdate, SignUpRequest, UserProfile


class StoredUser(TypedDict):
    user_id: str
    email: str | None
    name: str | None
    diet: str
    allergens: list[str]
    city: str
    budget: int
    address: str | None


class EmailAlreadyRegistered(Exception):
    pass


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _user_from_row(row: sqlite3.Row) -> StoredUser:
    return {
        "user_id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "diet": row["diet"],
        "allergens": json.loads(row["allergens_json"]),
        "city": row["city"],
        "budget": row["budget"],
        "address": row["address"],
    }


def create_eval_user(profile: EvalProfile) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = _token_hash(token)
    user_id = str(uuid.uuid4())

    with database_connection() as connection:
        connection.execute(
            """
            INSERT INTO users
                (id, token_hash, name, diet, allergens_json, city, budget, address)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                token_hash,
                profile.name.strip() if profile.name else None,
                profile.diet,
                json.dumps(profile.allergens),
                profile.city,
                profile.budget,
                profile.address,
            ),
        )

    return token


def create_registered_user(request: SignUpRequest, hashed_password: str) -> str:
    email = str(request.email).casefold()
    token = secrets.token_urlsafe(32)
    user_id = str(uuid.uuid4())

    with database_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            "SELECT 1 FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if existing is not None:
            raise EmailAlreadyRegistered

        connection.execute(
            """
            INSERT INTO users (
                id, token_hash, email, password_hash, name, diet, allergens_json,
                city, budget, address
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                _token_hash(token),
                email,
                hashed_password,
                request.name.strip() if request.name else None,
                request.diet,
                json.dumps(request.allergens),
                request.city,
                request.budget,
                request.address,
            ),
        )

    return token


def create_user_session(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    with database_connection() as connection:
        connection.execute(
            """
            INSERT INTO user_sessions (id, user_id, token_hash)
            VALUES (?, ?, ?)
            """,
            (str(uuid.uuid4()), user_id, _token_hash(token)),
        )
    return token


def get_account_for_email(email: str) -> tuple[StoredUser, str] | None:
    normalized_email = email.casefold()
    with database_connection() as connection:
        row = connection.execute(
            """
            SELECT id, email, name, password_hash, diet, allergens_json, city,
                budget, address
            FROM users
            WHERE email = ?
            """,
            (normalized_email,),
        ).fetchone()

    if row is None or row["password_hash"] is None:
        return None
    return _user_from_row(row), row["password_hash"]


def get_user_for_token(token: str) -> StoredUser | None:
    token_hash = _token_hash(token)
    with database_connection() as connection:
        row = connection.execute(
            """
            SELECT id, email, name, diet, allergens_json, city, budget, address
            FROM users
            WHERE token_hash = ?
            UNION ALL
            SELECT users.id, users.email, users.name, users.diet, users.allergens_json,
                users.city, users.budget, users.address
            FROM users
            JOIN user_sessions ON user_sessions.user_id = users.id
            WHERE user_sessions.token_hash = ?
            LIMIT 1
            """,
            (token_hash, token_hash),
        ).fetchone()

    if row is None:
        return None

    return _user_from_row(row)


def update_user_profile(user_id: str, profile: ProfileUpdate) -> None:
    with database_connection() as connection:
        connection.execute(
            """
            UPDATE users
            SET name = ?, diet = ?, allergens_json = ?, city = ?, budget = ?, address = ?
            WHERE id = ?
            """,
            (
                profile.name.strip() if profile.name else None,
                profile.diet,
                json.dumps(profile.allergens),
                profile.city,
                profile.budget,
                profile.address,
                user_id,
            ),
        )


def to_user_profile(user: StoredUser) -> UserProfile:
    return UserProfile(**user)
