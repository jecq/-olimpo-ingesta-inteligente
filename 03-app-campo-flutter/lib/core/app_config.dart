class AppConfig {
  const AppConfig._();

  /// URL pública HTTPS del API Gateway v2 en producción (VPS Coolify).
  /// Sobrescribe en build/ejecución con:
  /// flutter build apk --dart-define=API_BASE_URL=https://api-v2.olimpoenterprise.space
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'https://api-v2.olimpoenterprise.space',
  );

  /// URL pública del portal web v2 (para enlaces de Tarjeta Inteligente /c/[slug]).
  static const String webBaseUrl = String.fromEnvironment(
    'WEB_BASE_URL',
    defaultValue: 'https://tarjeta.olimpoenterprise.space',
  );

  /// Web Client ID de Google OAuth 2.0 (serverClientId para emitir idToken válido en backend v2).
  static const String googleServerClientId = String.fromEnvironment(
    'GOOGLE_SERVER_CLIENT_ID',
    defaultValue: '',
  );

  static const String defaultSellerId = String.fromEnvironment(
    'SELLER_ID',
    defaultValue: 'VEND-CAMPO-001',
  );

  static const String defaultZone = String.fromEnvironment(
    'DEFAULT_ZONE',
    defaultValue: 'LIM-SURCO',
  );

  static Uri endpoint(String path) {
    final normalizedBase = apiBaseUrl.replaceAll(RegExp(r'/+$'), '');
    final normalizedPath = path.startsWith('/') ? path : '/$path';
    return Uri.parse('$normalizedBase$normalizedPath');
  }
}
