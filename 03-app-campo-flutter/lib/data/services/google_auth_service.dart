import 'package:google_sign_in/google_sign_in.dart';

import '../../core/app_config.dart';

/// Gestiona la sesión Google OAuth 2.0 en móvil para emitir el `idToken`
/// exigido por la arquitectura Zero-Trust de `OLIMPO-INGESTA-V2`.
class GoogleAuthService {
  GoogleAuthService({
    GoogleSignIn? googleSignIn,
    Future<String?> Function()? customTokenProvider,
  })  : _customTokenProvider = customTokenProvider,
        _googleSignIn = googleSignIn ??
            GoogleSignIn(
              scopes: const ['email', 'profile', 'openid'],
              serverClientId: AppConfig.googleServerClientId.isNotEmpty
                  ? AppConfig.googleServerClientId
                  : null,
            );

  final GoogleSignIn _googleSignIn;
  final Future<String?> Function()? _customTokenProvider;

  String? _cachedEmail;
  String? _cachedToken;

  String? get currentEmail => _cachedEmail ?? _googleSignIn.currentUser?.email;
  bool get isSignedIn =>
      (_cachedToken != null && _cachedToken!.isNotEmpty) ||
      _googleSignIn.currentUser != null;

  /// Permite fijar un token QA/Bearer manual en pruebas o entornos sin Play Services.
  void setManualToken(String token, {String? email}) {
    _cachedToken = token.trim();
    if (email != null && email.trim().isNotEmpty) {
      _cachedEmail = email.trim();
    }
  }

  Future<String?> signIn() async {
    if (_customTokenProvider != null) {
      _cachedToken = await _customTokenProvider();
      return _cachedToken;
    }
    final account = await _googleSignIn.signIn();
    if (account == null) return null;
    _cachedEmail = account.email;
    final auth = await account.authentication;
    _cachedToken = auth.idToken;
    return _cachedToken;
  }

  Future<String?> getValidIdToken({bool interactiveIfMissing = false}) async {
    if (_customTokenProvider != null) {
      return _customTokenProvider();
    }
    if (_cachedToken != null && _cachedToken!.isNotEmpty) {
      return _cachedToken;
    }

    final silentUser = await _googleSignIn.signInSilently();
    if (silentUser != null) {
      _cachedEmail = silentUser.email;
      final auth = await silentUser.authentication;
      _cachedToken = auth.idToken;
      if (_cachedToken != null && _cachedToken!.isNotEmpty) {
        return _cachedToken;
      }
    }

    if (interactiveIfMissing) {
      return signIn();
    }
    return null;
  }

  Future<void> signOut() async {
    _cachedToken = null;
    _cachedEmail = null;
    if (_customTokenProvider == null) {
      await _googleSignIn.signOut();
    }
  }
}
