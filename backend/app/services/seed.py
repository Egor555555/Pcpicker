"""
Seed script to populate the database with sample PC components.
Run: python -m app.services.seed
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.core.database import SessionLocal, engine, Base
from app.models import (
    User, Category, Manufacturer, Component,
    Characteristic, ComponentCharacteristic, Store, Price
)
from app.core.security import hash_password
from datetime import date


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # Категории
        categories_data = [
            ("CPU", "Процессоры"),
            ("CPU Cooler", "Кулеры для процессора"),
            ("Motherboard", "Материнские платы"),
            ("RAM", "Оперативная память"),
            ("GPU", "Видеокарты"),
            ("SSD", "SSD накопители"),
            ("HDD", "HDD накопители"),
            ("Power Supply", "Блоки питания"),
            ("Case", "Корпуса"),
        ]
        categories = {}
        for name, desc in categories_data:
            cat = db.query(Category).filter(Category.name == name).first()
            if not cat:
                cat = Category(name=name, description=desc)
                db.add(cat)
                db.flush()
            categories[name] = cat

        # Производители
        mfrs_data = [
            ("AMD", "США"), ("Intel", "США"), ("NVIDIA", "США"),
            ("ASUS", "Тайвань"), ("MSI", "Тайвань"), ("Gigabyte", "Тайвань"),
            ("Corsair", "США"), ("Kingston", "США"), ("Samsung", "Южная Корея"),
            ("WD", "США"), ("Seasonic", "Тайвань"), ("Deepcool", "Китай"),
            ("Fractal Design", "Швеция"), ("Zotac", "Гонконг"),
            ("Noctua", "Австрия"), ("ID-COOLING", "Китай"), ("G.Skill", "Тайвань"),
        ]
        manufacturers = {}
        for name, country in mfrs_data:
            mfr = db.query(Manufacturer).filter(Manufacturer.name == name).first()
            if not mfr:
                mfr = Manufacturer(name=name, country=country)
                db.add(mfr)
                db.flush()
            manufacturers[name] = mfr

        # Магазины
        stores_data = [
            ("DNS", "https://dns-shop.ru"),
            ("Citilink", "https://citilink.ru"),
            ("Regard", "https://regard.ru"),
        ]
        stores = {}
        for name, url in stores_data:
            store = db.query(Store).filter(Store.name == name).first()
            if not store:
                store = Store(name=name, url=url)
                db.add(store)
                db.flush()
            stores[name] = store

        # Определения характеристик
        char_defs = {
            "socket": "Сокет",
            "supported_socket": "Поддерживаемый сокет",
            "cores": "Ядра",
            "threads": "Потоки",
            "base_clock": "Базовая частота",
            "boost_clock": "Частота в турбо",
            "tdp_w": "TDP",
            "supported_ram": "Поддерживаемая RAM",
            "ram_type": "Тип RAM",
            "ram_slots": "Слоты RAM",
            "max_ram": "Макс. RAM",
            "wifi": "Wi-Fi",
            "form_factor": "Форм-фактор",
            "capacity_gb": "Объём",
            "speed_mhz": "Частота",
            "memory_type": "Тип памяти",
            "vram_gb": "Видеопамять",
            "gpu_length_mm": "Длина",
            "max_gpu_length_mm": "Макс. длина GPU",
            "power_w": "Мощность",
            "efficiency": "Сертификат",
            "fan_size": "Размер вентилятора",
            "height_mm": "Высота",
            "connector": "Разъём",
            "max_drives": "Макс. накопителей",
            "interface": "Интерфейс",
            "read_speed": "Чтение",
            "write_speed": "Запись",
            "type": "Тип",
        }
        char_objects = {}
        for key, name in char_defs.items():
            char = db.query(Characteristic).filter(Characteristic.name == name).first()
            if not char:
                unit = "W" if "tdp" in key or "power" in key else \
                       "МГц" if "clock" in key or "speed" in key or "mhz" in key else \
                       "ГБ" if "gb" in key or "ram" in key.lower() else \
                       "мм" if "mm" in key else None
                char = Characteristic(name=name, unit=unit)
                db.add(char)
                db.flush()
            char_objects[key] = char

        # Данные компонентов
        components_data = [
            # Процессоры
            {
                "sku": "AMD-R5-5600X", "name": "AMD Ryzen 5 5600X",
                "mfr": "AMD", "cat": "CPU", "score": 75,
                "chars": {"socket": "AM4", "cores": "6", "threads": "12", "base_clock": "3700", "boost_clock": "4600", "tdp_w": "65", "supported_ram": "DDR4"},
                "prices": [("DNS", 12500), ("Citilink", 12900)],
            },
            {
                "sku": "AMD-R5-7600X", "name": "AMD Ryzen 5 7600X",
                "mfr": "AMD", "cat": "CPU", "score": 85,
                "chars": {"socket": "AM5", "cores": "6", "threads": "12", "base_clock": "4700", "boost_clock": "5300", "tdp_w": "105", "supported_ram": "DDR5"},
                "prices": [("DNS", 22000), ("Citilink", 21500)],
            },
            {
                "sku": "INTEL-I5-12400F", "name": "Intel Core i5-12400F",
                "mfr": "Intel", "cat": "CPU", "score": 72,
                "chars": {"socket": "LGA1700", "cores": "6", "threads": "12", "base_clock": "2500", "boost_clock": "4400", "tdp_w": "65", "supported_ram": "DDR4"},
                "prices": [("DNS", 11000), ("Regard", 10800)],
            },
            {
                "sku": "INTEL-I5-13600KF", "name": "Intel Core i5-13600KF",
                "mfr": "Intel", "cat": "CPU", "score": 88,
                "chars": {"socket": "LGA1700", "cores": "14", "threads": "20", "base_clock": "3500", "boost_clock": "5100", "tdp_w": "125", "supported_ram": "DDR5"},
                "prices": [("DNS", 25000), ("Citilink", 24500)],
            },
            {
                "sku": "AMD-R7-7800X3D", "name": "AMD Ryzen 7 7800X3D",
                "mfr": "AMD", "cat": "CPU", "score": 95,
                "chars": {"socket": "AM5", "cores": "8", "threads": "16", "base_clock": "4200", "boost_clock": "5000", "tdp_w": "120", "supported_ram": "DDR5"},
                "prices": [("DNS", 35000), ("Regard", 34000)],
            },

            # Охлаждение CPU
            {
                "sku": "DEEPCOOL-AG400", "name": "Deepcool AG400 BK ARGB",
                "mfr": "Deepcool", "cat": "CPU Cooler", "score": 60,
                "chars": {"tdp_w": "220", "fan_size": "120", "height_mm": "150", "connector": "4-pin PWM"},
                "prices": [("DNS", 1800), ("Citilink", 1700)],
            },
            {
                "sku": "IDCOOL-SE226", "name": "ID-COOLING SE-226-XT Black",
                "mfr": "ID-COOLING", "cat": "CPU Cooler", "score": 65,
                "chars": {"tdp_w": "250", "fan_size": "120", "height_mm": "154", "connector": "4-pin PWM"},
                "prices": [("DNS", 2200), ("Regard", 2100)],
            },
            {
                "sku": "DEEPCOOL-AK620", "name": "Deepcool AK620",
                "mfr": "Deepcool", "cat": "CPU Cooler", "score": 75,
                "chars": {"tdp_w": "260", "fan_size": "120", "height_mm": "160", "connector": "4-pin PWM"},
                "prices": [("DNS", 3800), ("Citilink", 3600)],
            },
            {
                "sku": "NOCTUA-NHD15", "name": "Noctua NH-D15",
                "mfr": "Noctua", "cat": "CPU Cooler", "score": 90,
                "chars": {"tdp_w": "250", "fan_size": "140", "height_mm": "165", "connector": "4-pin PWM"},
                "prices": [("DNS", 8500), ("Regard", 8200)],
            },
            {
                "sku": "DEEPCOOL-LS720", "name": "Deepcool LS720 SE ARGB Black",
                "mfr": "Deepcool", "cat": "CPU Cooler", "score": 85,
                "chars": {"tdp_w": "300", "fan_size": "120", "height_mm": "120", "connector": "4-pin PWM"},
                "prices": [("DNS", 6500), ("Citilink", 6200)],
            },

            # Материнские платы
            {
                "sku": "ASUS-B550M", "name": "ASUS TUF Gaming B550M-PLUS",
                "mfr": "ASUS", "cat": "Motherboard", "score": 70,
                "chars": {"supported_socket": "AM4", "ram_type": "DDR4", "ram_slots": "4", "max_ram": "128", "form_factor": "Micro-ATX", "wifi": "Нет"},
                "prices": [("DNS", 11000), ("Citilink", 10500)],
            },
            {
                "sku": "ASUS-B650M", "name": "ASUS TUF Gaming B650M-PLUS WIFI",
                "mfr": "ASUS", "cat": "Motherboard", "score": 80,
                "chars": {"supported_socket": "AM5", "ram_type": "DDR5", "ram_slots": "4", "max_ram": "128", "form_factor": "Micro-ATX", "wifi": "Да"},
                "prices": [("DNS", 18000), ("Citilink", 17500)],
            },
            {
                "sku": "MSI-B760M", "name": "MSI PRO B760M-A WiFi DDR5",
                "mfr": "MSI", "cat": "Motherboard", "score": 75,
                "chars": {"supported_socket": "LGA1700", "ram_type": "DDR5", "ram_slots": "4", "max_ram": "128", "form_factor": "Micro-ATX", "wifi": "Да"},
                "prices": [("DNS", 15000), ("Regard", 14800)],
            },
            {
                "sku": "GIGABYTE-B660M", "name": "Gigabyte B660M DS3H DDR4",
                "mfr": "Gigabyte", "cat": "Motherboard", "score": 60,
                "chars": {"supported_socket": "LGA1700", "ram_type": "DDR4", "ram_slots": "4", "max_ram": "128", "form_factor": "Micro-ATX", "wifi": "Нет"},
                "prices": [("DNS", 8500), ("Citilink", 8200)],
            },

            # Оперативная память
            {
                "sku": "KINGSTON-16G-DDR4", "name": "Kingston Fury Beast 16GB (2x8) DDR4-3200",
                "mfr": "Kingston", "cat": "RAM", "score": 60,
                "chars": {"type": "DDR4", "capacity_gb": "16", "speed_mhz": "3200", "memory_type": "DIMM"},
                "prices": [("DNS", 4000), ("Citilink", 3800)],
            },
            {
                "sku": "KINGSTON-32G-DDR5", "name": "Kingston Fury Beast 32GB (2x16) DDR5-5600",
                "mfr": "Kingston", "cat": "RAM", "score": 85,
                "chars": {"type": "DDR5", "capacity_gb": "32", "speed_mhz": "5600", "memory_type": "DIMM"},
                "prices": [("DNS", 10000), ("Regard", 9500)],
            },
            {
                "sku": "CORSAIR-32G-DDR5", "name": "Corsair Vengeance 32GB (2x16) DDR5-6000 RGB",
                "mfr": "Corsair", "cat": "RAM", "score": 90,
                "chars": {"type": "DDR5", "capacity_gb": "32", "speed_mhz": "6000", "memory_type": "DIMM"},
                "prices": [("DNS", 12000), ("Citilink", 11500)],
            },

            # Видеокарты
            {
                "sku": "NVIDIA-RTX4060", "name": "NVIDIA GeForce RTX 4060 8GB",
                "mfr": "NVIDIA", "cat": "GPU", "score": 70,
                "chars": {"vram_gb": "8", "gpu_length_mm": "240", "tdp_w": "115"},
                "prices": [("DNS", 32000), ("Citilink", 31000)],
            },
            {
                "sku": "NVIDIA-RTX4070", "name": "NVIDIA GeForce RTX 4070 12GB",
                "mfr": "NVIDIA", "cat": "GPU", "score": 85,
                "chars": {"vram_gb": "12", "gpu_length_mm": "285", "tdp_w": "200"},
                "prices": [("DNS", 52000), ("Regard", 50000)],
            },
            {
                "sku": "NVIDIA-RTX4080", "name": "NVIDIA GeForce RTX 4080 16GB",
                "mfr": "NVIDIA", "cat": "GPU", "score": 95,
                "chars": {"vram_gb": "16", "gpu_length_mm": "336", "tdp_w": "320"},
                "prices": [("DNS", 85000), ("Citilink", 83000)],
            },
            {
                "sku": "ZOTAC-RTX4060TI", "name": "Zotac Gaming RTX 4060 Ti Twin Edge 8GB",
                "mfr": "Zotac", "cat": "GPU", "score": 78,
                "chars": {"vram_gb": "8", "gpu_length_mm": "225", "tdp_w": "160"},
                "prices": [("DNS", 38000), ("Citilink", 37000)],
            },

            # SSD накопители
            {
                "sku": "SAMSUNG-980-500", "name": "Samsung 980 500GB NVMe SSD",
                "mfr": "Samsung", "cat": "SSD", "score": 65,
                "chars": {"capacity_gb": "500", "interface": "NVMe", "read_speed": "3100", "write_speed": "2600"},
                "prices": [("DNS", 4500), ("Citilink", 4300)],
            },
            {
                "sku": "SAMSUNG-990-1TB", "name": "Samsung 990 Pro 1TB NVMe SSD",
                "mfr": "Samsung", "cat": "SSD", "score": 90,
                "chars": {"capacity_gb": "1000", "interface": "NVMe", "read_speed": "7450", "write_speed": "6900"},
                "prices": [("DNS", 10000), ("Regard", 9800)],
            },
            {
                "sku": "KINGSTON-NV2-1TB", "name": "Kingston NV2 1TB NVMe SSD",
                "mfr": "Kingston", "cat": "SSD", "score": 55,
                "chars": {"capacity_gb": "1000", "interface": "NVMe", "read_speed": "3500", "write_speed": "2100"},
                "prices": [("DNS", 5500), ("Regard", 5200)],
            },

            # HDD накопители
            {
                "sku": "WD-BLUE-1TB", "name": "WD Blue 1TB HDD",
                "mfr": "WD", "cat": "HDD", "score": 30,
                "chars": {"capacity_gb": "1000", "interface": "SATA", "read_speed": "150", "write_speed": "150"},
                "prices": [("DNS", 3500), ("Citilink", 3300)],
            },
            {
                "sku": "WD-BLUE-2TB", "name": "WD Blue 2TB HDD",
                "mfr": "WD", "cat": "HDD", "score": 35,
                "chars": {"capacity_gb": "2000", "interface": "SATA", "read_speed": "150", "write_speed": "150"},
                "prices": [("DNS", 5000), ("Citilink", 4800)],
            },

            # Блоки питания
            {
                "sku": "DEEPCOOL-500W", "name": "Deepcool PF500 500W",
                "mfr": "Deepcool", "cat": "Power Supply", "score": 50,
                "chars": {"power_w": "500", "efficiency": "80+"},
                "prices": [("DNS", 3500), ("Citilink", 3200)],
            },
            {
                "sku": "SEASONIC-650W", "name": "Seasonic Focus GX-650 650W",
                "mfr": "Seasonic", "cat": "Power Supply", "score": 80,
                "chars": {"power_w": "650", "efficiency": "80+ Gold"},
                "prices": [("DNS", 8500), ("Regard", 8200)],
            },
            {
                "sku": "SEASONIC-850W", "name": "Seasonic Focus GX-850 850W",
                "mfr": "Seasonic", "cat": "Power Supply", "score": 90,
                "chars": {"power_w": "850", "efficiency": "80+ Gold"},
                "prices": [("DNS", 12000), ("Citilink", 11500)],
            },

            # Корпуса
            {
                "sku": "DEEPCOOL-MACUBE", "name": "Deepcool MACUBE 110",
                "mfr": "Deepcool", "cat": "Case", "score": 55,
                "chars": {"max_gpu_length_mm": "320", "form_factor": "ATX", "max_drives": "4"},
                "prices": [("DNS", 4000), ("Citilink", 3800)],
            },
            {
                "sku": "FRACTAL-POP", "name": "Fractal Design Pop XL Air",
                "mfr": "Fractal Design", "cat": "Case", "score": 75,
                "chars": {"max_gpu_length_mm": "465", "form_factor": "ATX", "max_drives": "6"},
                "prices": [("DNS", 8000), ("Regard", 7800)],
            },
            {
                "sku": "ASUS-TUF-GT", "name": "ASUS TUF Gaming GT301",
                "mfr": "ASUS", "cat": "Case", "score": 65,
                "chars": {"max_gpu_length_mm": "360", "form_factor": "ATX", "max_drives": "5"},
                "prices": [("DNS", 6500), ("Citilink", 6200)],
            },
        ]

        for comp_data in components_data:
            existing = db.query(Component).filter(Component.sku == comp_data["sku"]).first()
            if existing:
                comp = existing
                comp.name = comp_data["name"]
                comp.manufacturer_id = manufacturers[comp_data["mfr"]].id
                comp.category_id = categories[comp_data["cat"]].id
                comp.performance_score = comp_data["score"]
                db.query(ComponentCharacteristic).filter(
                    ComponentCharacteristic.component_id == comp.id
                ).delete()
            else:
                comp = Component(
                    sku=comp_data["sku"],
                    name=comp_data["name"],
                    manufacturer_id=manufacturers[comp_data["mfr"]].id,
                    category_id=categories[comp_data["cat"]].id,
                    performance_score=comp_data["score"],
                )
                db.add(comp)

            db.flush()

            for char_key, char_value in comp_data["chars"].items():
                db.add(ComponentCharacteristic(
                    component_id=comp.id,
                    characteristic_id=char_objects[char_key].id,
                    value=char_value,
                ))

            for store_name, price in comp_data["prices"]:
                existing_price = (
                    db.query(Price)
                    .filter(
                        Price.component_id == comp.id,
                        Price.store_id == stores[store_name].id,
                        Price.price_date == date.today(),
                    )
                    .first()
                )
                if existing_price:
                    existing_price.price = price
                    existing_price.in_stock = True
                else:
                    db.add(Price(
                        component_id=comp.id,
                        store_id=stores[store_name].id,
                        price=price,
                        in_stock=True,
                        price_date=date.today(),
                    ))

        # Администратор
        admin = db.query(User).filter(User.email == "admin@pcconfig.ru").first()
        if not admin:
            admin = User(
                full_name="Администратор",
                email="admin@pcconfig.ru",
                hashed_password=hash_password("admin12345"),
                is_admin=True,
            )
            db.add(admin)

        db.commit()
        print("Seed data loaded successfully!")

    except Exception as e:
        db.rollback()
        print(f"Error seeding data: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
