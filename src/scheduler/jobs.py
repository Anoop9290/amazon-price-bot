from __future__ import annotations

import asyncio
import logging

from telegram.constants import ParseMode
from telegram.ext import Application

from src.config import ALERT_THRESHOLD_PERCENT
from src.bot import messages
from src.db.database import Database
from src.scraper.amazon_scraper import AmazonScraper

logger = logging.getLogger(__name__)


async def price_check_job(app: Application) -> None:
    """Check prices for all tracked products and send alerts."""
    db: Database = app.bot_data["db"]
    scraper: AmazonScraper = app.bot_data["scraper"]

    all_products = await db.get_all_tracked_products()
    if not all_products:
        logger.info("No products to check")
        return

    logger.info("Checking prices for %d products", len(all_products))

    alerts_sent = 0

    for product in all_products:
        try:
            scraped = await scraper.scrape(product.url)
            if not scraped or scraped.price <= 0:
                logger.warning("Failed to get price for %s", product.asin)
                continue

            old_price = product.current_price

            await db.update_product_price(
                product.id,
                scraped.price,
                scraped.in_stock,
                scraped.title,
                scraped.image_url,
            )

            user = await db.get_user(product.user_id)
            if not user or not user.notifications_enabled:
                continue

            # Price drop alert
            if old_price > 0 and scraped.price < old_price:
                drop_pct = (old_price - scraped.price) / old_price * 100

                should_alert = False
                if product.target_price > 0 and scraped.price <= product.target_price:
                    should_alert = True
                elif drop_pct >= ALERT_THRESHOLD_PERCENT:
                    should_alert = True

                if should_alert:
                    updated_product = await db.get_product(product.id)
                    if updated_product:
                        text = messages.price_drop_alert(updated_product, old_price)
                        try:
                            await app.bot.send_message(
                                chat_id=product.user_id,
                                text=text,
                                parse_mode=ParseMode.MARKDOWN,
                                disable_web_page_preview=False,
                            )
                            alerts_sent += 1
                        except Exception as exc:
                            logger.error(
                                "Failed to send alert to %d: %s",
                                product.user_id, exc,
                            )

            # Back in stock alert
            if not product.in_stock and scraped.in_stock:
                updated_product = await db.get_product(product.id)
                if updated_product:
                    text = messages.back_in_stock_alert(updated_product)
                    try:
                        await app.bot.send_message(
                            chat_id=product.user_id,
                            text=text,
                            parse_mode=ParseMode.MARKDOWN,
                            disable_web_page_preview=False,
                        )
                        alerts_sent += 1
                    except Exception as exc:
                        logger.error(
                            "Failed to send stock alert to %d: %s",
                            product.user_id, exc,
                        )

        except Exception as exc:
            logger.error("Error checking %s: %s", product.asin, exc)

        await asyncio.sleep(2)

    logger.info(
        "Price check done: %d products checked, %d alerts sent",
        len(all_products),
        alerts_sent,
    )


def register_jobs(app: Application) -> None:
    from src.config import PRICE_CHECK_INTERVAL_HOURS

    job_queue = app.job_queue
    if job_queue is None:
        logger.warning("Job queue not available; scheduled jobs disabled")
        return

    job_queue.run_repeating(
        lambda ctx: price_check_job(ctx.application),
        interval=PRICE_CHECK_INTERVAL_HOURS * 3600,
        first=60,
        name="price_check",
    )

    logger.info(
        "Registered job: price_check (every %dh)",
        PRICE_CHECK_INTERVAL_HOURS,
    )
