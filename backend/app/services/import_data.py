"""
Import parsed data from DNS and Regard parsers into the database.

Clears existing component data and imports fresh data from parser JSON output.
Also runs the parsers themselves if needed.

Usage:
    python -m app.services.import_data
    python -m app.services.import_data --skip-parsers
"""

import argparse
import json
import logging
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.database import SessionLocal, engine, Base
from app.models import (
    Category, Manufacturer, Store, Component,
    Characteristic, ComponentCharacteristic, Price,
    BuildItem, Build,
)

logger = logging.getLogger(__name__)

# --- Пути ---
# В Docker через volume mount ./parsers:/parsers
DOCKER_DNS_DIR = Path("/parsers/dns")
DOCKER_REGARD_DIR = Path("/parsers/regard")
DNS_PARSER_DIR = DOCKER_DNS_DIR
REGARD_PARSER_DIR = DOCKER_REGARD_DIR
DNS_OUTPUT = DOCKER_DNS_DIR / "output" / "dns_components.json"
REGARD_OUTPUT = DOCKER_REGARD_DIR / "output" / "regard_perm.json"
# На хосте (вне Docker) — папки рядом с проектом
HOST_DNS_DIR = Path(__file__).resolve().parent.parent.parent.parent.parent / "парсер dns"
HOST_REGARD_DIR = Path(__file__).resolve().parent.parent.parent.parent.parent / "парсер regard"
HOST_DNS_OUTPUT = HOST_DNS_DIR / "output" / "dns_components.json"
HOST_REGARD_OUTPUT = HOST_REGARD_DIR / "output" / "regard_perm.json"

# --- Маппинг категорий: русское имя из парсера -> английское имя в бэкенде ---
CATEGORY_MAP: Dict[str, str] = {
    "Процессор": "CPU",
    "Видеокарта": "GPU",
    "ОЗУ": "RAM",
    "Материнская плата": "Motherboard",
    "SSD": "SSD",
    "SSD M.2": "SSD",
    "SSD SATA": "SSD",
    "HDD": "HDD",
    "Блок питания": "Power Supply",
    "Корпус": "Case",
    "Кулер": "CPU Cooler",
}

STORE_MAP: Dict[str, Tuple[str, str]] = {
    "dns": ("DNS", "https://www.dns-shop.ru"),
    "regard": ("Regard", "https://www.regard.ru"),
}

# --- Маппинг характеристик: русское поле (из парсера) -> английское имя в бэкенде ---
CHAR_MAP: Dict[str, Dict[str, str]] = {
    "CPU": {
        "сокет": "socket",
        "количество_ядер": "cores",
        "количество_потоков": "threads",
        "базовая_частота_мгц": "base_clock",
        "tdp_вт": "tdp_w",
        "тип_памяти": "supported_ram",
        "встроенная_графика": "integrated_graphics",
        "техпроцесс_нм": "process_nm",
    },
    "GPU": {
        "длина_мм": "gpu_length_mm",
        "tdp_вт": "tdp_w",
        "объем_видеопамяти_гб": "vram_gb",
        "тип_видеопамяти": "vram_type",
        "версия_pcie": "pcie_version",
        "разъемы_доп_питания": "power_connectors",
        "частота_ядра_мгц": "core_clock_mhz",
    },
    "Motherboard": {
        "сокет": "supported_socket",
        "чипсет": "chipset",
        "тип_памяти": "ram_type",
        "форм_фактор": "form_factor",
        "слотов_озу": "ram_slots",
        "портов_sata": "sata_ports",
        "поддержка_pcie": "pcie_support",
    },
    "RAM": {
        "тип_памяти": "type",
        "частота_мгц": "speed_mhz",
        "объем_модуля_гб": "module_size_gb",
        "количество_модулей": "module_count",
    },
    "Power Supply": {
        "мощность_вт": "power_w",
        "форм_фактор": "form_factor",
        "сертификат": "efficiency",
    },
    "Case": {
        "форм_факторы_плат": "supported_mobo_form_factors",
        "макс_длина_видеокарты_мм": "max_gpu_length_mm",
        "форм_факторы_бп": "supported_psu_form_factors",
        "отсеки_3_5": "drive_bays_35",
        "отсеки_2_5": "drive_bays_25",
        "макс_высота_кулера_мм": "max_cooler_height_mm",
    },
    "SSD": {
        "интерфейс": "interface",
        "форм_фактор": "form_factor",
        "объем_гб": "capacity_gb",
        "скорость_чтения_мбс": "read_speed",
        "скорость_записи_мбс": "write_speed",
    },
    "HDD": {
        "интерфейс": "interface",
        "объем_тб": "capacity_tb",
        "скорость_вращения": "rpm",
        "объем_кэш_мб": "cache_mb",
        "кэш_мб": "cache_mb",
    },
    "CPU Cooler": {
        "поддерживаемые_сокеты": "supported_sockets",
        "tdp_вт": "tdp_w",
        "высота_мм": "height_mm",
    },
}

