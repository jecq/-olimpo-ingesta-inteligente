import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;
import 'package:path/path.dart' as p;

import '../../core/app_config.dart';
import '../../domain/models/card_ingestion_result.dart';

class IngestaApiException implements Exception {
  const IngestaApiException(
    this.message, {
    this.statusCode,
    this.isPermanentRejection = false,
  });

  final String message;
  final int? statusCode;
  final bool isPermanentRejection;

  @override
  String toString() =>
      statusCode != null ? 'HTTP $statusCode: $message' : message;
}

class PresignIntakeResponse {
  const PresignIntakeResponse({
    required this.jobId,
    required this.uploadUrl,
    required this.objectKey,
    required this.expiresInSeconds,
  });

  final String jobId;
  final String uploadUrl;
  final String objectKey;
  final int expiresInSeconds;

  factory PresignIntakeResponse.fromJson(Map<String, dynamic> json) {
    return PresignIntakeResponse(
      jobId: (json['job_id'] as String?) ?? '',
      uploadUrl: (json['upload_url'] as String?) ?? '',
      objectKey: (json['object_key'] as String?) ?? '',
      expiresInSeconds: ((json['expires_in_seconds'] as num?) ?? 300).toInt(),
    );
  }
}

class IngestaApiService {
  IngestaApiService({http.Client? client}) : _client = client ?? http.Client();

  final http.Client _client;

  Future<bool> checkHealth() async {
    try {
      final response = await _client
          .get(AppConfig.endpoint('/health'))
          .timeout(const Duration(seconds: 6));
      return response.statusCode == 200;
    } catch (_) {
      return false;
    }
  }

  String _inferMimeType(File file) {
    final ext = p.extension(file.path).toLowerCase();
    switch (ext) {
      case '.png':
        return 'image/png';
      case '.webp':
        return 'image/webp';
      case '.pdf':
        return 'application/pdf';
      case '.csv':
        return 'text/csv';
      case '.xlsx':
        return 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
      case '.jpg':
      case '.jpeg':
      default:
        return 'image/jpeg';
    }
  }

  /// Paso 1 v2: Solicita URL firmada PUT hacia Cloudflare R2 privado (`raw/*`).
  Future<PresignIntakeResponse> presignIntake({
    required File file,
    required String assetType,
    required String idToken,
    int? fileSizeBytes,
  }) async {
    final size = fileSizeBytes ?? await file.length();
    final mimeType = _inferMimeType(file);
    final response = await _client
        .post(
          AppConfig.endpoint('/api/v2/intake/presign'),
          headers: {
            HttpHeaders.authorizationHeader: 'Bearer $idToken',
            HttpHeaders.contentTypeHeader: 'application/json',
            HttpHeaders.acceptHeader: 'application/json',
          },
          body: jsonEncode({
            'asset_type': assetType,
            'mime_type': mimeType,
            'size_bytes': size,
            'channel': 'FIELD_APP',
          }),
        )
        .timeout(const Duration(seconds: 15));

    if (response.statusCode == 200) {
      return PresignIntakeResponse.fromJson(
        jsonDecode(response.body) as Map<String, dynamic>,
      );
    }

    throw IngestaApiException(
      _extractErrorDetail(response.body, response.statusCode),
      statusCode: response.statusCode,
      isPermanentRejection:
          response.statusCode == 400 || response.statusCode == 403,
    );
  }

