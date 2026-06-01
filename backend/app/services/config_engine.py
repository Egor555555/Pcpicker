from typing import List, Dict, Optional, Tuple
from sqlalchemy.orm import Session, selectinload

from app.models import Component, Price, ComponentCharacteristic, Characteristic, Category, Store
from app.schemas import (
    ConfigRequest, ConfigResponse, ConfigComponent, ConfigPreferences,
    CharacteristicValue, PriceInfo, CompatibilityIssue
)
from app.services.compatibility import check_compatibility, _normalize_socket, _normalize_ram


CATEGORY_ORDER = ["CPU", "CPU Cooler", "Motherboard", "RAM", "GPU", "SSD", "HDD", "Power Supply", "Case"]

# Категории, которые выбираются всегда независимо от предпочтений (без preference — оба накопителя)
ALWAYS_SELECT = {"CPU", "CPU Cooler", "Motherboard", "RAM", "GPU", "Power Supply", "Case"}

# Распределение бюджета по назначению (нормализованные веса по категориям)
BUDGET_DISTRIBUTION = {
    "office":       {"CPU": 0.2, "CPU Cooler": 0.03, "Motherboard": 0.15, "RAM": 0.1, "GPU": 0.05, "SSD": 0.12, "HDD": 0.05, "Power Supply": 0.1, "Case": 0.1},
    "gaming":       {"CPU": 0.2, "CPU Cooler": 0.05, "Motherboard": 0.15, "RAM": 0.1, "GPU": 0.3, "SSD": 0.08, "HDD": 0.02, "Power Supply": 0.05, "Case": 0.05},
    "graphics":     {"CPU": 0.25, "CPU Cooler": 0.05, "Motherboard": 0.12, "RAM": 0.13, "GPU": 0.25, "SSD": 0.1, "HDD": 0.05, "Power Supply": 0.05, "Case": 0.03},
    "development":  {"CPU": 0.28, "CPU Cooler": 0.05, "Motherboard": 0.12, "RAM": 0.2, "GPU": 0.1, "SSD": 0.1, "HDD": 0.05, "Power Supply": 0.05, "Case": 0.05},
    "universal":    {"CPU": 0.22, "CPU Cooler": 0.05, "Motherboard": 0.13, "RAM": 0.13, "GPU": 0.2, "SSD": 0.12, "HDD": 0.05, "Power Supply": 0.07, "Case": 0.05},
}


