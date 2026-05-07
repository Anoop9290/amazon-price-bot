from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from src.db.models import TrackedProduct


def product_actions_keyboard(product_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "Set Target Price", callback_data=f"set_target:{product_id}"
                ),
                InlineKeyboardButton(
                    "Price History", callback_data=f"history:{product_id}"
                ),
            ],
            [
                InlineKeyboardButton(
                    "Refresh Price", callback_data=f"refresh:{product_id}"
                ),
                InlineKeyboardButton(
                    "Remove", callback_data=f"remove:{product_id}"
                ),
            ],
        ]
    )


def product_list_keyboard(
    products: list[TrackedProduct],
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    for p in products:
        title = p.title[:35] + "..." if len(p.title) > 35 else p.title
        if p.target_price > 0 and p.current_price > 0 and p.current_price <= p.target_price:
            icon = "[!!]"
        elif p.in_stock:
            icon = "[OK]"
        else:
            icon = "[X]"

        rows.append(
            [
                InlineKeyboardButton(
                    f"{icon} {title}",
                    callback_data=f"view:{p.id}",
                ),
            ]
        )

    rows.append(
        [
            InlineKeyboardButton("Refresh All", callback_data="refresh_all"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def confirm_remove_keyboard(product_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "Yes, Remove", callback_data=f"confirm_remove:{product_id}"
                ),
                InlineKeyboardButton(
                    "Cancel", callback_data=f"view:{product_id}"
                ),
            ],
        ]
    )


def settings_keyboard(notifications_on: bool) -> InlineKeyboardMarkup:
    notif_label = "Notifications: ON" if notifications_on else "Notifications: OFF"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    notif_label, callback_data="settings:toggle_notif"
                ),
            ],
        ]
    )


def back_to_list_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("Back to My List", callback_data="back_list")]]
    )
