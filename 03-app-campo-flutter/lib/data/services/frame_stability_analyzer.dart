import 'dart:math' as math;
import 'dart:typed_data';

class FrameStabilityConfig {
  const FrameStabilityConfig({
    this.requiredStableCycles = 5,
    this.minSharpnessVariance = 80.0,
    this.minContrastStdDev = 18.0,
    this.minEdgeDensity = 0.04,
    this.maxMotionMad = 7.5,
  });

  final int requiredStableCycles;
  final double minSharpnessVariance;
  final double minContrastStdDev;
  final double minEdgeDensity;
  final double maxMotionMad;
}

class FrameStabilityMetrics {
  const FrameStabilityMetrics({
    required this.sharpness,
    required this.contrast,
    required this.edgeDensity,
    required this.motionMad,
    required this.hasCardContent,
    required this.isSharp,
    required this.isStable,
    required this.readyForCapture,
  });

  final double sharpness;
  final double contrast;
  final double edgeDensity;
  final double motionMad;
  final bool hasCardContent;
  final bool isSharp;
  final bool isStable;
  final bool readyForCapture;
}

/// Analizador puro en Dart de nitidez (Laplaciano), contraste y estabilidad entre frames (MAD)
/// sobre el plano Y (luminancia) de `CameraImage` dentro del marco guía de tarjeta (1.6:1).
class FrameStabilityAnalyzer {
  FrameStabilityAnalyzer({
    this.config = const FrameStabilityConfig(),
    this.sampleWidth = 128,
    this.sampleHeight = 80,
  });

  final FrameStabilityConfig config;
  final int sampleWidth;
  final int sampleHeight;

  Uint8List? _previousGray;
  int _stableCycles = 0;

  int get stableCycles => _stableCycles;

  double get stabilityProgress =>
      (_stableCycles / config.requiredStableCycles).clamp(0.0, 1.0);

  void reset() {
    _previousGray = null;
    _stableCycles = 0;
  }

  /// Submuestrea el ROI centrado de la tarjeta desde el plano Y (YUV420).
  Uint8List sampleLumaRoi({
    required Uint8List yPlane,
    required int imageWidth,
    required int imageHeight,
    required int bytesPerRow,
  }) {
    final roiW = (imageWidth * 0.82).round().clamp(32, imageWidth);
    final roiH = (roiW / 1.6).round().clamp(20, (imageHeight * 0.78).round());
    final startX = ((imageWidth - roiW) / 2).round().clamp(0, imageWidth - roiW);
    final startY = ((imageHeight - roiH) / 2).round().clamp(0, imageHeight - roiH);

    final out = Uint8List(sampleWidth * sampleHeight);
    for (var sy = 0; sy < sampleHeight; sy++) {
      final srcY = startY + ((sy * roiH) ~/ sampleHeight);
      final rowOffset = srcY * bytesPerRow;
      final outRow = sy * sampleWidth;
      for (var sx = 0; sx < sampleWidth; sx++) {
        final srcX = startX + ((sx * roiW) ~/ sampleWidth);
        final idx = rowOffset + srcX;
        out[outRow + sx] = idx < yPlane.length ? yPlane[idx] : 0;
      }
    }
    return out;
  }

  /// Evalúa un buffer en escala de grises `sampleWidth x sampleHeight` y actualiza el contador estable.
  FrameStabilityMetrics evaluateGraySample(Uint8List gray) {
    final total = sampleWidth * sampleHeight;
    var sum = 0;
    for (var i = 0; i < total; i++) {
      sum += gray[i];
    }
    final mean = sum / total;

    var varAcc = 0.0;
    for (var i = 0; i < total; i++) {
      final d = gray[i] - mean;
      varAcc += d * d;
    }
    final contrast = math.sqrt(varAcc / total);

    var lapSum = 0.0;
    var lapSqSum = 0.0;
    var strongEdges = 0;
    var inner = 0;

    for (var y = 1; y < sampleHeight - 1; y++) {
      final row = y * sampleWidth;
      for (var x = 1; x < sampleWidth - 1; x++) {
        final idx = row + x;
        final c = gray[idx];
        final up = gray[idx - sampleWidth];
        final down = gray[idx + sampleWidth];
        final left = gray[idx - 1];
        final right = gray[idx + 1];

        final lap = (up + down + left + right - 4 * c).toDouble();
        lapSum += lap;
        lapSqSum += lap * lap;

        final grad = (right - left).abs() + (down - up).abs();
        if (grad > 36) strongEdges++;
        inner++;
      }
    }

    final lapMean = inner > 0 ? lapSum / inner : 0.0;
    final sharpness = inner > 0 ? (lapSqSum / inner) - (lapMean * lapMean) : 0.0;
    final edgeDensity = inner > 0 ? strongEdges / inner : 0.0;

    var motionMad = 99.0;
    final prev = _previousGray;
    if (prev != null && prev.length == gray.length) {
      var diffAcc = 0;
      for (var i = 0; i < total; i++) {
        diffAcc += (gray[i] - prev[i]).abs();
      }
      motionMad = diffAcc / total;
    }
    _previousGray = gray;

    final hasCardContent = contrast >= config.minContrastStdDev &&
        edgeDensity >= config.minEdgeDensity;
    final isSharp = sharpness >= config.minSharpnessVariance;
    final isStable = prev != null && motionMad <= config.maxMotionMad;
    final ready = hasCardContent && isSharp && isStable;

    if (ready) {
      _stableCycles = math.min(config.requiredStableCycles, _stableCycles + 1);
    } else {
      _stableCycles = math.max(0, _stableCycles - 2);
    }

    return FrameStabilityMetrics(
      sharpness: sharpness,
      contrast: contrast,
      edgeDensity: edgeDensity,
      motionMad: motionMad,
      hasCardContent: hasCardContent,
      isSharp: isSharp,
      isStable: isStable,
      readyForCapture: ready,
    );
  }

  bool get shouldTriggerCapture =>
      _stableCycles >= config.requiredStableCycles;
}
