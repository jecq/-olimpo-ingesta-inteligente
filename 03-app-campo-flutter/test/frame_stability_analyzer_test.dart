import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:olimpo_app_campo/data/services/frame_stability_analyzer.dart';

Uint8List _buildSyntheticCardFrame(int width, int height, {int shiftX = 0}) {
  final buffer = Uint8List(width * height);
  for (var y = 0; y < height; y++) {
    for (var x = 0; x < width; x++) {
      // Fondo blanco de tarjeta con bloques de alto contraste simulando texto y QR
      var val = 235;
      final sx = (x + shiftX) % width;
      if (y > 12 && y < 28 && sx > 10 && sx < 78 && (sx % 4 == 0)) {
        val = 25;
      } else if (y > 38 && y < 68 && sx > 82 && sx < 116 && ((sx + y) % 3 == 0)) {
        val = 20;
      } else if (y > 42 && y < 56 && sx > 10 && sx < 68 && (sx % 5 == 0)) {
        val = 35;
      }
      buffer[y * width + x] = val;
    }
  }
  return buffer;
}

void main() {
  group('FrameStabilityAnalyzer', () {
    test('rechaza superficie plana sin tarjeta', () {
      final analyzer = FrameStabilityAnalyzer(
        config: const FrameStabilityConfig(requiredStableCycles: 3),
      );
      final flat = Uint8List.fromList(List<int>.filled(128 * 80, 180));

      final m1 = analyzer.evaluateGraySample(flat);
      final m2 = analyzer.evaluateGraySample(flat);

      expect(m1.hasCardContent, isFalse);
      expect(m2.readyForCapture, isFalse);
      expect(analyzer.shouldTriggerCapture, isFalse);
    });

    test('dispara captura automática tras ciclos consecutivos nítidos y estables', () {
      final analyzer = FrameStabilityAnalyzer(
        config: const FrameStabilityConfig(requiredStableCycles: 3),
      );
      final cardFrame = _buildSyntheticCardFrame(128, 80);

      // Primer frame inicializa referencia anterior
      final first = analyzer.evaluateGraySample(cardFrame);
      expect(first.hasCardContent, isTrue);
      expect(first.isSharp, isTrue);
      expect(analyzer.shouldTriggerCapture, isFalse);

      // 3 ciclos consecutivos estables deben completar el umbral
      analyzer.evaluateGraySample(cardFrame);
      analyzer.evaluateGraySample(cardFrame);
      final third = analyzer.evaluateGraySample(cardFrame);

      expect(third.readyForCapture, isTrue);
      expect(analyzer.shouldTriggerCapture, isTrue);
      expect(analyzer.stabilityProgress, equals(1.0));
    });
  });
}
