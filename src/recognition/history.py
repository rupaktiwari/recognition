from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from recognition import export
from recognition.export import COLUMNS

_LABELS = {label: key for key, label, _width in COLUMNS}


def remember(path: Path, brief: str, year_from: int | None, max_steps: int) -> None:
    record = {
        "brief": brief,
        "year_from": year_from,
        "max_steps": max_steps,
        "created": datetime.now().isoformat(timespec="seconds"),
        "file": path.name,
    }
    path.with_suffix(".json").write_text(json.dumps(record), encoding="utf-8")


def list_records() -> list[dict[str, object]]:
    folder = export.EXCEL_DIR
    if not folder.is_dir():
        return []
    records = []
    for workbook in folder.glob("*.xlsx"):
        meta = _read_meta(workbook)
        created = str(meta.get("created") or _mtime(workbook))
        records.append(
            {
                "file": workbook.name,
                "brief": str(meta.get("brief") or _title_from_name(workbook.name)),
                "created": created,
                "year_from": meta.get("year_from"),
            }
        )
    records.sort(key=lambda item: str(item["created"]), reverse=True)
    return records


def read_record(name: str) -> dict[str, object]:
    path = workbook_path(name)
    if not path.is_file():
        raise FileNotFoundError(name)
    meta = _read_meta(path)
    return {
        "file": path.name,
        "brief": str(meta.get("brief") or path.stem),
        "created": str(meta.get("created") or _mtime(path)),
        "year_from": meta.get("year_from"),
        "papers": _papers(path),
    }


def delete_record(name: str) -> None:
    path = workbook_path(name)
    if path.is_file():
        path.unlink()
    sidecar = path.with_suffix(".json")
    if sidecar.is_file():
        sidecar.unlink()


def workbook_path(name: str) -> Path:
    if not name or "/" in name or "\\" in name or name.startswith(".") or not name.endswith(".xlsx"):
        raise ValueError("unknown workbook")
    folder = export.EXCEL_DIR.resolve()
    path = (folder / name).resolve()
    if path.parent != folder:
        raise ValueError("unknown workbook")
    return path


def _read_meta(workbook: Path) -> dict[str, object]:
    sidecar = workbook.with_suffix(".json")
    if not sidecar.is_file():
        return {}
    data = json.loads(sidecar.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _title_from_name(name: str) -> str:
    stem = name.removesuffix(".xlsx")
    stem = re.sub(r"^\d{8}-\d{6}-", "", stem)
    return stem.replace("-", " ").strip() or name


def _mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")


def _papers(path: Path) -> list[dict[str, object]]:
    sheet = load_workbook(path, read_only=True, data_only=True).active
    rows = sheet.iter_rows(values_only=True)
    header = next(rows, None)
    if not header:
        return []
    keys = [_LABELS.get(str(label), "") for label in header]
    papers = []
    for values in rows:
        if not any(values):
            continue
        paper = {}
        for key, value in zip(keys, values):
            if key:
                paper[key] = "" if value is None else value
        if paper.get("title"):
            papers.append(paper)
    return papers
