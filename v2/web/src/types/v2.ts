export type AssetType =
  | "BUSINESS_CARD"
  | "BROCHURE_FLYER"
  | "CATALOG_FILE"
  | "FREE_PHOTO";

export type VisibilityMode = "PUBLIC_PUBLISHED" | "UNLISTED" | "PRIVATE_DRAFT";

export type IntakeMachineState =
  | "IDLE"
  | "REQUESTING_PRESIGN"
  | "UPLOADING_R2"
  | "COMMITTING"
  | "PROCESSING_ASYNC"
  | "READY_CARD"
  | "REJECTED_FEEDBACK";

export interface SmartCardItem {
  sku: string;
  title: string;
  kind: "PRODUCT" | "SERVICE";
  price_pen: number | null;
  image_url: string | null;
  is_real_product_crop: boolean;
  available?: boolean;
}

export interface SmartCardContract {
  schema_version: string;
  card_id: string;
  slug: string;
  public_url: string;
  visibility: VisibilityMode;
  target_vertical: string;
  routing_status: string;
  media: {
    card_image_url: string;
    card_width?: number;
    card_height?: number;
    asset_format: string;
  };
  merchant: {
    name: string;
    category?: string;
    whatsapp_e164: string;
    ruc?: string | null;
    zone_id?: string | null;
    location_label?: string | null;
    geo?: { lat: number; lng: number } | null;
  };
  items: SmartCardItem[];
  diagnostic_summary: {
    automation_score: number;
    maturity_level: string;
    missing_channels: string[];
  };
  vertical_metadata?: Record<string, unknown>;
}

export interface DiagnosticServiceRecommendation {
  service_code: string;
  name: string;
  priority: "HIGH" | "MEDIUM" | "LOW";
  reference_price_pen: number;
  reason: string;
}

export interface DiagnosticAudit {
  job_id?: string;
  merchant_id?: string;
  template_version: string;
  automation_score: number;
  maturity_level: string;
  checklist?: Record<string, boolean>;
  missing_channels: string[];
  recommended_services: DiagnosticServiceRecommendation[];
  partial_pen: number;
  integral_pen: number;
  created_at_utc?: string;
}

export interface JobStatusResponse {
  job_id: string;
  user_id: string;
  asset_type: AssetType;
  status: string;
  r2_raw_key: string;
  zone_id?: string | null;
  merchant_id?: string | null;
  rejection_reason?: string | null;
  result_payload?: {
    smart_card_contract?: SmartCardContract;
  } | null;
  diagnostic_audit?: DiagnosticAudit | null;
  provisioning_event?: {
    event_id: string;
    target_vertical: string;
    routing_mode: string;
    delivery_status: string;
    external_tenant_id?: string | null;
  } | null;
}

export interface CmsCardSummary {
  card_id: string;
  slug: string;
  merchant_id: string;
  business_name: string;
  target_vertical: string;
  routing_status: string;
  visibility: VisibilityMode;
  public_url: string;
  items_count: number;
  updated_at_utc: string;
}

export interface CmsCardItemUpdate {
  sku: string;
  title: string;
  kind: "PRODUCT" | "SERVICE";
  price_pen: number | null;
  available: boolean;
}

export interface CmsCardPatchRequest {
  business_name?: string;
  visibility?: VisibilityMode;
  items?: CmsCardItemUpdate[];
}

export interface CmsPaymentItem {
  schema_version: string;
  payment_id: string;
  idempotency_key: string;
  merchant_id: string;
  amount_pen: number;
  currency: string;
  method: "CULQI" | "YAPE" | "PLIN";
  status:
    | "PENDING_MANUAL_REVIEW"
    | "VERIFIED_MANUAL_HASH"
    | "VERIFIED_AUTOMATIC"
    | "FAILED"
    | "DUPLICATE_VOUCHER_BLOCKED";
  culqi_event_id?: string | null;
  operation_hash?: string | null;
  voucher_object_key?: string | null;
  voucher_presigned_url?: string | null;
  voucher_url_expires_in_seconds?: number | null;
  approved_by_user_id?: string | null;
  approved_at_utc?: string | null;
  created_at_utc: string;
  audit_notes?: string | null;
}
