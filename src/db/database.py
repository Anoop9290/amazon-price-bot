from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite

from src.config import DB_PATH
from src.db.models import PriceHistory, TrackedProduct, User

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id           INTEGER PRIMARY KEY,
    notifications_enabled INTEGER DEFAULT 1,
    created_at            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tracked_products (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL,
    asin           TEXT NOT NULL,
    url            TEXT NOT NULL,
    title          TEXT NOT NULL DEFAULT '',
    target_price   REAL DEFAULT 0.0,
    current_price  REAL DEFAULT 0.0,
    highest_price  REAL DEFAULT 0.0,
    lowest_price   REAL DEFAULT 0.0,
    currency       TEXT DEFAULT 'INR',
    image_url      TEXT DEFAULT '',
    in_stock       INTEGER DEFAULT 1,
    last_checked   TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    UNIQUE(user_id, asin),
    FOREIGN KEY (user_id) REFERENCES users(telegram_id)
);

CREATE TABLE IF NOT EXISTS price_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id  INTEGER NOT NULL,
    price       REAL NOT NULL,
    in_stock    INTEGER DEFAULT 1,
    checked_at  TEXT NOT NULL,
    FOREIGN KEY (product_id) REFERENCES tracked_products(id) ON DELETE CASCADE
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: Path | str | None = None):
        self._path = str(db_path or DB_PATH)

    async def init(self) -> None:
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self._path) as db:
            await db.execute("PRAGMA foreign_keys = ON")
            await db.executescript(_SCHEMA)
            await db.commit()
        logger.info("Database initialized at %s", self._path)

    # ── Users ──

    async def upsert_user(self, telegram_id: int) -> User:
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute(
                """INSERT INTO users (telegram_id, created_at)
                   VALUES (?, ?)
                   ON CONFLICT(telegram_id) DO NOTHING""",
                (telegram_id, _now()),
            )
            await db.commit()
            cursor = await db.execute(
                "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
            )
            row = await cursor.fetchone()
            return User.from_row(row)

    async def get_user(self, telegram_id: int) -> User | None:
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
            )
            row = await cursor.fetchone()
            return User.from_row(row) if row else None

    async def update_user_notifications(
        self, telegram_id: int, enabled: bool
    ) -> None:
        async with aiosqlite.connect(self._path) as db:
            await db.execute(
                "UPDATE users SET notifications_enabled = ? WHERE telegram_id = ?",
                (int(enabled), telegram_id),
            )
            await db.commit()

    # ── Tracked Products ──

    async def add_tracked_product(
        self,
        user_id: int,
        asin: str,
        url: str,
        title: str,
        current_price: float,
        target_price: float,
        currency: str = "INR",
        image_url: str = "",
        in_stock: bool = True,
    ) -> TrackedProduct | None:
        now = _now()
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            try:
                cursor = await db.execute(
                    """INSERT INTO tracked_products
                       (user_id, asin, url, title, target_price, current_price,
                        highest_price, lowest_price, currency, image_url,
                        in_stock, last_checked, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        user_id, asin, url, title, target_price, current_price,
                        current_price, current_price, currency, image_url,
                        int(in_stock), now, now,
                    ),
                )
                await db.commit()
                row_id = cursor.lastrowid
                cur = await db.execute(
                    "SELECT * FROM tracked_products WHERE id = ?", (row_id,)
                )
                row = await cur.fetchone()
                return TrackedProduct.from_row(row)
            except Exception as exc:
                logger.error("Failed to add tracked product: %s", exc)
                return None

    async def get_user_products(self, user_id: int) -> list[TrackedProduct]:
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM tracked_products WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            )
            rows = await cursor.fetchall()
            return [TrackedProduct.from_row(r) for r in rows]

    async def get_product(self, product_id: int) -> TrackedProduct | None:
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM tracked_products WHERE id = ?", (product_id,)
            )
            row = await cursor.fetchone()
            return TrackedProduct.from_row(row) if row else None

    async def get_product_by_user_asin(
        self, user_id: int, asin: str
    ) -> TrackedProduct | None:
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM tracked_products WHERE user_id = ? AND asin = ?",
                (user_id, asin),
            )
            row = await cursor.fetchone()
            return TrackedProduct.from_row(row) if row else None

    async def get_all_tracked_products(self) -> list[TrackedProduct]:
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM tracked_products")
            rows = await cursor.fetchall()
            return [TrackedProduct.from_row(r) for r in rows]

    async def update_product_price(
        self,
        product_id: int,
        price: float,
        in_stock: bool,
        title: str = "",
        image_url: str = "",
    ) -> None:
        now = _now()
        async with aiosqlite.connect(self._path) as db:
            product = None
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM tracked_products WHERE id = ?", (product_id,)
            )
            row = await cursor.fetchone()
            if row:
                product = TrackedProduct.from_row(row)

            new_highest = max(product.highest_price, price) if product else price
            new_lowest = price
            if product and product.lowest_price > 0:
                new_lowest = min(product.lowest_price, price) if price > 0 else product.lowest_price

            update_title = title if title else (product.title if product else "")
            update_image = image_url if image_url else (product.image_url if product else "")

            await db.execute(
                """UPDATE tracked_products SET
                       current_price = ?, highest_price = ?, lowest_price = ?,
                       in_stock = ?, title = ?, image_url = ?, last_checked = ?
                   WHERE id = ?""",
                (price, new_highest, new_lowest, int(in_stock),
                 update_title, update_image, now, product_id),
            )

            await db.execute(
                """INSERT INTO price_history (product_id, price, in_stock, checked_at)
                   VALUES (?, ?, ?, ?)""",
                (product_id, price, int(in_stock), now),
            )
            await db.commit()

    async def update_target_price(
        self, product_id: int, target_price: float
    ) -> None:
        async with aiosqlite.connect(self._path) as db:
            await db.execute(
                "UPDATE tracked_products SET target_price = ? WHERE id = ?",
                (target_price, product_id),
            )
            await db.commit()

    async def remove_product(self, product_id: int) -> None:
        async with aiosqlite.connect(self._path) as db:
            await db.execute("PRAGMA foreign_keys = ON")
            await db.execute(
                "DELETE FROM tracked_products WHERE id = ?", (product_id,)
            )
            await db.commit()

    async def count_user_products(self, user_id: int) -> int:
        async with aiosqlite.connect(self._path) as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM tracked_products WHERE user_id = ?",
                (user_id,),
            )
            row = await cursor.fetchone()
            return row[0] if row else 0

    # ── Price History ──

    async def get_price_history(
        self, product_id: int, limit: int = 30
    ) -> list[PriceHistory]:
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """SELECT * FROM price_history
                   WHERE product_id = ? ORDER BY checked_at DESC LIMIT ?""",
                (product_id, limit),
            )
            rows = await cursor.fetchall()
            return [PriceHistory.from_row(r) for r in rows]
