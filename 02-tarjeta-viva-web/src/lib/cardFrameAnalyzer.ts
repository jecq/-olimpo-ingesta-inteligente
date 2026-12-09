export interface AutoCaptureConfig {
  /** Intervalo entre ciclos de análisis en milisegundos */
  intervalMs: number;
  /** Cantidad de ciclos consecutivos estables y nítidos requeridos para disparar */
  requiredStableCycles: number;
  /** Varianza mínima del Laplaciano dentro del marco para considerar la imagen nítida */
  minSharpnessVariance: number;
  /** Desviación estándar mínima de luminancia para descartar superficies planas */
  minContrastStdDev: number;
  /** Proporción mínima de píxeles con bordes fuertes (texto/logo/marco de tarjeta) */
  minEdgeDensity: number;
  /** Diferencia absoluta media máxima (0-255) entre fotogramas para considerar estable */
  maxMotionMad: number;
  /** Ancho relativo del marco guía respecto al lado útil del video */
  guideWidthRatio: number;
  /** Relación de aspecto estándar de tarjeta de negocio (~85x55mm) */
  guideAspectRatio: number;
}

export const AUTO_CAPTURE_CONFIG: AutoCaptureConfig = {
  intervalMs: 180,
  requiredStableCycles: 6,
  minSharpnessVariance: 85,
  minContrastStdDev: 18,
  minEdgeDensity: 0.04,
  maxMotionMad: 7.5,
  guideWidthRatio: 0.86,
  guideAspectRatio: 1.6,
};

export interface FrameAnalysisMetrics {
  sharpness: number;
  contrast: number;
  edgeDensity: number;
  motionMad: number;
  hasCardContent: boolean;
  isSharp: boolean;
  isStable: boolean;
  readyForCapture: boolean;
}

export interface RoiRect {
  sx: number;
  sy: number;
  sw: number;
  sh: number;
}

/**
 * Calcula la región (ROI) en píxeles nativos del <video> correspondiente al marco guía 1.6:1,
 * compensando el recorte visual de `object-cover` cuando el elemento tiene un aspect-ratio distinto.
 */
export function computeCardGuideRoi(
  videoWidth: number,
  videoHeight: number,
  config: AutoCaptureConfig = AUTO_CAPTURE_CONFIG,
  displayWidth?: number,
  displayHeight?: number,
  marginRatio = 0
): RoiRect {
  let visibleX = 0;
  let visibleY = 0;
  let visibleW = videoWidth;
  let visibleH = videoHeight;

  if (displayWidth && displayHeight && displayWidth > 0 && displayHeight > 0) {
    const videoRatio = videoWidth / videoHeight;
    const displayRatio = displayWidth / displayHeight;

    if (videoRatio > displayRatio) {
      // Video más ancho que el contenedor -> object-cover recorta izquierda/derecha
      visibleW = videoHeight * displayRatio;
      visibleX = (videoWidth - visibleW) / 2;
    } else if (videoRatio < displayRatio) {
      // Video más alto que el contenedor -> object-cover recorta arriba/abajo
      visibleH = videoWidth / displayRatio;
      visibleY = (videoHeight - visibleH) / 2;
    }
  }

  const maxW = visibleW * config.guideWidthRatio;
  const maxH = visibleH * 0.82;

  let sw = maxW;
  let sh = sw / config.guideAspectRatio;

  if (sh > maxH) {
    sh = maxH;
    sw = sh * config.guideAspectRatio;
  }

  if (marginRatio > 0) {
    sw = Math.min(videoWidth, sw * (1 + marginRatio * 2));
    sh = Math.min(videoHeight, sh * (1 + marginRatio * 2));
  }

  const centerX = visibleX + visibleW / 2;
  const centerY = visibleY + visibleH / 2;
  const sx = Math.max(0, Math.min(videoWidth - sw, centerX - sw / 2));
  const sy = Math.max(0, Math.min(videoHeight - sh, centerY - sh / 2));

  return {
    sx: Math.round(sx),
    sy: Math.round(sy),
    sw: Math.max(32, Math.round(Math.min(sw, videoWidth - sx))),
    sh: Math.max(20, Math.round(Math.min(sh, videoHeight - sy))),
  };
}

/**
 * Extrae el ROI de la tarjeta en escala de grises sobre un canvas ligero (160x100) para análisis en vivo.
 */
export function sampleGrayscaleCardRoi(
  video: HTMLVideoElement,
  workCanvas: HTMLCanvasElement,
  sampleWidth = 160,
  sampleHeight = 100
): Uint8Array | null {
  const vw = video.videoWidth;
  const vh = video.videoHeight;
  if (!vw || !vh) return null;

  if (workCanvas.width !== sampleWidth) workCanvas.width = sampleWidth;
  if (workCanvas.height !== sampleHeight) workCanvas.height = sampleHeight;

  const ctx = workCanvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return null;

  const roi = computeCardGuideRoi(
    vw,
    vh,
    AUTO_CAPTURE_CONFIG,
    video.clientWidth,
    video.clientHeight,
    0
  );
  ctx.drawImage(video, roi.sx, roi.sy, roi.sw, roi.sh, 0, 0, sampleWidth, sampleHeight);

  const imageData = ctx.getImageData(0, 0, sampleWidth, sampleHeight).data;
  const gray = new Uint8Array(sampleWidth * sampleHeight);

  for (let i = 0, p = 0; i < imageData.length; i += 4, p++) {
    // Luminancia perceptual Rec. 709
    gray[p] = (imageData[i] * 77 + imageData[i + 1] * 150 + imageData[i + 2] * 29) >> 8;
  }

  return gray;
}

