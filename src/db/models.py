from __future__ import annotations

from dataclasses import dataclass


@dataclass
class User:
    telegram_id: int
    notifications_enabled: bool = True
    created_at: str = ""

    @classmethod
    def from_row(cls, row) -> User:
        return cls(
            telegram_id=row["telegram_id"],
            notifications_enabled=bool(row["notifications_enabled"]),
            created_at=row["created_at"],
        )


@dataclass
class TrackedProduct:
    id: int
    user_id: int
    asin: str
    url: str
    title: str
    target_price: float
    current_price: float
    highest_price: float
    lowest_price: float
    currency: str
    image_url: str
    in_stock: bool
    last_checked: str
    created_at: str

    @classmethod
    def from_row(cls, row) -> TrackedProduct:
        return cls(
            id=row["id"],
            user_id=row["user_id"],
            asin=row["asin"],
            url=row["url"],
            title=row["title"],
            target_price=row["target_price"],
            current_price=row["current_price"],
            highest_price=row["highest_price"],
            lowest_price=row["lowest_price"],
            currency=row["currency"],
            image_url=row["image_url"],
            in_stock=bool(row["in_stock"]),
            last_checked=row["last_checked"],
            created_at=row["created_at"],
        )


@dataclass
class PriceHistory:
    id: int
    product_id: int
    price: float
    in_stock: bool
    checked_at: str

    @classmethod
    def from_row(cls, row) -> PriceHistory:
        return cls(
            id=row["id"],
            product_id=row["product_id"],
            price=row["price"],
            in_stock=bool(row["in_stock"]),
            checked_at=row["checked_at"],
        )
