import 'dart:async';
import 'dart:io';

import 'package:camera/camera.dart';
import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_mlkit_document_scanner/google_mlkit_document_scanner.dart';
import 'package:image_picker/image_picker.dart';

import '../../../../core/app_config.dart';
import '../../../../data/repositories/field_capture_repository.dart';
import '../../../../data/services/frame_stability_analyzer.dart';
import '../../../../data/services/ingesta_api_service.dart';
import '../../../../domain/models/card_ingestion_result.dart';

enum CameraCapturePhase {
  initializing,
  searching,
  adjusting,
  stabilizing,
  capturing,
  uploading,
  manualReady,
  unavailable,
}

class AutoCaptureViewModel extends ChangeNotifier {
  AutoCaptureViewModel({
    required FieldCaptureRepository repository,
    FrameStabilityAnalyzer? analyzer,
  })  : _repository = repository,
        _analyzer = analyzer ?? FrameStabilityAnalyzer();

  final FieldCaptureRepository _repository;
  final FrameStabilityAnalyzer _analyzer;
  final ImagePicker _imagePicker = ImagePicker();

  CameraController? _cameraController;
  CameraController? get cameraController => _cameraController;

  bool _autoCaptureEnabled = true;
  bool get autoCaptureEnabled => _autoCaptureEnabled;

  CameraCapturePhase _phase = CameraCapturePhase.initializing;
  CameraCapturePhase get phase => _phase;

  double _stabilityProgress = 0.0;
  double get stabilityProgress => _stabilityProgress;

  FrameStabilityMetrics? _lastMetrics;
  FrameStabilityMetrics? get lastMetrics => _lastMetrics;

  String _sellerId = AppConfig.defaultSellerId;
  String get sellerId => _sellerId;

  String _zone = AppConfig.defaultZone;
  String get zone => _zone;

  String _assetType = 'BUSINESS_CARD';
  String get assetType => _assetType;

  void setAssetType(String nextType) {
    _assetType = nextType;
    _safeNotify();
  }

  double? _lat;
  double? get lat => _lat;

  double? _lng;
  double? get lng => _lng;

  String? _statusMessage;
  String? get statusMessage => _statusMessage;

  String? _errorMessage;
  String? get errorMessage => _errorMessage;

  CardIngestionResult? _lastIngestionResult;
  CardIngestionResult? get lastIngestionResult => _lastIngestionResult;

  ProvisionPreviewResult? _lastProvisionPreview;
  ProvisionPreviewResult? get lastProvisionPreview => _lastProvisionPreview;

  bool _loadingProvision = false;
  bool get loadingProvision => _loadingProvision;

  bool _isCapturingOrUploading = false;
  bool get isBusy => _isCapturingOrUploading;

  bool _streamRunning = false;
  DateTime _lastAnalyzedAt = DateTime.fromMillisecondsSinceEpoch(0);
  bool _disposed = false;

  void updateMetadata({String? sellerId, String? zone}) {
    if (sellerId != null) _sellerId = sellerId;
    if (zone != null) _zone = zone;
    _safeNotify();
  }

  Future<void> initializeCamera() async {
    _errorMessage = null;
    _phase = CameraCapturePhase.initializing;
    _safeNotify();

    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) {
        _phase = CameraCapturePhase.unavailable;
        _errorMessage =
            'No se encontró una cámara disponible. Usa el botón de galería o ML Kit Scanner.';
        _safeNotify();
        return;
      }

      final backCamera = cameras.firstWhere(
        (c) => c.lensDirection == CameraLensDirection.back,
        orElse: () => cameras.first,
      );

      final controller = CameraController(
        backCamera,
        ResolutionPreset.high,
        enableAudio: false,
        imageFormatGroup: Platform.isAndroid
            ? ImageFormatGroup.yuv420
            : ImageFormatGroup.bgra8888,
      );

      await controller.initialize();
      if (_disposed) {
        await controller.dispose();
        return;
      }

      _cameraController = controller;
      _analyzer.reset();
      _phase = _autoCaptureEnabled
          ? CameraCapturePhase.searching
          : CameraCapturePhase.manualReady;
      _safeNotify();

