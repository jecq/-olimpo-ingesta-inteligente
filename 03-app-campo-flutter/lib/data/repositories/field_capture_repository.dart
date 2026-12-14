import 'dart:io';

import 'package:uuid/uuid.dart';

import '../../domain/models/card_ingestion_result.dart';
import '../../domain/models/offline_capture_item.dart';
import '../services/connectivity_service.dart';
import '../services/google_auth_service.dart';
import '../services/ingesta_api_service.dart';
import '../services/offline_queue_db.dart';

class CaptureSubmissionOutcome {
  const CaptureSubmissionOutcome({
    required this.queuedOffline,
    required this.queueItem,
    this.ingestionResult,
    this.infoMessage,
  });

  final bool queuedOffline;
  final OfflineCaptureItem queueItem;
  final CardIngestionResult? ingestionResult;
  final String? infoMessage;
}

class SyncBatchSummary {
  const SyncBatchSummary({
    required this.syncedCount,
    required this.failedCount,
  });

  final int syncedCount;
  final int failedCount;
}

/// Repositorio offline-first conectado a `OLIMPO-INGESTA-V2`:
/// si hay red y sesión Google, sube directo a R2 (`presign -> PUT -> commit -> poll`);
/// si no hay cobertura (sótano/galería) o falla la red, persiste en SQLite con
/// su `Idempotency-Key` fijo para sincronizar al recuperar conexión.
class FieldCaptureRepository {
  FieldCaptureRepository({
    required IngestaApiService apiService,
    required OfflineQueueDb queueDb,
    required ConnectivityService connectivityService,
    required GoogleAuthService authService,
  })  : _apiService = apiService,
        _queueDb = queueDb,
        _connectivityService = connectivityService,
        _authService = authService;

  final IngestaApiService _apiService;
  final OfflineQueueDb _queueDb;
  final ConnectivityService _connectivityService;
  final GoogleAuthService _authService;
  final Uuid _uuid = const Uuid();

  Stream<bool> get onOnlineChanged => _connectivityService.onOnlineChanged;

  Future<bool> isOnline() => _connectivityService.isOnline();

  Future<List<OfflineCaptureItem>> getQueueItems() => _queueDb.listAll();

  Future<void> deleteQueueItem(String id) => _queueDb.deleteById(id);

  Future<void> clearSyncedItems() => _queueDb.clearSynced();

  Future<CaptureSubmissionOutcome> submitOrQueueCapture({
    required File rawImageFile,
    required String sellerId,
    required String zone,
    String assetType = 'BUSINESS_CARD',
    double? lat,
    double? lng,
  }) async {
    final captureId = 'cap_${DateTime.now().microsecondsSinceEpoch}';
    final idempotencyKey = 'mob-${_uuid.v4()}';
    final persistedPath =
        await _queueDb.persistImageFile(rawImageFile, captureId);
    final baseItem = OfflineCaptureItem(
      id: captureId,
      imagePath: persistedPath,
      sellerId: sellerId,
      zone: zone,
      assetType: assetType,
      idempotencyKey: idempotencyKey,
      lat: lat,
      lng: lng,
      status: OfflineCaptureStatus.pending,
      retryCount: 0,
      createdAt: DateTime.now().toUtc(),
    );

    final online = await _connectivityService.isOnline();
    if (!online) {
      await _queueDb.upsert(baseItem);
      return CaptureSubmissionOutcome(
        queuedOffline: true,
        queueItem: baseItem,
        infoMessage:
            'Sin conexión detectada. Captura guardada en cola local y se enviará al recuperar red.',
      );
    }

    final idToken = await _authService.getValidIdToken();
    if (idToken == null || idToken.isEmpty) {
      await _queueDb.upsert(baseItem);
      return CaptureSubmissionOutcome(
        queuedOffline: true,
        queueItem: baseItem,
        infoMessage:
            'Inicia sesión con Google para sincronizar. Captura guardada en cola local.',
      );
    }

    try {
      final result = await _apiService.ingestAssetV2(
        imageFile: File(persistedPath),
        assetType: assetType,
        idempotencyKey: idempotencyKey,
        idToken: idToken,
        zoneId: zone,
        lat: lat,
        lng: lng,
      );
      final syncedItem = baseItem.copyWith(
        status: OfflineCaptureStatus.synced,
        ingestionId: result.ingestionId,
        commercialName: result.commercialName,
        targetSaas: result.targetSaas,
        clearError: true,
      );
      await _queueDb.upsert(syncedItem);
      return CaptureSubmissionOutcome(
        queuedOffline: false,
        queueItem: syncedItem,
        ingestionResult: result,
      );
    } on IngestaApiException catch (error) {
      if (error.isPermanentRejection) {
        final rejectedItem = baseItem.copyWith(
          status: OfflineCaptureStatus.failed,
          retryCount: 1,
          lastError: error.message,
        );
        await _queueDb.upsert(rejectedItem);
        rethrow;
      }
      final queuedOnError = baseItem.copyWith(
        status: OfflineCaptureStatus.pending,
        retryCount: 1,
        lastError: error.toString(),
      );
      await _queueDb.upsert(queuedOnError);
      return CaptureSubmissionOutcome(
        queuedOffline: true,
        queueItem: queuedOnError,
        infoMessage:
            'No se pudo contactar a API v2. La captura quedó en cola offline para reintento automático.',
      );
    } catch (error) {
      final queuedOnError = baseItem.copyWith(
        status: OfflineCaptureStatus.pending,
        retryCount: 1,
        lastError: error.toString(),
      );
      await _queueDb.upsert(queuedOnError);
      return CaptureSubmissionOutcome(
        queuedOffline: true,
        queueItem: queuedOnError,
        infoMessage:
            'Error de red temporal. La captura quedó en cola offline para reintento automático.',
      );
    }
  }

