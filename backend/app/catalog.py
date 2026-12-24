import json
import math
import os
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from app.models import Dish, Restaurant

ModelT = TypeVar("ModelT", bound=BaseModel)

DEFAULT_DATASET_DIR = (
    Path(__file__).resolve().parents[2] / "Dataset" / "twiggy_genie_v1"
)


def _load_records(path: Path, model: type[ModelT]) -> list[ModelT]:
    try:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Dataset file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Dataset file contains invalid JSON: {path}") from exc

    if not isinstance(raw_data, list):
        raise ValueError(f"Expected a JSON array in dataset file: {path}")

    return [model.model_validate(record) for record in raw_data]


class Catalog:
    def __init__(
        self,
        restaurants: list[Restaurant],
        dishes: list[Dish],
    ) -> None:
        self.restaurants = {restaurant.id: restaurant for restaurant in restaurants}
        self.dishes = {dish.id: dish for dish in dishes}

        if len(self.restaurants) != len(restaurants):
            raise ValueError("Restaurant IDs must be unique.")
        if len(self.dishes) != len(dishes):
            raise ValueError("Dish IDs must be unique.")

        unknown_restaurants = sorted(
            {dish.restaurant_id for dish in dishes} - self.restaurants.keys()
        )
        if unknown_restaurants:
            raise ValueError(
                "Dishes reference unknown restaurants: "
                + ", ".join(unknown_restaurants)
            )

        self.dishes_by_restaurant: dict[str, list[Dish]] = {
            restaurant_id: [] for restaurant_id in self.restaurants
        }
        for dish in dishes:
            self.dishes_by_restaurant[dish.restaurant_id].append(dish)

        self.city_centers: dict[str, tuple[float, float]] = {}
        restaurants_by_city: dict[str, list[Restaurant]] = {}
        for restaurant in restaurants:
            restaurants_by_city.setdefault(restaurant.city.casefold(), []).append(
                restaurant
            )
        for city, city_restaurants in restaurants_by_city.items():
            self.city_centers[city] = (
                sum(restaurant.lat for restaurant in city_restaurants)
                / len(city_restaurants),
                sum(restaurant.lng for restaurant in city_restaurants)
                / len(city_restaurants),
            )

    def search_restaurants(
        self,
        *,
        city: str,
        cuisine: str | None = None,
        veg_only: bool = False,
        max_price: int | None = None,
        min_rating: float | None = None,
        max_eta_minutes: int | None = None,
        user_latitude: float | None = None,
        user_longitude: float | None = None,
    ) -> list[dict[str, object]]:
        user_location = (
            (user_latitude, user_longitude)
            if user_latitude is not None and user_longitude is not None
            else self.city_centers.get(city.casefold())
        )
        if user_location is None:
            return []

        results: list[dict[str, object]] = []
        for restaurant in self.restaurants.values():
            if restaurant.city.casefold() != city.casefold() or not restaurant.is_open:
                continue
            if cuisine and restaurant.cuisine.casefold() != cuisine.casefold():
                continue
            if min_rating is not None and restaurant.rating < min_rating:
                continue

            matching_dishes = [
                dish
                for dish in self.dishes_by_restaurant[restaurant.id]
                if (not veg_only or dish.veg_type == "veg")
                and (max_price is None or dish.price <= max_price)
            ]
            if not matching_dishes:
                continue

            distance_km = _distance_km(
                user_location[0],
                user_location[1],
                restaurant.lat,
                restaurant.lng,
            )
            travel_minutes = math.ceil(distance_km * 3)
            eta_minutes = min(
                dish.prep_minutes + travel_minutes for dish in matching_dishes
            )
            if max_eta_minutes is not None and eta_minutes > max_eta_minutes:
                continue

            results.append(
                {
                    "restaurant": restaurant,
                    "matching_dishes": matching_dishes,
                    "distance_km": round(distance_km, 2),
                    "delivery_eta_minutes": eta_minutes,
                }
            )

        return sorted(
            results,
            key=lambda result: (
                result["delivery_eta_minutes"],
                -result["restaurant"].rating,
            ),
        )

    @classmethod
    def load(cls, data_dir: Path | None = None) -> "Catalog":
        if data_dir is None:
            configured_dir = os.environ.get("TWIGGY_DATA_DIR")
            data_dir = Path(configured_dir) if configured_dir else DEFAULT_DATASET_DIR

        restaurants = _load_records(data_dir / "restaurants.json", Restaurant)
        dishes = _load_records(data_dir / "dishes.json", Dish)
        return cls(restaurants, dishes)


def _distance_km(
    start_latitude: float,
    start_longitude: float,
    end_latitude: float,
    end_longitude: float,
) -> float:
    earth_radius_km = 6371.0
    start_latitude_radians = math.radians(start_latitude)
    end_latitude_radians = math.radians(end_latitude)
    latitude_delta = math.radians(end_latitude - start_latitude)
    longitude_delta = math.radians(end_longitude - start_longitude)

    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(start_latitude_radians)
        * math.cos(end_latitude_radians)
        * math.sin(longitude_delta / 2) ** 2
    )
    central_angle = 2 * math.atan2(math.sqrt(haversine), math.sqrt(1 - haversine))
    return earth_radius_km * central_angle