def generate_config(request: ConfigRequest, db: Session) -> ConfigResponse:
    purpose = request.purpose
    budget = request.budget
    prefs = request.preferences or ConfigPreferences()

    dist = BUDGET_DISTRIBUTION.get(purpose, BUDGET_DISTRIBUTION["universal"])

    selected: Dict[str, Tuple[Component, float, Store, str]] = {}
    remaining_budget = budget

    categories_to_select = list(CATEGORY_ORDER)

    if purpose == "office":
        categories_to_select = [c for c in categories_to_select if c != "GPU"]
        dist = dict(dist)
        gpu_share = dist.pop("GPU", 0.05)
        dist["Motherboard"] = dist.get("Motherboard", 0.15) + gpu_share * 0.3
        dist["RAM"] = dist.get("RAM", 0.1) + gpu_share * 0.7

    if prefs.storage_type == "SSD":
        categories_to_select = [c for c in categories_to_select if c != "HDD"]
    elif prefs.storage_type == "HDD":
        categories_to_select = [c for c in categories_to_select if c != "SSD"]

    skipped = []

    for cat_name in categories_to_select:
        cat_budget = budget * dist.get(cat_name, 0.1)
        cat_budget = min(cat_budget, remaining_budget * 0.9)

        component, price, store, url = _select_component(
            db, cat_name, cat_budget, prefs, purpose, selected
        )
        if component:
            selected[cat_name] = (component, price, store, url)
            remaining_budget -= price
        else:
            skipped.append(cat_name)

    for cat_name in skipped:
        cat_budget = budget * dist.get(cat_name, 0.1)
        cat_budget = max(cat_budget, remaining_budget * 0.9)
        component, price, store, url = _select_component(
            db, cat_name, cat_budget, prefs, purpose, selected
        )
        if component:
            selected[cat_name] = (component, price, store, url)
            remaining_budget -= price

    # Если материнская плата подобрана после RAM (в skipped), перепроверить RAM
    if "Motherboard" in skipped and "RAM" in selected:
        saved_ram = selected["RAM"]
        cat_budget = budget * dist.get("RAM", 0.1)
        cat_budget = max(cat_budget, remaining_budget * 0.5)
        ram_new, ram_price, ram_store, ram_url = _select_component(
            db, "RAM", cat_budget, prefs, purpose, selected
        )
        if not ram_new:
            cat_budget = remaining_budget * 0.9
            ram_new, ram_price, ram_store, ram_url = _select_component(
                db, "RAM", cat_budget, prefs, purpose, selected
            )
        if ram_new:
            remaining_budget += saved_ram[1] - ram_price
            selected["RAM"] = (ram_new, ram_price, ram_store, ram_url)

    issues = check_compatibility(_to_config_components(selected))
    error_issues = [i for i in issues if i.severity == "error"]

    for _ in range(3):
        if not error_issues:
            break
        fixed = _try_fix_issues(db, selected, error_issues, budget, prefs, purpose)
        if not fixed:
            break
        issues = check_compatibility(_to_config_components(selected))
        error_issues = [i for i in issues if i.severity == "error"]

    # Если нет материнской платы — попробовать подобрать другую платформу
    if "Motherboard" not in selected and "CPU" in selected:
        _fix_cpu_mobo_socket(db, selected, budget, prefs, purpose)

    required = ["CPU", "Motherboard", "RAM", "Power Supply", "Case"]
    if purpose != "office":
        required.append("GPU")
    storage_pref = prefs.storage_type or "SSD"
    if storage_pref == "SSD":
        required.append("SSD")
    elif storage_pref == "HDD":
        required.append("HDD")
    else:
        required.append("SSD")
        required.append("HDD")
    missing_req = [cat for cat in required if cat not in selected]
    missing_names = {
        "CPU": "процессор", "Motherboard": "материнская плата", "RAM": "ОЗУ",
        "GPU": "видеокарта", "Power Supply": "блок питания", "Case": "корпус",
        "SSD": "SSD", "HDD": "HDD",
    }

    if not selected or missing_req:
        missing_cats = missing_req if missing_req else list(selected.keys())
        msg = "Не удалось собрать ПК. Увеличьте бюджет или измените предпочтения."
        return ConfigResponse(
            components=[],
            total_price=0,
            budget=budget,
            budget_percentage=0,
            compatibility_issues=[CompatibilityIssue(
                severity="error",
                message=msg,
                components=[],
            )],
            is_compatible=False,
        )

    components_out = []
    for cat_name in CATEGORY_ORDER:
        if cat_name in selected:
            comp, price, store, url = selected[cat_name]
            components_out.append(_to_config_component(comp, price, store, url))

    issues = check_compatibility(components_out)

    for cat in missing_req:
        issues.append(CompatibilityIssue(
            severity="error",
            message=f"Отсутствует: {missing_names[cat]}",
            components=[],
        ))

    total_price = sum(c.price for c in components_out)

    if total_price > budget:
        issues.append(CompatibilityIssue(
            severity="error",
            message=f"Итоговая цена ({total_price:.0f} ₽) превышает бюджет ({budget:.0f} ₽). Рекомендуется увеличить бюджет или изменить предпочтения.",
            components=[],
        ))

    return ConfigResponse(
        components=components_out,
        total_price=total_price,
        budget=budget,
        budget_percentage=(total_price / budget) * 100 if budget > 0 else 0,
        compatibility_issues=issues,
        is_compatible=not any(i.severity == "error" for i in issues),
    )


