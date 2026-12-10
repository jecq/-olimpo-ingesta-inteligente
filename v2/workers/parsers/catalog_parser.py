from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from pypdf import PdfReader

# Nota contractual (adaptive-vision-pipeline.md): PROHIBIDO importar cv2 en parsers tabulares/PDF.

SKU_ALIASES = ("sku", "codigo", "código", "code", "id", "cod")
TITLE_ALIASES = (
    "nombre",
    "titulo",
    "título",
    "producto",
    "descripcion",
    "descripción",
    "name",
    "title",
    "item",
    "servicio",
)
PRICE_ALIASES = ("precio", "price", "precio_pen", "pvp", "valor", "tarifa", "monto", "soles")
KIND_ALIASES = ("tipo", "kind", "categoria_tipo")


@dataclass
class ParsedCatalogItem:
    sku: str
    title: str
    kind: str = "PRODUCT"
    price_pen: float | None = None


@dataclass
class ParsedCatalogResult:
    file_format: str
    items: list[ParsedCatalogItem] = field(default_factory=list)
    total_rows_read: int = 0
    raw_text_excerpt: str = ""
    has_structured_catalog: bool = False
    has_visible_prices: bool = False


def _clean_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9_áéíóúñ]+", "_", str(header or "").strip().lower()).strip("_")


def _parse_price(raw_val: Any) -> float | None:
    if raw_val is None:
        return None
    if isinstance(raw_val, (int, float)):
        val = float(raw_val)
        return round(val, 2) if val >= 0 else None
    text = str(raw_val).strip()
    if not text:
        return None
    text = text.replace("S/", "").replace("s/", "").replace("PEN", "").strip()
    text = text.replace(",", ".") if text.count(",") == 1 and "." not in text else text.replace(",", "")
    match = re.search(r"\d+(?:\.\d+)?", text)
    if not match:
        return None
    val = float(match.group(0))
    return round(val, 2) if val >= 0 else None


def _resolve_column_indices(headers: list[str]) -> tuple[int | None, int | None, int | None, int | None]:
    cleaned = [_clean_header(h) for h in headers]
    sku_idx = next((i for i, h in enumerate(cleaned) if any(a == h or a in h for a in SKU_ALIASES)), None)
    title_idx = next(
        (i for i, h in enumerate(cleaned) if any(a == h or a in h for a in TITLE_ALIASES)), None
    )
    price_idx = next(
        (i for i, h in enumerate(cleaned) if any(a == h or a in h for a in PRICE_ALIASES)), None
    )
    kind_idx = next((i for i, h in enumerate(cleaned) if any(a == h or a in h for a in KIND_ALIASES)), None)
    return sku_idx, title_idx, price_idx, kind_idx


def _normalize_row(
    row_values: list[Any],
    row_num: int,
    *,
    sku_idx: int | None,
    title_idx: int | None,
    price_idx: int | None,
    kind_idx: int | None,
) -> ParsedCatalogItem | None:
    if not row_values or all(v is None or str(v).strip() == "" for v in row_values):
        return None

    def _cell(idx: int | None) -> Any:
        if idx is None or idx >= len(row_values):
            return None
        return row_values[idx]

    raw_title = _cell(title_idx)
    if raw_title is None or str(raw_title).strip() == "":
        # Fallback: primer texto no numérico disponible si la cabecera fue ambigua
        for idx, v in enumerate(row_values):
            if idx in (sku_idx, price_idx, kind_idx):
                continue
            if v is not None and str(v).strip():
                raw_title = v
                break

    title = str(raw_title or "").strip()
    if not title:
        return None

    raw_sku = _cell(sku_idx)
    sku = re.sub(r"\s+", "-", str(raw_sku or "").strip().upper()) if raw_sku else f"CAT-{row_num:04d}"
    price_pen = _parse_price(_cell(price_idx))

    raw_kind = str(_cell(kind_idx) or "").strip().upper()
    kind = "SERVICE" if raw_kind in ("SERVICE", "SERVICIO", "SERVICIOS") else "PRODUCT"

    return ParsedCatalogItem(sku=sku[:48], title=title[:180], kind=kind, price_pen=price_pen)


