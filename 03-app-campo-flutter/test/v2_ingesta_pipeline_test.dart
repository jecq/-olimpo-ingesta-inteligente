import 'dart:convert';
import 'dart:io';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:olimpo_app_campo/data/repositories/field_capture_repository.dart';
import 'package:olimpo_app_campo/data/services/connectivity_service.dart';
import 'package:olimpo_app_campo/data/services/google_auth_service.dart';
import 'package:olimpo_app_campo/data/services/ingesta_api_service.dart';
import 'package:olimpo_app_campo/data/services/offline_queue_db.dart';
import 'package:olimpo_app_campo/domain/models/offline_capture_item.dart';

class _InMemoryQueueDb extends OfflineQueueDb {
  final Map<String, OfflineCaptureItem> _store = {};

  @override
  Future<String> persistImageFile(File sourceFile, String captureId) async {
    return sourceFile.path;
  }

  @override
  Future<void> upsert(OfflineCaptureItem item) async {
    _store[item.id] = item;
  }

  @override
  Future<List<OfflineCaptureItem>> listAll() async {
    return _store.values.toList();
  }

  @override
  Future<List<OfflineCaptureItem>> listPendingOrFailed() async {
    return _store.values
        .where((i) =>
            i.status == OfflineCaptureStatus.pending ||
            i.status == OfflineCaptureStatus.failed)
        .toList();
  }

  @override
  Future<void> deleteById(String id) async {
    _store.remove(id);
  }
}

class _FakeConnectivityService extends ConnectivityService {
  _FakeConnectivityService({required this.online});

  bool online;

  @override
  Future<bool> isOnline() async => online;

  @override
  Stream<bool> get onOnlineChanged => Stream<bool>.value(online);

  @override
  Future<List<ConnectivityResult>> checkConnectivity() async =>
      online ? [ConnectivityResult.wifi] : [ConnectivityResult.none];
}

