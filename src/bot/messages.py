from __future__ import annotations

from src.config import AMAZON_AFFILIATE_TAG, MAX_PRODUCTS_PER_USER
from src.db.models import PriceHistory, TrackedProduct
from src.scraper.amazon_scraper import build_affiliate_url


def welcome_message() -> str:
    return (
        "*Welcome to PriceHawk - Amazon Price Tracker!*\n\n"
        "I track Amazon product prices and alert you when they drop.\n\n"
        "*How to use:*\n"
        "1. Send me any Amazon product link\n"
        "2. I'll start tracking the price\n"
        "3. Set a target price to get alerts\n"
        "4. Get notified when the price drops!\n\n"
        "*Commands:*\n"
        "/track - Send an Amazon link to track\n"
        "/list - View all your tracked products\n"
        "/settings - Toggle notifications\n"
        "/help - Show this help message\n\n"
        f"You can track up to {MAX_PRODUCTS_PER_USER} products."
    )


def help_message() -> str:
    return (
        "*PriceHawk - Help*\n\n"
        "*Commands:*\n"
        "/start - Welcome & setup\n"
        "/track `<amazon-link>` - Start tracking a product\n"
        "/list - View all tracked products\n"
        "/settings - Toggle notifications\n"
        "/help - This help message\n\n"
        "*Quick track:*\n"
        "Just paste any Amazon link directly in the chat!\n"
        "Supports: amazon.in, amazon.com, amzn.in, amzn.to\n\n"
        "*How price alerts work:*\n"
        "1. Add a product with its Amazon link\n"
        "2. Set your target price (or leave 0 for any-drop alerts)\n"
        "3. Bot checks prices every few hours\n"
        "4. You get a message when price drops below your target\n\n"
        "*Tips:*\n"
        "- Tap a product in /list to see details\n"
        "- Use *Set Target Price* to customize your alert threshold\n"
        "- Use *Price History* to see past price changes"
    )


def product_added_message(product: TrackedProduct) -> str:
    title = _truncate(product.title, 80)
    price_str = _format_price(product.current_price, product.currency)
    stock = "In Stock" if product.in_stock else "Out of Stock"
    affiliate_url = build_affiliate_url(product.asin)

    lines = [
        "*Product Added!*\n",
        f"*{title}*",
        f"Price: {price_str}",
        f"Status: {stock}",
        f"\n[View on Amazon]({affiliate_url})",
        "\nUse *Set Target Price* to get alerted when it drops!",
    ]
    return "\n".join(lines)


def product_detail_message(product: TrackedProduct) -> str:
    title = _truncate(product.title, 80)
    current = _format_price(product.current_price, product.currency)
    highest = _format_price(product.highest_price, product.currency)
    lowest = _format_price(product.lowest_price, product.currency)
    target = _format_price(product.target_price, product.currency) if product.target_price > 0 else "Not set"
    stock = "In Stock" if product.in_stock else "Out of Stock"
    checked = product.last_checked[:16] if product.last_checked else "Never"
    affiliate_url = build_affiliate_url(product.asin)

    at_target = ""
    if product.target_price > 0 and product.current_price > 0:
        if product.current_price <= product.target_price:
            at_target = "\n*TARGET REACHED! Buy now!*"
        else:
            diff = product.current_price - product.target_price
            at_target = f"\n_{_format_price(diff, product.currency)} above target_"

    lines = [
        f"*{title}*\n",
        f"Current: {current}",
        f"Highest: {highest} | Lowest: {lowest}",
        f"Target: {target}{at_target}",
        f"Status: {stock}",
        f"Checked: {checked} UTC",
        f"\n[Buy on Amazon]({affiliate_url})",
    ]
    return "\n".join(lines)


def product_list_message(products: list[TrackedProduct], total_limit: int) -> str:
    if not products:
        return (
            "*Your Tracked Products*\n\n"
            "You're not tracking any products yet.\n"
            "Send me an Amazon link to start!"
        )

    lines = [f"*Your Tracked Products* ({len(products)}/{total_limit})\n"]
    lines.append("Tap a product to see details.\n")
    return "\n".join(lines)


def price_drop_alert(product: TrackedProduct, old_price: float) -> str:
    title = _truncate(product.title, 80)
    old_str = _format_price(old_price, product.currency)
    new_str = _format_price(product.current_price, product.currency)
    affiliate_url = build_affiliate_url(product.asin)

    drop_pct = ((old_price - product.current_price) / old_price * 100) if old_price > 0 else 0

    lines = [
        "*Price Drop Alert!*\n",
        f"*{title}*\n",
        f"Was: ~{old_str}~",
        f"Now: *{new_str}* ({drop_pct:.0f}% off!)",
    ]

    if product.target_price > 0 and product.current_price <= product.target_price:
        lines.append("\n*Your target price has been reached!*")

    if product.lowest_price > 0 and product.current_price <= product.lowest_price:
        lines.append("*This is the lowest price ever tracked!*")

    lines.append(f"\n[Buy Now on Amazon]({affiliate_url})")
    return "\n".join(lines)


def back_in_stock_alert(product: TrackedProduct) -> str:
    title = _truncate(product.title, 80)
    price_str = _format_price(product.current_price, product.currency)
    affiliate_url = build_affiliate_url(product.asin)

    return (
        f"*Back in Stock!*\n\n"
        f"*{title}*\n"
        f"Price: {price_str}\n\n"
        f"[Buy on Amazon]({affiliate_url})"
    )


def price_history_message(
    product: TrackedProduct, history: list[PriceHistory]
) -> str:
    title = _truncate(product.title, 50)
    if not history:
        return f"*Price History: {title}*\n\nNo history recorded yet."

    lines = [f"*Price History: {title}*\n"]
    for h in history[:15]:
        price_str = _format_price(h.price, product.currency)
        date = h.checked_at[:10]
        stock = "" if h.in_stock else " [OOS]"
        lines.append(f"  {date} — {price_str}{stock}")

    if len(history) > 15:
        lines.append(f"\n_...and {len(history) - 15} more entries_")

    return "\n".join(lines)


def already_tracking_message(product: TrackedProduct) -> str:
    title = _truncate(product.title, 60)
    price_str = _format_price(product.current_price, product.currency)
    return (
        f"*Already Tracking!*\n\n"
        f"*{title}*\n"
        f"Current: {price_str}\n\n"
        "Use /list to manage your tracked products."
    )


def limit_reached_message() -> str:
    return (
        f"*Limit Reached*\n\n"
        f"You're already tracking {MAX_PRODUCTS_PER_USER} products.\n"
        f"Remove one with /list before adding more."
    )


def settings_message(notifications_on: bool) -> str:
    notif = "Enabled" if notifications_on else "Disabled"
    return (
        "*Settings*\n\n"
        f"*Notifications:* {notif}\n\n"
        "Tap below to change."
    )


def _format_price(price: float, currency: str = "INR") -> str:
    if price <= 0:
        return "N/A"
    symbol = "Rs." if currency == "INR" else "$"
    if price >= 1000 and currency == "INR":
        return f"{symbol} {price:,.0f}"
    return f"{symbol} {price:,.2f}"


def _truncate(text: str, length: int) -> str:
    return text[:length] + "..." if len(text) > length else text