/**
 * Evalúa nitidez (varianza del Laplaciano), contraste, densidad de bordes y estabilidad entre frames.
 */
export function analyzeCardFrame(
  gray: Uint8Array,
  width: number,
  height: number,
  prevGray: Uint8Array | null,
  config: AutoCaptureConfig = AUTO_CAPTURE_CONFIG
): FrameAnalysisMetrics {
  const totalPixels = width * height;

  // 1. Contraste (desviación estándar de luminancia)
  let sum = 0;
  for (let i = 0; i < totalPixels; i++) {
    sum += gray[i];
  }
  const mean = sum / totalPixels;

  let varSum = 0;
  for (let i = 0; i < totalPixels; i++) {
    const diff = gray[i] - mean;
    varSum += diff * diff;
  }
  const contrast = Math.sqrt(varSum / totalPixels);

  // 2. Nitidez (varianza del Laplaciano 4-vecinos) y densidad de bordes
  let lapSum = 0;
  let lapSqSum = 0;
  let strongEdges = 0;
  let innerCount = 0;

  for (let y = 1; y < height - 1; y++) {
    const row = y * width;
    for (let x = 1; x < width - 1; x++) {
      const idx = row + x;
      const c = gray[idx];
      const up = gray[idx - width];
      const down = gray[idx + width];
      const left = gray[idx - 1];
      const right = gray[idx + 1];

      const lap = up + down + left + right - 4 * c;
      lapSum += lap;
      lapSqSum += lap * lap;

      const grad = Math.abs(right - left) + Math.abs(down - up);
      if (grad > 36) {
        strongEdges++;
      }
      innerCount++;
    }
  }

  const lapMean = innerCount > 0 ? lapSum / innerCount : 0;
  const sharpness = innerCount > 0 ? lapSqSum / innerCount - lapMean * lapMean : 0;
  const edgeDensity = innerCount > 0 ? strongEdges / innerCount : 0;

  // 3. Estabilidad entre fotogramas (MAD: Mean Absolute Difference)
  let motionMad = 99;
  if (prevGray && prevGray.length === gray.length) {
    let diffAcc = 0;
    for (let i = 0; i < totalPixels; i++) {
      diffAcc += Math.abs(gray[i] - prevGray[i]);
    }
    motionMad = diffAcc / totalPixels;
  }

  const hasCardContent =
    contrast >= config.minContrastStdDev && edgeDensity >= config.minEdgeDensity;
  const isSharp = sharpness >= config.minSharpnessVariance;
  const isStable = prevGray !== null && motionMad <= config.maxMotionMad;
  const readyForCapture = hasCardContent && isSharp && isStable;

  return {
    sharpness,
    contrast,
    edgeDensity,
    motionMad,
    hasCardContent,
    isSharp,
    isStable,
    readyForCapture,
  };
}

/**
 * Exporta el recorte nativo 1.6:1 del marco guía usando los píxeles completos del <video>
 * sin downscaling previo, en JPEG de alta calidad (0.95).
 */
export async function captureVideoFrameAsFile(
  video: HTMLVideoElement,
  captureCanvas: HTMLCanvasElement,
  filenamePrefix = "tarjeta-autocaptura",
  jpegQuality = 0.95
): Promise<File> {
  const vw = video.videoWidth;
  const vh = video.videoHeight;
  if (!vw || !vh) {
    throw new Error("La cámara aún no está lista para capturar un fotograma.");
  }

  // Recorte exacto del marco guía 1.6:1 + 5% de holgura perimetral para que OpenCV detecte bordes
  const roi = computeCardGuideRoi(
    vw,
    vh,
    AUTO_CAPTURE_CONFIG,
    video.clientWidth,
    video.clientHeight,
    0.05
  );

  // Sin downscaling previo: conserva exactamente los píxeles nativos del sensor
  captureCanvas.width = roi.sw;
  captureCanvas.height = roi.sh;

  const ctx = captureCanvas.getContext("2d");
  if (!ctx) {
    throw new Error("No se pudo inicializar el lienzo de captura.");
  }

  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(video, roi.sx, roi.sy, roi.sw, roi.sh, 0, 0, roi.sw, roi.sh);

  const blob = await new Promise<Blob | null>((resolve) =>
    captureCanvas.toBlob(resolve, "image/jpeg", jpegQuality)
  );
  if (!blob) {
    throw new Error("No se pudo codificar la fotografía capturada.");
  }

  return new File([blob], `${filenamePrefix}-${Date.now()}.jpg`, {
    type: "image/jpeg",
  });
}
