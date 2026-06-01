from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from .config import OUTPUT_DIR


def _flatten_record(record: dict[str, Any]) -> dict[str, Any]:
    flat = dict(record)
    specs = flat.pop("характеристики", {}) or {}
    if isinstance(specs, dict):
        for key, value in specs.items():
            flat[f"хар__{key}"] = value
    return flat


def save_json(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


def save_csv(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not records:
        path.write_text("", encoding="utf-8")
        return

    flat_records = [_flatten_record(r) for r in records]
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in flat_records:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)

    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(flat_records)


def save_xlsx(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "DNS"

    flat_records = [_flatten_record(r) for r in records]
    if not flat_records:
        wb.save(path)
        return

    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in flat_records:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)

    ws.append(fieldnames)
    for row in flat_records:
        ws.append([row.get(col) for col in fieldnames])
    wb.save(path)


def export_results(
    records: list[dict[str, Any]],
    *,
    prefix: str = "dns_components",
    formats: list[str] | None = None,
) -> dict[str, Path]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    formats = formats or ["json", "csv", "xlsx"]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stamped_base = OUTPUT_DIR / f"{prefix}_{timestamp}"

    paths: dict[str, Path] = {}
    if "json" in formats:
        path = OUTPUT_DIR / f"{prefix}.json"
        save_json(records, path)
        paths["json"] = path
    if "csv" in formats:
        path = stamped_base.with_suffix(".csv")
        save_csv(records, path)
        paths["csv"] = path
    if "xlsx" in formats:
        path = stamped_base.with_suffix(".xlsx")
        save_xlsx(records, path)
        paths["xlsx"] = path
    return paths
