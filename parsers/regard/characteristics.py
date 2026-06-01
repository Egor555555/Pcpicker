"""Извлечение характеристик по категориям."""

import re
from html import unescape


def _clean_html(text: str) -> str:
    if not text:
        return ""
    text = unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _format_value(item: dict) -> str:
    val = str(item.get("value", "")).strip()
    postfix = item.get("postfix", "") or ""
    postfix = postfix.replace("&nbsp", " ").strip()
    factor = item.get("factor")
    if factor:
        val = f"{val} ({factor})"
    if postfix:
        val = f"{val}{postfix}"
    if item.get("list") and isinstance(item["list"], list):
        val = ", ".join(str(x) for x in item["list"])
    return val.strip()


def flatten_characteristics(char_groups: list) -> dict[str, str]:
    """Плоский словарь name -> value из групп characteristics."""
    result = {}
    if not char_groups:
        return result
    for group in char_groups:
        if not isinstance(group, dict):
            continue
        for item in group.get("data", []) or []:
            if isinstance(item, dict) and item.get("name"):
                result[item["name"]] = _format_value(item)
    return result


def flatten_short_characteristics(short_chars: list) -> dict[str, str]:
    result = {}
    for item in short_chars or []:
        if isinstance(item, dict) and item.get("name"):
            result[item["name"]] = _format_value(item)
    return result


def _get(chars: dict, *names: str) -> str:
    for name in names:
        if name in chars and chars[name]:
            return chars[name]
    return ""


def _yes_no_from_graphics(val: str) -> str:
    if not val:
        return ""
    low = val.lower()
    if low in ("да", "yes", "true", "1"):
        return "есть"
    if low in ("нет", "no", "false", "0"):
        return "нет"
    if "нет" in low or val == "-":
        return "нет"
    return "есть"


def _extract_ddr(mem_str: str) -> str:
    if not mem_str:
        return ""
    m = re.search(r"DDR[45]", mem_str, re.I)
    return m.group(0).upper() if m else mem_str


def _extract_number(text: str) -> str:
    if not text:
        return ""
    m = re.search(r"[\d.,]+", str(text).replace(",", "."))
    return m.group(0).replace(",", ".") if m else str(text).strip()


# --- Маппинги по категориям ---

def parse_processor(chars: dict) -> dict:
    mem = _get(chars, "Максимальные стандарты памяти", "Тип памяти")
    gfx = _get(
        chars,
        "Интегрированное графическое ядро",
        "Видеопроцессор",
    )
    integrated = ""
    if _get(chars, "Интегрированное графическое ядро"):
        integrated = _yes_no_from_graphics(chars["Интегрированное графическое ядро"])
    elif gfx:
        integrated = "нет" if gfx.lower() in ("нет", "-", "none") else "есть"

    return {
        "сокет": _get(chars, "Socket"),
        "количество_ядер": _get(chars, "Количество ядер"),
        "количество_потоков": _get(chars, "Количество потоков"),
        "базовая_частота_мгц": _extract_number(_get(chars, "Тактовая частота")),
        "tdp_вт": _extract_number(_get(chars, "Типичное тепловыделение")),
        "тип_памяти": _extract_ddr(mem),
        "встроенная_графика": integrated,
        "техпроцесс_нм": _extract_number(_get(chars, "Технологический процесс")),
    }


def parse_gpu(chars: dict) -> dict:
    power = _get(
        chars,
        "Потребляемая мощность",
        "TGP",
        "TDP",
        "Типичное энергопотребление",
    )
    return {
        "длина_мм": _extract_number(_get(chars, "Длина", "Длина видеокарты")),
        "tdp_вт": _extract_number(power),
        "объем_видеопамяти_гб": _extract_number(_get(chars, "Объём памяти", "Объем видеопамяти")),
        "тип_видеопамяти": _get(chars, "Тип памяти"),
        "версия_pcie": _get(chars, "Версия PCI Express", "Интерфейс", "Версия PCIe"),
        "разъемы_доп_питания": _get(chars, "Разъём дополнительного питания", "Разъемы дополнительного питания"),
        "частота_ядра_мгц": _extract_number(_get(chars, "Частота графического процессора", "Частота ядра", "GPU Clock")),
    }


def parse_motherboard(chars: dict) -> dict:
    mem_type = _get(chars, "Тип памяти", "Поддерживаемая память")
    return {
        "сокет": _get(chars, "Сокет", "Socket"),
        "чипсет": _get(chars, "Чипсет"),
        "тип_памяти": _extract_ddr(mem_type),
        "форм_фактор": _get(chars, "Форм-фактор", "Форм фактор"),
        "слотов_озу": _get(chars, "Количество слотов памяти", "Количество слотов ОЗУ"),
        "портов_sata": _get(chars, "Контроллер SATA", "SATA"),
        "поддержка_pcie": _get(chars, "Слоты расширения", "PCI Express", "Поддержка PCIe"),
    }


