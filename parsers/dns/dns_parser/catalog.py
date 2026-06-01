from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from bs4 import BeautifulSoup
from playwright.async_api import Page

from .config import BASE_URL, DEFAULT_DELAY_SEC

# /product/96054164afeaed20/slug/ — без ?opinion и прочих суффиксов
PRODUCT_URL_RE = re.compile(
    r"^https?://(?:www\.)?dns-shop\.ru/product/[a-f0-9]{16,}/[^/?#]+/?$",
    re.IGNORECASE,
)


@dataclass
class CatalogProduct:
    name: str
    url: str
    price: int | None
    price_text: str | None
    in_stock: bool
    availability_text: str | None
    product_guid: str | None
    product_code: str | None


def _page_url(base_url: str, page_num: int) -> str:
    parsed = urlparse(base_url)
    query = parse_qs(parsed.query)
    query["p"] = [str(page_num)]
    new_query = urlencode({k: v[0] for k, v in query.items()})
    return urlunparse(parsed._replace(query=new_query))


def normalize_product_url(href: str) -> str | None:
    if not href:
        return None
    url = href if href.startswith("http") else f"{BASE_URL}{href}"
    url = url.split("?")[0].split("#")[0]
    if not url.endswith("/"):
        url += "/"
    if PRODUCT_URL_RE.match(url):
        return url
    return None


def _parse_price(text: str | None) -> tuple[int | None, str | None]:
    if not text:
        return None, None
    digits = re.sub(r"[^\d]", "", text)
    return (int(digits) if digits else None, text.strip())


def _parse_availability(text: str | None) -> tuple[bool, str | None]:
    if not text:
        return False, None
    normalized = text.strip().lower()
    in_stock = any(
        phrase in normalized
        for phrase in (
            "в наличии",
            "доступен",
            "доступны",
            "есть в наличии",
            "забрать сегодня",
        )
    ) and "нет в наличии" not in normalized
    return in_stock, text.strip()


async def get_total_pages(page: Page) -> int:
    title = await page.title()
    match = re.search(r"страница\s+\d+\s+из\s+(\d+)", title, re.I)
    if match:
        return int(match.group(1))

    html = await page.content()
    soup = BeautifulSoup(html, "lxml")
    pages = []
    for el in soup.select(".pagination-widget__page, a.pagination-widget__page-link"):
        text = el.get_text(strip=True)
        if text.isdigit():
            pages.append(int(text))
    return max(pages) if pages else 1


def parse_catalog_html(html: str) -> list[CatalogProduct]:
    soup = BeautifulSoup(html, "lxml")
    items: list[CatalogProduct] = []
    seen: set[str] = set()

    for block in soup.select(".catalog-product"):
        name_el = block.select_one("a.catalog-product__name")
        if not name_el:
            continue
        url = normalize_product_url(name_el.get("href", ""))
        if not url or url in seen:
            continue
        seen.add(url)

        price_el = block.select_one(".product-buy__price")
        avail_el = block.select_one(".order-avail-wrap")

        price, price_text = _parse_price(
            price_el.get_text(" ", strip=True) if price_el else None
        )
        in_stock, avail_text = _parse_availability(
            avail_el.get_text(" ", strip=True) if avail_el else None
        )

        items.append(
            CatalogProduct(
                name=name_el.get_text(strip=True),
                url=url,
                price=price,
                price_text=price_text,
                in_stock=in_stock,
                availability_text=avail_text,
                product_guid=block.get("data-product"),
                product_code=block.get("data-code"),
            )
        )
    return items


async def load_catalog_page(page: Page, catalog_url: str, page_num: int) -> None:
    """Открывает страницу каталога и ждёт подгрузки цен."""
    await page.goto(
        _page_url(catalog_url, page_num),
        wait_until="domcontentloaded",
        timeout=120_000,
    )
    await page.wait_for_selector(".catalog-product", timeout=60_000)
    try:
        await page.wait_for_selector(".product-buy__price", timeout=30_000)
    except Exception:
        pass
    await page.wait_for_timeout(2000)


async def fetch_catalog_page_products(
    page: Page, catalog_url: str, page_num: int
) -> list[CatalogProduct]:
    """Загружает одну страницу каталога и возвращает товары с неё."""
    await load_catalog_page(page, catalog_url, page_num)
    return parse_catalog_html(await page.content())


async def resolve_catalog_page_count(
    page: Page,
    catalog_url: str,
    *,
    max_pages: int | None = None,
) -> int:
    """Открывает 1-ю страницу каталога и определяет число страниц."""
    await load_catalog_page(page, catalog_url, 1)
    total = await get_total_pages(page)
    if max_pages is not None:
        total = min(total, max_pages)
    return total


async def collect_catalog_products(
    page: Page,
    catalog_url: str,
    *,
    max_pages: int | None = None,
    delay_sec: float = DEFAULT_DELAY_SEC,
) -> list[CatalogProduct]:
    """Собирает все товары каталога (для режима --catalog-only)."""
    total_pages = await resolve_catalog_page_count(
        page, catalog_url, max_pages=max_pages
    )
    all_products: list[CatalogProduct] = []
    seen_urls: set[str] = set()

    for page_num in range(1, total_pages + 1):
        if page_num > 1:
            await load_catalog_page(page, catalog_url, page_num)
        for product in parse_catalog_html(await page.content()):
            if product.url in seen_urls:
                continue
            seen_urls.add(product.url)
            all_products.append(product)
        if page_num < total_pages:
            await asyncio.sleep(delay_sec)

    return all_products
