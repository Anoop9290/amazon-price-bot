from __future__ import annotations

import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from src.config import ADMIN_USER_ID, MAX_PRODUCTS_PER_USER
from src.bot import keyboards, messages
from src.db.database import Database
from src.scraper.amazon_scraper import AmazonScraper, extract_asin, is_amazon_url

logger = logging.getLogger(__name__)

TARGET_PRICE_INPUT = 1


def _is_admin(update: Update) -> bool:
    user = update.effective_user
    if ADMIN_USER_ID == 0:
        return True
    return user is not None and user.id == ADMIN_USER_ID


def _get_db(context: ContextTypes.DEFAULT_TYPE) -> Database:
    return context.bot_data["db"]


def _get_scraper(context: ContextTypes.DEFAULT_TYPE) -> AmazonScraper:
    return context.bot_data["scraper"]


# ── /start ──


async def start_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not _is_admin(update):
        return
    db = _get_db(context)
    user = update.effective_user
    assert user is not None
    await db.upsert_user(user.id)
    await update.message.reply_text(
        messages.welcome_message(), parse_mode=ParseMode.MARKDOWN
    )


# ── /help ──


async def help_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not _is_admin(update):
        return
    await update.message.reply_text(
        messages.help_message(), parse_mode=ParseMode.MARKDOWN
    )


# ── /track or pasted Amazon link ──


