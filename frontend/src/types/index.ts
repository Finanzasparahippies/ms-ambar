export interface User {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  is_staff: boolean;
  is_superuser: boolean;
  phone?: string;
}

export interface UserProfile extends User {
  phone: string;
}

export interface Theater {
  id: number;
  name: string;
  location: string;
  layout?: any;
  seats?: any[];
  complimentary_rows_priority?: string[];
}

export interface Event {
  id: number;
  title: string;
  artist: string;
  date: string;
  event_type: 'concert' | 'meet_greet';
  theater?: number | Theater;
  image?: string;
  flyer?: string;
  is_active: boolean;
  mg_price: number | string;
  mg_limit: number;
  price_multiplier: number | string;
  seatless_ticket_price?: number | string;
  numbered_ticket_price?: number | string;
  enable_dynamic_pricing?: boolean;
  monthly_price_increment?: number | string;
  allow_seatless_tickets?: boolean;
  allow_numbered_tickets?: boolean;
  venue_name?: string;
  venue_address?: string;
  timezone?: string;
  local_date?: string;
  local_doors_open?: string;
  complimentary_rows_priority?: string[];
}

export interface TicketSeatAssignment {
  id?: string;
  row?: string;
  row_letter?: string;
  table_number?: string | number;
  table_label?: string;
  number?: string | number;
  section?: string;
  [key: string]: any;
}

export interface Ticket {
  id: number;
  event: Event;
  seat?: any;
  ga_zone?: any;
  user_email: string;
  user_phone?: string;
  status: 'reserved' | 'paid' | 'used' | 'cancelled';
  token: string;
  has_mg: boolean;
  amount_paid?: string | number;
  created_at: string;
}

export interface OrderItem {
  product_id: number | null;
  product_name: string;
  quantity: number;
  price: number;
  total: number;
}

export type ShippingStatus = 
  | 'pending'
  | 'requested'
  | 'processing'
  | 'created'
  | 'label_pending'
  | 'completed'
  | 'failed'
  | 'reconciliation_required'
  | 'cancelled';

export interface Order {
  id: number;
  user_email: string;
  status: 'pending' | 'paid' | 'shipped' | 'delivered' | 'cancelled';
  total_amount: number;
  created_at: string;
  full_name: string;
  phone?: string;
  street_and_number?: string;
  suburb?: string;
  city: string;
  state?: string;
  postal_code?: string;
  country: string;
  address?: string;
  items: OrderItem[];
  selected_rate_id?: string;
  shipping_cost?: number;
  shipping_provider?: string;
  tracking_number?: string;
  tracking_url?: string;
  shipping_label_pdf?: string;
  shipping_status?: ShippingStatus;
  shipping_attempt_id?: string;
  skydropx_shipment_id?: string;
  shipping_error?: string;
  packaging_type?: 'box' | 'bag';
}

export interface ShopShippingConfig {
  id?: number;
  method_mode: 'quotation' | 'direct_rate';
  default_carrier: string;
  default_service: string;
  allow_customer_carrier_selection: boolean;
  auto_advance_sandbox: boolean;
  min_balance_alert: number;
  default_packaging_type?: 'box' | 'bag';
  box_length?: number;
  box_width?: number;
  box_height?: number;
  box_weight?: number;
  bag_length?: number;
  bag_width?: number;
  bag_height?: number;
  bag_weight?: number;
  origin_name?: string;
  origin_company?: string;
  origin_phone?: string;
  origin_email?: string;
  origin_street?: string;
  origin_suburb?: string;
  origin_city?: string;
  origin_state?: string;
  origin_postal_code?: string;
  updated_at?: string;
}

export interface TrackingEventItem {
  status: string;
  description: string;
  location: string;
  timestamp: string | null;
}

export interface TrackingResponse {
  success: boolean;
  tracking_number?: string;
  order_id?: number;
  status?: string;
  shipping_status?: ShippingStatus;
  carrier?: string;
  carrier_url?: string;
  estimated_delivery?: string | null;
  events?: TrackingEventItem[];
  is_simulated?: boolean;
  message?: string;
  error?: string;
}

export interface ShippingEvent {
  id: number;
  order: number | null;
  shipment_id: string | null;
  event_type: string;
  correlation_id: string | null;
  idempotency_key: string | null;
  http_status: number | null;
  request_payload_hash: string;
  response_payload: any;
  balance_before: number | null;
  balance_after: number | null;
  created_at: string;
}

export interface Expense {
  id: number;
  title: string;
  amount: number;
  category: string;
  description: string;
  created_at: string;
}

export interface Coupon {
  id: number;
  code: string;
  discount_type: 'free_vip' | 'percentage' | 'fixed';
  discount_value: number | string;
  max_uses: number;
  times_used: number;
  is_active: boolean;
  event: number | null;
  event_title?: string | null;
  assigned_email?: string | null;
  allowed_emails?: string[];
  requires_seat?: boolean;
  is_complimentary?: boolean;
  complimentary_allocation_mode?: 'OPEN' | 'DESIGNATED_ROW';
  complimentary_rows_priority?: string[];
  max_tickets?: number;
  max_uses_per_email?: number;
  allow_mixed_checkout?: boolean;
  expiration_date?: string | null;
  created_at?: string;
}