CHAR_DISPLAY_NAMES: Dict[str, str] = {
    "socket": "Сокет",
    "supported_socket": "Поддерживаемый сокет",
    "cores": "Ядра",
    "threads": "Потоки",
    "base_clock": "Базовая частота (МГц)",
    "boost_clock": "Частота в турбо (МГц)",
    "tdp_w": "TDP (Вт)",
    "supported_ram": "Поддерживаемая RAM",
    "ram_type": "Тип RAM",
    "ram_slots": "Слоты RAM",
    "max_ram": "Макс. RAM (ГБ)",
    "form_factor": "Форм-фактор",
    "capacity_gb": "Объём (ГБ)",
    "speed_mhz": "Частота (МГц)",
    "memory_type": "Тип памяти",
    "vram_gb": "Видеопамять (ГБ)",
    "vram_type": "Тип видеопамяти",
    "gpu_length_mm": "Длина (мм)",
    "max_gpu_length_mm": "Макс. длина GPU (мм)",
    "power_w": "Мощность (Вт)",
    "efficiency": "Сертификат",
    "height_mm": "Высота (мм)",
    "interface": "Интерфейс",
    "read_speed": "Чтение (МБ/с)",
    "write_speed": "Запись (МБ/с)",
    "integrated_graphics": "Встроенная графика",
    "process_nm": "Техпроцесс (нм)",
    "pcie_version": "Версия PCIe",
    "power_connectors": "Разъёмы питания",
    "core_clock_mhz": "Частота ядра (МГц)",
    "chipset": "Чипсет",
    "sata_ports": "Порты SATA",
    "pcie_support": "Поддержка PCIe",
    "module_size_gb": "Объём модуля (ГБ)",
    "module_count": "Количество модулей",
    "supported_mobo_form_factors": "Поддерживаемые форм-факторы плат",
    "supported_psu_form_factors": "Поддерживаемые форм-факторы БП",
    "drive_bays_35": "Отсеки 3.5\"",
    "drive_bays_25": "Отсеки 2.5\"",
    "max_cooler_height_mm": "Макс. высота кулера (мм)",
    "capacity_tb": "Объём (ТБ)",
    "rpm": "Скорость вращения (об/мин)",
    "cache_mb": "Кэш (МБ)",
    "supported_sockets": "Поддерживаемые сокеты",
    "type": "Тип",
    "wifi": "Wi-Fi",
}

MANUFACTURER_KEYWORDS: List[Tuple[str, str]] = [
    ("amd", "AMD"), ("ryzen", "AMD"),
    ("intel", "Intel"), ("core i", "Intel"), ("core ultra", "Intel"),
    ("nvidia", "NVIDIA"), ("geforce", "NVIDIA"), ("rtx", "NVIDIA"), ("gtx", "NVIDIA"),
    ("asus", "ASUS"),
    ("msi", "MSI"),
    ("gigabyte", "Gigabyte"),
    ("corsair", "Corsair"),
    ("kingston", "Kingston"),
    ("samsung", "Samsung"),
    ("wd ", "WD"), ("western digital", "WD"),
    ("seasonic", "Seasonic"),
    ("deepcool", "Deepcool"),
    ("fractal", "Fractal Design"),
    ("zalman", "Zalman"),
    ("zotac", "Zotac"),
    ("noctua", "Noctua"),
    ("id-cooling", "ID-COOLING"),
    ("g.skill", "G.Skill"),
    ("be quiet", "be quiet!"),
    ("cougar", "Cougar"),
    ("chieftec", "Chieftec"),
    ("aero", "AeroCool"),
    ("thermaltake", "Thermaltake"),
    ("cooler master", "Cooler Master"),
    ("silverstone", "SilverStone"),
    ("adata", "ADATA"),
    ("hynix", "SK hynix"),
    ("micron", "Micron"),
    ("crucial", "Crucial"),
    ("seagate", "Seagate"),
    ("toshiba", "Toshiba"),
    ("transcend", "Transcend"),
    ("team group", "Team Group"),
    ("patriot", "Patriot"),
    ("palit", "Palit"),
    ("gainward", "Gainward"),
    ("inno3d", "INNO3D"),
    ("colorful", "Colorful"),
    ("pny", "PNY"),
    ("lga ", "Intel"),
]


