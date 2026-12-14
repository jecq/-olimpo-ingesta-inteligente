import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'core/app_config.dart';
import 'data/repositories/field_capture_repository.dart';
import 'data/services/connectivity_service.dart';
import 'data/services/google_auth_service.dart';
import 'data/services/ingesta_api_service.dart';
import 'data/services/offline_queue_db.dart';
import 'ui/features/capture/view_models/auto_capture_view_model.dart';
import 'ui/features/capture/views/auto_capture_screen.dart';
import 'ui/features/queue/view_models/offline_queue_view_model.dart';
import 'ui/features/queue/views/offline_queue_screen.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SystemChrome.setPreferredOrientations([
    DeviceOrientation.portraitUp,
  ]);
  runApp(const OlimpoCampoApp());
}

class OlimpoCampoApp extends StatelessWidget {
  const OlimpoCampoApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Olimpo Campo · Auto-Captura',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF4F46E5)),
        useMaterial3: true,
      ),
      home: const _CampoShellPage(),
    );
  }
}

class _CampoShellPage extends StatefulWidget {
  const _CampoShellPage();

  @override
  State<_CampoShellPage> createState() => _CampoShellPageState();
}

class _CampoShellPageState extends State<_CampoShellPage> {
  late final IngestaApiService _apiService;
  late final GoogleAuthService _authService;
  late final FieldCaptureRepository _repository;
  late final AutoCaptureViewModel _captureViewModel;
  late final OfflineQueueViewModel _queueViewModel;

  int _selectedIndex = 0;
  bool _signingIn = false;
  String? _authError;

  Future<void> _handleGoogleSignIn() async {
    setState(() {
      _signingIn = true;
      _authError = null;
    });
    try {
      final token = await _authService.signIn();
      if (token == null || token.isEmpty) {
        setState(() {
          _authError =
              'Google no devolvió idToken (verifica que GOOGLE_SERVER_CLIENT_ID y la cuenta de prueba estén activos).';
        });
      }
    } catch (e) {
      setState(() {
        _authError = 'Error al iniciar sesión con Google: $e';
      });
    } finally {
      if (mounted) {
        setState(() => _signingIn = false);
      }
    }
  }

