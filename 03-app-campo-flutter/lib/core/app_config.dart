class AppConfig {
  const AppConfig._();

  /// URL pública HTTPS del backend 01-ingesta-api desplegado en Hugging Face Spaces (o Railway).
  /// Sobrescribe en build/ejecución con:
  /// flutter build apk --dart-define=API_BASE_URL=https://<tu-usuario>-olimpo-ingesta-api.hf.space
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'https://tu-usuario-olimpo-ingesta-api.hf.space',
  );

  static const String defaultSellerId = String.fromEnvironment(
    'SELLER_ID',
    defaultValue: 'VEND-CAMPO-001',
  );

  static const String defaultZone = String.fromEnvironment(
    'DEFAULT_ZONE',
    defaultValue: 'Lima Metropolitana',
  );

  static Uri endpoint(String path) {
    final normalizedBase = apiBaseUrl.replaceAll(RegExp(r'/+$'), '');
    final normalizedPath = path.startsWith('/') ? path : '/$path';
    return Uri.parse('$normalizedBase$normalizedPath');
  }
}
