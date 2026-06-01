from dataclasses import dataclass
from pathlib import Path

BASE_URL = "https://www.dns-shop.ru"

# Пермь (из cookies DNS: city_path=perm)
CITY_NAME = "Пермь"
CITY_ID = "a9f47dbf-f564-11de-97f8-00151716f9f5"
CITY_PATH = "perm"
# Cookie current_path для Перми (снят с рабочей сессии DNS)
CURRENT_PATH_COOKIE = (
    "0ade23fd6a439b986198c2aac1213be47601fdc95f22e1ed4bdbc2f5a7d45646a"
    "%3A2%3A%7Bi%3A0%3Bs%3A12%3A%22current_path%22%3Bi%3A1%3Bs%3A109%3A%22"
    "%7B%22city%22%3A%22a9f47dbf-f564-11de-97f8-00151716f9f5%22%2C%22cityName%22%3A%22"
    "%5Cu041f%5Cu0435%5Cu0440%5Cu043c%5Cu044c%22%2C%22method%22%3A%22manual%22%7D%22%3B%7D"
)

PROJECT_DIR = Path(__file__).resolve().parent.parent
BROWSER_PROFILE_DIR = PROJECT_DIR / "browser_profile"
OUTPUT_DIR = PROJECT_DIR / "output"

DEFAULT_DELAY_SEC = 1.5
CATALOG_PAGE_SIZE = 18


@dataclass(frozen=True)
class CategoryConfig:
    key: str
    name: str
    url: str
    subcategory: str | None = None


CATEGORIES: dict[str, CategoryConfig] = {
    "processor": CategoryConfig(
        key="processor",
        name="Процессор",
        url=f"{BASE_URL}/catalog/17a899cd16404e77/processory/",
    ),
    "gpu": CategoryConfig(
        key="gpu",
        name="Видеокарта",
        url=f"{BASE_URL}/catalog/17a89aab16404e77/videokarty/",
    ),
    "ram": CategoryConfig(
        key="ram",
        name="ОЗУ",
        url=f"{BASE_URL}/catalog/17a89a3916404e77/operativnaa-pamat-dimm/",
    ),
    "motherboard": CategoryConfig(
        key="motherboard",
        name="Материнская плата",
        url=f"{BASE_URL}/catalog/17a89a0416404e77/materinskie-platy/",
    ),
    "ssd_sata": CategoryConfig(
        key="ssd_sata",
        name="SSD",
        url=f"{BASE_URL}/catalog/8a9ddfba20724e77/ssd-nakopiteli/",
        subcategory="SATA",
    ),
    "ssd_m2": CategoryConfig(
        key="ssd_m2",
        name="SSD",
        url=f"{BASE_URL}/catalog/dd58148920724e77/ssd-m2-nakopiteli/",
        subcategory="M.2",
    ),
    "hdd": CategoryConfig(
        key="hdd",
        name="HDD",
        url=f"{BASE_URL}/catalog/17a8914916404e77/zestkie-diski-35/",
    ),
    "psu": CategoryConfig(
        key="psu",
        name="Блок питания",
        url=f"{BASE_URL}/catalog/17a89c2216404e77/bloki-pitania/",
    ),
    "case": CategoryConfig(
        key="case",
        name="Корпус",
        url=f"{BASE_URL}/catalog/17a89c5616404e77/korpusa/",
    ),
    "cooler": CategoryConfig(
        key="cooler",
        name="Кулер",
        url=f"{BASE_URL}/catalog/17a9cc2d16404e77/kulery-dla-processorov/",
    ),
}

DEFAULT_CATEGORY_KEYS = list(CATEGORIES.keys())