def _select_component(
    db: Session,
    category_name: str,
    budget: float,
    prefs: ConfigPreferences,
    purpose: str,
    selected: Dict[str, Tuple[Component, float, Store, str]],
) -> Tuple[Optional[Component], float, Optional[Store], str]:
    category = db.query(Category).filter(Category.name == category_name).first()
    if not category:
        return None, 0.0, None, ""

    components = (
        db.query(Component)
        .filter(Component.category_id == category.id)
        .options(
            selectinload(Component.characteristics).joinedload(ComponentCharacteristic.characteristic),
            selectinload(Component.prices).selectinload(Price.store),
            selectinload(Component.manufacturer),
        )
        .all()
    )

    candidates = []
    for comp in components:
        best_price = None
        best_store = None
        best_url = ""
        for p in comp.prices:
            if p.in_stock:
                if best_price is None or p.price < best_price:
                    best_price = p.price
                    best_store = p.store
                    best_url = p.product_url or ""
        if best_price is not None:
            candidates.append((comp, best_price, best_store, best_url))

    if not candidates:
        return None, 0.0, None, ""

    if prefs.cpu_manufacturer and category_name == "CPU":
        mfr_name = prefs.cpu_manufacturer.lower()
        candidates = [t for t in candidates
                      if t[0].manufacturer and t[0].manufacturer.name.lower() == mfr_name]

    if prefs.wifi_motherboard and category_name == "Motherboard":
        wifi_candidates = [t for t in candidates
                           if _get_char_value(t[0], "wifi").lower() == "РґР°"]
        candidates = wifi_candidates if wifi_candidates else candidates

    affordable = [t for t in candidates if t[1] <= budget]
    if not affordable:
        return None, 0.0, None, ""

    if selected:
        compatible = [t for t in affordable if _is_compatible_with_selected(t[0], category_name, selected)]
        if compatible:
            affordable = compatible
        else:
            return None, 0.0, None, ""

    if purpose == "office" and category_name == "CPU":
        with_igpu = [t for t in affordable if _get_char_value(t[0], "integrated_graphics").lower() == "РµСЃС‚СЊ"]
        if with_igpu:
            affordable = with_igpu

    if purpose != "office" and category_name == "RAM":
        ram_16gb = [t for t in affordable if _get_ram_total_gb(t[0]) >= 16]
        if ram_16gb:
            affordable = ram_16gb

    # Оценка и сортировка по производительности (убыв.); запасной вариант — цена (убыв.)
    scored = []
    for t in affordable:
        score = _compute_performance_score(t[0], category_name, purpose)
        scored.append((score, t))
    scored.sort(key=lambda x: (-x[0], -x[1][1]))
    best = scored[0][1]
    return best[0], best[1], best[2], best[3]


