import hashlib
import json
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import TypedDict

from app.database import database_connection
from app.models import Dish

CONFIRMATION_LIFETIME = timedelta(minutes=5)
HIGH_VALUE_ORDER_THRESHOLD = 2000
ORDER_STAGE_SECONDS = 15
ACTIVE_ORDER_STATES = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)


class OrderConfirmationError(Exception):
    pass


class OrderItemRecord(TypedDict):
    dish_id: str
    quantity: int


class PlacedOrderItem(TypedDict):
    dish: Dish
    quantity: int
    line_total: int


class PlacedOrder(TypedDict):
    order_id: str
    status: str
    total: int
    created_at: str
    items: list[PlacedOrderItem]


class StoredOrderItem(TypedDict):
    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int


class StoredOrder(TypedDict):
    order_id: str
    status: str
    total: int
    created_at: str
    items: list[StoredOrderItem]


def _confirmation_hash(confirmation_id: str) -> str:
    return hashlib.sha256(confirmation_id.encode("utf-8")).hexdigest()


def issue_order_confirmation(
    user_id: str,
    cart_items: list[OrderItemRecord],
    total: int,
) -> tuple[str, datetime]:
    confirmation_id = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + CONFIRMATION_LIFETIME

    with database_connection() as connection:
        connection.execute(
            """
            INSERT INTO order_confirmations (
                id, user_id, confirmation_hash, cart_snapshot_json,
                total, expires_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                user_id,
                _confirmation_hash(confirmation_id),
                json.dumps(cart_items, sort_keys=True),
                total,
                expires_at.isoformat(),
            ),
        )

    return confirmation_id, expires_at


def place_confirmed_order(
    *,
    user_id: str,
    confirmation_id: str,
    high_value_confirmed: bool,
    current_cart: list[OrderItemRecord],
    dishes: dict[str, Dish],
) -> PlacedOrder:
    confirmation_hash = _confirmation_hash(confirmation_id)
    order_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc)
    normalized_cart = sorted(current_cart, key=lambda item: item["dish_id"])

    with database_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        confirmation = connection.execute(
            """
            SELECT cart_snapshot_json, total, expires_at, consumed_at
            FROM order_confirmations
            WHERE confirmation_hash = ? AND user_id = ?
            """,
            (confirmation_hash, user_id),
        ).fetchone()

        if confirmation is None:
            raise OrderConfirmationError(
                "Confirmation ID is invalid or does not belong to this user."
            )
        if confirmation["consumed_at"] is not None:
            raise OrderConfirmationError("This confirmation ID has already been used.")
        if datetime.fromisoformat(confirmation["expires_at"]) <= created_at:
            raise OrderConfirmationError("This confirmation ID has expired.")

        confirmed_cart = json.loads(confirmation["cart_snapshot_json"])
        if confirmed_cart != normalized_cart:
            raise OrderConfirmationError(
                "The cart changed after preview; preview it again before ordering."
            )
        if not normalized_cart:
            raise OrderConfirmationError("The cart is empty.")

        total = confirmation["total"]
        if total > HIGH_VALUE_ORDER_THRESHOLD and not high_value_confirmed:
            raise OrderConfirmationError(
                "Orders above ₹2,000 require an additional explicit confirmation."
            )

        connection.execute(
            """
            INSERT INTO orders (
                id, user_id, confirmation_hash, status, total, created_at
            )
            VALUES (?, ?, ?, 'PLACED', ?, ?)
            """,
            (
                order_id,
                user_id,
                confirmation_hash,
                total,
                created_at.isoformat(),
            ),
        )
        for item in normalized_cart:
            dish = dishes[item["dish_id"]]
            connection.execute(
                """
                INSERT INTO order_items (
                    order_id, dish_id, dish_name, unit_price, quantity
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    dish.id,
                    dish.name,
                    dish.price,
                    item["quantity"],
                ),
            )

        cursor = connection.execute(
            """
            UPDATE order_confirmations
            SET consumed_at = ?
            WHERE confirmation_hash = ? AND user_id = ? AND consumed_at IS NULL
            """,
            (created_at.isoformat(), confirmation_hash, user_id),
        )
        if cursor.rowcount != 1:
            raise OrderConfirmationError("This confirmation ID has already been used.")
        connection.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))

    return {
        "order_id": order_id,
        "status": "PLACED",
        "total": total,
        "created_at": created_at.isoformat(),
        "items": [
            {
                "dish": dishes[item["dish_id"]],
                "quantity": item["quantity"],
                "line_total": dishes[item["dish_id"]].price * item["quantity"],
            }
            for item in normalized_cart
        ],
    }


