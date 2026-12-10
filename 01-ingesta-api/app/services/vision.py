from __future__ import annotations

import gc
import io
import logging
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.schemas import VisionProcessingInfo

logger = logging.getLogger(__name__)

EXIF_ORIENTATION_TAG = 274
DEFAULT_SUPERRES_MODEL_FILENAME = "FSRCNN_x2.pb"
DEFAULT_SUPERRES_MODEL_URL = (
    "https://github.com/Saafke/FSRCNN_Tensorflow/raw/master/models/FSRCNN_x2.pb"
)
CARD_JPEG_QUALITY = 94
MAX_DECODED_SIDE = 2400
SUPERRES_TILE_SIZE = 256
SUPERRES_TILE_PAD = 16

_SUPERRES_LOCK = threading.Lock()
_SUPERRES_MODEL_PATHS: dict[str, Optional[Path]] = {}


@dataclass
class PreparedCardImage:
    image_bgr: np.ndarray
    crop_source_bgr: np.ndarray
    jpeg_bytes: bytes
    info: VisionProcessingInfo


@dataclass
class RectifiedImageResult:
    image_bgr: np.ndarray
    crop_source_bgr: np.ndarray
    jpeg_bytes: bytes
    saved_path: Optional[Path]
    public_url: str
    info: VisionProcessingInfo


def decode_with_exif_normalization(image_bytes: bytes) -> Tuple[np.ndarray, bool]:
    """Decodifica bytes de imagen aplicando primero la orientación EXIF real a los píxeles."""
    exif_applied = False
    try:
        with Image.open(io.BytesIO(image_bytes)) as pil_img:
            exif = pil_img.getexif()
            orientation = exif.get(EXIF_ORIENTATION_TAG, 1) if exif else 1
            if orientation not in (None, 1):
                exif_applied = True
            normalized = ImageOps.exif_transpose(pil_img)
            rgb = normalized.convert("RGB")
            rgb_arr = np.asarray(rgb, dtype=np.uint8)
            bgr = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2BGR)
            return _cap_decoded_resolution(bgr), exif_applied
    except Exception:
        # Respaldo OpenCV si Pillow no soporta el contenedor
        np_buf = np.frombuffer(image_bytes, dtype=np.uint8)
        decoded = cv2.imdecode(np_buf, cv2.IMREAD_COLOR)
        if decoded is None:
            raise ValueError(
                "No se pudo decodificar la imagen. Sube un archivo JPG, PNG o WebP válido."
            )
        return _cap_decoded_resolution(decoded), False


def _cap_decoded_resolution(image_bgr: np.ndarray) -> np.ndarray:
    """Limita fotos ultra-grandes (ej. 12-48MP) a 2400px para evitar picos OOM en contenedores 512MB."""
    h, w = image_bgr.shape[:2]
    max_side = max(h, w)
    if max_side <= MAX_DECODED_SIDE:
        return image_bgr
    scale = MAX_DECODED_SIDE / float(max_side)
    return cv2.resize(
        image_bgr,
        (int(round(w * scale)), int(round(h * scale))),
        interpolation=cv2.INTER_AREA,
    )