def _compute_performance_score(comp: Component, category_name: str, purpose: str) -> float:
    if comp.performance_score and comp.performance_score > 0:
        return comp.performance_score

    if category_name == "CPU":
        cores = _safe_float(_get_char_value(comp, "cores"))
        threads = _safe_float(_get_char_value(comp, "threads"))
        base_clock = _safe_float(_get_char_value(comp, "base_clock"))
        boost_clock = _safe_float(_get_char_value(comp, "boost_clock"))
        max_clock = boost_clock if boost_clock > 0 else base_clock
        if purpose == "office":
            return max_clock * 0.01
        if purpose in ("gaming", "universal"):
            return max_clock * (1 + (max(cores - 1, 0) * 0.1))
        return (cores * threads * max_clock) / 100

    if category_name == "GPU":
        vram = _safe_float(_get_char_value(comp, "vram_gb"))
        tdp = _safe_float(_get_char_value(comp, "tdp_w"))
        core_clock = _safe_float(_get_char_value(comp, "core_clock_mhz"))
        score = vram * 20 + tdp * 0.2
        if core_clock > 0:
            score += core_clock * 0.005
        return score

    if category_name == "RAM":
        modules = _safe_float(_get_char_value(comp, "module_count"))
        mod_size = _safe_float(_get_char_value(comp, "module_size_gb"))
        speed = _safe_float(_get_char_value(comp, "speed_mhz"))
        if modules > 0 and mod_size > 0:
            return (modules * mod_size * max(speed, 1)) / 1000
        capacity = _safe_float(_get_char_value(comp, "capacity_gb"))
        if capacity > 0:
            return capacity * max(speed / 1000, 1)
        return 0

    if category_name == "SSD":
        read_speed = _safe_float(_get_char_value(comp, "read_speed"))
        write_speed = _safe_float(_get_char_value(comp, "write_speed"))
        return (read_speed + write_speed) / 1000

    if category_name == "HDD":
        capacity = _safe_float(_get_char_value(comp, "capacity_gb"))
        rpm = _safe_float(_get_char_value(comp, "rpm"))
        return capacity * (1 + rpm / 10000) / 100

    if category_name == "Power Supply":
        return _safe_float(_get_char_value(comp, "power_w"))

    if category_name == "CPU Cooler":
        return _safe_float(_get_char_value(comp, "tdp_w"))

    if category_name == "Case":
        return _safe_float(_get_char_value(comp, "max_gpu_length_mm"))

    if category_name == "Motherboard":
        slots = _safe_float(_get_char_value(comp, "ram_slots"))
        wifi = 20 if _get_char_value(comp, "wifi").lower() == "РґР°" else 0
        score = slots * 5 + wifi
        return score

    return 0.0


def _safe_float(val) -> float:
    try:
        return float(val)
    except (ValueError, TypeError):
        return 0.0


def _is_compatible_with_selected(
    component: Component,
    category_name: str,
    selected: Dict[str, Tuple[Component, float, Store, str]],
) -> bool:
    if category_name == "Motherboard" and "CPU" in selected:
        cpu = selected["CPU"][0]
        mobo_socket = _get_char_value(component, "supported_socket")
        cpu_socket = _get_char_value(cpu, "socket")
        if mobo_socket and cpu_socket:
            if _normalize_socket(mobo_socket) != _normalize_socket(cpu_socket):
                return False

    if category_name == "RAM":
        ram_type = _get_ram_type(component)
        if "Motherboard" in selected:
            mobo = selected["Motherboard"][0]
            mobo_ram = _get_mobo_ram_type(mobo)
            if ram_type and mobo_ram:
                if _normalize_ram(ram_type) != _normalize_ram(mobo_ram):
                    return False
            elif ram_type and not mobo_ram:
                return False
            elif mobo_ram and not ram_type:
                return False
        elif "CPU" in selected:
            cpu = selected["CPU"][0]
            cpu_ram = _get_char_value(cpu, "supported_ram")
            if ram_type and cpu_ram:
                cpu_types = [t.strip() for t in cpu_ram.replace("/", ",").split(",")]
                if not any(_normalize_ram(rt) == _normalize_ram(ram_type) for rt in cpu_types):
                    return False

    if category_name == "Case" and "GPU" in selected:
        gpu = selected["GPU"][0]
        gpu_len = _get_char_value(gpu, "gpu_length_mm")
        case_max = _get_char_value(component, "max_gpu_length_mm")
        if gpu_len and case_max:
            try:
                if float(gpu_len) > float(case_max):
                    return False
            except ValueError:
                pass

    if category_name == "Power Supply":
        total_tdp = 0.0
        for cat in ("CPU", "GPU"):
            if cat in selected:
                comp = selected[cat][0]
                tdp = _get_char_value(comp, "tdp_w")
                if tdp:
                    try:
                        total_tdp += float(tdp)
                    except ValueError:
                        pass
        psu_power = _get_char_value(component, "power_w")
        if psu_power and total_tdp > 0:
            try:
                required = total_tdp * 1.25
                if float(psu_power) < required:
                    return False
            except ValueError:
                pass

    return True


