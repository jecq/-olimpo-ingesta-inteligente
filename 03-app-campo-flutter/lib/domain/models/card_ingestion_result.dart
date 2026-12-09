import 'dart:convert';

class CardIngestionResult {
  const CardIngestionResult({
    required this.ingestionId,
    required this.commercialName,
    required this.targetSaas,
    required this.sector,
    required this.category,
    required this.confidenceScore,
    required this.cardImageUrl,
    required this.extractionEngine,
    required this.hotspotsCount,
    required this.productsCount,
    required this.digitalMaturityScore,
    required this.missingAssets,
    required this.recommendedOption,
    required this.integralSetupPen,
    required this.integralMonthlyPen,
    required this.partialSetupPen,
    required this.whatsappPitchText,
    this.phone,
    this.whatsapp,
  });

  final String ingestionId;
  final String commercialName;
  final String targetSaas;
  final String sector;
  final String category;
  final double confidenceScore;
  final String cardImageUrl;
  final String extractionEngine;
  final int hotspotsCount;
  final int productsCount;
  final int digitalMaturityScore;
  final List<String> missingAssets;
  final String recommendedOption;
  final double integralSetupPen;
  final double integralMonthlyPen;
  final double partialSetupPen;
  final String whatsappPitchText;
  final String? phone;
  final String? whatsapp;

  factory CardIngestionResult.fromJson(Map<String, dynamic> json) {
    final merchant =
        (json['merchant_profile'] as Map<String, dynamic>?) ?? const {};
    final classification =
        (json['classification'] as Map<String, dynamic>?) ?? const {};
    final audit =
        (json['digital_gaps_audit'] as Map<String, dynamic>?) ?? const {};
    final integral =
        (audit['integral_package'] as Map<String, dynamic>?) ?? const {};
    final hotspots = (json['interactive_hotspots'] as List<dynamic>?) ?? const [];
    final products = (json['products_detected'] as List<dynamic>?) ?? const [];

    return CardIngestionResult(
      ingestionId: (json['ingestion_id'] as String?) ?? '',
      commercialName: (merchant['commercial_name'] as String?) ?? 'Sin nombre',
      targetSaas: (classification['target_saas'] as String?) ?? 'OptiCore',
      sector: (classification['sector'] as String?) ?? '',
      category: (classification['category'] as String?) ?? '',
      confidenceScore:
          ((classification['confidence_score'] as num?) ?? 0).toDouble(),
      cardImageUrl: (json['card_image_url'] as String?) ?? '',
      extractionEngine: (json['extraction_engine'] as String?) ?? '',
      hotspotsCount: hotspots.length,
      productsCount: products.length,
      digitalMaturityScore:
          ((audit['digital_maturity_score'] as num?) ?? 0).toInt(),
      missingAssets: ((audit['missing_assets'] as List<dynamic>?) ?? const [])
          .map((e) => e.toString())
          .toList(),
      recommendedOption: (audit['recommended_option'] as String?) ?? 'integral',
      integralSetupPen: ((integral['setup_pen'] as num?) ?? 0).toDouble(),
      integralMonthlyPen:
          ((integral['monthly_maintenance_pen'] as num?) ?? 0).toDouble(),
      partialSetupPen:
          ((audit['partial_quote_total_setup_pen'] as num?) ?? 0).toDouble(),
      whatsappPitchText: (audit['whatsapp_pitch_text'] as String?) ?? '',
      phone: merchant['phone'] as String?,
      whatsapp: merchant['whatsapp'] as String?,
    );
  }
}

class ProvisionPreviewResult {
  const ProvisionPreviewResult({
    required this.event,
    required this.eventId,
    required this.idempotencyKey,
    required this.targetSaas,
    required this.webhookTargetPattern,
    required this.rawJson,
  });

  final String event;
  final String eventId;
  final String idempotencyKey;
  final String targetSaas;
  final String webhookTargetPattern;
  final Map<String, dynamic> rawJson;

  String get prettyJson => const JsonEncoder.withIndent('  ').convert(rawJson);

  factory ProvisionPreviewResult.fromJson(Map<String, dynamic> json) {
    return ProvisionPreviewResult(
      event: (json['event'] as String?) ?? '',
      eventId: (json['event_id'] as String?) ?? '',
      idempotencyKey: (json['idempotency_key'] as String?) ?? '',
      targetSaas: (json['target_saas'] as String?) ?? 'OptiCore',
      webhookTargetPattern: (json['webhook_target_pattern'] as String?) ?? '',
      rawJson: json,
    );
  }
}