  /// Sincroniza secuencialmente todas las capturas pendientes o fallidas.
  Future<SyncBatchSummary> syncPendingQueue() async {
    final online = await _connectivityService.isOnline();
    if (!online) {
      return const SyncBatchSummary(syncedCount: 0, failedCount: 0);
    }

    final idToken = await _authService.getValidIdToken();
    if (idToken == null || idToken.isEmpty) {
      return const SyncBatchSummary(syncedCount: 0, failedCount: 0);
    }

    final items = await _queueDb.listPendingOrFailed();
    var synced = 0;
    var failed = 0;

    for (final item in items) {
      final file = File(item.imagePath);
      if (!await file.exists()) {
        await _queueDb.upsert(
          item.copyWith(
            status: OfflineCaptureStatus.failed,
            lastError: 'El archivo de imagen local ya no existe.',
          ),
        );
        failed++;
        continue;
      }

      await _queueDb.upsert(
        item.copyWith(status: OfflineCaptureStatus.syncing, clearError: true),
      );

      final idemKey = item.idempotencyKey.isNotEmpty
          ? item.idempotencyKey
          : 'mob-${item.id}';

      try {
        final result = await _apiService.ingestAssetV2(
          imageFile: file,
          assetType: item.assetType,
          idempotencyKey: idemKey,
          idToken: idToken,
          zoneId: item.zone,
          lat: item.lat,
          lng: item.lng,
        );
        await _queueDb.upsert(
          item.copyWith(
            status: OfflineCaptureStatus.synced,
            ingestionId: result.ingestionId,
            commercialName: result.commercialName,
            targetSaas: result.targetSaas,
            clearError: true,
          ),
        );
        synced++;
      } catch (error) {
        await _queueDb.upsert(
          item.copyWith(
            status: OfflineCaptureStatus.failed,
            retryCount: item.retryCount + 1,
            lastError: error.toString(),
          ),
        );
        failed++;
      }
    }

    return SyncBatchSummary(syncedCount: synced, failedCount: failed);
  }

  Future<ProvisionPreviewResult> fetchProvisionPreview({
    required String ingestionId,
    String selectedQuoteMode = 'integral',
  }) async {
    final idToken = await _authService.getValidIdToken(
      interactiveIfMissing: true,
    );
    if (idToken == null || idToken.isEmpty) {
      throw const IngestaApiException(
        'Inicia sesión con Google para consultar el detalle v2.',
        statusCode: 401,
      );
    }
    return _apiService.fetchProvisionPreview(
      ingestionId: ingestionId,
      idToken: idToken,
      selectedQuoteMode: selectedQuoteMode,
    );
  }
}
