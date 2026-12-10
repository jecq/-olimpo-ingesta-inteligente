from __future__ import annotations

import gc
import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_PROCESSED_SIDE = 2400
JPEG_QUALITY = 92
MIN_READABLE_SIDE = 120
MIN_LAPLACIAN_VARIANCE = 12.0


class UnreadableImageError(ValueError):
    """Imagen rechazada antes de Gemini por desenfoque o resolución insuficiente."""

    def __init__(self, message: str, *, laplacian_variance: float, width: int, height: int) -> None:
        super().__init__(message)
        self.laplacian_variance = laplacian_variance
        self.width = width
        self.height = height


@dataclass
class ReadabilityResult:
    is_readable: bool
    laplacian_variance: float
    width: int
    height: int
    reason: str | None = None


@dataclass
class AdaptiveAssetResult:
    card_jpeg_bytes: bytes
    width: int
    height: int
    asset_format: str
    perspective_corrected: bool
    laplacian_variance: float
    crop_pngs: dict[str, bytes]
    blocked_text_crops: list[str]


def evaluate_image_readability(
    image_bgr: np.ndarray,
    *,
    min_side: int = MIN_READABLE_SIDE,
    min_laplacian_var: float = MIN_LAPLACIAN_VARIANCE,
) -> ReadabilityResult:
    """Evalúa resolución mínima y nitidez Laplaciana antes de consumir tokens Gemini."""
    h, w = image_bgr.shape[:2]
    if min(h, w) < min_side:
        return ReadabilityResult(
            is_readable=False,
            laplacian_variance=0.0,
            width=w,
            height=h,
            reason=(
                f"Imagen con resolución insuficiente ({w}x{h}px; mínimo {min_side}px). "
                "Acércate más y vuelve a capturar."
            ),
        )

    gray: np.ndarray | None = None
    lap: np.ndarray | None = None
    try:
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        lap = cv2.Laplacian(gray, cv2.CV_64F)
        variance = float(lap.var())
    finally:
        del gray, lap

    if variance < min_laplacian_var:
        return ReadabilityResult(
            is_readable=False,
            laplacian_variance=round(variance, 2),
            width=w,
            height=h,
            reason=(
                f"Imagen borrosa o fuera de foco (nitidez={variance:.1f} < {min_laplacian_var}). "
                "Sostén el dispositivo firme con mejor iluminación."
            ),
        )

    return ReadabilityResult(
        is_readable=True,
        laplacian_variance=round(variance, 2),
        width=w,
        height=h,
    )


def _classify_asset_format(requested_asset_type: str, width: int, height: int) -> str:
    """Clasifica formato real sin forzar proporción fija 1.6:1."""
    if requested_asset_type == "BROCHURE_FLYER":
        return "BROCHURE_FLYER"
    if requested_asset_type == "CATALOG_FILE":
        return "CATALOG_FILE"
    if requested_asset_type == "FREE_PHOTO":
        return "FREE_PHOTO"

    ratio = width / float(max(height, 1))
    if 0.85 <= ratio <= 1.18:
        return "BUSINESS_CARD_SQUARE"
    if height > width:
        return "BUSINESS_CARD_VERTICAL"
    return "BUSINESS_CARD_HORIZONTAL"


def _order_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _try_natural_card_homography(image_bgr: np.ndarray) -> np.ndarray | None:
    """Detecta cuadrilátero nítido de tarjeta preservando proporción natural (H/V/cuadrada)."""
    orig_h, orig_w = image_bgr.shape[:2]
    max_dim = 800.0
    scale = 1.0
    resized: np.ndarray | None = None
    gray: np.ndarray | None = None
    edges: np.ndarray | None = None
    closed: np.ndarray | None = None
    try:
        if max(orig_h, orig_w) > max_dim:
            scale = max_dim / float(max(orig_h, orig_w))
            resized = cv2.resize(
                image_bgr,
                (max(1, round(orig_w * scale)), max(1, round(orig_h * scale))),
                interpolation=cv2.INTER_AREA,
            )
        else:
            resized = image_bgr

        rh, rw = resized.shape[:2]
        frame_area = float(rh * rw)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blur, 35, 110)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
        closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=2)

        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
            hull = cv2.convexHull(contour)
            hull_area = float(cv2.contourArea(hull))
            area_ratio = hull_area / max(frame_area, 1.0)
            if area_ratio < 0.16 or area_ratio > 0.92:
                continue

            peri = cv2.arcLength(hull, True)
            approx = cv2.approxPolyDP(hull, 0.03 * peri, True)
            if len(approx) != 4 or not cv2.isContourConvex(approx):
                continue

            pts = (approx.reshape(4, 2).astype("float32")) / scale
            ordered = _order_points(pts)
            (tl, tr, br, bl) = ordered
            out_w = round(max(float(np.linalg.norm(tr - tl)), float(np.linalg.norm(br - bl))))
            out_h = round(max(float(np.linalg.norm(bl - tl)), float(np.linalg.norm(br - tr))))
            if out_w < 160 or out_h < 160:
                continue

            dst = np.array(
                [[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]],
                dtype="float32",
            )
            matrix = cv2.getPerspectiveTransform(ordered, dst)
            return cv2.warpPerspective(
                image_bgr, matrix, (out_w, out_h), flags=cv2.INTER_CUBIC
            )
        return None
    finally:
        del resized, gray, edges, closed


