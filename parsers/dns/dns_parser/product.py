from __future__ import annotations

import asyncio
import re
from urllib.parse import urlparse

from playwright.async_api import Page

from .config import BASE_URL, DEFAULT_DELAY_SEC

EXTRACT_SPECS_JS = """
() => {
    const result = {};
    const root =
        document.querySelector('[data-role="specs"]') ||
        document.querySelector('.product-characteristics-content') ||
        document.querySelector('.product-card-description-specs') ||
        document;
    root.querySelectorAll('.product-characteristics__spec').forEach(row => {
        const title = row.querySelector('.product-characteristics__spec-title-content');
        const value = row.querySelector('.product-characteristics__spec-value');
        if (!title || !value) return;
        const key = title.innerText.replace(/\\s+/g, ' ').trim();
        const val = value.innerText.replace(/\\s+/g, ' ').trim();
        if (key) result[key] = val;
    });
    return result;
}
"""

EXTRACT_DESCRIPTION_JS = """
() => {
    const blocks = document.querySelectorAll(
        '.product-card-description__text, .product-card-description__content p'
    );
    const parts = [];
    blocks.forEach(el => {
        if (el.closest('.product-characteristics, [data-role="specs"]')) return;
        const text = el.innerText.replace(/\\s+/g, ' ').trim();
        if (text.length > 30 && !text.startsWith('Характеристики')) {
            parts.push(text);
        }
    });
    if (parts.length) return parts.join('\\n\\n');
    const fallback = document.querySelector('.product-card-description__text');
    return fallback ? fallback.innerText.trim() : null;
}
"""

COUNT_SPECS_JS = """
() => document.querySelectorAll('.product-characteristics__spec').length
"""


def product_to_characteristics_url(product_url: str) -> str:
    """Преобразует ссылку каталога/карточки в URL страницы характеристик."""
    parsed = urlparse(product_url)
    path = parsed.path
    if "/product/characteristics/" in path:
        return f"{BASE_URL}{path}".split("?")[0]
    if "/product/" in path:
        path = path.replace("/product/", "/product/characteristics/", 1)
    return f"{BASE_URL}{path}".split("?")[0]


async def _count_specs(page: Page) -> int:
    return await page.evaluate(COUNT_SPECS_JS)


async def _click_if_visible(page: Page, selector: str) -> bool:
    button = page.locator(selector).first
    if await button.count() == 0 or not await button.is_visible():
        return False
    try:
        await button.scroll_into_view_if_needed(timeout=5000)
        await button.click(timeout=5000)
        await page.wait_for_timeout(1000)
        return True
    except Exception:
        return False


async def _expand_sections(page: Page) -> None:
    """Раскрывает полное описание и все группы характеристик."""
    await _click_if_visible(page, 'button:has-text("Развернуть описание")')

    for _ in range(3):
        if not await _click_if_visible(page, 'button:has-text("Развернуть все")'):
            break
        await page.wait_for_timeout(1200)

    await page.evaluate(
        """() => {
            document.querySelectorAll('.product-characteristics_collapsed')
                .forEach(el => el.classList.remove('product-characteristics_collapsed'));
        }"""
    )
    await page.wait_for_timeout(500)


async def _wait_specs_loaded(page: Page, min_specs: int = 1, timeout_ms: int = 20000) -> None:
    elapsed = 0
    step = 400
    while elapsed < timeout_ms:
        if await _count_specs(page) >= min_specs:
            return
        await page.wait_for_timeout(step)
        elapsed += step


async def _extract_from_characteristics_page(
    page: Page, product_url: str
) -> tuple[dict[str, str], str | None]:
    url = product_to_characteristics_url(product_url)
    await page.goto(url, wait_until="domcontentloaded", timeout=120_000)

    try:
        await page.wait_for_selector(".product-characteristics__spec", timeout=60_000)
    except Exception:
        return {}, None

    await page.wait_for_timeout(1000)
    await _wait_specs_loaded(page)
    await _expand_sections(page)

    # Дождаться подгрузки всех групп после «Развернуть все»
    prev = await _count_specs(page)
    for _ in range(8):
        await page.wait_for_timeout(500)
        cur = await _count_specs(page)
        if cur > prev:
            prev = cur
            continue
        await page.evaluate(
            """() => {
                const box = document.querySelector('[data-role="specs"]')
                    || document.querySelector('.product-characteristics-content');
                if (box) box.scrollTop = box.scrollHeight;
                else window.scrollTo(0, document.body.scrollHeight);
            }"""
        )
        await page.wait_for_timeout(400)
        cur = await _count_specs(page)
        if cur == prev:
            break
        prev = cur

    specs = await page.evaluate(EXTRACT_SPECS_JS)
    description = await page.evaluate(EXTRACT_DESCRIPTION_JS)
    return specs, description


async def fetch_product_details(
    page: Page,
    product_url: str,
    *,
    delay_sec: float = DEFAULT_DELAY_SEC,
) -> tuple[dict[str, str], str | None]:
    specs, description = await _extract_from_characteristics_page(page, product_url)

    if delay_sec:
        await asyncio.sleep(delay_sec)

    return specs, description


def parse_specs_from_name(name: str) -> dict[str, str]:
    """Дополняет характеристики из краткого описания в названии товара."""
    extra: dict[str, str] = {}
    bracket = re.search(r"\[(.+?)\]", name)
    if not bracket:
        return extra
    parts = [p.strip() for p in bracket.group(1).split(",")]
    for part in parts:
        if re.search(r"tdp", part, re.I):
            extra.setdefault("TDP", part)
        if "ddr" in part.lower():
            extra.setdefault("Тип поддерживаемой памяти", part)
        if re.search(r"\d+\s*x\s*[\d.]+\s*ггц", part, re.I):
            extra.setdefault("Базовая тактовая частота", part)
        if re.search(r"am\d|lga", part, re.I):
            extra.setdefault("Сокет", part.split()[0])
    return extra
