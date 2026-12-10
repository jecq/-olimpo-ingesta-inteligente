from __future__ import annotations

import io

from openpyxl import Workbook
from pypdf import PdfWriter

from v2.workers.parsers.catalog_parser import parse_catalog_bytes
from v2.workers.tasks import execute_intake_job
from v2.workers.triage.classifier import AuditEvidenceFlags, TriageExtractionResult


def _build_400_row_csv() -> bytes:
    lines = ["sku,producto,precio_pen,tipo"]
    for idx in range(1, 405):
        lines.append(f"AB-{idx:04d},Arroz Extra {idx}kg,{12.5 + (idx % 10):.2f},PRODUCT")
    return "\n".join(lines).encode("utf-8")


def _build_400_row_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["Código", "Descripción", "Precio", "Tipo"])
    for idx in range(1, 405):
        ws.append([f"XL-{idx:04d}", f"Detergente Limpio {idx}", f"S/ {9.9 + (idx % 7):.2f}", "PRODUCT"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class CatalogStubClassifier:
    def classify_image(self, *, image_jpeg_bytes: bytes, asset_type: str, zone_id=None):
        raise AssertionError("No debe invocar classify_image en archivos CATALOG_FILE tabulares.")

    def classify_catalog_text(self, *, catalog_excerpt: str, items_count: int, zone_id=None):
        assert items_count >= 400
        return TriageExtractionResult(
            triage_decision="ADMITTED",
            domain_category="COMMERCE_PRODUCTS",
            target_vertical="OptiAbarrotes",
            confidence_score=0.93,
            business_name="Distribuidora Mayorista Lima",
            whatsapp_e164="+51944555666",
            audit_evidence=AuditEvidenceFlags(has_whatsapp=True),
        )


def test_parse_400_row_csv_and_xlsx_without_opencv(monkeypatch):
    # Prohibido pasar por OpenCV en archivos CATALOG_FILE
    import cv2

    def _forbid_cv2(*_args, **_kwargs):
        raise AssertionError("OpenCV no debe invocarse en parsers de catálogos.")

    monkeypatch.setattr(cv2, "imdecode", _forbid_cv2)
    monkeypatch.setattr(cv2, "cvtColor", _forbid_cv2)

    csv_res = parse_catalog_bytes(_build_400_row_csv(), object_key="raw/u/lista.csv")
    assert csv_res.file_format == "CSV"
    assert len(csv_res.items) == 404
    assert csv_res.items[0].sku == "AB-0001"
    assert csv_res.items[0].price_pen == 13.50
    assert csv_res.has_structured_catalog is True
    assert csv_res.has_visible_prices is True

    xlsx_res = parse_catalog_bytes(_build_400_row_xlsx(), object_key="raw/u/catalogo.xlsx")
    assert xlsx_res.file_format == "XLSX"
    assert len(xlsx_res.items) == 404
    assert xlsx_res.items[0].sku == "XL-0001"
    assert xlsx_res.items[0].price_pen == 10.90

    pdf_writer = PdfWriter()
    pdf_writer.add_blank_page(width=300, height=300)
    pdf_buf = io.BytesIO()
    pdf_writer.write(pdf_buf)
    pdf_res = parse_catalog_bytes(pdf_buf.getvalue(), object_key="raw/u/vacio.pdf")
    assert pdf_res.file_format == "PDF"


def test_catalog_file_pipeline_end_to_end_skips_vision(v2_env, make_google_jwt, monkeypatch):
    client = v2_env["client"]
    r2 = v2_env["r2"]
    db_factory = v2_env["db_factory"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    # Asegura que el pipeline visual NO sea llamado para .xlsx
    import v2.workers.tasks as tasks_mod

    monkeypatch.setattr(
        tasks_mod,
        "process_adaptive_asset",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("No debe invocar visión en .xlsx")),
    )

    presign = client.post(
        "/api/v2/intake/presign",
        headers={"Authorization": f"Bearer {seller_jwt}"},
        json={
            "asset_type": "CATALOG_FILE",
            "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "size_bytes": 500_000,
        },
    )
    assert presign.status_code == 200
    obj_key = presign.json()["object_key"]
    assert obj_key.endswith(".xlsx")
    r2.put_private_bytes(
        obj_key,
        _build_400_row_xlsx(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    commit = client.post(
        "/api/v2/intake/commit",
        headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-cat-xlsx-01"},
        json={
            "job_id": presign.json()["job_id"],
            "object_key": obj_key,
            "asset_type": "CATALOG_FILE",
        },
    ).json()

    with db_factory() as db:
        job = execute_intake_job(
            commit["job_id"],
            db=db,
            r2=r2,
            extractor=CatalogStubClassifier(),
            settings=v2_env["settings"],
        )
        assert job.status == "COMPLETED"
        contract = job.result_payload["smart_card_contract"]
        assert contract["media"]["asset_format"] == "CATALOG_FILE"
        assert len(contract["items"]) == 404
        assert all(i["image_url"] is None and i["is_real_product_crop"] is False for i in contract["items"])
