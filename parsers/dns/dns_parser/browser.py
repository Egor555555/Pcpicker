from __future__ import annotations

from pathlib import Path

from playwright.async_api import BrowserContext, Page, async_playwright

from .config import (
    BROWSER_PROFILE_DIR,
    CITY_PATH,
    CURRENT_PATH_COOKIE,
)


class DnsBrowser:
    """Браузер Playwright с профилем Edge для обхода Qrator."""

    def __init__(
        self,
        profile_dir: Path | None = None,
        headless: bool = False,
        channel: str = "msedge",
    ):
        self.profile_dir = profile_dir or BROWSER_PROFILE_DIR
        self.headless = headless
        self.channel = channel
        self._playwright = None
        self._context: BrowserContext | None = None

    async def __aenter__(self) -> "DnsBrowser":
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = await async_playwright().start()
        self._context = await self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(self.profile_dir),
            channel=self.channel,
            headless=self.headless,
            locale="ru-RU",
            viewport={"width": 1920, "height": 1080},
            args=["--disable-blink-features=AutomationControlled"],
        )
        await self._ensure_perm_city()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._context:
            await self._context.close()
        if self._playwright:
            await self._playwright.stop()

    @property
    def context(self) -> BrowserContext:
        if not self._context:
            raise RuntimeError("Браузер не запущен")
        return self._context

    async def new_page(self) -> Page:
        page = self.context.pages[0] if self.context.pages else await self.context.new_page()
        return page

    async def _ensure_perm_city(self) -> None:
        cookies = await self.context.cookies("https://www.dns-shop.ru")
        names = {c["name"] for c in cookies}
        await self.context.add_cookies(
            [
                {
                    "name": "city_path",
                    "value": CITY_PATH,
                    "domain": ".dns-shop.ru",
                    "path": "/",
                },
                {
                    "name": "current_path",
                    "value": CURRENT_PATH_COOKIE,
                    "domain": ".dns-shop.ru",
                    "path": "/",
                },
            ]
        )
