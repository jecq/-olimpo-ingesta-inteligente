import 'dart:io';

import '../../domain/models/card_ingestion_result.dart';
import '../../domain/models/offline_capture_item.dart';
import '../services/connectivity_service.dart';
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

/// Repositorio offline-first: intenta enviar a `01-ingesta-api` si hay red;
/// si el vendedor está sin cobertura (ej. sótano/galería) o falla el enlace,
/// guarda de forma segura en SQLite y sincroniza al recuperar conexión.
class FieldCaptureRepository {
  FieldCaptureRepository({
    required IngestaApiService apiService,
    required OfflineQueueDb queueDb,
    required ConnectivityService connectivityService,
  })  : _apiService = apiService,
        _queueDb = queueDb,
        _connectivityService = connectivityService;

  final IngestaApiService _apiService;
  final OfflineQueueDb _queueDb;
  final ConnectivityService _connectivityService;

  Stream<bool> get onOnlineChanged => _connectivityService.onOnlineChanged;

  Future<bool> isOnline() => _connectivityService.isOnline();

  Future<List<OfflineCaptureItem>> getQueueItems() => _queueDb.listAll();

  Future<void> deleteQueueItem(String id) => _queueDb.deleteById(id);

  Future<void> clearSyncedItems() => _queueDb.clearSynced();

  Future<CaptureSubmissionOutcome> submitOrQueueCapture({
    required File rawImageFile,
    required String sellerId,
    required String zone,
    double? lat,
    double? lng,
  }) async {
    final captureId = 'cap_${DateTime.now().microsecondsSinceEpoch}';
    final persistedPath = await _queueDb.persistImageFile(rawImageFile, captureId);
    final baseItem = OfflineCaptureItem(
      id: captureId,
      imagePath: persistedPath,
      sellerId: sellerId,
      zone: zone,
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
            'Sin conexión detectada. Tarjeta guardada en cola local y se enviará al recuperar red.',
      );
    }

    try {
      final result = await _apiService.ingestCard(
        imageFile: File(persistedPath),
        sellerId: sellerId,
        zone: zone,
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
            'No se pudo contactar a 01-ingesta-api. La captura quedó en cola offline para reintento automático.',
      );
    }
  }

  /// Sincroniza secuencialmente todas las capturas pendientes o fallidas.
  Future<SyncBatchSummary> syncPendingQueue() async {
    final online = await _connectivityService.isOnline();
    if (!online) {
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

      try {
        final result = await _apiService.ingestCard(
          imageFile: file,
          sellerId: item.sellerId,
          zone: item.zone,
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
  }) {
    return _apiService.fetchProvisionPreview(
      ingestionId: ingestionId,
      selectedQuoteMode: selectedQuoteMode,
    );
  }
}
