import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../../../data/repositories/field_capture_repository.dart';
import '../../../../domain/models/card_ingestion_result.dart';
import '../../../../domain/models/offline_capture_item.dart';

class OfflineQueueViewModel extends ChangeNotifier {
  OfflineQueueViewModel({required FieldCaptureRepository repository})
      : _repository = repository;

  final FieldCaptureRepository _repository;
  StreamSubscription<bool>? _connectivitySub;

  List<OfflineCaptureItem> _items = const [];
  List<OfflineCaptureItem> get items => _items;

  bool _isOnline = true;
  bool get isOnline => _isOnline;

  bool _isSyncing = false;
  bool get isSyncing => _isSyncing;

  String? _syncFeedback;
  String? get syncFeedback => _syncFeedback;

  int get pendingCount => _items
      .where((i) =>
          i.status == OfflineCaptureStatus.pending ||
          i.status == OfflineCaptureStatus.failed)
      .length;

  Future<void> initialize() async {
    _isOnline = await _repository.isOnline();
    await refreshQueue();

    _connectivitySub?.cancel();
    _connectivitySub = _repository.onOnlineChanged.listen((online) {
      final recovered = !_isOnline && online;
      _isOnline = online;
      notifyListeners();
      if (recovered && pendingCount > 0) {
        unawaited(syncNow());
      }
    });
  }

  Future<void> refreshQueue() async {
    _items = await _repository.getQueueItems();
    notifyListeners();
  }

  Future<void> syncNow() async {
    if (_isSyncing) return;
    _isSyncing = true;
    _syncFeedback = 'Sincronizando cola con 01-ingesta-api...';
    notifyListeners();

    try {
      final summary = await _repository.syncPendingQueue();
      await refreshQueue();
      _syncFeedback =
          'Sincronizadas: ${summary.syncedCount} · Pendientes/error: ${summary.failedCount}';
    } catch (e) {
      _syncFeedback = 'Error al sincronizar cola: $e';
    } finally {
      _isSyncing = false;
      notifyListeners();
    }
  }

  Future<ProvisionPreviewResult> fetchProvisionPreview(String ingestionId) {
    return _repository.fetchProvisionPreview(ingestionId: ingestionId);
  }

  Future<void> deleteItem(String id) async {
    await _repository.deleteQueueItem(id);
    await refreshQueue();
  }

  Future<void> clearSynced() async {
    await _repository.clearSyncedItems();
    await refreshQueue();
  }

  @override
  void dispose() {
    _connectivitySub?.cancel();
    super.dispose();
  }
}
