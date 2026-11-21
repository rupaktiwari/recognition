from __future__ import annotations

import re
from datetime import datetime
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from recognition.models import Paper

COLUMNS = [
    ("title", "Title", 46),
    ("authors", "Authors", 32),
    ("publication_date", "Publication date", 18),
    ("published_on", "Published on", 32),
    ("doi", "DOI", 28),
    ("paper_link", "Paper link", 36),
    ("pdf_link", "PDF link", 36),
    ("citation_count", "Citation count", 16),
    ("source", "Source", 14),
    ("found_via", "Found via", 36),
    ("relevance", "Relevance", 12),
    ("abstract", "Abstract", 72),
]

_ILLEGAL = re.compile(r"[\000-\010\013\014\016-\037]")
_SLUG = re.compile(r"[^a-z0-9]+")
EXCEL_DIR = Path(__file__).resolve().parents[2] / "excel-files"


def excel_file(brief: str) -> Path:
    EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    slug = _SLUG.sub("-", brief.casefold()).strip("-")[:48] or "papers"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return EXCEL_DIR / f"{stamp}-{slug}.xlsx"


def _clean(value: object) -> str:
    return _ILLEGAL.sub("", str(value or ""))


def to_xlsx(papers: list[Paper]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Papers"
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1F3A5F")
    wrap = Alignment(wrap_text=True, vertical="top")

    for index, (_key, label, width) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(1, index, label)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
        sheet.column_dimensions[get_column_letter(index)].width = width

    link_columns = {"doi", "paper_link", "pdf_link"}
    for row_index, paper in enumerate(papers, start=2):
        record = paper.to_dict()
        for column, (key, _label, _width) in enumerate(COLUMNS, start=1):
            value = record[key]
            text = _clean(value if key != "citation_count" else value)
            if key == "citation_count":
                cell = sheet.cell(row_index, column, int(value or 0))
            elif key == "relevance":
                cell = sheet.cell(row_index, column, float(value or 0))
            else:
                cell = sheet.cell(row_index, column, text)
            cell.alignment = wrap
            if key in link_columns and text.startswith(("http://", "https://")):
                cell.hyperlink = text
                cell.font = Font(color="1D4E89", underline="single")

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{max(1, len(papers) + 1)}"
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
