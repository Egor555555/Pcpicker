#!/usr/bin/env python3
"""Парсер комплектующих PC с regard.ru для города Пермь."""

import argparse
import logging
import sys

from parser import RegardParser, CATEGORIES

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)


def _safe_save(parser: RegardParser, output: str, fmt: str):
    try:
        parser.save(output, fmt=fmt)
    except (PermissionError, OSError) as e:
        logging.error("Не удалось сохранить: %s. Закройте regard_perm.csv в Excel.", e)
        parser.save(output, fmt="json")
        logging.info("Сохранён только JSON в %s", output)


def main():
    ap = argparse.ArgumentParser(description="Парсер regard.ru (Пермь)")
    ap.add_argument(
        "--categories",
        nargs="+",
        choices=list(CATEGORIES.keys()) + ["all"],
        default=["all"],
        help="Категории для парсинга (по умолчанию: all)",
    )
    ap.add_argument(
        "--output",
        default="output",
        help="Папка для результатов (по умолчанию: output)",
    )
    ap.add_argument(
        "--format",
        choices=["json", "csv", "both"],
        default="both",
        help="Формат выгрузки",
    )
    ap.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Лимит товаров на категорию (0 = без лимита)",
    )
    ap.add_argument(
        "--headless",
        action="store_true",
        default=True,
        help="Запуск браузера в headless режиме",
    )
    ap.add_argument(
        "--no-headless",
        action="store_false",
        dest="headless",
        help="Показать окно браузера",
    )
    ap.add_argument(
        "--delay",
        type=float,
        default=1.2,
        help="Задержка между запросами страниц товаров (сек, по умолчанию 1.2)",
    )
    ap.add_argument(
        "--retries",
        type=int,
        default=5,
        help="Повторов при ошибке 429 (по умолчанию 5)",
    )
    ap.add_argument(
        "--save-every",
        type=int,
        default=25,
        help="Промежуточное сохранение каждые N товаров (0 = отключить)",
    )
    args = ap.parse_args()

    cats = list(CATEGORIES.keys()) if "all" in args.categories else args.categories

    parser = RegardParser(
        city_id=248,
        city_name="Пермь",
        headless=args.headless,
        delay=args.delay,
        max_retries=args.retries,
        save_every=args.save_every,
        output_dir=args.output,
    )

    try:
        parser.start()
        for cat_key in cats:
            logging.info("=== Категория: %s ===", CATEGORIES[cat_key]["name"])
            parser.parse_category(cat_key, limit=args.limit)
        _safe_save(parser, args.output, args.format)
        logging.info("Готово. Сохранено %s товаров в %s", len(parser.products), args.output)
    except KeyboardInterrupt:
        logging.warning("Прервано пользователем")
        if parser.products:
            _safe_save(parser, args.output, args.format)
            logging.info("Сохранены частичные данные: %s товаров", len(parser.products))
        sys.exit(130)
    finally:
        parser.stop()


if __name__ == "__main__":
    main()
