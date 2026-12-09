import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:path/path.dart' as p;

import '../../core/app_config.dart';
import '../../domain/models/card_ingestion_result.dart';

CardIngestionResult _parseCardIngestion(String body) {
  final decoded = jsonDecode(body) as Map<String, dynamic>;
  return CardIngestionResult.fromJson(decoded);
}

ProvisionPreviewResult _parseProvisionPreview(String body) {
  final decoded = jsonDecode(body) as Map<String, dynamic>;
  return ProvisionPreviewResult.fromJson(decoded);
}

class IngestaApiException implements Exception {
  const IngestaApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() =>
      statusCode != null ? 'HTTP $statusCode: $message' : message;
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

  /// Envía la foto capturada a POST /api/v1/ingest/card con metadatos de campo.
  Future<CardIngestionResult> ingestCard({
    required File imageFile,
    required String sellerId,
    required String zone,
    double? lat,
    double? lng,
  }) async {
    final uri = AppConfig.endpoint('/api/v1/ingest/card');
    final request = http.MultipartRequest('POST', uri)
      ..headers[HttpHeaders.acceptHeader] = 'application/json';

    if (sellerId.trim().isNotEmpty) {
      request.fields['seller_id'] = sellerId.trim();
    }
    if (zone.trim().isNotEmpty) {
      request.fields['zone'] = zone.trim();
    }
    if (lat != null) {
      request.fields['lat'] = lat.toStringAsFixed(6);
    }
    if (lng != null) {
      request.fields['lng'] = lng.toStringAsFixed(6);
    }

    request.files.add(
      await http.MultipartFile.fromPath(
        'file',
        imageFile.path,
        filename: p.basename(imageFile.path),
      ),
    );

    final streamedResponse = await _client
        .send(request)
        .timeout(const Duration(seconds: 45));
    final response = await http.Response.fromStream(streamedResponse);

    if (response.statusCode == 201 || response.statusCode == 200) {
      return compute(_parseCardIngestion, response.body);
    }

    throw IngestaApiException(
      _extractErrorDetail(response.body, response.statusCode),
      statusCode: response.statusCode,
    );
  }

  /// Obtiene el contrato JSON desacoplado en POST /api/v1/provision/preview.
  Future<ProvisionPreviewResult> fetchProvisionPreview({
    required String ingestionId,
    String selectedQuoteMode = 'integral',
    List<String>? selectedAssetKeys,
  }) async {
    final uri = AppConfig.endpoint('/api/v1/provision/preview');
    final payload = <String, dynamic>{
      'ingestion_id': ingestionId,
      'selected_quote_mode': selectedQuoteMode,
      if (selectedAssetKeys != null) 'selected_asset_keys': selectedAssetKeys,
    };

    final response = await _client
        .post(
          uri,
          headers: const {
            HttpHeaders.contentTypeHeader: 'application/json; charset=UTF-8',
            HttpHeaders.acceptHeader: 'application/json',
          },
          body: jsonEncode(payload),
        )
        .timeout(const Duration(seconds: 20));

    if (response.statusCode == 200) {
      return compute(_parseProvisionPreview, response.body);
    }

    throw IngestaApiException(
      _extractErrorDetail(response.body, response.statusCode),
      statusCode: response.statusCode,
    );
  }

  String _extractErrorDetail(String body, int statusCode) {
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map<String, dynamic> && decoded['detail'] is String) {
        return decoded['detail'] as String;
      }
    } catch (_) {
      // Respuesta no JSON
    }
    return 'Error del servidor de ingesta ($statusCode).';
  }

  void dispose() {
    _client.close();
  }
}
