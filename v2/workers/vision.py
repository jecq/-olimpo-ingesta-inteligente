from __future__ import annotations

import gc
import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_PROCESSED_SIDE = 2200
JPEG_QUALITY = 92


@dataclass
class AdaptiveAssetResult:
    card_jpeg_bytes: bytes
    width: int
    height: int
    asset_format: str
    crop_pngs: dict[str, bytes]


def _classify_asset_format(requested_asset_type: str, width: int, height: int) -> str:
    """Clasifica formato adaptativo sin forzar proporción fija 1.6:1."""
    if requested_asset_type == "BROCHURE_FLYER":
        return "BROCHURE_FLYER"
    if requested_asset_type == "CATALOG_FILE":
        return "CATALOG_FILE"
    if requested_asset_type == "FREE_PHOTO":
        return "FREE_PHOTO"

    ratio = width / float(max(height, 1))
    if 0.88 <= ratio <= 1.15:
        return "BUSINESS_CARD_SQUARE"
    if height > width:
        return "BUSINESS_CARD_VERTICAL"
    return "BUSINESS_CARD_HORIZONTAL"


def _crop_region_png(image_bgr: np.ndarray, bbox: list[int]) -> bytes | None:
    if len(bbox) != 4:
        return None
    h, w = image_bgr.shape[:2]
    ymin, xmin, ymax, xmax = [max(0, min(1000, int(v))) for v in bbox]
    if ymax <= ymin or xmax <= xmin:
        return None

    y1 = max(0, round((ymin / 1000.0) * h) - 8)
    x1 = max(0, round((xmin / 1000.0) * w) - 8)
    y2 = min(h, round((ymax / 1000.0) * h) + 8)
    x2 = min(w, round((xmax / 1000.0) * w) + 8)
    if (y2 - y1) < 12 or (x2 - x1) < 12:
        return None

    region = None
    buf = None
    try:
        region = image_bgr[y1:y2, x1:x2]
        ok, buf = cv2.imencode(".png", region, [int(cv2.IMWRITE_PNG_COMPRESSION), 3])
        if not ok:
            return None
        return buf.tobytes()
    finally:
        del region, buf


def process_adaptive_asset(
    raw_bytes: bytes,
    *,
    requested_asset_type: str,
    crop_bboxes: dict[str, list[int]] | None = None,
) -> AdaptiveAssetResult:
    """Procesamiento de visión multi-formato con liberación explícita de memoria OpenCV en `finally`."""
    img_bgr: np.ndarray | None = None
    resized: np.ndarray | None = None
    rgb_arr: np.ndarray | None = None
    encoded = None

    try:
        with Image.open(io.BytesIO(raw_bytes)) as pil_img:
            normalized = ImageOps.exif_transpose(pil_img).convert("RGB")
            rgb_arr = np.asarray(normalized, dtype=np.uint8)
            img_bgr = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2BGR)

        if img_bgr is None:
            raise ValueError("No se pudo decodificar la imagen de entrada.")

        h, w = img_bgr.shape[:2]
        if max(h, w) > MAX_PROCESSED_SIDE:
            scale = MAX_PROCESSED_SIDE / float(max(h, w))
            resized = cv2.resize(
                img_bgr,
                (max(1, round(w * scale)), max(1, round(h * scale))),
                interpolation=cv2.INTER_AREA,
            )
            working = resized
        else:
            working = img_bgr

        out_h, out_w = working.shape[:2]
        asset_format = _classify_asset_format(requested_asset_type, out_w, out_h)

        ok, encoded = cv2.imencode(".jpg", working, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
        if not ok or encoded is None:
            raise RuntimeError("Error codificando el activo JPEG procesado.")
        jpeg_bytes = encoded.tobytes()

        crop_pngs: dict[str, bytes] = {}
        if crop_bboxes:
            for sku_key, bbox in crop_bboxes.items():
                png_data = _crop_region_png(working, bbox)
                if png_data:
                    crop_pngs[sku_key] = png_data

        return AdaptiveAssetResult(
            card_jpeg_bytes=jpeg_bytes,
            width=out_w,
            height=out_h,
            asset_format=asset_format,
            crop_pngs=crop_pngs,
        )
    finally:
        del img_bgr, resized, rgb_arr, encoded
        gc.collect()
