from __future__ import annotations

import asyncio
from typing import Any

from tqdm import tqdm

from .browser import DnsBrowser
from .catalog import (
    CatalogProduct,
    fetch_catalog_page_products,
    parse_catalog_html,
    resolve_catalog_page_count,
)
from .config import (
    CATEGORIES,
    CITY_NAME,
    DEFAULT_DELAY_SEC,
    CategoryConfig,
)
from .mappings import extract_mapped_specs
from .product import fetch_product_details, parse_specs_from_name


def _build_product_record(
    category: CategoryConfig,
    catalog_item: CatalogProduct,
    specs: dict[str, str],
    description: str | None,
) -> dict[str, Any]:
    merged_specs = {**parse_specs_from_name(catalog_item.name), **specs}
    mapped = extract_mapped_specs(category.key, merged_specs, catalog_item.name)

    record: dict[str, Any] = {
        "категория": category.name,
        "подкатегория": category.subcategory,
        "город": CITY_NAME,
        "наименование": catalog_item.name,
        "цена": catalog_item.price,
        "цена_текст": catalog_item.price_text,
        "в_наличии": catalog_item.in_stock,
        "наличие_текст": catalog_item.availability_text,
        "ссылка": catalog_item.url,
        "описание": description,
        "характеристики": merged_specs,
        "код_товара": catalog_item.product_code,
        "guid": catalog_item.product_guid,
    }
    record.update(mapped)
    return record


async def parse_category(
    browser: DnsBrowser,
    category_key: str,
    *,
    limit: int | None = None,
    max_pages: int | None = None,
    delay_sec: float = DEFAULT_DELAY_SEC,
    skip_details: bool = False,
) -> list[dict[str, Any]]:
    """
    Постраничный парсинг: для каждой страницы каталога сразу собираются
    характеристики всех товаров на этой странице.
    """
    category = CATEGORIES[category_key]
    page = await browser.new_page()
    results: list[dict[str, Any]] = []

    total_pages = await resolve_catalog_page_count(
        page, category.url, max_pages=max_pages
    )

    page_bar = tqdm(
        range(1, total_pages + 1),
        desc=f"{category.name} (страницы)",
        unit="стр",
    )

    for page_num in page_bar:
        if page_num == 1:
            products = parse_catalog_html(await page.content())
        else:
            products = await fetch_catalog_page_products(page, category.url, page_num)

        if not products:
            page_bar.write(
                f"Предупреждение: на стр. {page_num} нет товаров ({category.url})"
            )

        product_bar = tqdm(
            products,
            desc=f"{category.name} стр.{page_num}/{total_pages}",
            unit="товар",
            leave=False,
        )

        for item in product_bar:
            if limit is not None and len(results) >= limit:
                product_bar.close()
                page_bar.close()
                return results

            specs: dict[str, str] = {}
            description: str | None = None
            if not skip_details:
                try:
                    specs, description = await fetch_product_details(
                        page, item.url, delay_sec=delay_sec
                    )
                except Exception as exc:
                    product_bar.write(f"Ошибка {item.url}: {exc}")

            results.append(_build_product_record(category, item, specs, description))

        if page_num < total_pages and delay_sec:
            await asyncio.sleep(delay_sec)

    page_bar.close()
    return results


async def parse_category_catalog_only(
    browser: DnsBrowser,
    category_key: str,
    *,
    limit: int | None = None,
    max_pages: int | None = None,
    delay_sec: float = DEFAULT_DELAY_SEC,
) -> list[dict[str, Any]]:
    """Только данные каталога, постранично."""
    category = CATEGORIES[category_key]
    page = await browser.new_page()
    results: list[dict[str, Any]] = []

    total_pages = await resolve_catalog_page_count(
        page, category.url, max_pages=max_pages
    )

    for page_num in range(1, total_pages + 1):
        if page_num > 1:
            products = await fetch_catalog_page_products(page, category.url, page_num)
        else:
            products = parse_catalog_html(await page.content())

        for item in products:
            if limit is not None and len(results) >= limit:
                return results
            results.append(
                {
                    "категория": category.name,
                    "подкатегория": category.subcategory,
                    "город": CITY_NAME,
                    "наименование": item.name,
                    "цена": item.price,
                    "цена_текст": item.price_text,
                    "в_наличии": item.in_stock,
                    "наличие_текст": item.availability_text,
                    "ссылка": item.url,
                    "описание": None,
                    "характеристики": {},
                    "код_товара": item.product_code,
                    "guid": item.product_guid,
                }
            )

        if page_num < total_pages and delay_sec:
            await asyncio.sleep(delay_sec)

    return results


async def parse_all_categories(
    category_keys: list[str] | None = None,
    *,
    limit: int | None = None,
    max_pages: int | None = None,
    delay_sec: float = DEFAULT_DELAY_SEC,
    headless: bool = False,
    profile_dir=None,
    skip_details: bool = False,
) -> list[dict[str, Any]]:
    keys = category_keys or list(CATEGORIES.keys())
    all_records: list[dict[str, Any]] = []

    async with DnsBrowser(profile_dir=profile_dir, headless=headless) as browser:
        for key in keys:
            if skip_details:
                records = await parse_category_catalog_only(
                    browser,
                    key,
                    limit=limit,
                    max_pages=max_pages,
                    delay_sec=delay_sec,
                )
            else:
                records = await parse_category(
                    browser,
                    key,
                    limit=limit,
                    max_pages=max_pages,
                    delay_sec=delay_sec,
                )
            all_records.extend(records)
            await asyncio.sleep(delay_sec)

    return all_records