async def track_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not _is_admin(update):
        return

    text = update.message.text or ""

    # Extract URL from message -- either "/track <url>" or just a pasted URL
    url = ""
    parts = text.split()
    for part in parts:
        if is_amazon_url(part):
            url = part
            break

    if not url:
        await update.message.reply_text(
            "Send me an Amazon product link to track.\n\n"
            "Example:\n`/track https://amazon.in/dp/B0XXXXXX`\n\n"
            "Or just paste the link directly!",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    await _add_product(update, context, url)


async def handle_amazon_link(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Auto-detect Amazon links pasted without /track."""
    if not _is_admin(update):
        return
    text = update.message.text or ""
    if is_amazon_url(text.split()[0] if text.split() else ""):
        await _add_product(update, context, text.split()[0])


async def _add_product(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    url: str,
) -> None:
    db = _get_db(context)
    scraper = _get_scraper(context)
    user = update.effective_user
    assert user is not None

    count = await db.count_user_products(user.id)
    if count >= MAX_PRODUCTS_PER_USER:
        await update.message.reply_text(
            messages.limit_reached_message(), parse_mode=ParseMode.MARKDOWN
        )
        return

    msg = await update.message.reply_text("Fetching product details...")

    scraped = await scraper.scrape(url)
    if not scraped or not scraped.asin:
        await msg.edit_text(
            "Could not fetch product details.\n"
            "Make sure it's a valid Amazon product link."
        )
        return

    existing = await db.get_product_by_user_asin(user.id, scraped.asin)
    if existing:
        await msg.edit_text(
            messages.already_tracking_message(existing),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    await db.upsert_user(user.id)
    product = await db.add_tracked_product(
        user_id=user.id,
        asin=scraped.asin,
        url=scraped.url,
        title=scraped.title,
        current_price=scraped.price,
        target_price=0.0,
        currency=scraped.currency,
        image_url=scraped.image_url,
        in_stock=scraped.in_stock,
    )

    if not product:
        await msg.edit_text("Failed to save product. Please try again.")
        return

    await msg.edit_text(
        messages.product_added_message(product),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.product_actions_keyboard(product.id),
    )


# ── /list ──


async def list_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not _is_admin(update):
        return

    db = _get_db(context)
    user = update.effective_user
    assert user is not None

    products = await db.get_user_products(user.id)
    text = messages.product_list_message(products, MAX_PRODUCTS_PER_USER)

    if products:
        await update.message.reply_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.product_list_keyboard(products),
        )
    else:
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


# ── Callback handlers ──


async def product_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""

    db = _get_db(context)
    user = update.effective_user
    assert user is not None

    if data.startswith("view:"):
        product_id = int(data.split(":")[1])
        product = await db.get_product(product_id)
        if not product:
            await query.edit_message_text("Product not found.")
            return
        await query.edit_message_text(
            messages.product_detail_message(product),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.product_actions_keyboard(product.id),
        )

    elif data.startswith("refresh:"):
        product_id = int(data.split(":")[1])
        product = await db.get_product(product_id)
        if not product:
            await query.edit_message_text("Product not found.")
            return

        scraper = _get_scraper(context)
        await query.edit_message_text("Refreshing price...")

        scraped = await scraper.scrape(product.url)
        if scraped and scraped.price > 0:
            await db.update_product_price(
                product.id, scraped.price, scraped.in_stock,
                scraped.title, scraped.image_url,
            )
            product = await db.get_product(product.id)

        if product:
            await query.edit_message_text(
                messages.product_detail_message(product),
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.product_actions_keyboard(product.id),
            )

    elif data.startswith("history:"):
        product_id = int(data.split(":")[1])
        product = await db.get_product(product_id)
        if not product:
            await query.edit_message_text("Product not found.")
            return
        history = await db.get_price_history(product_id)
        await query.edit_message_text(
            messages.price_history_message(product, history),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.back_to_list_keyboard(),
        )

    elif data.startswith("remove:"):
        product_id = int(data.split(":")[1])
        product = await db.get_product(product_id)
        if not product:
            await query.edit_message_text("Product not found.")
            return
        title = product.title[:40] + "..." if len(product.title) > 40 else product.title
        await query.edit_message_text(
            f"Remove *{title}* from tracking?",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.confirm_remove_keyboard(product_id),
        )

    elif data.startswith("confirm_remove:"):
        product_id = int(data.split(":")[1])
        await db.remove_product(product_id)
        products = await db.get_user_products(user.id)
        text = messages.product_list_message(products, MAX_PRODUCTS_PER_USER)
        if not text:
            text = "Product removed!"
        if products:
            await query.edit_message_text(
                "Removed!\n\n" + text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.product_list_keyboard(products),
            )
        else:
            await query.edit_message_text(
                "Product removed! Your tracking list is empty.\n"
                "Send an Amazon link to start tracking.",
            )

    elif data.startswith("set_target:"):
        product_id = int(data.split(":")[1])
        context.user_data["set_target_product_id"] = product_id
        product = await db.get_product(product_id)
        current = ""
        if product and product.current_price > 0:
            current = f"\nCurrent price: Rs. {product.current_price:,.0f}"
        await query.edit_message_text(
            f"*Set Target Price*{current}\n\n"
            "Send me the price you want to be alerted at.\n"
            "Example: `1499` or `24999.50`\n\n"
            "Send /cancel to go back.",
            parse_mode=ParseMode.MARKDOWN,
        )

    elif data == "refresh_all":
        scraper = _get_scraper(context)
        products = await db.get_user_products(user.id)
        if not products:
            await query.edit_message_text("No products to refresh.")
            return

        await query.edit_message_text(
            f"Refreshing {len(products)} products..."
        )

        for p in products:
            scraped = await scraper.scrape(p.url)
            if scraped and scraped.price > 0:
                await db.update_product_price(
                    p.id, scraped.price, scraped.in_stock,
                    scraped.title, scraped.image_url,
                )

        products = await db.get_user_products(user.id)
        text = messages.product_list_message(products, MAX_PRODUCTS_PER_USER)
        await query.edit_message_text(
            "Refreshed!\n\n" + text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.product_list_keyboard(products),
        )

    elif data == "back_list":
        products = await db.get_user_products(user.id)
        text = messages.product_list_message(products, MAX_PRODUCTS_PER_USER)
        if products:
            await query.edit_message_text(
                text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.product_list_keyboard(products),
            )
        else:
            await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN)


# ── Target price input ──


async def target_price_input(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    text = update.message.text.strip()

    try:
        price = float(text.replace(",", ""))
        if price < 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text(
            "Please enter a valid price (e.g. `1499` or `24999.50`).\n"
            "Send /cancel to go back.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return TARGET_PRICE_INPUT

    product_id = context.user_data.get("set_target_product_id")
    if not product_id:
        await update.message.reply_text("Something went wrong. Try again from /list.")
        return ConversationHandler.END

    db = _get_db(context)
    await db.update_target_price(product_id, price)
    product = await db.get_product(product_id)

    if product:
        await update.message.reply_text(
            f"Target price set to *Rs. {price:,.0f}*!\n\n"
            "I'll alert you when the price drops to this level.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.product_actions_keyboard(product.id),
        )
    else:
        await update.message.reply_text("Target price updated!")

    context.user_data.pop("set_target_product_id", None)
    return ConversationHandler.END


async def target_cancel(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    context.user_data.pop("set_target_product_id", None)
    await update.message.reply_text("Cancelled. Use /list to see your products.")
    return ConversationHandler.END


# ── /settings ──


async def settings_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not _is_admin(update):
        return
    db = _get_db(context)
    user = update.effective_user
    assert user is not None
    db_user = await db.get_user(user.id)
    if not db_user:
        await db.upsert_user(user.id)
        db_user = await db.get_user(user.id)

    enabled = db_user.notifications_enabled if db_user else True
    await update.message.reply_text(
        messages.settings_message(enabled),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.settings_keyboard(enabled),
    )


async def settings_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""

    db = _get_db(context)
    user = update.effective_user
    assert user is not None

    if data == "settings:toggle_notif":
        db_user = await db.get_user(user.id)
        if db_user:
            new_val = not db_user.notifications_enabled
            await db.update_user_notifications(user.id, new_val)
            await query.edit_message_text(
                messages.settings_message(new_val),
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.settings_keyboard(new_val),
            )


# ── Handler Registration ──


def get_all_handlers() -> list:
    target_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(
                _set_target_entry, pattern=r"^set_target:\d+$"
            )
        ],
        states={
            TARGET_PRICE_INPUT: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, target_price_input
                ),
            ],
        },
        fallbacks=[CommandHandler("cancel", target_cancel)],
    )

    return [
        CommandHandler("start", start_command),
        CommandHandler("help", help_command),
        CommandHandler("track", track_command),
        CommandHandler("list", list_command),
        CommandHandler("settings", settings_command),
        target_conv,
        CallbackQueryHandler(settings_callback, pattern=r"^settings:"),
        CallbackQueryHandler(product_callback, pattern=r"^(view|refresh|history|remove|confirm_remove|refresh_all|back_list)"),
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.Regex(
                r"https?://.*(?:amazon\.|amzn\.)"
            ),
            handle_amazon_link,
        ),
    ]


async def _set_target_entry(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Entry point for the target-price conversation from a callback."""
    query = update.callback_query
    await query.answer()
    data = query.data or ""

    product_id = int(data.split(":")[1])
    context.user_data["set_target_product_id"] = product_id

    db = _get_db(context)
    product = await db.get_product(product_id)
    current = ""
    if product and product.current_price > 0:
        current = f"\nCurrent price: Rs. {product.current_price:,.0f}"

    await query.edit_message_text(
        f"*Set Target Price*{current}\n\n"
        "Send me the price you want to be alerted at.\n"
        "Example: `1499` or `24999.50`\n\n"
        "Send /cancel to go back.",
        parse_mode=ParseMode.MARKDOWN,
    )
    return TARGET_PRICE_INPUT
