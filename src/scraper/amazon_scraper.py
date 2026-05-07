from __future__ import annotations

import logging
import random
import re
from dataclasses import dataclass
from urllib.parse import urlparse, urlencode, parse_qs, urlunparse

import httpx
from bs4 import BeautifulSoup

from src.config import AMAZON_AFFILIATE_TAG, AMAZON_DOMAINS, USER_AGENTS

logger = logging.getLogger(__name__)


@dataclass
class ScrapedProduct:
    asin: str
    title: str
    price: float
    currency: str
    in_stock: bool
    image_url: str
    url: str


def extract_asin(url: str) -> str | None:
    """Extract ASIN from any Amazon URL format."""
    # Resolve short URLs first
    parsed = urlparse(url)

    # /dp/ASIN or /gp/product/ASIN patterns
    match = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", parsed.path)
    if match:
        return match.group(1)

    # /d/ASIN pattern
    match = re.search(r"/d/([A-Z0-9]{10})", parsed.path)
    if match:
        return match.group(1)

    # ASIN in query params
    qs = parse_qs(parsed.query)
    if "ASIN" in qs:
        return qs["ASIN"][0]

    return None


def is_amazon_url(url: str) -> bool:
    """Check if URL belongs to an Amazon domain."""
    try:
        parsed = urlparse(url)
        host = parsed.hostname or ""
        return any(domain in host for domain in AMAZON_DOMAINS)
    except Exception:
        return False


def build_affiliate_url(asin: str, base_domain: str = "amazon.in") -> str:
    """Build a clean product URL with affiliate tag."""
    url = f"https://www.{base_domain}/dp/{asin}"
    if AMAZON_AFFILIATE_TAG:
        url += f"?tag={AMAZON_AFFILIATE_TAG}"
    return url


def _get_domain(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.hostname or "amazon.in"
    for d in AMAZON_DOMAINS:
        if d in host:
            return d
    return "amazon.in"


class AmazonScraper:
    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0),
            follow_redirects=True,
            limits=httpx.Limits(max_connections=5),
        )
        logger.info("Amazon scraper HTTP client started")

    async def stop(self) -> None:
        if self._client:
            await self._client.aclose()
        logger.info("Amazon scraper HTTP client stopped")

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Cache-Control": "no-cache",
        }

    async def resolve_short_url(self, url: str) -> str:
        """Resolve amzn.in/amzn.to short URLs to full URLs."""
        parsed = urlparse(url)
        host = parsed.hostname or ""
        if "amzn.in" in host or "amzn.to" in host or "amzn.eu" in host:
            assert self._client is not None
            try:
                resp = await self._client.head(url, headers=self._headers())
                if resp.has_redirect_location:
                    return str(resp.headers["location"])
                return str(resp.url)
            except Exception as exc:
                logger.warning("Failed to resolve short URL %s: %s", url, exc)
        return url

    async def scrape(self, url: str) -> ScrapedProduct | None:
        """Scrape product details from an Amazon product page."""
        assert self._client is not None

        resolved_url = await self.resolve_short_url(url)
        asin = extract_asin(resolved_url)
        if not asin:
            logger.error("Could not extract ASIN from URL: %s", url)
            return None

        domain = _get_domain(resolved_url)
        product_url = f"https://www.{domain}/dp/{asin}"

        logger.info("Scraping ASIN %s from %s", asin, product_url)

        try:
            resp = await self._client.get(product_url, headers=self._headers())
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("HTTP error scraping %s: %s", asin, exc)
            return None

        soup = BeautifulSoup(resp.text, "html.parser")

        title = self._extract_title(soup)
        price, currency = self._extract_price(soup, domain)
        in_stock = self._check_stock(soup)
        image_url = self._extract_image(soup)

        return ScrapedProduct(
            asin=asin,
            title=title,
            price=price,
            currency=currency,
            in_stock=in_stock,
            image_url=image_url,
            url=product_url,
        )

    def _extract_title(self, soup: BeautifulSoup) -> str:
        el = soup.find(id="productTitle")
        if el:
            return el.get_text(strip=True)
        el = soup.find("span", class_="product-title-word-break")
        if el:
            return el.get_text(strip=True)
        og = soup.find("meta", property="og:title")
        if og:
            return og.get("content", "")
        return ""

    def _extract_price(
        self, soup: BeautifulSoup, domain: str
    ) -> tuple[float, str]:
        currency = "INR" if "amazon.in" in domain else "USD"

        for selector_id in [
            "priceblock_ourprice",
            "priceblock_dealprice",
            "priceblock_saleprice",
        ]:
            el = soup.find(id=selector_id)
            if el:
                price = self._parse_price(el.get_text())
                if price > 0:
                    return price, currency

        # apex price block (modern layout)
        price_whole = soup.find("span", class_="a-price-whole")
        price_frac = soup.find("span", class_="a-price-fraction")
        if price_whole:
            whole = price_whole.get_text(strip=True).replace(",", "").rstrip(".")
            frac = price_frac.get_text(strip=True) if price_frac else "00"
            try:
                return float(f"{whole}.{frac}"), currency
            except ValueError:
                pass

        # Fallback: any element with a-price class
        price_el = soup.select_one("span.a-price > span.a-offscreen")
        if price_el:
            price = self._parse_price(price_el.get_text())
            if price > 0:
                return price, currency

        return 0.0, currency

    def _parse_price(self, text: str) -> float:
        cleaned = re.sub(r"[^\d.]", "", text.replace(",", ""))
        try:
            return float(cleaned)
        except ValueError:
            return 0.0

    def _check_stock(self, soup: BeautifulSoup) -> bool:
        avail = soup.find(id="availability")
        if avail:
            text = avail.get_text(strip=True).lower()
            if "in stock" in text or "available" in text:
                return True
            if "out of stock" in text or "unavailable" in text or "currently unavailable" in text:
                return False

        add_btn = soup.find(id="add-to-cart-button")
        if add_btn:
            return True

        buy_btn = soup.find(id="buy-now-button")
        if buy_btn:
            return True

        body = soup.get_text().lower()
        if "currently unavailable" in body:
            return False

        return True

    def _extract_image(self, soup: BeautifulSoup) -> str:
        img = soup.find(id="landingImage")
        if img and img.get("src"):
            return img["src"]
        img = soup.find(id="imgBlkFront")
        if img and img.get("src"):
            return img["src"]
        og = soup.find("meta", property="og:image")
        if og:
            return og.get("content", "")
        return ""
