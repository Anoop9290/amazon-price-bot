from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(override=False)

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "price_hawk.db"

TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
ADMIN_USER_ID: int = int(os.getenv("ADMIN_USER_ID", "0"))

# Amazon affiliate tag -- appended to all product links so you earn commission
AMAZON_AFFILIATE_TAG: str = os.getenv("AMAZON_AFFILIATE_TAG", "")

# How often to check prices (hours)
PRICE_CHECK_INTERVAL_HOURS: int = int(os.getenv("PRICE_CHECK_INTERVAL_HOURS", "4"))

# Max products a single user can track
MAX_PRODUCTS_PER_USER: int = int(os.getenv("MAX_PRODUCTS_PER_USER", "20"))

# Price drop threshold (%) to trigger alert -- avoids noise from tiny fluctuations
ALERT_THRESHOLD_PERCENT: float = float(os.getenv("ALERT_THRESHOLD_PERCENT", "1.0"))

AMAZON_DOMAINS = [
    "amazon.in",
    "amazon.com",
    "amzn.in",
    "amzn.to",
    "amzn.eu",
]

USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
]