def parse_ram(chars: dict) -> dict:
    modules = _get(chars, "Количество модулей в комплекте", "Количество модулей")
    module_size = _get(chars, "Объём одного модуля", "Объём модуля")
    total = _get(chars, "Объём", "Объём комплекта")
    if not module_size and modules and total:
        try:
            t = float(_extract_number(total))
            m = float(_extract_number(modules))
            if m:
                module_size = str(int(t / m)) if t == int(t / m) else str(round(t / m, 1))
        except (ValueError, ZeroDivisionError):
            pass
    return {
        "тип_памяти": _extract_ddr(_get(chars, "Тип памяти")),
        "частота_мгц": _extract_number(_get(chars, "Частота", "Тактовая частота")),
        "объем_модуля_гб": _extract_number(module_size),
        "количество_модулей": _extract_number(modules),
    }


def parse_psu(chars: dict) -> dict:
    cert = _get(chars, "Сертификат 80 PLUS", "80 PLUS", "Сертификат эффективности")
    return {
        "мощность_вт": _extract_number(_get(chars, "Мощность", "Номинальная мощность")),
        "форм_фактор": _get(chars, "Стандарт", "Форм фактор"),
        "сертификат": cert,
    }


def parse_case(chars: dict) -> dict:
    return {
        "форм_факторы_плат": _get(
            chars,
            "Поддерживаемые форм-факторы материнских плат",
            "Форм-фактор",
            "Материнская плата",
        ),
        "макс_длина_видеокарты_мм": _extract_number(
            _get(chars, "Максимальная длина видеокарты", "Длина видеокарты")
        ),
        "форм_факторы_бп": _get(chars, "Форм-фактор БП"),
        "отсеки_3_5": _get(chars, 'Внутренние отсеки 3.5"', "Отсеки 3.5"),
        "отсеки_2_5": _get(chars, 'Внутренние отсеки 2.5"', "Отсеки 2.5"),
        "макс_высота_кулера_мм": _extract_number(
            _get(chars, "Максимальная высота кулера", "Высота кулера")
        ),
    }


def parse_ssd(chars: dict) -> dict:
    return {
        "интерфейс": _get(chars, "Интерфейс", "Подключение"),
        "форм_фактор": _get(chars, "Форм-фактор", "Форм фактор"),
        "объем_гб": _extract_number(_get(chars, "Объём накопителя", "Объем", "Ёмкость")),
        "скорость_чтения_мбс": _extract_number(_get(chars, "Скорость чтения", "Чтение")),
        "скорость_записи_мбс": _extract_number(_get(chars, "Скорость записи", "Запись")),
    }


def parse_hdd(chars: dict) -> dict:
    volume = _get(chars, "Объём жёсткого диска", "Объем")
    # ТБ в названии характеристик
    vol_num = _extract_number(volume)
    return {
        "интерфейс": _get(chars, "Интерфейс"),
        "объем_тб": vol_num,
        "скорость_вращения": _extract_number(_get(chars, "Скорость вращения", "Скорость вращения шпинделя")),
        "кэш_мб": _extract_number(_get(chars, "Объём буферной памяти", "Буфер", "Кэш")),
    }


def parse_cooler(chars: dict) -> dict:
    sockets = _get(
        chars,
        "Поддерживаемые сокеты",
        "Совместимость (сокет)",
        "Socket",
        "Сокет",
    )
    return {
        "поддерживаемые_сокеты": sockets,
        "tdp_вт": _extract_number(
            _get(
                chars,
                "Максимальная рассеиваемая мощность",
                "Рассеиваемая мощность",
                "TDP",
                "Максимальное TDP",
                "Тепловыделение",
            )
        ),
        "высота_мм": _extract_number(
            _get(chars, "Высота кулера", "Высота", "Габариты (высота)")
        ),
    }


CATEGORY_PARSERS = {
    "processor": parse_processor,
    "gpu": parse_gpu,
    "motherboard": parse_motherboard,
    "ram": parse_ram,
    "psu": parse_psu,
    "case": parse_case,
    "ssd_m2": parse_ssd,
    "ssd_sata": parse_ssd,
    "hdd": parse_hdd,
    "cooler": parse_cooler,
}


def extract_category_fields(category_key: str, product: dict) -> dict:
    """Извлечь специфичные поля категории из product data."""
    chars = flatten_characteristics(product.get("characteristics"))
    short = flatten_short_characteristics(product.get("short_characteristics"))
    merged = {**short, **chars}  # полные перекрывают краткие

    parser = CATEGORY_PARSERS.get(category_key)
    if parser:
        return parser(merged)
    return {}
