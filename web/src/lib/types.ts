export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

export interface Profile {
  user_id: string;
  email: string;
  name: string;
  city: string;
  address: string;
  lat: number;
  lng: number;
  diet: DietType;
  allergens: string[];
  default_budget: number;
  version: number;
  is_evaluator?: boolean;
}

export interface AuthResponse {
  token: string;
  token_type: string;
  expires_in: number;
  profile: Profile;
}

export interface DishCard {
  dish_id: string;
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  eta_minutes: number;
  distance_km: number;
  rating: number;
  restaurant_rating: number;
  is_near_miss?: boolean;
}

export interface CartItemView {
  dish_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
  safe: boolean;
  block_reason: string | null;
  block_message: string | null;
}

export interface CartView {
  ok: boolean;
  cart_id: string;
  cart_version: number;
  profile_version: number;
  restaurant: {
    restaurant_id: string;
    name: string;
    city: string;
    cuisine: string;
    is_open: boolean;
  } | null;
  items: CartItemView[];
  item_count: number;
  total_amount: number;
  eta_minutes: number | null;
  distance_km: number | null;
  delivery_address: string;
  active_constraints: {
    city: string;
    diet: string;
    excluded_allergens: string[];
    effective_budget: number;
    profile_budget: number;
    budget_override_active: boolean;
    max_eta_minutes: number | null;
    session_restrictions: Record<string, unknown>;
  };
  blocked_items: Array<{ dish_id: string; dish_name: string; code: string; message: string }>;
  cart_blocks: Array<{ code: string; message: string }>;
  can_preview: boolean;
  requires_high_value_ack: boolean;
  active_confirmation_id: string | null;
  allergen_note: string;
}

export interface OrderPreviewPayload {
  confirmation_id: string;
  expires_at: string;
  expires_in_seconds?: number;
  requires_high_value_ack: boolean;
  high_value_threshold?: number;
  high_value_warning?: string | null;
  high_value_step_two_ready?: boolean;
  preview: {
    cart_version: number;
    profile_version: number;
    restaurant_id: string;
    restaurant_name: string;
    city: string;
    delivery_address: string;
    items: Array<{
      dish_id: string;
      name: string;
      unit_price: number;
      quantity: number;
      line_total: number;
    }>;
    total_amount: number;
    eta_minutes: number;
    constraints: {
      diet: string;
      excluded_allergens: string[];
      effective_budget: number;
      max_eta_minutes: number | null;
    };
  };
  safety_checks?: {
    diet_verified: string;
    excluded_allergens: string[];
    budget_verified: string;
    restaurant_open: boolean;
    allergen_note: string;
  };
}

export interface OrderTimelineStep {
  status: string;
  label: string;
  reached: boolean;
  timestamp: string | null;
  scheduled_at?: string;
}

export interface OrderView {
  order_id: string;
  confirmation_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
  cancellable: boolean;
  total_amount: number;
  delivery_address: string;
  catalogue_eta_minutes: number;
  placed_at: string;
  cancelled_at: string | null;
  items: Array<{
    dish_id: string;
    name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
  }>;
  timeline: OrderTimelineStep[];
  simulation_note: string;
}

export interface ToolTraceItem {
  tool: string;
  status: "running" | "completed" | "blocked" | "awaiting_high_value_ack";
  duration_ms?: number;
  summary: string;
  blocked_reasons: string[];
}

export interface ChatTurnMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  streaming?: boolean;
  error?: boolean;
  retryPrompt?: string;
  route?: string | null;
  tool_trace?: ToolTraceItem[];
  dishes?: DishCard[];
  preview?: OrderPreviewPayload | null;
  order?: OrderView | null;
  blocked_reasons?: string[];
  allergen_note?: string | null;
}

export interface SafetyDemoResult {
  ok: boolean;
  demo_type: string;
  title: string;
  passed: boolean;
  blocked_code: string;
  summary: string;
  steps: Array<Record<string, unknown>>;
}

export interface UserPreferences {
  ok: boolean;
  has_history: boolean;
  order_count: number;
  cleared_at: string | null;
  top_dishes: Array<{
    dish_id: string;
    name: string;
    restaurant_id: string | null;
    restaurant_name: string;
    price: number | null;
    times_ordered: number;
    last_ordered_at: string;
    currently_safe: boolean;
    unavailable_reason: string | null;
  }>;
  favourite_restaurants: Array<{
    restaurant_id: string;
    name: string;
    cuisine: string | null;
    order_count: number;
    is_open: boolean;
    same_city: boolean;
  }>;
  favourite_cuisines: Array<{ cuisine: string; order_count: number }>;
  preferred_spice_level: number | null;
  preferred_spice_label: string | null;
  typical_spend_inr: number | null;
  avg_spend_inr: number | null;
  reorder_suggestions: Array<DishCard & { times_ordered?: number }>;
  safety_note: string;
}