def is_visual_product_crop(region_bgr: np.ndarray) -> bool:
    """Filtra recortes SKU reales y bloquea bloques de texto puro sobre fondo uniforme."""
    if region_bgr is None or region_bgr.size == 0:
        return False
    h, w = region_bgr.shape[:2]
    if min(h, w) < 28:
        return False

    aspect = w / float(max(h, 1))
    if aspect > 4.5 or aspect < 0.22:
        return False

    hsv: np.ndarray | None = None
    gray: np.ndarray | None = None
    try:
        hsv = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2HSV)
        sat = hsv[:, :, 1]
        sat_p85 = float(np.percentile(sat, 85))
        colorful_ratio = float(np.mean(sat > 26))

        # Imagen de producto real con coloración o empaque distintivo
        if sat_p85 >= 28.0 and colorful_ratio >= 0.08:
            return True

        # Región casi acromática: distinguir fotografía en escala de grises vs texto plano bimodal
        gray = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2GRAY)
        p5, p95 = np.percentile(gray, [5, 95])
        span = float(p95 - p5)
        if span < 18.0:
            return False

        # Píxeles en la banda intermedia (sombreados 3D / volumen real) vs texto bimodal puro
        mid_low = float(p5) + 0.20 * span
        mid_high = float(p95) - 0.20 * span
        midtone_ratio = float(np.mean((gray > mid_low) & (gray < mid_high)))
        return midtone_ratio >= 0.22
    finally:
        del hsv, gray


def _crop_region_png(image_bgr: np.ndarray, bbox: list[int]) -> tuple[bytes | None, bool]:
    """Recorta SKU visual real sin halos blancos (`>= 10%` margen en recortes pequeños/angostos)."""
    if len(bbox) != 4:
        return None, False
    h, w = image_bgr.shape[:2]
    ymin, xmin, ymax, xmax = [max(0, min(1000, int(v))) for v in bbox]
    if ymax <= ymin or xmax <= xmin:
        return None, False

    raw_y1 = round((ymin / 1000.0) * h)
    raw_x1 = round((xmin / 1000.0) * w)
    raw_y2 = round((ymax / 1000.0) * h)
    raw_x2 = round((xmax / 1000.0) * w)
    raw_h = max(1, raw_y2 - raw_y1)
    raw_w = max(1, raw_x2 - raw_x1)

    is_small_or_narrow = min(raw_w, raw_h) < 180 or (raw_w / float(raw_h) > 2.2)
    pad_ratio = 0.10 if is_small_or_narrow else 0.05
    pad_x = max(8, round(raw_w * pad_ratio))
    pad_y = max(8, round(raw_h * pad_ratio))

    y1 = max(0, raw_y1 - pad_y)
    x1 = max(0, raw_x1 - pad_x)
    y2 = min(h, raw_y2 + pad_y)
    x2 = min(w, raw_x2 + pad_x)
    if (y2 - y1) < 28 or (x2 - x1) < 28:
        return None, False

    region: np.ndarray | None = None
    buf = None
    try:
        region = image_bgr[y1:y2, x1:x2]
        if not is_visual_product_crop(region):
            return None, True  # Bloqueado explícitamente por ser texto puro / no producto visual

        ok, buf = cv2.imencode(".png", region, [int(cv2.IMWRITE_PNG_COMPRESSION), 3])
        if not ok or buf is None:
            return None, False
        return buf.tobytes(), False
    finally:
        del region, buf


def process_adaptive_asset(
    raw_bytes: bytes,
    *,
    requested_asset_type: str,
    crop_bboxes: dict[str, list[int]] | None = None,
    enforce_readability: bool = True,
) -> AdaptiveAssetResult:
    """Procesamiento multi-formato sin 1.6:1 forzado, anti-recorte de texto y limpieza en `finally`."""
    img_bgr: np.ndarray | None = None
    resized: np.ndarray | None = None
    warped: np.ndarray | None = None
    smooth_bgr: np.ndarray | None = None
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

        readability = evaluate_image_readability(working)
        if enforce_readability and not readability.is_readable:
            raise UnreadableImageError(
                readability.reason or "Imagen ilegible para procesamiento.",
                laplacian_variance=readability.laplacian_variance,
                width=readability.width,
                height=readability.height,
            )

        perspective_corrected = False
        if requested_asset_type == "BUSINESS_CARD":
            warped = _try_natural_card_homography(working)
            if warped is not None:
                working = warped
                perspective_corrected = True

        # Imagen suavizada ligera para evitar halos blancos al extraer crops/
        smooth_bgr = cv2.bilateralFilter(working, d=3, sigmaColor=16, sigmaSpace=16)

        out_h, out_w = working.shape[:2]
        asset_format = _classify_asset_format(requested_asset_type, out_w, out_h)

        ok, encoded = cv2.imencode(".jpg", working, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
        if not ok or encoded is None:
            raise RuntimeError("Error codificando el activo JPEG procesado.")
        jpeg_bytes = encoded.tobytes()

        crop_pngs: dict[str, bytes] = {}
        blocked_text_crops: list[str] = []
        if crop_bboxes:
            for sku_key, bbox in crop_bboxes.items():
                png_data, was_blocked_text = _crop_region_png(smooth_bgr, bbox)
                if png_data is not None:
                    crop_pngs[sku_key] = png_data
                elif was_blocked_text:
                    blocked_text_crops.append(sku_key)

        return AdaptiveAssetResult(
            card_jpeg_bytes=jpeg_bytes,
            width=out_w,
            height=out_h,
            asset_format=asset_format,
            perspective_corrected=perspective_corrected,
            laplacian_variance=readability.laplacian_variance,
            crop_pngs=crop_pngs,
            blocked_text_crops=blocked_text_crops,
        )
    finally:
        del img_bgr, resized, warped, smooth_bgr, rgb_arr, encoded
        gc.collect()
