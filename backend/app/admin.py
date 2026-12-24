import json
from typing import Any

from app.database import database_connection
from app.models import Dish


def get_admin_overview(dishes: dict[str, Dish]) -> dict[str, Any]:
    with database_connection() as connection:
        user_rows = connection.execute(
            """
            SELECT id, email, password_hash IS NOT NULL AS has_password,
                   diet, allergens_json, city, budget, address, created_at
            FROM users
            ORDER BY created_at DESC
            """
        ).fetchall()
        cart_rows = connection.execute(
            """
            SELECT cart_items.user_id, users.email, cart_items.dish_id,
                   cart_items.quantity
            FROM cart_items
            JOIN users ON users.id = cart_items.user_id
            ORDER BY cart_items.user_id, cart_items.dish_id
            """
        ).fetchall()
        order_rows = connection.execute(
            """
            SELECT orders.id, orders.user_id, users.email, orders.status,
                   orders.total, orders.created_at
            FROM orders
            JOIN users ON users.id = orders.user_id
            ORDER BY orders.created_at DESC
            """
        ).fetchall()
        order_item_rows = connection.execute(
            """
            SELECT order_id, dish_id, dish_name, unit_price, quantity
            FROM order_items
            ORDER BY order_id, dish_id
            """
        ).fetchall()
        confirmation_count = connection.execute(
            "SELECT COUNT(*) AS count FROM order_confirmations WHERE consumed_at IS NULL"
        ).fetchone()["count"]
        session_count = connection.execute(
            "SELECT COUNT(*) AS count FROM user_sessions"
        ).fetchone()["count"]

    items_by_order: dict[str, list[dict[str, Any]]] = {}
    for row in order_item_rows:
        items_by_order.setdefault(row["order_id"], []).append(
            {
                "dish_id": row["dish_id"],
                "dish_name": row["dish_name"],
                "unit_price": row["unit_price"],
                "quantity": row["quantity"],
            }
        )

    users = [
        {
            "id": row["id"],
            "email": row["email"],
            "account_type": "registered" if row["has_password"] else "eval",
            "diet": row["diet"],
            "allergens": json.loads(row["allergens_json"]),
            "city": row["city"],
            "budget": row["budget"],
            "address": row["address"],
            "created_at": row["created_at"],
        }
        for row in user_rows
    ]

    carts = []
    for row in cart_rows:
        dish = dishes.get(row["dish_id"])
        unit_price = dish.price if dish else 0
        carts.append(
            {
                "user_id": row["user_id"],
                "email": row["email"],
                "dish_id": row["dish_id"],
                "dish_name": dish.name if dish else row["dish_id"],
                "quantity": row["quantity"],
                "line_total": unit_price * row["quantity"],
            }
        )

    orders = [
        {
            "id": row["id"],
            "user_id": row["user_id"],
            "email": row["email"],
            "status": row["status"],
            "total": row["total"],
            "created_at": row["created_at"],
            "items": items_by_order.get(row["id"], []),
        }
        for row in order_rows
    ]

    return {
        "stats": {
            "users": len(users),
            "registered_users": sum(u["account_type"] == "registered" for u in users),
            "eval_users": sum(u["account_type"] == "eval" for u in users),
            "active_sessions": session_count,
            "cart_lines": len(carts),
            "pending_confirmations": confirmation_count,
            "orders": len(orders),
            "gross_order_value": sum(
                o["total"] for o in orders if o["status"] != "CANCELLED"
            ),
        },
        "users": users,
        "carts": carts,
        "orders": orders,
    }