export interface Campaign {
  id: number;
  subject: string;
  poem_text: string;
  email_title?: string;
  footer_text?: string;
  template_type: string;
  image?: string;
  bg_image?: string;
  bg_opacity?: number;
  bg_saturation?: number;
  bg_position?: string;
  cta_text?: string;
  cta_link?: string;
  font_family?: string;
  title_font_family?: string;
  footer_font_family?: string;
  image_style?: any;
  ctas?: any[];
  custom_styles?: any;
  email_background_color?: string;
  card_background_color?: string;
  marketing_list?: number | string;
  marketing_list_name?: string;
  status?: 'DRAFT' | 'SCHEDULED' | 'PROCESSING' | 'SENT' | 'FAILED' | 'CANCELLED';
  scheduled_at?: string | null;
  scheduled_timezone?: string;
  last_error?: string;
  is_sent?: boolean;
  sent_at?: string | null;
}

export interface MarketingList {
  id: number;
  name: string;
  description: string;
  slug: string;
  subscriber_count?: number;
  event_title?: string;
  created_at?: string;
}

export interface Subscriber {
  id: number;
  email: string;
  name?: string;
  is_active: boolean;
  is_premium: boolean;
}

export interface CampaignTemplateImage {
  id: number;
  image: string;
  created_at: string;
}

export interface BookingInquiry {
  id: number;
  name: string;
  email: string;
  phone: string;
  company?: string;
  date?: string;
  venue_type: string;
  message: string;
  created_at: string;
  is_reviewed: boolean;
  contract_id?: number;
}

export interface BookingContract {
  id: number;
  inquiry: number | BookingInquiry;
  inquiry_detail?: BookingInquiry;
  fee: number | string;
  signature_base64?: string;
  signed_at?: string;
  manager_signature?: string;
  manager_signed_at?: string;
  is_fully_signed: boolean;
  created_at: string;
  pdf_file?: string;
}

export interface ProductSpecification {
  material?: string;
  dimensions?: string;
  weight?: string;
  care_instructions?: string;
  origin?: string;
  details?: Record<string, string>;
}

export interface ProductImage {
  id?: number;
  image: string;
  alt_text?: string;
  is_primary?: boolean;
  order?: number;
  created_at?: string;
}

export interface Product {
  id: number;
  name: string;
  slug: string;
  description: string;
  detailed_description?: string;
  material?: string;
  dimensions?: string;
  weight?: string;
  origin?: string;
  care_instructions?: string;
  specifications?: ProductSpecification;
  price: string | number;
  stock: number;
  category: number | string | { id?: number; name: string; slug?: string };
  category_name?: string;
  is_active: boolean;
  image?: string;
  images?: (string | ProductImage)[];
  gallery?: string[];
  requires_shipping?: boolean;
  is_digital?: boolean;
}

export interface CartFinancials {
  subtotal: number;
  discount_amount: number;
  shipping_cost: number | null; // null si no se ha cotizado/seleccionado
  service_fee: number;
  total: number; // subtotal - discount + (shipping_cost ?? 0) + service_fee
  requires_shipping: boolean; // true si hay al menos un producto físico
}

export interface Category {
  id: number;
  name: string;
  slug: string;
}

export interface Financials {
  gross_sales: number;
  ticket_sales: number;
  shop_sales: number;
  mg_revenue: number;
  total_expenses: number;
  net_profit: number;
}

export interface DashboardStats {
  financials: Financials;
  users?: {
    new_users: number;
    total_users: number;
  };
  funnel?: {
    successful_count: number;
    successful_amount: number;
    failed_count: number;
  };
  tickets: {
    total_sold: number;
    mg_upgrades: number;
  };
  shop: {
    total_orders: number;
    low_stock_count: number;
    total_products: number;
    top_products: any[];
  };
  vitals: any[];
  charts: {
    daily_sales: any[];
    weekly_sales: any[];
    monthly_sales: any[];
    event_sales: any[];
    revenue_breakdown: any[];
  };
  ads?: {
    is_connected?: boolean;
    summary?: {
      total_spend: number;
      total_impressions: number;
      total_clicks: number;
      total_conversions: number;
      ctr: number;
      cpa: number;
      roas: number;
    };
    platforms?: any;
    campaigns?: any[];
  };
  status: string;
  is_restricted?: boolean;
  is_historical_fallback?: boolean;
}

export interface SystemMetrics {
  cpu: {
    percent: number;
    cores: number;
  };
  memory: {
    total_gb: number;
    used_gb: number;
    percent: number;
  };
  disk: {
    total_gb: number;
    used_gb: number;
    percent: number;
  };
  database: {
    status: string;
  };
  system: {
    uptime: string;
    message?: string;
  };
}