def detect_manufacturer(name: str) -> str:
    name_lower = name.lower()
    for keyword, mfr in MANUFACTURER_KEYWORDS:
        if keyword in name_lower:
            return mfr
    return "Unknown"


def normalize_category(cat_name: str) -> str:
    return CATEGORY_MAP.get(cat_name, cat_name)


def detect_store(url: str) -> str:
    url_lower = url.lower()
    for key, (name, _) in STORE_MAP.items():
        if key in url_lower:
            return name
    return "Unknown"


def generate_sku(store: str, name: str, category: str) -> str:
    prefix = store[:2].upper()
    clean = re.sub(r"[^\w]", "", name)[:40].upper()
    return f"{prefix}-{clean}"


def parse_dns_in_stock(val) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return "нет" not in val.lower() and "под заказ" not in val.lower()
    return False


def parse_regard_in_stock(val) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.lower() in ("в наличии", "есть", "true")
    return False


def _resolve_paths(dns_path: Optional[Path], regard_path: Optional[Path]) -> Tuple[Path, Path]:
    if dns_path is None:
        if DNS_OUTPUT.exists():
            dns_path = DNS_OUTPUT
        elif HOST_DNS_OUTPUT.exists():
            dns_path = HOST_DNS_OUTPUT
        else:
            dns_path = DNS_OUTPUT
    if regard_path is None:
        if REGARD_OUTPUT.exists():
            regard_path = REGARD_OUTPUT
        elif HOST_REGARD_OUTPUT.exists():
            regard_path = HOST_REGARD_OUTPUT
        else:
            regard_path = REGARD_OUTPUT
    return dns_path, regard_path