      if (_autoCaptureEnabled) {
        await _startImageAnalysisStream();
      }
      unawaited(refreshGpsLocation());
    } catch (e) {
      _phase = CameraCapturePhase.unavailable;
      _errorMessage = 'No se pudo iniciar la cámara: $e';
      _safeNotify();
    }
  }

  Future<void> setAutoCaptureEnabled(bool enabled) async {
    _autoCaptureEnabled = enabled;
    _analyzer.reset();
    _stabilityProgress = 0.0;

    if (_cameraController?.value.isInitialized ?? false) {
      if (enabled) {
        _phase = CameraCapturePhase.searching;
        await _startImageAnalysisStream();
      } else {
        await _stopImageAnalysisStream();
        _phase = CameraCapturePhase.manualReady;
      }
    }
    _safeNotify();
  }

  Future<void> _startImageAnalysisStream() async {
    final controller = _cameraController;
    if (controller == null || !controller.value.isInitialized || _streamRunning) {
      return;
    }

    _streamRunning = true;
    await controller.startImageStream(_onCameraFrame);
  }

  Future<void> _stopImageAnalysisStream() async {
    final controller = _cameraController;
    if (controller == null || !_streamRunning) return;
    _streamRunning = false;
    try {
      if (controller.value.isStreamingImages) {
        await controller.stopImageStream();
      }
    } catch (_) {
      // Ignora cierre duplicado del stream
    }
  }

  void _onCameraFrame(CameraImage image) {
    if (!_autoCaptureEnabled || _isCapturingOrUploading || _disposed) return;

    final now = DateTime.now();
    if (now.difference(_lastAnalyzedAt).inMilliseconds < 180) return;
    _lastAnalyzedAt = now;

    if (image.planes.isEmpty) return;
    final primaryPlane = image.planes.first;

    final graySample = _analyzer.sampleLumaRoi(
      yPlane: primaryPlane.bytes,
      imageWidth: image.width,
      imageHeight: image.height,
      bytesPerRow: primaryPlane.bytesPerRow,
    );

    final metrics = _analyzer.evaluateGraySample(graySample);
    _lastMetrics = metrics;
    _stabilityProgress = _analyzer.stabilityProgress;

    if (_analyzer.shouldTriggerCapture) {
      unawaited(captureFromLiveCamera(isAuto: true));
      return;
    }

    if (metrics.readyForCapture) {
      _phase = CameraCapturePhase.stabilizing;
    } else if (metrics.hasCardContent) {
      _phase = CameraCapturePhase.adjusting;
    } else {
      _phase = CameraCapturePhase.searching;
    }
    _safeNotify();
  }

  Future<void> captureFromLiveCamera({required bool isAuto}) async {
    final controller = _cameraController;
    if (controller == null ||
        !controller.value.isInitialized ||
        _isCapturingOrUploading) {
      return;
    }

    _isCapturingOrUploading = true;
    _errorMessage = null;
    _statusMessage = isAuto
        ? 'Capturando automáticamente...'
        : 'Capturando fotografía...';
    _phase = CameraCapturePhase.capturing;
    _safeNotify();

    try {
      await _stopImageAnalysisStream();
      final xFile = await controller.takePicture();
      await _submitImageFile(File(xFile.path));
    } catch (e) {
      _errorMessage = 'Error al capturar fotografía: $e';
    } finally {
      _isCapturingOrUploading = false;
      _analyzer.reset();
      _stabilityProgress = 0.0;
      if (!_disposed && (_cameraController?.value.isInitialized ?? false)) {
        _phase = _autoCaptureEnabled
            ? CameraCapturePhase.searching
            : CameraCapturePhase.manualReady;
        if (_autoCaptureEnabled) {
          await _startImageAnalysisStream();
        }
      }
      _safeNotify();
    }
  }

  /// Escáner automático nativo de documentos (Google ML Kit Document Scanner en Android).
  Future<void> captureWithMlKitScanner() async {
    if (_isCapturingOrUploading) return;
    _isCapturingOrUploading = true;
    _errorMessage = null;
    _statusMessage = 'Abriendo escáner automático ML Kit...';
    _safeNotify();

    final scanner = DocumentScanner(
      options: DocumentScannerOptions(
        documentFormat: DocumentFormat.jpeg,
        mode: ScannerMode.filter,
        pageLimit: 1,
        isGalleryImport: true,
      ),
    );

    try {
      await _stopImageAnalysisStream();
      final result = await scanner.scanDocument();
      if (result.images.isNotEmpty) {
        await _submitImageFile(File(result.images.first));
      } else {
        _statusMessage = 'Escaneo cancelado.';
      }
    } catch (e) {
      _errorMessage =
          'ML Kit Document Scanner no está disponible en este dispositivo: $e';
    } finally {
      await scanner.close();
      _isCapturingOrUploading = false;
      if (!_disposed &&
          _autoCaptureEnabled &&
          (_cameraController?.value.isInitialized ?? false)) {
        _phase = CameraCapturePhase.searching;
        await _startImageAnalysisStream();
      }
      _safeNotify();
    }
  }

  Future<void> pickFromGallery() async {
    if (_isCapturingOrUploading) return;
    final picked = await _imagePicker.pickImage(
      source: ImageSource.gallery,
      imageQuality: 92,
      maxWidth: 1600,
    );
    if (picked == null) return;

    _isCapturingOrUploading = true;
    _errorMessage = null;
    _safeNotify();

    try {
      await _stopImageAnalysisStream();
      await _submitImageFile(File(picked.path));
    } finally {
      _isCapturingOrUploading = false;
      if (!_disposed &&
          _autoCaptureEnabled &&
          (_cameraController?.value.isInitialized ?? false)) {
        await _startImageAnalysisStream();
      }
      _safeNotify();
    }
  }

  Future<void> _submitImageFile(File file) async {
    _phase = CameraCapturePhase.uploading;
    _statusMessage =
        'Subiendo directo a R2 y procesando en Olimpo v2 (o guardando offline)...';
    _errorMessage = null;
    _lastProvisionPreview = null;
    _safeNotify();

    try {
      final outcome = await _repository.submitOrQueueCapture(
        rawImageFile: file,
        sellerId: _sellerId,
        zone: _zone,
        assetType: _assetType,
        lat: _lat,
        lng: _lng,
      );

      if (outcome.queuedOffline) {
        _lastIngestionResult = null;
        _statusMessage = outcome.infoMessage;
      } else {
        _lastIngestionResult = outcome.ingestionResult;
        _statusMessage =
            'Tarjeta ingerida en ${outcome.ingestionResult?.targetSaas ?? 'eOlimpo'}.';
      }
    } on IngestaApiException catch (e) {
      _lastIngestionResult = null;
      _statusMessage = null;
      _errorMessage = e.message;
    }
    _safeNotify();
  }

  Future<void> loadProvisionPreview({String mode = 'integral'}) async {
    final ingestionId = _lastIngestionResult?.ingestionId;
    if (ingestionId == null || ingestionId.isEmpty) return;

    _loadingProvision = true;
    _errorMessage = null;
    _safeNotify();

    try {
      _lastProvisionPreview = await _repository.fetchProvisionPreview(
        ingestionId: ingestionId,
        selectedQuoteMode: mode,
      );
    } catch (e) {
      _errorMessage = 'No se pudo obtener provision/preview: $e';
    } finally {
      _loadingProvision = false;
      _safeNotify();
    }
  }

  void clearLastResult() {
    _lastIngestionResult = null;
    _lastProvisionPreview = null;
    _statusMessage = null;
    _safeNotify();
  }

  Future<void> refreshGpsLocation() async {
    try {
      final enabled = await Geolocator.isLocationServiceEnabled();
      if (!enabled) return;

      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        return;
      }

      final pos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.medium,
          timeLimit: Duration(seconds: 6),
        ),
      );
      _lat = pos.latitude;
      _lng = pos.longitude;
      _safeNotify();
    } catch (_) {
      // GPS opcional
    }
  }

  void _safeNotify() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    unawaited(_stopImageAnalysisStream());
    _cameraController?.dispose();
    super.dispose();
  }
}
