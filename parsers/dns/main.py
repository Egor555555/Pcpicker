#!/usr/bin/env python3
"""Парсер комплектующих DNS Shop (Пермь)."""

from __future__ import annotations

import argparse
import asyncio
import sys

from dns_parser.config import CATEGORIES, DEFAULT_CATEGORY_KEYS
from dns_parser.export import export_results
from dns_parser.parser import (
    parse_all_categories,
    parse_category,
    parse_category_catalog_only,
)
from dns_parser.browser import DnsBrowser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Парсер комплектующих с dns-shop.ru (регион: Пермь)",
    )
    parser.add_argument(
        "--categories",
        nargs="+",
        choices=DEFAULT_CATEGORY_KEYS,
        default=DEFAULT_CATEGORY_KEYS,
        help="Категории для парсинга",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Ограничить число товаров в каждой категории (для теста)",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Ограничить число страниц каталога в каждой категории",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Пауза между запросами (сек)",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Запуск браузера без окна (может не пройти защиту сайта)",
    )
    parser.add_argument(
        "--formats",
        nargs="+",
        choices=["json", "csv", "xlsx"],
        default=["json", "csv", "xlsx"],
        help="Форматы экспорта",
    )
    parser.add_argument(
        "--catalog-only",
        action="store_true",
        help="Только каталог (без описания и полных характеристик)",
    )
    return parser


async def run(args: argparse.Namespace) -> int:
    if args.catalog_only:
        async with DnsBrowser(headless=args.headless) as browser:
            records = []
            for key in args.categories:
                records.extend(
                    await parse_category_catalog_only(
                        browser,
                        key,
                        limit=args.limit,
                        max_pages=args.max_pages,
                        delay_sec=args.delay,
                    )
                )
    elif len(args.categories) == 1:
        async with DnsBrowser(headless=args.headless) as browser:
            records = await parse_category(
                browser,
                args.categories[0],
                limit=args.limit,
                max_pages=args.max_pages,
                delay_sec=args.delay,
            )
    else:
        records = await parse_all_categories(
            args.categories,
            limit=args.limit,
            max_pages=args.max_pages,
            delay_sec=args.delay,
            headless=args.headless,
        )

    paths = export_results(records, formats=args.formats)
    print(f"Собрано товаров: {len(records)}")
    for fmt, path in paths.items():
        print(f"  {fmt}: {path}")
    return 0


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
