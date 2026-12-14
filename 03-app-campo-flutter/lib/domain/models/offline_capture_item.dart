enum OfflineCaptureStatus {
  pending,
  syncing,
  synced,
  failed,
}

extension OfflineCaptureStatusX on OfflineCaptureStatus {
  String get dbValue => name;

  static OfflineCaptureStatus fromDb(String value) {
    return OfflineCaptureStatus.values.firstWhere(
      (s) => s.name == value,
      orElse: () => OfflineCaptureStatus.pending,
    );
  }
}

class OfflineCaptureItem {
  const OfflineCaptureItem({
    required this.id,
    required this.imagePath,
    required this.sellerId,
    required this.zone,
    required this.status,
    required this.retryCount,
    required this.createdAt,
    this.assetType = 'BUSINESS_CARD',
    this.idempotencyKey = '',
    this.lat,
    this.lng,
    this.ingestionId,
    this.commercialName,
    this.targetSaas,
    this.lastError,
  });

  final String id;
  final String imagePath;
  final String sellerId;
  final String zone;
  final String assetType;
  final String idempotencyKey;
  final double? lat;
  final double? lng;
  final OfflineCaptureStatus status;
  final int retryCount;
  final DateTime createdAt;
  final String? ingestionId;
  final String? commercialName;
  final String? targetSaas;
  final String? lastError;

  OfflineCaptureItem copyWith({
    OfflineCaptureStatus? status,
    int? retryCount,
    String? ingestionId,
    String? commercialName,
    String? targetSaas,
    String? lastError,
    bool clearError = false,
  }) {
    return OfflineCaptureItem(
      id: id,
      imagePath: imagePath,
      sellerId: sellerId,
      zone: zone,
      assetType: assetType,
      idempotencyKey: idempotencyKey,
      lat: lat,
      lng: lng,
      status: status ?? this.status,
      retryCount: retryCount ?? this.retryCount,
      createdAt: createdAt,
      ingestionId: ingestionId ?? this.ingestionId,
      commercialName: commercialName ?? this.commercialName,
      targetSaas: targetSaas ?? this.targetSaas,
      lastError: clearError ? null : (lastError ?? this.lastError),
    );
  }

  Map<String, Object?> toMap() => {
        'id': id,
        'image_path': imagePath,
        'seller_id': sellerId,
        'zone': zone,
        'asset_type': assetType,
        'idempotency_key': idempotencyKey,
        'lat': lat,
        'lng': lng,
        'status': status.dbValue,
        'retry_count': retryCount,
        'created_at': createdAt.toIso8601String(),
        'ingestion_id': ingestionId,
        'commercial_name': commercialName,
        'target_saas': targetSaas,
        'last_error': lastError,
      };

  factory OfflineCaptureItem.fromMap(Map<String, Object?> map) {
    return OfflineCaptureItem(
      id: map['id'] as String,
      imagePath: map['image_path'] as String,
      sellerId: (map['seller_id'] as String?) ?? '',
      zone: (map['zone'] as String?) ?? '',
      assetType: (map['asset_type'] as String?) ?? 'BUSINESS_CARD',
      idempotencyKey: (map['idempotency_key'] as String?) ?? '',
      lat: (map['lat'] as num?)?.toDouble(),
      lng: (map['lng'] as num?)?.toDouble(),
      status: OfflineCaptureStatusX.fromDb(
          (map['status'] as String?) ?? 'pending'),
      retryCount: (map['retry_count'] as num?)?.toInt() ?? 0,
      createdAt: DateTime.tryParse((map['created_at'] as String?) ?? '') ??
          DateTime.now().toUtc(),
      ingestionId: map['ingestion_id'] as String?,
      commercialName: map['commercial_name'] as String?,
      targetSaas: map['target_saas'] as String?,
      lastError: map['last_error'] as String?,
    );
  }
}