def rotate_image_clockwise(image_bgr: np.ndarray, degrees: int) -> np.ndarray:
    """Rota los píxeles en sentido horario por múltiplos exactos de 90 grados."""
    deg = degrees % 360
    if deg == 90:
        return cv2.rotate(image_bgr, cv2.ROTATE_90_CLOCKWISE)
    if deg == 180:
        return cv2.rotate(image_bgr, cv2.ROTATE_180)
    if deg == 270:
        return cv2.rotate(image_bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return image_bgr


def rotate_bbox_clockwise(bbox: List[int], degrees: int) -> List[int]:
    """Transforma coordenadas normalizadas [ymin, xmin, ymax, xmax] (0..1000) tras rotar la imagen."""
    if len(bbox) != 4:
        return bbox
    ymin, xmin, ymax, xmax = [max(0, min(1000, int(round(v)))) for v in bbox]
    deg = degrees % 360

    if deg == 90:
        ny1, nx1, ny2, nx2 = xmin, 1000 - ymax, xmax, 1000 - ymin
    elif deg == 180:
        ny1, nx1, ny2, nx2 = 1000 - ymax, 1000 - xmax, 1000 - ymin, 1000 - xmin
    elif deg == 270:
        ny1, nx1, ny2, nx2 = 1000 - xmax, ymin, 1000 - xmin, ymax
    else:
        ny1, nx1, ny2, nx2 = ymin, xmin, ymax, xmax

    return [
        max(0, min(1000, min(ny1, ny2))),
        max(0, min(1000, min(nx1, nx2))),
        max(0, min(1000, max(ny1, ny2))),
        max(0, min(1000, max(nx1, nx2))),
    ]


def _order_points(pts: np.ndarray) -> np.ndarray:
    """Ordena 4 puntos en sentido: top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]

    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _expand_quad_with_margin(
    pts: np.ndarray,
    image_width: int,
    image_height: int,
    margin_ratio: float = 0.04,
) -> np.ndarray:
    """Expande suavemente el cuadrilátero (ej. 4%) para preservar bordes y texto sin incluir fondo extra."""
    ordered = _order_points(pts)
    centroid = ordered.mean(axis=0)
    expanded = centroid + (ordered - centroid) * (1.0 + margin_ratio)
    expanded[:, 0] = np.clip(expanded[:, 0], 0.0, float(image_width - 1))
    expanded[:, 1] = np.clip(expanded[:, 1], 0.0, float(image_height - 1))
    return expanded.astype("float32")


def _four_point_transform(image: np.ndarray, pts: np.ndarray) -> np.ndarray:
    rect = _order_points(pts)
    (tl, tr, br, bl) = rect

    width_a = float(np.linalg.norm(br - bl))
    width_b = float(np.linalg.norm(tr - tl))
    max_width = max(int(round(max(width_a, width_b))), 1)

    height_a = float(np.linalg.norm(tr - br))
    height_b = float(np.linalg.norm(tl - bl))
    max_height = max(int(round(max(height_a, height_b))), 1)

    dst = np.array(
        [
            [0, 0],
            [max_width - 1, 0],
            [max_width - 1, max_height - 1],
            [0, max_height - 1],
        ],
        dtype="float32",
    )

    matrix = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(image, matrix, (max_width, max_height), flags=cv2.INTER_CUBIC)


def _extract_quad_from_contour(contour: np.ndarray) -> Optional[Tuple[np.ndarray, float]]:
    """Extrae un cuadrilátero desde un contorno, soportando tanto esquinas rectas como redondeadas."""
    hull = cv2.convexHull(contour)
    hull_area = float(cv2.contourArea(hull))
    if hull_area <= 0:
        return None

    peri = cv2.arcLength(hull, True)
    for eps in (0.02, 0.03, 0.045):
        approx = cv2.approxPolyDP(hull, eps * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            pts = approx.reshape(4, 2).astype("float32")
            rect_area = float(cv2.contourArea(pts))
            if rect_area > 0:
                solidity = min(1.0, hull_area / rect_area)
                return pts, solidity

    # Respaldo para tarjetas con esquinas redondeadas usando rectángulo de área mínima
    min_rect = cv2.minAreaRect(hull)
    (_, (rw, rh), _) = min_rect
    box_area = float(rw * rh)
    if box_area <= 0:
        return None
    rectangularity = hull_area / box_area
    if rectangularity >= 0.78:
        box = cv2.boxPoints(min_rect).astype("float32")
        return box, rectangularity

    return None


def _build_card_candidate_masks(resized: np.ndarray) -> List[np.ndarray]:
    """Construye máscaras complementarias (bordes LAB + sustracción de fondo de mesa)."""
    h, w = resized.shape[:2]
    lab = cv2.cvtColor(resized, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)

    # 1. Bordes multi-canal sobre imagen suavizada preservando aristas (bilateral)
    l_smooth = cv2.bilateralFilter(l_ch, d=7, sigmaColor=50, sigmaSpace=50)
    edges_l_low = cv2.Canny(l_smooth, 18, 58)
    edges_l_mid = cv2.Canny(l_smooth, 35, 110)
    edges_a = cv2.Canny(cv2.GaussianBlur(a_ch, (5, 5), 0), 15, 45)
    edges_b = cv2.Canny(cv2.GaussianBlur(b_ch, (5, 5), 0), 15, 45)

    combined_low = cv2.bitwise_or(edges_l_low, cv2.bitwise_or(edges_a, edges_b))
    combined_mid = cv2.bitwise_or(edges_l_mid, cv2.bitwise_or(edges_a, edges_b))

    k7 = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    k11 = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11))
    mask_edges_low = cv2.morphologyEx(combined_low, cv2.MORPH_CLOSE, k7, iterations=2)
    mask_edges_mid = cv2.morphologyEx(combined_mid, cv2.MORPH_CLOSE, k11, iterations=2)

    # 2. Sustracción de fondo muestreando la franja exterior (color de la mesa/superficie)
    border_pad_y = max(6, int(h * 0.05))
    border_pad_x = max(6, int(w * 0.05))
    border_samples = np.concatenate(
        [
            lab[:border_pad_y, :, :].reshape(-1, 3),
            lab[h - border_pad_y :, :, :].reshape(-1, 3),
            lab[:, :border_pad_x, :].reshape(-1, 3),
            lab[:, w - border_pad_x :, :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_median = np.median(border_samples.astype("float32"), axis=0)
    lab_f = lab.astype("float32")
    delta_l = lab_f[:, :, 0] - bg_median[0]
    delta_a = lab_f[:, :, 1] - bg_median[1]
    delta_b = lab_f[:, :, 2] - bg_median[2]
    dist = np.sqrt(delta_l * delta_l + 1.6 * delta_a * delta_a + 1.6 * delta_b * delta_b)
    dist_u8 = np.clip(dist * 2.0, 0, 255).astype("uint8")
    dist_blur = cv2.GaussianBlur(dist_u8, (5, 5), 0)

    _, mask_otsu = cv2.threshold(dist_blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask_otsu = cv2.morphologyEx(mask_otsu, cv2.MORPH_CLOSE, k11, iterations=2)
    mask_otsu = cv2.morphologyEx(mask_otsu, cv2.MORPH_OPEN, k7, iterations=1)

    fixed_thr = int(max(24, min(68, np.percentile(dist_blur, 68))))
    _, mask_bg_gentle = cv2.threshold(dist_blur, fixed_thr, 255, cv2.THRESH_BINARY)
    mask_bg_gentle = cv2.morphologyEx(mask_bg_gentle, cv2.MORPH_CLOSE, k11, iterations=2)
    mask_bg_gentle = cv2.morphologyEx(mask_bg_gentle, cv2.MORPH_OPEN, k7, iterations=1)

    return [mask_edges_low, mask_edges_mid, mask_otsu, mask_bg_gentle]


def _score_card_quad(
    pts: np.ndarray,
    rectangularity: float,
    resized_w: int,
    resized_h: int,
    edge_map: np.ndarray,
) -> float:
    """Puntúa qué tan probable es que un cuadrilátero corresponda a una tarjeta de negocio."""
    ordered = _order_points(pts)
    (tl, tr, br, bl) = ordered

    w1 = float(np.linalg.norm(tr - tl))
    w2 = float(np.linalg.norm(br - bl))
    h1 = float(np.linalg.norm(bl - tl))
    h2 = float(np.linalg.norm(br - tr))
    avg_w = 0.5 * (w1 + w2)
    avg_h = 0.5 * (h1 + h2)

    if avg_w < 80 or avg_h < 60:
        return -1.0

    # Consistencia de lados opuestos (evita trapecios degenerados)
    if max(w1, w2) / max(min(w1, w2), 1.0) > 1.45:
        return -1.0
    if max(h1, h2) / max(min(h1, h2), 1.0) > 1.45:
        return -1.0

    aspect = max(avg_w, avg_h) / max(min(avg_w, avg_h), 1.0)
    if aspect < 1.15 or aspect > 2.35:
        return -1.0

    area = float(cv2.contourArea(ordered))
    frame_area = float(resized_w * resized_h)
    area_ratio = area / frame_area
    if area_ratio < 0.08 or area_ratio > 0.94:
        return -1.0

    # Penaliza candidatos pegados a los bordes del encuadre (piernas, teclado, sombra de mesa)
    margin = 4.0
    borders_touched = 0
    if np.min(ordered[:, 0]) <= margin:
        borders_touched += 1
    if np.max(ordered[:, 0]) >= resized_w - margin:
        borders_touched += 1
    if np.min(ordered[:, 1]) <= margin:
        borders_touched += 1
    if np.max(ordered[:, 1]) >= resized_h - margin:
        borders_touched += 1
    if borders_touched >= 3:
        return -1.0

    # Cercanía al centro del encuadre (las tarjetas se fotografían centradas)
    cx, cy = ordered.mean(axis=0)
    dx = (cx - resized_w / 2.0) / (resized_w / 2.0)
    dy = (cy - resized_h / 2.0) / (resized_h / 2.0)
    center_dist = float(np.hypot(dx, dy))
    center_score = max(0.0, 1.0 - center_dist * 0.85)

    # Cercanía a relación de aspecto estándar de tarjeta (~1.62)
    aspect_score = max(0.0, 1.0 - abs(aspect - 1.62) / 0.85)

    # Contenido visual interno (texto/logos/QR generan densidad de bordes dentro de la tarjeta)
    poly_mask = np.zeros((resized_h, resized_w), dtype=np.uint8)
    cv2.fillConvexPoly(poly_mask, ordered.astype(np.int32), 255)
    interior_pixels = float(cv2.countNonZero(poly_mask))
    interior_edges = float(cv2.countNonZero(cv2.bitwise_and(edge_map, poly_mask)))
    edge_density = interior_edges / max(interior_pixels, 1.0)
    if edge_density < 0.012:
        return -1.0
    detail_score = min(1.0, edge_density / 0.09)

    border_penalty = 0.22 * borders_touched
    area_score = min(1.0, area_ratio / 0.35)

    return (
        0.30 * rectangularity
        + 0.25 * aspect_score
        + 0.22 * center_score
        + 0.15 * detail_score
        + 0.08 * area_score
        - border_penalty
    )


def _detect_card_quadrilateral(image: np.ndarray) -> Optional[np.ndarray]:
    """Detecta el cuadrilátero más fiable de la tarjeta combinando bordes LAB y sustracción de fondo."""
    orig_h, orig_w = image.shape[:2]
    max_dim = 900.0
    scale = 1.0
    if max(orig_h, orig_w) > max_dim:
        scale = max_dim / float(max(orig_h, orig_w))
        resized = cv2.resize(
            image,
            (int(round(orig_w * scale)), int(round(orig_h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        resized = image.copy()

    rh, rw = resized.shape[:2]
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    edge_map = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 30, 100)

    best_pts: Optional[np.ndarray] = None
    best_score = 0.52  # Umbral mínimo de confianza; si no se supera, fallback seguro

    for mask in _build_card_candidate_masks(resized):
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            continue
        contours = sorted(contours, key=cv2.contourArea, reverse=True)[:10]
        for contour in contours:
            extracted = _extract_quad_from_contour(contour)
            if extracted is None:
                continue
            pts, rectangularity = extracted
            score = _score_card_quad(pts, rectangularity, rw, rh, edge_map)
            if score > best_score:
                best_score = score
                best_pts = pts

    if best_pts is None:
        return None

    return best_pts / scale


def _ensure_fsrcnn_model_path(
    models_dir: Optional[Path],
    model_url: str = DEFAULT_SUPERRES_MODEL_URL,
) -> Optional[Path]:
    """Asegura el archivo FSRCNN_x2.pb en disco sin retener buffers C++ de cv2.dnn en RAM."""
    if not hasattr(cv2, "dnn_superres"):
        return None

    target_dir = models_dir or (Path(__file__).resolve().parent.parent.parent / "models")
    model_path = target_dir / DEFAULT_SUPERRES_MODEL_FILENAME
    cache_key = str(model_path.resolve())

    with _SUPERRES_LOCK:
        if cache_key in _SUPERRES_MODEL_PATHS:
            cached = _SUPERRES_MODEL_PATHS[cache_key]
            if cached is not None and cached.exists() and cached.stat().st_size >= 10_000:
                return cached
            return None

        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            if not model_path.exists() or model_path.stat().st_size < 10_000:
                if model_url:
                    req = urllib.request.Request(
                        model_url,
                        headers={"User-Agent": "OlimpoIngestaAPI/1.0"},
                    )
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        data = resp.read()
                    if len(data) >= 10_000:
                        model_path.write_bytes(data)

            if not model_path.exists() or model_path.stat().st_size < 10_000:
                _SUPERRES_MODEL_PATHS[cache_key] = None
                return None

            _SUPERRES_MODEL_PATHS[cache_key] = model_path
            logger.info("Modelo OpenCV DNN SuperRes FSRCNN x2 listo en %s", model_path)
            return model_path
        except Exception as exc:
            logger.warning(
                "No se pudo preparar FSRCNN x2 (se usará fallback INTER_LANCZOS4): %s", exc
            )
            _SUPERRES_MODEL_PATHS[cache_key] = None
            return None


def _upsample_fsrcnn_tiled(
    image: np.ndarray,
    model_path: Path,
    tile_size: int = SUPERRES_TILE_SIZE,
    pad: int = SUPERRES_TILE_PAD,
    scale: int = 2,
) -> np.ndarray:
    """Ejecuta FSRCNN x2 por mosaicos 256x256 con solape para mantener la RAM <150MB y liberar al terminar."""
    h, w = image.shape[:2]
    out = np.empty((h * scale, w * scale, 3), dtype=np.uint8)
    sr = cv2.dnn_superres.DnnSuperResImpl_create()
    try:
        sr.readModel(str(model_path))
        sr.setModel("fsrcnn", scale)
        for y in range(0, h, tile_size):
            for x in range(0, w, tile_size):
                y1 = max(0, y - pad)
                x1 = max(0, x - pad)
                y2 = min(h, y + tile_size + pad)
                x2 = min(w, x + tile_size + pad)
                up = sr.upsample(image[y1:y2, x1:x2])
                ty1 = (y - y1) * scale
                tx1 = (x - x1) * scale
                ty2 = ty1 + min(tile_size, h - y) * scale
                tx2 = tx1 + min(tile_size, w - x) * scale
                out[
                    y * scale : y * scale + (ty2 - ty1),
                    x * scale : x * scale + (tx2 - tx1),
                ] = up[ty1:ty2, tx1:tx2]
                del up
        return out
    finally:
        del sr
        gc.collect()


def _upscale_card_resolution(
    image: np.ndarray,
    *,
    perspective_corrected: bool,
    models_dir: Optional[Path],
    enable_superres: bool,
    superres_min_width: int,
    target_min_width: int,
    superres_model_url: str,
) -> Tuple[np.ndarray, List[str]]:
    """Conserva resolución nativa del cuadrilátero y aplica SuperRes FSRCNN x2 (en mosaicos) o Lanczos4."""
    applied: List[str] = []
    working = image
    cur_h, cur_w = working.shape[:2]

    # 1. Si el ancho recortado es menor a superres_min_width (ej. <1200px), aplica FSRCNN x2 en mosaicos o Lanczos4
    if perspective_corrected and cur_w < superres_min_width:
        sr_done = False
        if enable_superres:
            model_path = _ensure_fsrcnn_model_path(models_dir, model_url=superres_model_url)
            if model_path is not None:
                try:
                    with _SUPERRES_LOCK:
                        working = _upsample_fsrcnn_tiled(working, model_path)
                    applied.append("superres_fsrcnn_x2")
                    sr_done = True
                except Exception as exc:
                    logger.warning("Fallo ejecutando FSRCNN x2, usando Lanczos4: %s", exc)

        if not sr_done:
            desired_w = max(target_min_width, cur_w * 2)
            scale = desired_w / float(cur_w)
            working = cv2.resize(
                working,
                (int(round(cur_w * scale)), int(round(cur_h * scale))),
                interpolation=cv2.INTER_LANCZOS4,
            )
            applied.append("lanczos4_upscale")

    # 2. Asegura al menos target_min_width (1400px) en tarjetas rectificadas
    cur_h, cur_w = working.shape[:2]
    if perspective_corrected and cur_w < target_min_width:
        scale = target_min_width / float(cur_w)
        working = cv2.resize(
            working,
            (int(round(cur_w * scale)), int(round(cur_h * scale))),
            interpolation=cv2.INTER_LANCZOS4,
        )
        applied.append("lanczos4_min_1400px")

    # 3. Tope generoso (2200px) para preservar resolución nativa Full HD sin sobrepeso excesivo
    cur_h, cur_w = working.shape[:2]
    if max(cur_h, cur_w) > 2200:
        resize_ratio = 2200.0 / float(max(cur_h, cur_w))
        working = cv2.resize(
            working,
            (int(round(cur_w * resize_ratio)), int(round(cur_h * resize_ratio))),
            interpolation=cv2.INTER_AREA,
        )

    return working, applied


def _enhance_card_readability(
    image: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """Reducción de ruido preservando bordes + CLAHE moderado + nitidez suave.

    Devuelve `(sharpened_for_card, smooth_for_crops, enhancements)` para que los recortes
    de SKUs en `/static/crops/` no hereden halos blancos del `unsharp_mask`.
    """
    enhancements: List[str] = []

    # 1. Filtro bilateral ligero: suaviza grano en fondos oscuros/texturizados preservando aristas
    denoised = cv2.bilateralFilter(image, d=5, sigmaColor=22, sigmaSpace=22)
    enhancements.append("bilateral_denoise")

    # 2. CLAHE moderado en canal L para equilibrar luz sin levantar ruido de fondo
    lab = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.35, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l_channel)
    merged = cv2.merge((l_enhanced, a_channel, b_channel))
    balanced = cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
    enhancements.append("clahe_contrast_moderate")

    # 3. Unsharp mask suave solo para la tarjeta completa; los recortes SKU usan `balanced`
    gaussian = cv2.GaussianBlur(balanced, (0, 0), sigmaX=1.0)
    sharpened = cv2.addWeighted(balanced, 1.14, gaussian, -0.14, 0)
    enhancements.append("unsharp_mask_gentle")

    return sharpened, balanced, enhancements


def preprocess_card(
    image_bytes: bytes,
    margin_ratio: float = 0.04,
    *,
    models_dir: Optional[Path] = None,
    enable_superres: bool = True,
    superres_min_width: int = 1200,
    target_min_width: int = 1400,
    superres_model_url: str = DEFAULT_SUPERRES_MODEL_URL,
) -> PreparedCardImage:
    """Normaliza EXIF, recorta en resolución nativa, aplica SuperRes/Lanczos4 + denoise sin guardar aún."""
    decoded, exif_applied = decode_with_exif_normalization(image_bytes)

    orig_h, orig_w = decoded.shape[:2]
    if orig_w < 80 or orig_h < 80:
        raise ValueError("La imagen es demasiado pequeña (mínimo 80x80 píxeles).")

    quad = _detect_card_quadrilateral(decoded)
    perspective_corrected = False
    working = decoded

    if quad is not None:
        expanded_quad = _expand_quad_with_margin(quad, orig_w, orig_h, margin_ratio=margin_ratio)
        warped = _four_point_transform(decoded, expanded_quad)
        wh, ww = warped.shape[:2]
        if ww >= 160 and wh >= 100 and 0.35 <= (ww / float(wh)) <= 3.2:
            working = warped
            perspective_corrected = True

    del decoded

    working, scale_enhancements = _upscale_card_resolution(
        working,
        perspective_corrected=perspective_corrected,
        models_dir=models_dir,
        enable_superres=enable_superres,
        superres_min_width=superres_min_width,
        target_min_width=target_min_width,
        superres_model_url=superres_model_url,
    )

    enhanced, smooth_for_crops, enhancements = _enhance_card_readability(working)
    enhancements = scale_enhancements + enhancements
    if perspective_corrected:
        enhancements.insert(0, "homography_perspective_rectification")
    else:
        enhancements.insert(0, "full_frame_preserved")
    if exif_applied:
        enhancements.insert(0, "exif_orientation_normalized")

    rect_h, rect_w = enhanced.shape[:2]
    encode_ok, jpeg_arr = cv2.imencode(
        ".jpg", enhanced, [int(cv2.IMWRITE_JPEG_QUALITY), CARD_JPEG_QUALITY]
    )
    if not encode_ok:
        raise RuntimeError("Error interno al codificar la tarjeta rectificada.")

    return PreparedCardImage(
        image_bgr=enhanced,
        crop_source_bgr=smooth_for_crops,
        jpeg_bytes=jpeg_arr.tobytes(),
        info=VisionProcessingInfo(
            perspective_corrected=perspective_corrected,
            exif_orientation_applied=exif_applied,
            rotation_applied_degrees=0,
            original_width=orig_w,
            original_height=orig_h,
            rectified_width=rect_w,
            rectified_height=rect_h,
            enhancements_applied=enhancements,
        ),
    )


def finalize_card_image(
    prepared: PreparedCardImage,
    clockwise_rotation_degrees: int = 0,
) -> Tuple[np.ndarray, np.ndarray, bytes, VisionProcessingInfo]:
    """Aplica la rotación final de lectura y devuelve `(card_bgr, crop_source_bgr, jpeg_bytes, info)`."""
    deg = clockwise_rotation_degrees % 360
    final_bgr = prepared.image_bgr
    final_crop_source = prepared.crop_source_bgr
    enhancements = list(prepared.info.enhancements_applied)

    if deg in (90, 180, 270):
        final_bgr = rotate_image_clockwise(final_bgr, deg)
        final_crop_source = rotate_image_clockwise(final_crop_source, deg)
        enhancements.append(f"reading_orientation_rotated_{deg}deg_cw")

    final_h, final_w = final_bgr.shape[:2]
    if deg == 0:
        jpeg_bytes = prepared.jpeg_bytes
    else:
        encode_ok, jpeg_arr = cv2.imencode(
            ".jpg", final_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), CARD_JPEG_QUALITY]
        )
        if not encode_ok:
            raise RuntimeError("Error interno al codificar la tarjeta rotada.")
        jpeg_bytes = jpeg_arr.tobytes()

    info = VisionProcessingInfo(
        perspective_corrected=prepared.info.perspective_corrected,
        exif_orientation_applied=prepared.info.exif_orientation_applied,
        rotation_applied_degrees=deg,
        original_width=prepared.info.original_width,
        original_height=prepared.info.original_height,
        rectified_width=final_w,
        rectified_height=final_h,
        enhancements_applied=enhancements,
    )
    return final_bgr, final_crop_source, jpeg_bytes, info


def finalize_and_save_card(
    prepared: PreparedCardImage,
    ingestion_id: str,
    cards_dir: Path,
    clockwise_rotation_degrees: int = 0,
) -> RectifiedImageResult:
    """Aplica la rotación final de lectura y guarda localmente la tarjeta en JPEG calidad 94."""
    final_bgr, final_crop_source, jpeg_bytes, info = finalize_card_image(
        prepared, clockwise_rotation_degrees=clockwise_rotation_degrees
    )

    cards_dir.mkdir(parents=True, exist_ok=True)
    saved_path = cards_dir / f"{ingestion_id}.jpg"
    saved_path.write_bytes(jpeg_bytes)

    return RectifiedImageResult(
        image_bgr=final_bgr,
        crop_source_bgr=final_crop_source,
        jpeg_bytes=jpeg_bytes,
        saved_path=saved_path,
        public_url=f"/static/cards/{ingestion_id}.jpg",
        info=info,
    )


def preprocess_and_save_card(
    image_bytes: bytes,
    ingestion_id: str,
    cards_dir: Path,
) -> RectifiedImageResult:
    """Helper directo que ejecuta preprocesamiento + guardado (rotación 0)."""
    prepared = preprocess_card(image_bytes)
    return finalize_and_save_card(prepared, ingestion_id=ingestion_id, cards_dir=cards_dir)


def extract_normalized_crop_png(
    image_bgr: np.ndarray,
    bbox: List[int],
    padding_ratio: float = 0.04,
) -> Optional[bytes]:
    """Recorta una región [ymin, xmin, ymax, xmax] (0..1000) sin halos y la codifica en PNG sin pérdida.

    Si el recorte es pequeño o muy angosto (ej. bloque de texto o ícono), amplía ligeramente el
    margen de contexto y suaviza bordes para evitar pixelado y halos blancos.
    """
    if len(bbox) != 4:
        return None

    h, w = image_bgr.shape[:2]
    ymin, xmin, ymax, xmax = [max(0, min(1000, int(v))) for v in bbox]
    if ymax <= ymin or xmax <= xmin:
        return None

    y1 = int(round((ymin / 1000.0) * h))
    x1 = int(round((xmin / 1000.0) * w))
    y2 = int(round((ymax / 1000.0) * h))
    x2 = int(round((xmax / 1000.0) * w))

    raw_h = max(1, y2 - y1)
    raw_w = max(1, x2 - x1)
    aspect = raw_w / float(raw_h)

    # Margen contextual dinámico cuando el recorte es pequeño o muy angosto/alargado
    is_small = min(raw_w, raw_h) < 180
    is_narrow = aspect > 2.4 or aspect < 0.42
    eff_pad_x = max(padding_ratio, 0.10 if (is_small or aspect < 0.5) else 0.06 if is_narrow else padding_ratio)
    eff_pad_y = max(padding_ratio, 0.12 if (is_small or aspect > 2.2) else 0.06 if is_narrow else padding_ratio)

    pad_x = max(int(round(raw_w * eff_pad_x)), 12 if is_small else 6)
    pad_y = max(int(round(raw_h * eff_pad_y)), 12 if is_small else 6)

    y1 = max(0, y1 - pad_y)
    x1 = max(0, x1 - pad_x)
    y2 = min(h, y2 + pad_y)
    x2 = min(w, x2 + pad_x)

    if (y2 - y1) < 16 or (x2 - x1) < 16:
        return None

    crop = image_bgr[y1:y2, x1:x2]

    # Suavizado sutil anti-halo / anti-pixelado en recortes pequeños o de texto
    if min(crop.shape[0], crop.shape[1]) < 260:
        crop = cv2.bilateralFilter(crop, d=3, sigmaColor=16, sigmaSpace=16)

    ok, buf = cv2.imencode(".png", crop, [int(cv2.IMWRITE_PNG_COMPRESSION), 3])
    if not ok:
        return None
    return buf.tobytes()


def crop_normalized_region(
    image_bgr: np.ndarray,
    bbox: List[int],
    output_path: Path,
    padding_ratio: float = 0.04,
) -> Optional[str]:
    """Recorta una región [ymin, xmin, ymax, xmax] (0..1000) y la guarda localmente en PNG sin pérdida."""
    png_bytes = extract_normalized_crop_png(image_bgr, bbox, padding_ratio=padding_ratio)
    if png_bytes is None:
        return None

    final_path = output_path.with_suffix(".png")
    final_path.parent.mkdir(parents=True, exist_ok=True)
    final_path.write_bytes(png_bytes)
    return f"/static/crops/{final_path.name}"