  /// Paso 2 v2: Sube los bytes directamente a Cloudflare R2 sin pasar por FastAPI.
  Future<void> uploadToR2({
    required String uploadUrl,
    required File file,
    required String mimeType,
  }) async {
    final bytes = await file.readAsBytes();
    final response = await _client
        .put(
          Uri.parse(uploadUrl),
          headers: {
            HttpHeaders.contentTypeHeader: mimeType,
          },
          body: bytes,
        )
        .timeout(const Duration(seconds: 60));

    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw IngestaApiException(
        'Error subiendo activo a R2 (HTTP ${response.statusCode}).',
        statusCode: response.statusCode,
      );
    }
  }

  /// Paso 3 v2: Confirma el objeto en R2 y encola en Celery (`202 Accepted`).
  Future<String> commitIntake({
    required String jobId,
    required String objectKey,
    required String assetType,
    required String idempotencyKey,
    required String idToken,
    String? zoneId,
    double? lat,
    double? lng,
  }) async {
    final response = await _client
        .post(
          AppConfig.endpoint('/api/v2/intake/commit'),
          headers: {
            HttpHeaders.authorizationHeader: 'Bearer $idToken',
            HttpHeaders.contentTypeHeader: 'application/json',
            HttpHeaders.acceptHeader: 'application/json',
            'Idempotency-Key': idempotencyKey,
          },
          body: jsonEncode({
            'job_id': jobId,
            'object_key': objectKey,
            'asset_type': assetType,
            if (zoneId != null && zoneId.trim().isNotEmpty)
              'zone_id': zoneId.trim(),
            if (lat != null) 'lat': double.parse(lat.toStringAsFixed(6)),
            if (lng != null) 'lng': double.parse(lng.toStringAsFixed(6)),
          }),
        )
        .timeout(const Duration(seconds: 15));

    if (response.statusCode == 202 || response.statusCode == 200) {
      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      return (decoded['job_id'] as String?) ?? jobId;
    }

    throw IngestaApiException(
      _extractErrorDetail(response.body, response.statusCode),
      statusCode: response.statusCode,
      isPermanentRejection:
          response.statusCode == 400 || response.statusCode == 403,
    );
  }

  /// Paso 4 v2: Consulta estado del job hasta `COMPLETED` o rechazo/fallo.
  Future<CardIngestionResult> pollJobUntilDone({
    required String jobId,
    required String idToken,
    Duration pollInterval = const Duration(seconds: 2),
    int maxAttempts = 30,
  }) async {
    for (var attempt = 0; attempt < maxAttempts; attempt++) {
      final response = await _client
          .get(
            AppConfig.endpoint('/api/v2/intake/jobs/$jobId'),
            headers: {
              HttpHeaders.authorizationHeader: 'Bearer $idToken',
              HttpHeaders.acceptHeader: 'application/json',
            },
          )
          .timeout(const Duration(seconds: 15));

      if (response.statusCode != 200) {
        throw IngestaApiException(
          _extractErrorDetail(response.body, response.statusCode),
          statusCode: response.statusCode,
        );
      }

      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      final status = (decoded['status'] as String?) ?? 'QUEUED';

      if (status == 'COMPLETED') {
        return CardIngestionResult.fromV2JobJson(decoded);
      }

      if (status == 'REJECTED_OUT_OF_SCOPE' ||
          status == 'REJECTED_UNREADABLE' ||
          status == 'FAILED') {
        final reason = (decoded['rejection_reason'] as String?)?.trim();
        throw IngestaApiException(
          (reason != null && reason.isNotEmpty)
              ? reason
              : 'Insumo rechazado ($status).',
          statusCode: 422,
          isPermanentRejection: true,
        );
      }

      if (attempt < maxAttempts - 1) {
        await Future<void>.delayed(pollInterval);
      }
    }

    throw const IngestaApiException(
      'El procesamiento sigue en curso. Revisa el historial en unos segundos.',
      statusCode: 408,
    );
  }

  /// Ejecuta el flujo completo v2: `presign -> PUT R2 -> commit -> poll`.
  Future<CardIngestionResult> ingestAssetV2({
    required File imageFile,
    required String assetType,
    required String idempotencyKey,
    required String idToken,
    String? zoneId,
    double? lat,
    double? lng,
    Duration pollInterval = const Duration(seconds: 2),
    int maxPollAttempts = 30,
  }) async {
    final mimeType = _inferMimeType(imageFile);
    final presigned = await presignIntake(
      file: imageFile,
      assetType: assetType,
      idToken: idToken,
    );
    await uploadToR2(
      uploadUrl: presigned.uploadUrl,
      file: imageFile,
      mimeType: mimeType,
    );
    final committedJobId = await commitIntake(
      jobId: presigned.jobId,
      objectKey: presigned.objectKey,
      assetType: assetType,
      idempotencyKey: idempotencyKey,
      idToken: idToken,
      zoneId: zoneId,
      lat: lat,
      lng: lng,
    );
    return pollJobUntilDone(
      jobId: committedJobId,
      idToken: idToken,
      pollInterval: pollInterval,
      maxAttempts: maxPollAttempts,
    );
  }

  /// Obtiene el detalle de provisión/diagnóstico del job en v2.
  Future<ProvisionPreviewResult> fetchProvisionPreview({
    required String ingestionId,
    required String idToken,
    String selectedQuoteMode = 'integral',
  }) async {
    final response = await _client
        .get(
          AppConfig.endpoint('/api/v2/intake/jobs/$ingestionId'),
          headers: {
            HttpHeaders.authorizationHeader: 'Bearer $idToken',
            HttpHeaders.acceptHeader: 'application/json',
          },
        )
        .timeout(const Duration(seconds: 15));

    if (response.statusCode == 200) {
      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      final prov =
          (decoded['provisioning_event'] as Map<String, dynamic>?) ?? decoded;
      return ProvisionPreviewResult.fromJson(prov);
    }

    throw IngestaApiException(
      _extractErrorDetail(response.body, response.statusCode),
      statusCode: response.statusCode,
    );
  }

  String _extractErrorDetail(String body, int statusCode) {
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map<String, dynamic> && decoded['detail'] != null) {
        return decoded['detail'].toString();
      }
    } catch (_) {}
    return 'Error de servidor ($statusCode)';
  }

  void dispose() {
    _client.close();
  }
}