def read_dns_products(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        logger.warning("DNS JSON not found: %s", path)
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    logger.info("DNS: loaded %d products from %s", len(data), path)
    return data


def read_regard_products(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        logger.warning("Regard JSON not found: %s", path)
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    logger.info("Regard: loaded %d products from %s", len(data), path)
    return data


def _ensure_char(db: Session, eng_name: str) -> Characteristic:
    char = db.query(Characteristic).filter(Characteristic.name == eng_name).first()
    if not char:
        char = Characteristic(name=eng_name, unit="")
        db.add(char)
        db.flush()
    return char


def _ensure_category(db: Session, name: str) -> Category:
    cat = db.query(Category).filter(Category.name == name).first()
    if not cat:
        cat = Category(name=name)
        db.add(cat)
        db.flush()
    return cat


def _ensure_manufacturer(db: Session, name: str) -> Manufacturer:
    mfr = db.query(Manufacturer).filter(Manufacturer.name == name).first()
    if not mfr:
        mfr = Manufacturer(name=name)
        db.add(mfr)
        db.flush()
    return mfr


def _ensure_store(db: Session, name: str, url: str) -> Store:
    store = db.query(Store).filter(Store.name == name).first()
    if not store:
        store = Store(name=name, url=url)
        db.add(store)
        db.flush()
    return store


def import_product(
    db: Session,
    record: Dict[str, Any],
    store_name: str,
    eng_category: str,
) -> Optional[int]:
    name = record.get("наименование") or ""
    if not name:
        return None

    price_val = record.get("цена")
    if price_val is None:
        return None
    try:
        price_val = float(price_val)
    except (ValueError, TypeError):
        return None

    url = record.get("ссылка") or ""

    mfr_name = detect_manufacturer(name)
    sku = generate_sku(store_name, name, eng_category)

    manufacturer = _ensure_manufacturer(db, mfr_name)
    category = _ensure_category(db, eng_category)
    store = _ensure_store(db, store_name, STORE_MAP.get(store_name.lower(), ("Unknown", ""))[1])

    component = db.query(Component).filter(Component.sku == sku).first()
    if not component:
        component = Component(
            sku=sku,
            name=name,
            manufacturer_id=manufacturer.id,
            category_id=category.id,
            performance_score=0.0,
        )
        db.add(component)
        db.flush()

    today = date.today()
    existing_price = (
        db.query(Price)
        .filter(
            Price.component_id == component.id,
            Price.store_id == store.id,
            Price.price_date == today,
        )
        .first()
    )

    in_stock = record.get("в_наличии", record.get("есть_в_наличии", True))
    if isinstance(in_stock, str):
        in_stock = parse_regard_in_stock(in_stock) if store_name == "Regard" else parse_dns_in_stock(in_stock)

    if existing_price:
        existing_price.price = price_val
        existing_price.in_stock = in_stock
        existing_price.product_url = url
    else:
        db.add(Price(
            component_id=component.id,
            store_id=store.id,
            price=price_val,
            in_stock=in_stock,
            product_url=url,
            price_date=today,
        ))
    db.flush()

    char_mapping = CHAR_MAP.get(eng_category, {})
    for parser_field, eng_field in char_mapping.items():
        value = record.get(parser_field)
        if value is None or value == "" or value == "None":
            continue
        value_str = str(value).strip()
        if not value_str:
            continue

        char = _ensure_char(db, eng_field)

        existing_cc = (
            db.query(ComponentCharacteristic)
            .filter(
                ComponentCharacteristic.component_id == component.id,
                ComponentCharacteristic.characteristic_id == char.id,
            )
            .first()
        )
        if existing_cc:
            existing_cc.value = value_str
        else:
            db.add(ComponentCharacteristic(
                component_id=component.id,
                characteristic_id=char.id,
                value=value_str,
            ))

    return component.id


def clear_data(db: Session):
    logger.info("Clearing existing component data...")
    db.query(BuildItem).delete()
    db.query(Build).delete()
    db.query(ComponentCharacteristic).delete()
    db.query(Price).delete()
    db.query(Component).delete()
    db.commit()
    logger.info("Old component data cleared.")


def _parser_dir() -> Path:
    """Возвращает корневую папку парсеров (Docker или хост)."""
    if DOCKER_DNS_DIR.exists():
        return DOCKER_DNS_DIR.parent
    return Path(__file__).resolve().parent.parent.parent.parent.parent


def run_parsers():
    base = _parser_dir()
    dns_dir = base / "dns"
    regard_dir = base / "regard"

    logger.info("Running DNS parser...")
    try:
        subprocess.run(
            [sys.executable, "main.py", "--catalog-only", "--formats", "json"],
            cwd=str(dns_dir),
            check=True,
            capture_output=True,
            timeout=600,
        )
        logger.info("DNS parser completed.")
    except subprocess.TimeoutExpired:
        logger.error("DNS parser timed out")
    except subprocess.CalledProcessError as e:
        logger.error("DNS parser failed: %s", e.stderr.decode("utf-8", errors="replace")[:500])

    logger.info("Running Regard parser...")
    try:
        subprocess.run(
            [sys.executable, "main.py", "--format", "json", "--limit", "0"],
            cwd=str(regard_dir),
            check=True,
            capture_output=True,
            timeout=600,
        )
        logger.info("Regard parser completed.")
    except subprocess.TimeoutExpired:
        logger.error("Regard parser timed out")
    except subprocess.CalledProcessError as e:
        logger.error("Regard parser failed: %s", e.stderr.decode("utf-8", errors="replace")[:500])


def import_all(dns_products: List[Dict], regard_products: List[Dict], db: Session) -> int:
    total = 0
    errors = 0

    for record in dns_products:
        eng_cat = normalize_category(record.get("категория", ""))
        try:
            with db.begin_nested():
                cid = import_product(db, record, "DNS", eng_cat)
            if cid:
                total += 1
        except Exception as e:
            logger.error("DNS import error: %s - %s", record.get("наименование", "?"), e)
            errors += 1

    for record in regard_products:
        eng_cat = normalize_category(record.get("категория", ""))
        try:
            with db.begin_nested():
                cid = import_product(db, record, "Regard", eng_cat)
            if cid:
                total += 1
        except Exception as e:
            logger.error("Regard import error: %s - %s", record.get("наименование", "?"), e)
            errors += 1

    db.commit()
    logger.info("Imported %d products (%d errors)", total, errors)
    return total


def main():
    parser = argparse.ArgumentParser(description="Import parsed data into database")
    parser.add_argument("--skip-parsers", action="store_true", help="Skip running parsers, use existing JSON files")
    parser.add_argument("--dns-json", type=str, default=None, help="Path to DNS JSON file")
    parser.add_argument("--regard-json", type=str, default=None, help="Path to Regard JSON file")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    if not args.skip_parsers:
        run_parsers()

    dns_path, regard_path = _resolve_paths(
        Path(args.dns_json) if args.dns_json else None,
        Path(args.regard_json) if args.regard_json else None,
    )

    dns_products = read_dns_products(dns_path)
    regard_products = read_regard_products(regard_path)

    if not dns_products and not regard_products:
        logger.error("No products loaded from either parser. Nothing to import.")
        sys.exit(1)

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        clear_data(db)
        total = import_all(dns_products, regard_products, db)
        logger.info("Successfully imported %d products", total)
    except Exception as e:
        db.rollback()
        logger.error("Import failed: %s", e)
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
