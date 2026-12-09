export type HotspotType =
  | "phone"
  | "whatsapp"
  | "email"
  | "web"
  | "social"
  | "qr"
  | "location"
  | "product";

export interface SocialMediaLinks {
  facebook?: string | null;
  instagram?: string | null;
  tiktok?: string | null;
}

export interface MerchantProfile {
  commercial_name: string;
  legal_name?: string | null;
  ruc?: string | null;
  tagline?: string | null;
  phone?: string | null;
  whatsapp?: string | null;
  email?: string | null;
  address?: string | null;
  website?: string | null;
  has_ecommerce_signal: boolean;
  social_media: SocialMediaLinks;
}

export interface ClassificationResult {
  sector: string;
  category: string;
  subcategory: string;
  target_saas: string;
  confidence_score: number;
  reasoning?: string | null;
}

export interface InteractiveHotspot {
  id: string;
  label: string;
  type: HotspotType;
  bbox: [number, number, number, number]; // [ymin, xmin, ymax, xmax] 0..1000
  raw_value?: string | null;
  action_url: string;
  product_id?: string | null;
}

export interface ProductDetected {
  id: string;
  sku_code: string;
  name: string;
  description?: string | null;
  price_pen: number;
  price_estimated: boolean;
  category_tag?: string | null;
  bbox: [number, number, number, number];
  crop_url?: string | null;
}

export interface ModularServiceItem {
  asset_key: string;
  code: string;
  name: string;
  short_label: string;
  description: string;
  setup_pen: number;
  monthly_maintenance_pen: number;
  priority: number;
}

export interface IntegralPackageQuote {
  code: string;
  name: string;
  description: string;
  included_assets: string[];
  setup_pen: number;
  monthly_maintenance_pen: number;
  setup_savings_pen: number;
  monthly_savings_pen: number;
}

export interface DigitalGapsAudit {
  currency: string;
  currency_symbol: string;
  tax_note: string;
  digital_maturity_score: number;
  present_assets: string[];
  missing_assets: string[];
  modular_items: ModularServiceItem[];
  partial_quote_total_setup_pen: number;
  partial_quote_monthly_pen: number;
  integral_package: IntegralPackageQuote;
  recommended_option: "integral" | "modular" | "none";
  whatsapp_pitch_text: string;
}

export interface CaptureMetadata {
  seller_id?: string | null;
  zone?: string | null;
  lat?: number | null;
  lng?: number | null;
}

export interface VisionProcessingInfo {
  perspective_corrected: boolean;
  exif_orientation_applied?: boolean;
  rotation_applied_degrees?: number;
  original_width: number;
  original_height: number;
  rectified_width: number;
  rectified_height: number;
  enhancements_applied: string[];
}

export interface CardIngestionResponse {
  ingestion_id: string;
  tenant_id: string;
  status: string;
  extraction_engine: string;
  created_at: string;
  card_image_url: string;
  capture_metadata: CaptureMetadata;
  vision_info: VisionProcessingInfo;
  merchant_profile: MerchantProfile;
  classification: ClassificationResult;
  interactive_hotspots: InteractiveHotspot[];
  products_detected: ProductDetected[];
  digital_gaps_audit: DigitalGapsAudit;
}

export interface CardSummaryItem {
  ingestion_id: string;
  commercial_name: string;
  target_saas: string;
  sector: string;
  zone?: string | null;
  seller_id?: string | null;
  card_image_url: string;
  products_count: number;
  missing_assets_count: number;
  created_at: string;
}

export interface ProvisionPreviewResponse {
  contract_version: string;
  event: string;
  event_id: string;
  idempotency_key: string;
  generated_at: string;
  simulation_mode: boolean;
  target_saas: string;
  webhook_target_pattern: string;
  headers_preview: Record<string, string>;
  payload: Record<string, unknown>;
}