def _get_ram_total_gb(comp: Component) -> float:
    size_val = _get_char_value(comp, "module_size_gb")
    count_val = _get_char_value(comp, "module_count")
    if not size_val:
        return 0.0
    try:
        size = float(size_val.split()[0]) if " " in size_val else float(size_val)
        count = 1.0
        if count_val:
            count = float(count_val.split()[0]) if " " in count_val else float(count_val)
        return size * count
    except ValueError:
        return 0.0


def _to_config_component(comp: Component, price: float, store: Store, product_url: str = "") -> ConfigComponent:
    chars = []
    for cc in comp.characteristics:
        chars.append(CharacteristicValue(
            name=cc.characteristic.name,
            value=cc.value,
            unit=cc.characteristic.unit,
        ))

    return ConfigComponent(
        id=comp.id,
        category=comp.category.name,
        name=comp.name,
        sku=comp.sku,
        manufacturer=comp.manufacturer.name,
        price=price,
        store=store.name,
        product_url=product_url or None,
        key_characteristics=chars,
    )


def _get_char_value(comp: Component, char_name: str) -> str:
    for cc in comp.characteristics:
        if cc.characteristic.name.lower() == char_name.lower():
            return cc.value
    return ""


def _get_ram_type(comp: Component) -> str:
    val = _get_char_value(comp, "type")
    if val:
        return val

    name_upper = comp.name.upper().replace(" ", "")
    for pat in ["DDR5", "DDR4", "DDR3", "DDR2"]:
        if pat in name_upper:
            return pat

    for pat in ["PC5", "PC4", "PC3"]:
        if pat in name_upper:
            return {"PC5": "DDR5", "PC4": "DDR4", "PC3": "DDR3"}[pat]

    speed = _safe_float(_get_char_value(comp, "speed_mhz"))
    if speed:
        if speed >= 4000:
            return "DDR5"
        if speed >= 1600:
            return "DDR4"
        if speed >= 800:
            return "DDR3"

    return ""


def _get_mobo_ram_type(comp: Component) -> str:
    val = _get_char_value(comp, "ram_type")
    if val:
        return val

    name_upper = comp.name.upper().replace(" ", "")
    for pat in ["DDR5", "DDR4", "DDR3", "DDR2"]:
        if pat in name_upper:
            return pat

    socket = _get_char_value(comp, "supported_socket")
    if socket:
        s = socket.upper().replace(" ", "")
        if "AM5" in s:
            return "DDR5"
        if "AM4" in s:
            return "DDR4"
        if "LGA1200" in s or "LGA1151" in s or "LGA1150" in s or "LGA1155" in s:
            return "DDR4"
        if "LGA1700" in s:
            return ""

    return ""


def _to_config_components(selected: Dict) -> List:
    from app.schemas import ConfigComponent, CharacteristicValue
    result = []
    for cat_name in CATEGORY_ORDER:
        if cat_name in selected:
            comp, price, store, url = selected[cat_name]
            chars = []
            for cc in comp.characteristics:
                chars.append(CharacteristicValue(
                    name=cc.characteristic.name,
                    value=cc.value,
                    unit=cc.characteristic.unit,
                ))
            result.append(ConfigComponent(
                id=comp.id,
                category=comp.category.name,
                name=comp.name,
                sku=comp.sku,
                manufacturer=comp.manufacturer.name,
                price=price,
                store=store.name,
                product_url=url or None,
                key_characteristics=chars,
            ))
    return result


