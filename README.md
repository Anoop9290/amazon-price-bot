# PriceHawk - Amazon Price Tracker Bot

A Telegram bot that tracks Amazon product prices and alerts you when they drop. Earn affiliate commission on every purchase through your tracked links.

## Features

- **Track any Amazon product** -- paste a link, bot starts tracking
- **Price drop alerts** -- get notified when prices drop below your target
- **Back-in-stock alerts** -- know instantly when sold-out items return
- **Price history** -- see how prices changed over time
- **Affiliate links** -- every link includes your Amazon affiliate tag (earn 3-8% commission)
- **Auto price checks** -- bot checks every 4 hours automatically
- **Supports** amazon.in, amazon.com, amzn.in, amzn.to short links

## Prerequisites

1. **Telegram Bot Token** -- create via [@BotFather](https://t.me/BotFather)
2. **Your Telegram User ID** -- get from [@userinfobot](https://t.me/userinfobot)
3. **Amazon Affiliate Tag** (optional) -- sign up at [affiliate-program.amazon.in](https://affiliate-program.amazon.in)

## Setup

```bash
git clone https://github.com/Anoop9290/amazon-price-bot.git
cd amazon-price-bot

cp .env.example .env
# Edit .env with your bot token, user ID, and affiliate tag

pip install -r requirements.txt

python -m src.main
```

## Deploy to Railway

```bash
# Push to GitHub, then on Railway:
# 1. New Project → Deploy from GitHub
# 2. Add env vars: TELEGRAM_BOT_TOKEN, ADMIN_USER_ID, AMAZON_AFFILIATE_TAG
# 3. Deploy -- Railway auto-detects Dockerfile
```

## Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome & setup |
| `/track <link>` | Start tracking an Amazon product |
| `/list` | View all tracked products |
| `/settings` | Toggle notifications |
| `/help` | Help & usage guide |

Or just **paste any Amazon link** directly -- the bot auto-detects it!

## How It Works

```
You paste an Amazon link
  → Bot scrapes the product page (price, stock, title, image)
  → Saves to SQLite database
  → Checks price every 4 hours
  → Price dropped? → Sends you an alert with affiliate buy link
  → Out of stock → back in stock? → Sends alert
```

## Monetization

Sign up for [Amazon Associates](https://affiliate-program.amazon.in) and set your `AMAZON_AFFILIATE_TAG` in the env. Every "Buy on Amazon" link the bot sends will include your tag -- you earn commission on every purchase.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `TELEGRAM_BOT_TOKEN` | (required) | Bot token from BotFather |
| `ADMIN_USER_ID` | `0` | Your Telegram user ID |
| `AMAZON_AFFILIATE_TAG` | (empty) | Your Amazon affiliate tag |
| `PRICE_CHECK_INTERVAL_HOURS` | `4` | Auto-check frequency |
| `MAX_PRODUCTS_PER_USER` | `20` | Product limit per user |
| `ALERT_THRESHOLD_PERCENT` | `1.0` | Min % drop to trigger alert |

## Tech Stack

- Python 3.12 + asyncio
- python-telegram-bot v22.7
- httpx + BeautifulSoup4 (lightweight scraping, no browser needed)
- SQLite via aiosqlite
- Docker for deployment
