from typing import TypedDict

from app.database import database_connection


class StoredCartItem(TypedDict):
    dish_id: str
    quantity: int


def add_cart_item(user_id: str, dish_id: str, quantity: int) -> None:
    with database_connection() as connection:
        connection.execute(
            """
            INSERT INTO cart_items (user_id, dish_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT (user_id, dish_id)
            DO UPDATE SET quantity = cart_items.quantity + excluded.quantity
            """,
            (user_id, dish_id, quantity),
        )


def get_cart_items(user_id: str) -> list[StoredCartItem]:
    with database_connection() as connection:
        rows = connection.execute(
            """
            SELECT dish_id, quantity
            FROM cart_items
            WHERE user_id = ?
            ORDER BY dish_id
            """,
            (user_id,),
        ).fetchall()

    return [{"dish_id": row["dish_id"], "quantity": row["quantity"]} for row in rows]


def remove_cart_item(user_id: str, dish_id: str) -> bool:
    with database_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM cart_items WHERE user_id = ? AND dish_id = ?",
            (user_id, dish_id),
        )
    return cursor.rowcount == 1
