import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class Restaurant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class Dish(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class MenuResponse(BaseModel):
    restaurant: Restaurant
    dishes: list[Dish]


class RestaurantSearchResult(BaseModel):
    restaurant: Restaurant
    matching_dishes: list[Dish]
    distance_km: float
    delivery_eta_minutes: int


class HealthResponse(BaseModel):
    status: str
    restaurants: int
    dishes: int


class ProfileData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1)
    budget: int = Field(default=500, ge=0)
    address: str | None = None
    name: str | None = Field(default=None, max_length=100)


class EvalProfile(ProfileData):
    pass


class SignUpRequest(ProfileData):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password_complexity(cls, value: str) -> str:
        if not (
            re.search(r"[A-Za-z]", value)
            and re.search(r"\d", value)
            and re.search(r"[^A-Za-z0-9\s]", value)
        ):
            raise ValueError(
                "Password must include letters, a number, and a special character."
            )
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str]
    city: str = Field(min_length=1)
    budget: int = Field(ge=0)
    address: str | None
    name: str | None = Field(default=None, max_length=100)


class EvalTokenResponse(BaseModel):
    token: str


class UserProfile(BaseModel):
    user_id: str
    email: str | None
    name: str | None = None
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str]
    city: str
    budget: int
    address: str | None


class CartItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(min_length=1)
    quantity: int = Field(default=1, gt=0)


class CartLine(BaseModel):
    dish: Dish
    quantity: int
    line_total: int


class CartResponse(BaseModel):
    items: list[CartLine]
    item_count: int
    total: int


class OrderPreviewResponse(CartResponse):
    confirmation_id: str
    expires_at: datetime
    requires_additional_confirmation: bool


class PlaceOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(min_length=1)
    high_value_confirmed: bool = False


class OrderResponse(BaseModel):
    order_id: str
    status: Literal[
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
        "CANCELLED",
    ]
    items: list[CartLine]
    total: int
    created_at: datetime


class UsualDish(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    order_count: int
    total_quantity: int
    current_price: int
    last_ordered_at: datetime


class OrderHistoryResponse(BaseModel):
    orders: list[OrderResponse]
    usual_dishes: list[UsualDish]


class GenieConversationMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class GenieChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=2000)
    history: list[GenieConversationMessage] = Field(
        default_factory=list,
        max_length=10,
    )
