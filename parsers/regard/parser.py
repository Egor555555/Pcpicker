"""Парсер regard.ru с использованием Playwright и requests."""

from __future__ import annotations

import csv
import json
import logging
import random
import re
import time
from pathlib import Path
from typing import Any

import requests
from playwright.sync_api import sync_playwright, Page, Browser, BrowserContext

from config import BASE_URL, CATEGORIES, PAGE_SIZE, PERM_CITY_ID, PERM_CITY_NAME
from characteristics import (
    extract_category_fields,
    flatten_characteristics,
    _clean_html,
)

logger = logging.getLogger(__name__)


def _availability(item: dict, html: str = "") -> str:
    """Определить наличие товара в Перми."""
    if html:
        if re.search(r"PriceBlock_inStock[^>]*>\s*В наличии", html):
            return "В наличии"
        if re.search(r"PriceBlock_preorder|Предзаказ|Под заказ", html, re.I):
            return "Под заказ"
        if re.search(r"PriceBlock_outOfStock|outOfStock[^>]*>\s*Нет в наличии", html, re.I):
            return "Нет в наличии"

    if item.get("show_flag", 1) != 1:
        return "Нет в наличии"
    if item.get("preorder"):
        return "Под заказ"
    return "В наличии"


def _product_url(item: dict) -> str:
    pid = item.get("id")
    seo = item.get("seo_url", "")
    if pid and seo:
        return f"{BASE_URL}/product/{pid}/{seo}"
    return ""