def _advance_order_status(
    status: str,
    created_at: str,
    now: datetime,
) -> str:
    if status == "CANCELLED":
        return status

    elapsed_seconds = max(
        0.0,
        (now - datetime.fromisoformat(created_at)).total_seconds(),
    )
    target_index = min(
        int(elapsed_seconds // ORDER_STAGE_SECONDS),
        len(ACTIVE_ORDER_STATES) - 1,
    )
    current_index = ACTIVE_ORDER_STATES.index(status)
    return ACTIVE_ORDER_STATES[max(current_index, target_index)]


def _order_from_connection(
    connection: sqlite3.Connection,
    user_id: str,
    order_id: str,
) -> StoredOrder | None:
    row = connection.execute(
        """
        SELECT id, status, total, created_at
        FROM orders
        WHERE id = ? AND user_id = ?
        """,
        (order_id, user_id),
    ).fetchone()
    if row is None:
        return None

    items = connection.execute(
        """
        SELECT dish_id, dish_name, unit_price, quantity
        FROM order_items
        WHERE order_id = ?
        ORDER BY dish_id
        """,
        (order_id,),
    ).fetchall()
    return {
        "order_id": row["id"],
        "status": row["status"],
        "total": row["total"],
        "created_at": row["created_at"],
        "items": [
            {
                "dish_id": item["dish_id"],
                "dish_name": item["dish_name"],
                "unit_price": item["unit_price"],
                "quantity": item["quantity"],
            }
            for item in items
        ],
    }


def track_order_for_user(user_id: str, order_id: str) -> StoredOrder | None:
    now = datetime.now(timezone.utc)
    with database_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        order = _order_from_connection(connection, user_id, order_id)
        if order is None:
            return None

        updated_status = _advance_order_status(
            order["status"],
            order["created_at"],
            now,
        )
        if updated_status != order["status"]:
            connection.execute(
                "UPDATE orders SET status = ? WHERE id = ? AND user_id = ?",
                (updated_status, order_id, user_id),
            )
            order["status"] = updated_status

    return order


def cancel_order_for_user(
    user_id: str,
    order_id: str,
) -> tuple[StoredOrder | None, bool]:
    now = datetime.now(timezone.utc)
    with database_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        order = _order_from_connection(connection, user_id, order_id)
        if order is None:
            return None, False

        updated_status = _advance_order_status(
            order["status"],
            order["created_at"],
            now,
        )
        can_cancel = updated_status in {"PLACED", "ACCEPTED", "PREPARING"}
        final_status = "CANCELLED" if can_cancel else updated_status
        if final_status != order["status"]:
            connection.execute(
                "UPDATE orders SET status = ? WHERE id = ? AND user_id = ?",
                (final_status, order_id, user_id),
            )
            order["status"] = final_status

    return order, can_cancel


def get_order_history_for_user(
    user_id: str,
    limit: int = 10,
) -> list[StoredOrder]:
    with database_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, status, total, created_at
            FROM orders
            WHERE user_id = ? AND status != 'CANCELLED'
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()

        orders: list[StoredOrder] = []
        for row in rows:
            items = connection.execute(
                """
                SELECT dish_id, dish_name, unit_price, quantity
                FROM order_items
                WHERE order_id = ?
                ORDER BY dish_id
                """,
                (row["id"],),
            ).fetchall()
            orders.append(
                {
                    "order_id": row["id"],
                    "status": row["status"],
                    "total": row["total"],
                    "created_at": row["created_at"],
                    "items": [
                        {
                            "dish_id": item["dish_id"],
                            "dish_name": item["dish_name"],
                            "unit_price": item["unit_price"],
                            "quantity": item["quantity"],
                        }
                        for item in items
                    ],
                }
            )
    return orders


def get_frequent_dish_ids_for_user(
    user_id: str,
    limit: int = 5,
) -> list[dict[str, object]]:
    with database_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                order_items.dish_id,
                order_items.dish_name,
                SUM(order_items.quantity) AS total_quantity,
                COUNT(DISTINCT orders.id) AS order_count,
                MAX(orders.created_at) AS last_ordered_at
            FROM order_items
            JOIN orders ON orders.id = order_items.order_id
            WHERE orders.user_id = ? AND orders.status != 'CANCELLED'
            GROUP BY order_items.dish_id, order_items.dish_name
            ORDER BY order_count DESC, total_quantity DESC, last_ordered_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
    return [
        {
            "dish_id": row["dish_id"],
            "dish_name": row["dish_name"],
            "order_count": row["order_count"],
            "total_quantity": row["total_quantity"],
            "last_ordered_at": row["last_ordered_at"],
        }
        for row in rows
    ]
