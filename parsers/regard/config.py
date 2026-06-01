"""Конфигурация категорий regard.ru."""

BASE_URL = "https://www.regard.ru"

# ID города Пермь
PERM_CITY_ID = 248
PERM_CITY_NAME = "Пермь"

# Категории: ключ -> настройки
# type: catalog (byCategory) | receipt (подборка, ID из URL)
CATEGORIES = {
    "processor": {
        "name": "Процессор",
        "url": "/catalog/1001/processory",
        "list_id": "1001",
        "type": "catalog",
    },
    "gpu": {
        "name": "Видеокарта",
        "url": "/catalog/1013/videokarty",
        "list_id": "1013",
        "type": "catalog",
    },
    "motherboard": {
        "name": "Материнская плата",
        "url": "/catalog/1000/materinskie-platy",
        "list_id": "1000",
        "type": "catalog",
    },
    "ram": {
        "name": "ОЗУ",
        "url": "/catalog/1010/operativnaya-pamyat",
        "list_id": "1010",
        "type": "catalog",
    },
    "case": {
        "name": "Корпус",
        "url": "/catalog/1032/korpusa",
        "list_id": "1032",
        "type": "catalog",
    },
    "psu": {
        "name": "Блок питания",
        "url": "/catalog/1225/bloki-pitaniya",
        "list_id": "1225",
        "type": "catalog",
    },
    "ssd_m2": {
        "name": "SSD M.2",
        "url": "/reciept/211059/nakopiteli-ssd-m2",
        "list_id": "211059",
        "type": "receipt",
    },
    "ssd_sata": {
        "name": "SSD SATA",
        "url": "/reciept/38445/nakopiteli-ssd-sata-iii",
        "list_id": "38445",
        "type": "receipt",
    },
    "hdd": {
        "name": "HDD",
        "url": "/reciept/1826/zestkie-diski-hdd-35",
        "list_id": "1826",
        "type": "receipt",
    },
    "cooler": {
        "name": "Кулер",
        "url": "/catalog/5162/kulery-dlya-processorov",
        "list_id": "5162",
        "type": "catalog",
    },
}

# Размер страницы в API листинга
PAGE_SIZE = 24

# Базовые поля выгрузки
BASE_FIELDS = [
    "категория",
    "наименование",
    "цена",
    "есть_в_наличии",
    "ссылка",
    "описание",
    "характеристики",
]