  @override
  void initState() {
    super.initState();
    _apiService = IngestaApiService();
    _authService = GoogleAuthService();
    _repository = FieldCaptureRepository(
      apiService: _apiService,
      queueDb: OfflineQueueDb(),
      connectivityService: ConnectivityService(),
      authService: _authService,
    );
    _captureViewModel = AutoCaptureViewModel(repository: _repository);
    _queueViewModel = OfflineQueueViewModel(repository: _repository);
    _queueViewModel.initialize();
    _authService.getValidIdToken().then((_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _captureViewModel.dispose();
    _queueViewModel.dispose();
    _apiService.dispose();
    super.dispose();
  }

  Future<void> _openMetadataDialog() async {
    final sellerController =
        TextEditingController(text: _captureViewModel.sellerId);
    final zoneController = TextEditingController(text: _captureViewModel.zone);

    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Metadatos de vendedor'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: sellerController,
              decoration: const InputDecoration(labelText: 'ID Vendedor'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: zoneController,
              decoration: const InputDecoration(labelText: 'Zona / Galería'),
            ),
            const SizedBox(height: 12),
            const Text(
              'API: ${AppConfig.apiBaseUrl}',
              style: TextStyle(fontSize: 11, color: Colors.blueGrey),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () {
              _captureViewModel.updateMetadata(
                sellerId: sellerController.text.trim(),
                zone: zoneController.text.trim(),
              );
              Navigator.of(ctx).pop();
            },
            child: const Text('Guardar'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _queueViewModel,
      builder: (context, _) {
        final pending = _queueViewModel.pendingCount;

        return Scaffold(
          appBar: AppBar(
            title: const Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Olimpo Campo',
                  style: TextStyle(fontWeight: FontWeight.w800, fontSize: 17),
                ),
                Text(
                  'eOlimpo Enterprise · Ingesta Inteligente',
                  style: TextStyle(fontSize: 11),
                ),
              ],
            ),
            actions: [
              IconButton(
                tooltip: _authService.isSignedIn
                    ? 'Sesión Google: ${_authService.currentEmail ?? 'Activa'}'
                    : 'Iniciar sesión con Google',
                onPressed: () async {
                  if (_authService.isSignedIn) {
                    await _authService.signOut();
                  } else {
                    await _authService.signIn();
                  }
                  if (mounted) setState(() {});
                },
                icon: Icon(
                  _authService.isSignedIn
                      ? Icons.verified_user
                      : Icons.login,
                  color: _authService.isSignedIn ? Colors.green : null,
                ),
              ),
              IconButton(
                tooltip: 'Configurar vendedor y zona',
                onPressed: _openMetadataDialog,
                icon: const Icon(Icons.badge_outlined),
              ),
            ],
          ),
          body: !_authService.isSignedIn
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Card(
                      elevation: 2,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Padding(
                        padding: const EdgeInsets.all(24),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(
                              Icons.document_scanner,
                              size: 56,
                              color: Color(0xFF4F46E5),
                            ),
                            const SizedBox(height: 16),
                            const Text(
                              'Olimpo Campo · Ingesta v2',
                              style: TextStyle(
                                fontSize: 19,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                            const SizedBox(height: 8),
                            const Text(
                              'Inicia sesión con tu cuenta Google autorizada para escanear tarjetas y convertirlas en Tarjetas Digitales Interactivas.',
                              textAlign: TextAlign.center,
                              style: TextStyle(
                                fontSize: 13,
                                color: Colors.blueGrey,
                              ),
                            ),
                            const SizedBox(height: 20),
                            SizedBox(
                              width: double.infinity,
                              height: 48,
                              child: FilledButton.icon(
                                onPressed: _signingIn ? null : _handleGoogleSignIn,
                                icon: _signingIn
                                    ? const SizedBox(
                                        width: 18,
                                        height: 18,
                                        child: CircularProgressIndicator(
                                          strokeWidth: 2,
                                          color: Colors.white,
                                        ),
                                      )
                                    : const Icon(Icons.login),
                                label: Text(
                                  _signingIn
                                      ? 'Conectando con Google...'
                                      : 'Iniciar sesión con Google',
                                ),
                              ),
                            ),
                            if (_authError != null) ...[
                              const SizedBox(height: 12),
                              Container(
                                width: double.infinity,
                                padding: const EdgeInsets.all(10),
                                decoration: BoxDecoration(
                                  color: Colors.red.shade50,
                                  borderRadius: BorderRadius.circular(10),
                                ),
                                child: SelectableText(
                                  _authError!,
                                  style: TextStyle(
                                    fontSize: 12,
                                    color: Colors.red.shade800,
                                  ),
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                  ),
                )
              : IndexedStack(
                  index: _selectedIndex,
                  children: [
                    AutoCaptureScreen(
                      viewModel: _captureViewModel,
                      onCaptureQueuedOrCompleted: _queueViewModel.refreshQueue,
                    ),
                    OfflineQueueScreen(viewModel: _queueViewModel),
                  ],
                ),
          bottomNavigationBar: NavigationBar(
            selectedIndex: _selectedIndex,
            onDestinationSelected: (idx) {
              setState(() => _selectedIndex = idx);
              if (idx == 1) {
                _queueViewModel.refreshQueue();
              }
            },
            destinations: [
              const NavigationDestination(
                icon: Icon(Icons.document_scanner_outlined),
                selectedIcon: Icon(Icons.document_scanner),
                label: 'Auto-Captura',
              ),
              NavigationDestination(
                icon: Badge(
                  isLabelVisible: pending > 0,
                  label: Text('$pending'),
                  child: const Icon(Icons.cloud_sync_outlined),
                ),
                selectedIcon: Badge(
                  isLabelVisible: pending > 0,
                  label: Text('$pending'),
                  child: const Icon(Icons.cloud_sync),
                ),
                label: 'Cola Offline',
              ),
            ],
          ),
        );
      },
    );
  }
}