def _try_fix_issues(
    db: Session,
    selected: Dict,
    issues: List,
    budget: float,
    prefs: ConfigPreferences,
    purpose: str,
) -> bool:
    fixed = False

    for issue in issues:
        if "incompatible sockets" in issue.message:
            fixed |= _fix_cpu_mobo_socket(db, selected, budget, prefs, purpose)
        elif "RAM type" in issue.message and "not supported by motherboard" in issue.message:
            fixed |= _fix_ram_mobo_conflict(db, selected, budget, prefs, purpose)
            if not fixed:
                fixed |= _fix_cpu_mobo_socket(db, selected, budget, prefs, purpose)

    return fixed


def _get_category_components(db: Session, category_name: str):
    category = db.query(Category).filter(Category.name == category_name).first()
    if not category:
        return []
    return (
        db.query(Component)
        .filter(Component.category_id == category.id)
        .options(
            selectinload(Component.characteristics).joinedload(ComponentCharacteristic.characteristic),
            selectinload(Component.prices).selectinload(Price.store),
            selectinload(Component.manufacturer),
        )
        .all()
    )


def _get_best_price(comp: Component) -> Tuple[Optional[float], Optional[Store], str]:
    best_price = None
    best_store = None
    best_url = ""
    for p in comp.prices:
        if p.in_stock:
            if best_price is None or p.price < best_price:
                best_price = p.price
                best_store = p.store
                best_url = p.product_url or ""
    return best_price, best_store, best_url


def _fix_cpu_mobo_socket(
    db: Session,
    selected: Dict,
    budget: float,
    prefs: ConfigPreferences,
    purpose: str,
) -> bool:
    if "CPU" not in selected:
        return False

    old_cpu = selected["CPU"][0]
    old_cpu_socket = _get_char_value(old_cpu, "socket")

    if not old_cpu_socket:
        return False

    dist = BUDGET_DISTRIBUTION.get(purpose, BUDGET_DISTRIBUTION["universal"])

    remaining = budget - sum(v[1] for v in selected.values())
    remaining += selected["CPU"][1]
    if "Motherboard" in selected:
        remaining += selected["Motherboard"][1]
    if "RAM" in selected:
        remaining += selected["RAM"][1]

    mobo_components = _get_category_components(db, "Motherboard")
    cpus = _get_category_components(db, "CPU")
    ram_components = _get_category_components(db, "RAM")

    affordable_mobos = []
    for comp in mobo_components:
        price, store, url = _get_best_price(comp)
        if price is not None:
            socket_val = _get_char_value(comp, "supported_socket")
            mobo_ram = _get_mobo_ram_type(comp)
            affordable_mobos.append((comp, price, store, url, socket_val, mobo_ram))

    best_swap = None
    best_score = -1

    for mobo_entry in affordable_mobos:
        mobo_comp, mobo_price, mobo_store, mobo_url, mobo_socket, mobo_ram = mobo_entry
        if not mobo_socket:
            continue

        ns = _normalize_socket(mobo_socket)
        mobo_budget = remaining * 0.9
        if mobo_price > mobo_budget:
            continue

        # Поиск CPU, подходящих к сокету материнской платы, в рамках бюджета
        cpu_budget = (remaining - mobo_price) * 0.9
        cpu_found = None
        for comp in cpus:
            if prefs.cpu_manufacturer:
                if not comp.manufacturer or comp.manufacturer.name.lower() != prefs.cpu_manufacturer.lower():
                    continue
            cpu_socket = _get_char_value(comp, "socket")
            if cpu_socket and _normalize_socket(cpu_socket) == ns:
                price, store, url = _get_best_price(comp)
                if price is not None and price <= cpu_budget:
                    if purpose == "office":
                        igpu = _get_char_value(comp, "integrated_graphics").lower()
                        if igpu != "РµСЃС‚СЊ":
                            continue
                    if cpu_found is None or _compute_performance_score(comp, "CPU", purpose) > _compute_performance_score(cpu_found[0], "CPU", purpose):
                        cpu_found = (comp, price, store, url)

        if not cpu_found:
            continue

        # Поиск совместимой RAM
        ram_budget = (remaining - mobo_price - cpu_found[1]) * 0.9
        ram_found = None
        nr = _normalize_ram(mobo_ram) if mobo_ram else None
        for comp in ram_components:
            ram_type = _get_ram_type(comp)
            if nr and ram_type:
                if purpose != "office" and _get_ram_total_gb(comp) < 16:
                    continue
                if _normalize_ram(ram_type) == nr:
                    price, store, url = _get_best_price(comp)
                    if price is not None and price <= ram_budget:
                        if ram_found is None or _compute_performance_score(comp, "RAM", purpose) > _compute_performance_score(ram_found[0], "RAM", purpose):
                            ram_found = (comp, price, store, url)
            elif nr and not ram_type:
                continue

        total_cost = cpu_found[1] + mobo_price + (ram_found[1] if ram_found else 0)
        if total_cost > remaining:
            continue

        if mobo_ram and not ram_found:
            continue

        cpu_score = _compute_performance_score(cpu_found[0], "CPU", purpose)
        if cpu_score > best_score:
            best_score = cpu_score
            best_swap = (cpu_found, (mobo_comp, mobo_price, mobo_store, mobo_url), ram_found, mobo_ram)

    if best_swap:
        best_cpu, best_mobo, best_ram, mobo_ram = best_swap
        del selected["CPU"]
        if "Motherboard" in selected:
            del selected["Motherboard"]
        selected["CPU"] = best_cpu
        selected["Motherboard"] = best_mobo
        if best_ram:
            if "RAM" in selected:
                old_ram_type = _get_ram_type(selected["RAM"][0])
                if old_ram_type and mobo_ram and _normalize_ram(old_ram_type) != _normalize_ram(mobo_ram):
                    del selected["RAM"]
                    selected["RAM"] = best_ram
            else:
                selected["RAM"] = best_ram
        elif mobo_ram and "RAM" in selected:
            ram_type = _get_ram_type(selected["RAM"][0])
            if ram_type and _normalize_ram(ram_type) != _normalize_ram(mobo_ram):
                del selected["RAM"]
        return True

    return False


