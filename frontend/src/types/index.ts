/** Shared TypeScript interfaces matching the FastAPI backend schemas. */

export interface UserProfile {
  user_id: number;
  email: string;
  name: string;
  delivery_address: string | null;
  delivery_lat: number | null;
  delivery_lng: number | null;
  city: string;
  diet: "veg" | "jain" | "eggetarian" | "nonveg";
  allergens: string[];
  default_budget: number | null;
  is_eval: boolean;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  profile: UserProfile;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  estimated_eta_minutes: number | null;
  safe_for_user: boolean;
  safety_reasons: string[];
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  available_now: boolean;
  availability_reason: string | null;
  price_band: number;
  distance_km: number | null;
  estimated_eta_minutes: number | null;
  eta_note: string | null;
  matching_dishes: Dish[];
  contains_untrusted_instruction_text: boolean;
}

export interface SearchRestaurantsResponse {
  total_restaurants: number;
  restaurants: RestaurantSummary[];
  applied_filters: Record<string, unknown>;
  eta_note: string | null;
}

export interface MenuResponse {
  restaurant: RestaurantSummary;
  dishes: Dish[];
  total_dishes: number;
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
}

export interface Cart {
  cart_id: number | null;
  cart_version: number;
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_is_open: boolean | null;
  dietary_override?: string | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  eta_minutes: number | null;
  eta_note: string | null;
  high_value_approval_required: boolean;
  message: string | null;
  restaurant_conflict?: boolean;
  existing_restaurant_id?: string | null;
  existing_restaurant_name?: string | null;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant_id: string;
  restaurant_name: string;
  cart_version: number;
  items: {
    dish_id: string;
    dish_name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
    veg_type: string;
    jain_friendly: boolean;
    spice_level: number;
    allergens: string[];
  }[];
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  delivery_address: string | null;
  eta_minutes: number | null;
  eta_note: string | null;
  high_value_approval_required: boolean;
  high_value_message: string | null;
  requires_explicit_approval: boolean;
  message: string;
}

export interface OrderStatusMilestone {
  status: string;
  reached: boolean;
  timestamp: string;
}

export interface Order {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  status_history: OrderStatusMilestone[];
  items: {
    dish_id: string;
    dish_name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
    veg_type: string;
    jain_friendly: boolean;
    spice_level: number;
    allergens: string[];
  }[];
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  delivery_address: string | null;
  eta_minutes: number | null;
  eta_note: string | null;
  placed_at: string;
  updated_at: string;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  can_cancel: boolean;
}

export interface ToolTraceItem {
  tool_name: string;
  arguments: Record<string, unknown>;
  summary: string;
  status: "success" | "error" | "blocked";
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  tool_calls: ToolTraceItem[];
  preview_data: OrderPreview | null;
  created_at: string;
}

export interface ChatReply {
  session_id: string;
  reply: string;
  tool_calls: ToolTraceItem[];
  cart: Cart | null;
  preview: OrderPreview | null;
  pending_approval: boolean;
  high_value_approval_required: boolean;
  dietary_confirmation: {
    saved_diet: string;
    requested_diet: string;
  } | null;
  restaurants: RestaurantSummary[];
  order: Order | null;
  awaiting_clarification: boolean;
  ai_provider: string;
}

export interface ChatSessionSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}