void main() {
  late Directory tempDir;
  late File sampleImage;

  setUp(() async {
    tempDir = await Directory.systemTemp.createTemp('olimpo_flutter_v2_test_');
    sampleImage = File('${tempDir.path}/tarjeta.jpg');
    await sampleImage.writeAsBytes(List<int>.filled(64, 0xAB));
  });

  tearDown(() async {
    if (await tempDir.exists()) {
      await tempDir.delete(recursive: true);
    }
  });

  test('ingestAssetV2 ejecuta presign -> PUT R2 sin Auth -> commit -> poll COMPLETED',
      () async {
    final calls = <String>[];
    String? commitIdemKey;
    Map<String, dynamic>? commitBody;
    var r2HadAuthHeader = false;

    final mockClient = MockClient((request) async {
      calls.add('${request.method} ${request.url.path}');
      if (request.url.path == '/api/v2/intake/presign') {
        expect(request.headers['authorization'], 'Bearer test-google-jwt');
        return http.Response(
          jsonEncode({
            'job_id': 'job-v2-001',
            'upload_url': 'https://r2.example.invalid/raw/u/job-v2-001.jpg?sig=1',
            'object_key': 'raw/u/job-v2-001.jpg',
            'expires_in_seconds': 300,
          }),
          200,
        );
      }

      if (request.url.host == 'r2.example.invalid') {
        r2HadAuthHeader = request.headers.containsKey('authorization');
        return http.Response('', 200);
      }

      if (request.url.path == '/api/v2/intake/commit') {
        commitIdemKey = request.headers['Idempotency-Key'] ??
            request.headers['idempotency-key'];
        commitBody = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response(
          jsonEncode({
            'job_id': 'job-v2-001',
            'status': 'QUEUED',
            'queue': 'q_intake_realtime',
            'idempotency_key': commitIdemKey,
          }),
          202,
        );
      }

      if (request.url.path == '/api/v2/intake/jobs/job-v2-001') {
        return http.Response(
          jsonEncode({
            'job_id': 'job-v2-001',
            'status': 'COMPLETED',
            'asset_type': 'BUSINESS_CARD',
            'result_payload': {
              'business_name': 'Luz Medic SAC',
              'domain_category': 'COMMERCE_PRODUCTS',
              'target_vertical': 'OptiSalud',
              'public_url': 'https://tarjeta.olimpoenterprise.space/c/luz-medic',
              'items': [
                {'sku': 'CHAQ-01', 'title': 'Chaqueta Médica'}
              ],
            },
            'diagnostic_audit': {
              'automation_score': 35,
              'maturity_level': 'NIVEL_1_PRESENCIA_INFORMAL',
              'missing_channels': ['website', 'ecommerce'],
              'partial_pen': 228.0,
              'integral_pen': 410.0,
            },
            'provisioning_event': {
              'event_id': 'evt-1',
              'target_vertical': 'OptiSalud',
              'routing_mode': 'IMMEDIATE',
              'delivery_status': 'DELIVERED',
            },
          }),
          200,
        );
      }

      return http.Response('Not Found', 404);
    });

    final api = IngestaApiService(client: mockClient);
    final result = await api.ingestAssetV2(
      imageFile: sampleImage,
      assetType: 'BUSINESS_CARD',
      idempotencyKey: 'mob-test-idem-0001',
      idToken: 'test-google-jwt',
      zoneId: 'LIM-SURCO',
      lat: -12.145678,
      lng: -76.991234,
      pollInterval: Duration.zero,
      maxPollAttempts: 3,
    );

    expect(calls, [
      'POST /api/v2/intake/presign',
      'PUT /raw/u/job-v2-001.jpg',
      'POST /api/v2/intake/commit',
      'GET /api/v2/intake/jobs/job-v2-001',
    ]);
    expect(r2HadAuthHeader, isFalse);
    expect(commitIdemKey, 'mob-test-idem-0001');
    expect(commitBody?['zone_id'], 'LIM-SURCO');
    expect(commitBody?['lat'], -12.145678);
    expect(commitBody?['lng'], -76.991234);
    expect(result.commercialName, 'Luz Medic SAC');
    expect(result.targetSaas, 'OptiSalud');
    expect(result.digitalMaturityScore, 35);
    expect(
      result.publicCardUrl,
      'https://tarjeta.olimpoenterprise.space/c/luz-medic',
    );
  });

  test('pollJobUntilDone lanza rechazo permanente en REJECTED_OUT_OF_SCOPE',
      () async {
    final mockClient = MockClient((request) async {
      return http.Response(
        jsonEncode({
          'job_id': 'job-rej-1',
          'status': 'REJECTED_OUT_OF_SCOPE',
          'rejection_reason': 'Invitación social fuera de alcance comercial.',
        }),
        200,
      );
    });

    final api = IngestaApiService(client: mockClient);
    await expectLater(
      () => api.pollJobUntilDone(
        jobId: 'job-rej-1',
        idToken: 'jwt',
        pollInterval: Duration.zero,
      ),
      throwsA(
        isA<IngestaApiException>()
            .having((e) => e.isPermanentRejection, 'isPermanentRejection', true)
            .having((e) => e.message, 'message',
                contains('Invitación social fuera de alcance')),
      ),
    );
  });

  test('cola offline guarda captura sin red y sincroniza con el mismo Idempotency-Key',
      () async {
    String? syncedIdemKey;
    final mockClient = MockClient((request) async {
      if (request.url.path == '/api/v2/intake/presign') {
        return http.Response(
          jsonEncode({
            'job_id': 'job-sync-1',
            'upload_url': 'https://r2.example.invalid/raw/u/job-sync-1.jpg',
            'object_key': 'raw/u/job-sync-1.jpg',
            'expires_in_seconds': 300,
          }),
          200,
        );
      }
      if (request.url.host == 'r2.example.invalid') {
        return http.Response('', 200);
      }
      if (request.url.path == '/api/v2/intake/commit') {
        syncedIdemKey = request.headers['Idempotency-Key'] ??
            request.headers['idempotency-key'];
        return http.Response(
          jsonEncode({'job_id': 'job-sync-1', 'status': 'QUEUED'}),
          202,
        );
      }
      if (request.url.path == '/api/v2/intake/jobs/job-sync-1') {
        return http.Response(
          jsonEncode({
            'job_id': 'job-sync-1',
            'status': 'COMPLETED',
            'result_payload': {
              'business_name': 'Bodega Don Pepe',
              'target_vertical': 'OptiAbarrotes',
            },
            'diagnostic_audit': {
              'automation_score': 20,
              'maturity_level': 'NIVEL_0_ANALOGICO_PURO',
              'missing_channels': ['website'],
              'partial_pen': 79.0,
              'integral_pen': 200.0,
            },
          }),
          200,
        );
      }
      return http.Response('Not found', 404);
    });

    final db = _InMemoryQueueDb();
    final connectivity = _FakeConnectivityService(online: false);
    final auth = GoogleAuthService(
      customTokenProvider: () async => 'test-google-jwt',
    );
    final repo = FieldCaptureRepository(
      apiService: IngestaApiService(client: mockClient),
      queueDb: db,
      connectivityService: connectivity,
      authService: auth,
    );

    final offlineOutcome = await repo.submitOrQueueCapture(
      rawImageFile: sampleImage,
      sellerId: 'VEND-01',
      zone: 'LIM-SURCO',
      assetType: 'FREE_PHOTO',
      lat: -12.15,
      lng: -76.99,
    );

    expect(offlineOutcome.queuedOffline, isTrue);
    expect(offlineOutcome.queueItem.assetType, 'FREE_PHOTO');
    expect(offlineOutcome.queueItem.idempotencyKey, startsWith('mob-'));

    // Recupera conexión y sincroniza
    connectivity.online = true;
    final summary = await repo.syncPendingQueue();

    expect(summary.syncedCount, 1);
    expect(summary.failedCount, 0);
    expect(syncedIdemKey, offlineOutcome.queueItem.idempotencyKey);

    final itemsAfter = await repo.getQueueItems();
    expect(itemsAfter.single.status, OfflineCaptureStatus.synced);
    expect(itemsAfter.single.commercialName, 'Bodega Don Pepe');
  });
}