class RegardParser:
    def __init__(
        self,
        city_id: int = PERM_CITY_ID,
        city_name: str = PERM_CITY_NAME,
        headless: bool = True,
        delay: float = 1.2,
        max_retries: int = 5,
        save_every: int = 25,
        output_dir: str = "output",
    ):
        self.city_id = city_id
        self.city_name = city_name
        self.headless = headless
        self.delay = delay
        self.max_retries = max_retries
        self.save_every = save_every
        self.output_dir = output_dir
        self.products: list[dict[str, Any]] = []
        self._consecutive_errors = 0
        self._playwright = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._session: requests.Session | None = None

    def start(self):
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=self.headless)
        self._context = self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            locale="ru-RU",
        )
        self._context.add_cookies([
            {
                "name": "cookieTownId",
                "value": str(self.city_id),
                "domain": ".regard.ru",
                "path": "/",
            },
            {
                "name": "city_id",
                "value": str(self.city_id),
                "domain": ".regard.ru",
                "path": "/",
            },
        ])
        self._page = self._context.new_page()
        self._page.goto(f"{BASE_URL}/", wait_until="domcontentloaded", timeout=60000)
        self._init_requests_session()
        logger.info("Сессия запущена, город: %s (id=%s)", self.city_name, self.city_id)

    def _init_requests_session(self):
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "ru-RU,ru;q=0.9",
        })
        for c in self._context.cookies():
            domain = c.get("domain") or ".regard.ru"
            self._session.cookies.set(c["name"], c["value"], domain=domain)

    def stop(self):
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()
        self._browser = None
        self._context = None
        self._page = None
        self._playwright = None

    def _fetch_listing_api(self, list_id: str, start: int, length: int) -> dict:
        """Запрос листинга через API в контексте браузера."""
        assert self._page is not None
        return self._page.evaluate(
            """async ({list_id, start, length}) => {
                const r = await fetch('/api/site/goods/list', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        start,
                        length,
                        scope: {byCategory: String(list_id), orderByPopularity: 'desc'},
                    }),
                });
                if (!r.ok) throw new Error('API ' + r.status);
                return await r.json();
            }""",
            {"list_id": list_id, "start": start, "length": length},
        )

    def _fetch_listing_pages(self, url: str, list_id: str, limit: int = 0) -> list[dict]:
        """Собрать товары из листинга (API для catalog, пагинация для receipt)."""
        assert self._page is not None
        cat_cfg = None
        for cfg in CATEGORIES.values():
            if cfg["list_id"] == list_id:
                cat_cfg = cfg
                break

        items: list[dict] = []
        seen_ids: set[int] = set()

        if cat_cfg and cat_cfg["type"] == "catalog":
            start = 0
            total = None
            while True:
                data = self._fetch_listing_api(list_id, start, PAGE_SIZE)
                batch = data.get("data") or []
                if total is None:
                    total = data.get("recordsFiltered", 0)
                    logger.info("  товаров в категории: %s", total)
                for it in batch:
                    pid = it.get("id")
                    if pid and pid not in seen_ids:
                        seen_ids.add(pid)
                        items.append(it)
                        if limit and len(items) >= limit:
                            return items
                start += PAGE_SIZE
                if start >= total or not batch:
                    break
                time.sleep(0.3)
        else:
            # Receipt / подборки — пагинация через URL и __NEXT_DATA__
            # На regard: 1-я страница без ?page, 2-я — ?page=2, 3-я — ?page=3 (не ?page=1!)
            page_index = 0
            total = None
            while True:
                page_url = self._receipt_page_url(url, page_index)
                self._page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
                time.sleep(0.5)
                batch = self._extract_listing_current_page(list_id)
                if not batch and page_index > 0:
                    break
                if total is None:
                    total = self._get_records_filtered(list_id)
                    logger.info("  товаров в подборке: %s", total)
                added = 0
                for it in batch:
                    pid = it.get("id")
                    if pid and pid not in seen_ids:
                        seen_ids.add(pid)
                        items.append(it)
                        added += 1
                        if limit and len(items) >= limit:
                            return items
                logger.info(
                    "  страница %s (%s): +%s (всего %s/%s)",
                    page_index,
                    page_url.split("?")[-1] if "?" in page_url else "1",
                    added,
                    len(items),
                    total,
                )
                if total and len(items) >= total:
                    break
                if added == 0:
                    break
                page_index += 1
                time.sleep(0.3)

        return items

    @staticmethod
    def _receipt_page_url(url: str, page_index: int) -> str:
        """URL страницы подборки (regard: вторая страница = ?page=2)."""
        base = f"{BASE_URL}{url}"
        if page_index <= 0:
            return base
        return f"{base}?page={page_index + 1}"

    def _extract_listing_current_page(self, list_id: str) -> list[dict]:
        """Только товары с текущей страницы листинга (не все pages из SSR)."""
        assert self._page is not None
        return self._page.evaluate(
            """(list_id) => {
                const el = document.getElementById('__NEXT_DATA__');
                if (!el) return [];
                const listing = JSON.parse(el.textContent).props.initialState.listing?.data?.[list_id];
                if (!listing?.pages) return [];
                const pageKey = String(listing.pageIndex ?? 0);
                return listing.pages[pageKey]?.data || [];
            }""",
            list_id,
        )

    def _get_records_filtered(self, list_id: str) -> int:
        assert self._page is not None
        return self._page.evaluate(
            """(list_id) => {
                const el = document.getElementById('__NEXT_DATA__');
                if (!el) return 0;
                const listing = JSON.parse(el.textContent).props.initialState.listing?.data?.[list_id];
                return listing?.recordsFiltered || 0;
            }""",
            list_id,
        ) or 0

    def _parse_product_html(self, html: str) -> dict | None:
        m = re.search(
            r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',
            html,
            re.DOTALL,
        )
        if not m:
            return None
        data = json.loads(m.group(1))
        prod = data.get("props", {}).get("initialState", {}).get("product", {}).get("data")
        if prod:
            prod["_html"] = html
        return prod

    def _fetch_product_via_browser(self, url: str) -> dict | None:
        assert self._page is not None
        try:
            self._page.goto(url, wait_until="domcontentloaded", timeout=60000)
            time.sleep(0.8)
            html = self._page.content()
            return self._parse_product_html(html)
        except Exception as e:
            logger.warning("Браузер не загрузил %s: %s", url, e)
            return None

    def _fetch_product_details(self, item: dict) -> dict | None:
        url = _product_url(item)
        if not url or not self._session:
            return None

        wait_seconds = [5, 15, 30, 60, 90]
        last_error: Exception | None = None

        for attempt in range(self.max_retries):
            try:
                r = self._session.get(url, timeout=45)
                if r.status_code == 429:
                    raise requests.HTTPError("429 Too Many Requests", response=r)
                r.raise_for_status()
                self._consecutive_errors = 0
                return self._parse_product_html(r.text)
            except requests.HTTPError as e:
                last_error = e
                if e.response is not None and e.response.status_code == 429:
                    pause = wait_seconds[min(attempt, len(wait_seconds) - 1)]
                    pause += random.uniform(0, pause * 0.3)
                    logger.warning(
                        "429 для %s — пауза %.0f с (попытка %s/%s)",
                        item.get("id"),
                        pause,
                        attempt + 1,
                        self.max_retries,
                    )
                    time.sleep(pause)
                    self.delay = min(self.delay * 1.2, 5.0)
                    continue
                logger.warning("Ошибка загрузки %s: %s", url, e)
                break
            except requests.RequestException as e:
                last_error = e
                logger.warning("Ошибка загрузки %s: %s", url, e)
                time.sleep(wait_seconds[min(attempt, len(wait_seconds) - 1)])
                continue

        self._consecutive_errors += 1
        if self._consecutive_errors >= 3:
            logger.info(
                "Много ошибок подряд — загрузка через браузер: %s",
                item.get("id"),
            )
            prod = self._fetch_product_via_browser(url)
            if prod:
                self._consecutive_errors = 0
            return prod

        if last_error:
            logger.warning(
                "Пропуск деталей %s после %s попыток: %s",
                item.get("id"),
                self.max_retries,
                last_error,
            )
        return None

    def _sleep_between_products(self):
        pause = self.delay + random.uniform(0, self.delay * 0.5)
        time.sleep(pause)

    def parse_category(self, category_key: str, limit: int = 0):
        cfg = CATEGORIES[category_key]
        list_id = cfg["list_id"]
        url = cfg["url"]

        logger.info("Загрузка листинга: %s", cfg["name"])
        listing_items = self._fetch_listing_pages(url, list_id, limit=limit)
        logger.info("  найдено позиций: %s", len(listing_items))

        for i, item in enumerate(listing_items, 1):
            pid = item.get("id")
            logger.info("  [%s/%s] id=%s %s", i, len(listing_items), pid, item.get("title", "")[:50])
            details = self._fetch_product_details(item)
            record = self._build_record(category_key, cfg["name"], item, details)
            self.products.append(record)
            self._sleep_between_products()

            if self.save_every and len(self.products) % self.save_every == 0:
                logger.info("  промежуточное сохранение (%s товаров)...", len(self.products))
                self.save(self.output_dir, fmt="both")

    def _build_record(
        self,
        category_key: str,
        category_name: str,
        listing_item: dict,
        details: dict | None,
    ) -> dict[str, Any]:
        prod = details or listing_item
        html = ""
        if isinstance(prod, dict):
            html = prod.pop("_html", "") or ""

        name = prod.get("full_title") or prod.get("title") or listing_item.get("title", "")
        price = prod.get("price") or listing_item.get("price")
        description = _clean_html(prod.get("postscript") or prod.get("rich_content", {}).get("content", ""))
        if not description and prod.get("brief"):
            description = _clean_html(prod.get("brief"))

        all_chars = flatten_characteristics(prod.get("characteristics"))
        spec_fields = extract_category_fields(category_key, prod)

        record: dict[str, Any] = {
            "категория": category_name,
            "наименование": name,
            "цена": price,
            "есть_в_наличии": _availability(prod, html),
            "ссылка": _product_url(prod) or _product_url(listing_item),
            "описание": description,
            "характеристики": json.dumps(all_chars, ensure_ascii=False),
            "город": self.city_name,
            "id_товара": prod.get("id") or listing_item.get("id"),
        }
        record.update(spec_fields)
        return record

    @staticmethod
    def _write_file_safe(path: Path, write_fn) -> Path:
        """Запись через временный файл; при блокировке — резервное имя."""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        try:
            write_fn(tmp)
            try:
                tmp.replace(path)
                return path
            except OSError:
                backup = path.with_stem(path.stem + "_backup")
                tmp.replace(backup)
                logger.warning(
                    "Файл занят (откройте Excel?): сохранено как %s",
                    backup.name,
                )
                return backup
        except PermissionError:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            alt = path.with_stem(f"{path.stem}_{stamp}")
            write_fn(alt)
            logger.warning(
                "Нет доступа к %s (закройте файл в Excel). Сохранено: %s",
                path.name,
                alt.name,
            )
            return alt

    def save(self, output_dir: str | None = None, fmt: str = "both"):
        out = Path(output_dir or self.output_dir)
        out.mkdir(parents=True, exist_ok=True)

        if not self.products:
            logger.warning("Нет данных для сохранения")
            return

        fieldnames: list[str] = []
        seen: set[str] = set()
        for row in self.products:
            for k in row:
                if k not in seen:
                    seen.add(k)
                    fieldnames.append(k)

        if fmt in ("json", "both"):
            json_path = out / "regard_perm.json"

            def write_json(p: Path):
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(self.products, f, ensure_ascii=False, indent=2)

            saved = self._write_file_safe(json_path, write_json)
            logger.info("JSON: %s", saved)

        if fmt in ("csv", "both"):
            csv_path = out / "regard_perm.csv"

            def write_csv(p: Path):
                with open(p, "w", encoding="utf-8-sig", newline="") as f:
                    writer = csv.DictWriter(
                        f, fieldnames=fieldnames, extrasaction="ignore"
                    )
                    writer.writeheader()
                    writer.writerows(self.products)

            saved = self._write_file_safe(csv_path, write_csv)
            logger.info("CSV: %s", saved)