def _decode_csv_text(raw_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def parse_csv_catalog(raw_bytes: bytes) -> ParsedCatalogResult:
    text = _decode_csv_text(raw_bytes)
    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = list(reader)
    if not rows:
        return ParsedCatalogResult(file_format="CSV")

    headers = rows[0]
    sku_idx, title_idx, price_idx, kind_idx = _resolve_column_indices(headers)
    items: list[ParsedCatalogItem] = []

    for idx, row in enumerate(rows[1:], start=1):
        parsed = _normalize_row(
            row,
            idx,
            sku_idx=sku_idx,
            title_idx=title_idx,
            price_idx=price_idx,
            kind_idx=kind_idx,
        )
        if parsed is not None:
            items.append(parsed)

    has_prices = any(item.price_pen is not None for item in items)
    return ParsedCatalogResult(
        file_format="CSV",
        items=items,
        total_rows_read=max(0, len(rows) - 1),
        raw_text_excerpt="\n".join(", ".join(i.title for i in items[:15]).split(", ")),
        has_structured_catalog=len(items) > 0,
        has_visible_prices=has_prices,
    )


def parse_xlsx_catalog(raw_bytes: bytes) -> ParsedCatalogResult:
    wb = load_workbook(filename=io.BytesIO(raw_bytes), read_only=True, data_only=True)
    items: list[ParsedCatalogItem] = []
    total_rows = 0
    try:
        sheet = wb.active
        row_iter = sheet.iter_rows(values_only=True)
        headers_tuple = next(row_iter, None)
        if headers_tuple is None:
            return ParsedCatalogResult(file_format="XLSX")

        headers = [str(h or "") for h in headers_tuple]
        sku_idx, title_idx, price_idx, kind_idx = _resolve_column_indices(headers)

        for idx, row in enumerate(row_iter, start=1):
            total_rows += 1
            parsed = _normalize_row(
                list(row),
                idx,
                sku_idx=sku_idx,
                title_idx=title_idx,
                price_idx=price_idx,
                kind_idx=kind_idx,
            )
            if parsed is not None:
                items.append(parsed)
    finally:
        wb.close()

    has_prices = any(item.price_pen is not None for item in items)
    return ParsedCatalogResult(
        file_format="XLSX",
        items=items,
        total_rows_read=total_rows,
        raw_text_excerpt="\n".join(i.title for i in items[:15]),
        has_structured_catalog=len(items) > 0,
        has_visible_prices=has_prices,
    )


def parse_pdf_catalog(raw_bytes: bytes) -> ParsedCatalogResult:
    reader = PdfReader(io.BytesIO(raw_bytes))
    extracted_lines: list[str] = []
    for page in reader.pages:
        page_text = (page.extract_text() or "").strip()
        if page_text:
            extracted_lines.extend(line.strip() for line in page_text.splitlines() if line.strip())

    items: list[ParsedCatalogItem] = []
    for idx, line in enumerate(extracted_lines, start=1):
        price_match = re.search(r"(?:S/|PEN)\s*(\d+(?:[.,]\d{1,2})?)", line, flags=re.IGNORECASE)
        if price_match:
            price = _parse_price(price_match.group(1))
            title = line[: price_match.start()].strip(" -:|·\t") or f"Ítem {idx}"
            items.append(
                ParsedCatalogItem(
                    sku=f"PDF-{idx:04d}",
                    title=title[:180],
                    kind="PRODUCT",
                    price_pen=price,
                )
            )

    return ParsedCatalogResult(
        file_format="PDF",
        items=items,
        total_rows_read=len(extracted_lines),
        raw_text_excerpt="\n".join(extracted_lines[:25]),
        has_structured_catalog=len(items) > 0 or len(extracted_lines) > 0,
        has_visible_prices=any(i.price_pen is not None for i in items),
    )


def parse_catalog_bytes(
    raw_bytes: bytes,
    *,
    object_key: str,
    mime_type: str = "",
) -> ParsedCatalogResult:
    """Enruta catálogos .xlsx / .csv / .pdf directo a parsers sin invocar OpenCV."""
    ext = Path(object_key).suffix.lower()
    mime = mime_type.strip().lower()

    if ext in (".xlsx", ".xlsm") or "spreadsheetml" in mime:
        return parse_xlsx_catalog(raw_bytes)
    if ext == ".csv" or "csv" in mime:
        return parse_csv_catalog(raw_bytes)
    if ext == ".pdf" or "pdf" in mime or raw_bytes.startswith(b"%PDF"):
        return parse_pdf_catalog(raw_bytes)

    raise ValueError(f"Formato de catálogo no soportado en parsers: key={object_key}, mime={mime}")