def _fix_ram_mobo_conflict(
    db: Session,
    selected: Dict,
    budget: float,
    prefs: ConfigPreferences,
    purpose: str,
) -> bool:
    if "RAM" not in selected or "Motherboard" not in selected:
        return False

    mobo = selected["Motherboard"][0]
    mobo_ram_type = _get_mobo_ram_type(mobo)
    ram_comp = selected["RAM"][0]
    ram_type = _get_ram_type(ram_comp)

    if not mobo_ram_type and not ram_type:
        return False

    # Определить, на какой тип переключаться (сначала попробовать под материнскую плату)
    target_type = mobo_ram_type or ram_type

    socket = _get_char_value(selected["CPU"][0], "socket") if "CPU" in selected else ""

    dist = BUDGET_DISTRIBUTION.get(purpose, BUDGET_DISTRIBUTION["universal"])
    total_budget = budget
    remaining = total_budget - sum(v[1] for v in selected.values())
    remaining += selected["Motherboard"][1]
    remaining += selected["RAM"][1]

    cat_ram = db.query(Category).filter(Category.name == "RAM").first()
    ram_components = (
        db.query(Component)
        .filter(Component.category_id == cat_ram.id)
        .options(
            selectinload(Component.characteristics).joinedload(ComponentCharacteristic.characteristic),
            selectinload(Component.prices).selectinload(Price.store),
        )
        .all()
    )

    category = db.query(Category).filter(Category.name == "Motherboard").first()
    mobo_components = (
        db.query(Component)
        .filter(Component.category_id == category.id)
        .options(
            selectinload(Component.characteristics).joinedload(ComponentCharacteristic.characteristic),
            selectinload(Component.prices).selectinload(Price.store),
            selectinload(Component.manufacturer),
        )
        .all()
    )

    def _filter_ram_16gb(comps):
        if purpose == "office":
            return comps
        return [t for t in comps if _get_ram_total_gb(t[0]) >= 16]

    # 1) Попробовать оставить материнскую плату и заменить RAM на совместимый тип
    ram_budget = total_budget * dist.get("RAM", 0.1)
    ram_budget = min(ram_budget, remaining * 0.9)

    ram_candidates = []
    for comp in ram_components:
        comp_ram_type = _get_ram_type(comp)
        if comp_ram_type and _normalize_ram(comp_ram_type) == _normalize_ram(target_type):
            if purpose != "office" and _get_ram_total_gb(comp) < 16:
                continue
            best_price = None
            best_store = None
            best_url = ""
            for p in comp.prices:
                if p.in_stock:
                    if best_price is None or p.price < best_price:
                        best_price = p.price
                        best_store = p.store
                        best_url = p.product_url or ""
            if best_price is not None and best_price <= ram_budget:
                ram_candidates.append((comp, best_price, best_store, best_url))

    if ram_candidates:
        ram_candidates.sort(key=lambda x: _compute_performance_score(x[0], "RAM", purpose), reverse=True)
        del selected["RAM"]
        selected["RAM"] = ram_candidates[0]
        return True

    # 1b) РџРѕРїСЂРѕР±РѕРІР°С‚СЊ СЃ СѓРІРµР»РёС‡РµРЅРЅС‹Рј Р±СЋРґР¶РµС‚РѕРј (РІРµСЃСЊ РѕСЃС‚Р°С‚РѕРє)
    ram_budget = remaining * 0.9
    ram_candidates = []
    for comp in ram_components:
        comp_ram_type = _get_ram_type(comp)
        if comp_ram_type and _normalize_ram(comp_ram_type) == _normalize_ram(target_type):
            if purpose != "office" and _get_ram_total_gb(comp) < 16:
                continue
            best_price = None
            best_store = None
            best_url = ""
            for p in comp.prices:
                if p.in_stock:
                    if best_price is None or p.price < best_price:
                        best_price = p.price
                        best_store = p.store
                        best_url = p.product_url or ""
            if best_price is not None and best_price <= ram_budget:
                ram_candidates.append((comp, best_price, best_store, best_url))

    if ram_candidates:
        ram_candidates.sort(key=lambda x: _compute_performance_score(x[0], "RAM", purpose), reverse=True)
        del selected["RAM"]
        selected["RAM"] = ram_candidates[0]
        return True

    # 2) Попробовать оставить RAM и заменить материнскую плату
    mobo_budget = total_budget * dist.get("Motherboard", 0.1)
    mobo_budget = min(mobo_budget, remaining * 0.9)

    mobo_candidates = []
    for comp in mobo_components:
        if prefs.cpu_manufacturer:
            if not comp.manufacturer or comp.manufacturer.name.lower() != prefs.cpu_manufacturer.lower():
                continue
        comp_ram = _get_mobo_ram_type(comp)
        if comp_ram and _normalize_ram(comp_ram) == _normalize_ram(target_type):
            best_price = None
            best_store = None
            best_url = ""
            for p in comp.prices:
                if p.in_stock:
                    if best_price is None or p.price < best_price:
                        best_price = p.price
                        best_store = p.store
                        best_url = p.product_url or ""
            if best_price is not None and best_price <= mobo_budget:
                if socket:
                    mobo_socket = _get_char_value(comp, "supported_socket")
                    if mobo_socket and _normalize_socket(mobo_socket) != _normalize_socket(socket):
                        continue
                mobo_candidates.append((comp, best_price, best_store, best_url))

    if mobo_candidates:
        mobo_candidates.sort(key=lambda x: x[1])
        del selected["Motherboard"]
        selected["Motherboard"] = mobo_candidates[0]
        return True

    return False
