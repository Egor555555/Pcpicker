from typing import List, Dict, Any, Optional
from app.schemas import CompatibilityIssue, ConfigComponent, CharacteristicValue


SOCKET_CPU = "socket"
SOCKET_MOBO = "supported_socket"
RAM_TYPE_CPU = "supported_ram"
RAM_TYPE_MOBO = "ram_type"
GPU_LENGTH = "gpu_length_mm"
CASE_MAX_GPU = "max_gpu_length_mm"
TDP_CPU = "tdp_w"
TDP_GPU = "tdp_w"
PSU_POWER = "power_w"
PSU_EFFICIENCY_MARGIN = 1.25


def get_char_value(characteristics: List[CharacteristicValue], name: str) -> Optional[str]:
    for c in characteristics:
        if c.name.lower() == name.lower():
            return c.value
    return None


def check_compatibility(components: List[ConfigComponent]) -> List[CompatibilityIssue]:
    issues = []

    cpu = _find_component(components, "CPU")
    mobo = _find_component(components, "Motherboard")
    ram = _find_component(components, "RAM")
    gpu = _find_component(components, "GPU")
    psu = _find_component(components, "Power Supply")
    case = _find_component(components, "Case")

    if cpu and mobo:
        _check_socket(cpu, mobo, issues)

    if ram and mobo:
        _check_ram_type(ram, mobo, issues)

    if gpu and case:
        _check_gpu_length(gpu, case, issues)

    if psu and components:
        _check_psu_power(components, psu, issues)

    return issues


def _infer_socket(name: str) -> Optional[str]:
    name_upper = name.upper().replace(" ", "")
    for pat in ["LGA1700", "LGA1200", "LGA1151", "LGA1150", "LGA1155", "LGA2066",
                "AM5", "AM4", "AM3+", "AM3", "FM2+", "FM2", "FM1", "TR4", "sTRX4",
                "LGA3647", "LGA2011", "LGA4189", "LGA4677"]:
        if pat in name_upper:
            return pat
    return None


def _check_socket(cpu: ConfigComponent, mobo: ConfigComponent, issues: List[CompatibilityIssue]):
    cpu_socket = get_char_value(cpu.key_characteristics, SOCKET_CPU) or _infer_socket(cpu.name)
    mobo_socket = get_char_value(mobo.key_characteristics, SOCKET_MOBO) or _infer_socket(mobo.name)

    if cpu_socket and mobo_socket:
        if _normalize_socket(cpu_socket) != _normalize_socket(mobo_socket):
            issues.append(CompatibilityIssue(
                severity="error",
                message=f"Несовместимые сокеты процессора ({cpu_socket}) и материнской платы ({mobo_socket})",
                components=[cpu.name, mobo.name],
            ))


def _infer_ram_type(name: str) -> Optional[str]:
    name_upper = name.upper().replace(" ", "")
    for pat in ["DDR5", "DDR4", "DDR3", "DDR2"]:
        if pat in name_upper:
            return pat
    for pat, ddr in [("PC5", "DDR5"), ("PC4", "DDR4"), ("PC3", "DDR3")]:
        if pat in name_upper:
            return ddr
    return None


def _check_ram_type(ram: ConfigComponent, mobo: ConfigComponent, issues: List[CompatibilityIssue]):
    ram_type = get_char_value(ram.key_characteristics, "type") or _infer_ram_type(ram.name)
    mobo_ram = get_char_value(mobo.key_characteristics, RAM_TYPE_MOBO) or _infer_ram_type(mobo.name)

    if ram_type and mobo_ram:
        if _normalize_ram(ram_type) != _normalize_ram(mobo_ram):
            issues.append(CompatibilityIssue(
                severity="error",
                message=f"Тип ОЗУ ({ram_type}) не поддерживается материнской платой ({mobo_ram})",
                components=[ram.name, mobo.name],
            ))


def _check_gpu_length(gpu: ConfigComponent, case: ConfigComponent, issues: List[CompatibilityIssue]):
    gpu_len = get_char_value(gpu.key_characteristics, GPU_LENGTH)
    case_max = get_char_value(case.key_characteristics, CASE_MAX_GPU)

    if gpu_len and case_max:
        try:
            if float(gpu_len) > float(case_max):
                issues.append(CompatibilityIssue(
                    severity="error",
                    message=f"Длина видеокарты ({gpu_len}мм) превышает максимальную длину корпуса ({case_max}мм)",
                    components=[gpu.name, case.name],
                ))
        except ValueError:
            pass


def _check_psu_power(components: List[ConfigComponent], psu: ConfigComponent, issues: List[CompatibilityIssue]):
    total_tdp = 0.0
    for comp in components:
        if comp.category in ("CPU", "GPU"):
            tdp = get_char_value(comp.key_characteristics, TDP_CPU)
            if tdp:
                try:
                    total_tdp += float(tdp)
                except ValueError:
                    pass

    psu_power = get_char_value(psu.key_characteristics, PSU_POWER)
    if psu_power:
        try:
            required = total_tdp * PSU_EFFICIENCY_MARGIN
            if float(psu_power) < required:
                issues.append(CompatibilityIssue(
                    severity="warning",
                    message=f"Мощность БП ({psu_power}Вт) может быть недостаточной. Рекомендуется: {required:.0f}Вт (TDP: {total_tdp:.0f}Вт + 25% запас)",
                    components=[psu.name],
                ))
        except ValueError:
            pass


def _normalize_socket(s: str) -> str:
    return s.strip().upper().replace(" ", "")


def _normalize_ram(s: str) -> str:
    return s.strip().upper().replace(" ", "").replace("-", "")


def _find_component(components: List[ConfigComponent], category: str) -> Optional[ConfigComponent]:
    for c in components:
        if c.category.lower() == category.lower():
            return c
    return None
