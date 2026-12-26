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
  personalization_enabled?: boolean;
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
  trust_provenance?: string;
  trust_label?: string;
  trust_message?: string;
  trust_warning?: string | null;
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
  decision_receipt?: Record<string, unknown>;
  simulation_note: string;
}

export interface MealPlanItem {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  course: string;
  assigned_to: string;
  is_shared: boolean;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  rating: number;
}

export interface MealPlan {
  plan_id: string;
  mode: string;
  mode_label: string;
  restaurant: {
    restaurant_id: string;
    name: string;
    cuisine: string;
    rating: number;
    city: string;
    distance_km: number;
    eta_minutes: number;
  };
  diners_count: number;
  items: MealPlanItem[];
  item_count: number;
  total_amount: number;
  budget_limit: number;
  budget_remaining: number;
  eta_minutes: number;
  distance_km: number;
  avg_rating: number;
  courses: string[];
  reason: string;
  constraints_satisfied: string[];
  requires_high_value_ack: boolean;
  allergen_note: string;
  pareto_optimal?: boolean;
  pareto_role?: string;
  pareto_label?: string;
  tradeoff_summary?: string;
  tradeoffs?: string[];
  trust?: {
    provenance: string;
    provenance_label: string;
    safe_to_order: boolean;
    message: string;
    warnings?: string[];
  };
}

export interface WhatIfAction {
  type: "set_budget" | "accept_eta_and_add" | "add_dish";
  label: string;
  max_budget?: number;
  max_eta_minutes?: number;
  dish_id?: string;
  quantity?: number;
}

export interface WhatIfOption {
  id: string;
  relaxation_type: string;
  title: string;
  explanation: string;
  delta_label: string;
  new_budget?: number;
  new_eta_minutes?: number;
  new_quantity?: number;
  suggested_cuisine?: string;
  dishes: DishCard[];
  action: WhatIfAction;
  requires_user_authorization: boolean;
}

export interface WhatIfPayload {
  ok: boolean;
  city?: string;
  blocking_summary?: string;
  safe_alternatives_exist?: boolean;
  technical_details?: {
    blocking_counts?: Record<string, number>;
    evaluated_restaurants?: number;
    relaxable_dimensions?: string[];
    non_relaxable_dimensions?: string[];
  };
  options: WhatIfOption[];
  immutable_safety_rules?: string[];
  allergen_note?: string;
}

export interface FoodPassportView {
  ok: boolean;
  schema_version: string;
  passport_version: number;
  profile_version: number;
  layers: {
    hard_safety_restrictions: {
      label: string;
      permanent_diet: string;
      declared_allergens: string[];
      tracked_catalogue_allergens: string[];
    };
    explicit_session_constraints: {
      label: string;
      diet_override?: string | null;
      extra_allergens: string[];
      max_budget?: number | null;
      max_eta_minutes?: number | null;
    };
    learned_soft_preferences: {
      label: string;
      personalization_consent: boolean;
      preferred_cuisines: string[];
      preferred_spice_level: number | null;
      typical_budget_inr: number;
      default_delivery_notes: string;
    };
    contextual_recommendations: {
      label: string;
      period: string;
      greeting: string;
      suggested_prompt: string;
    };
  };
  conflicts: Array<{ code: string; severity: string; message: string }>;
  snapshots: Array<{
    version: number;
    source: string;
    created_at: string;
    diet?: string;
    allergens: string[];
  }>;
  safety_protections_preserved?: string[];
}

export interface SavedAutopilotPlan {
  id: string;
  title: string;
  schedule_type: string;
  schedule_days: string[];
  meal_slot: string;
  prompt_text: string;
  budget_cap: number;
  cuisine: string | null;
  diners_count: number;
  reminder_opt_in: boolean;
  is_active: boolean;
  auto_order_enabled: boolean;
  last_suggested_at: string | null;
}

export interface RescueReconcileResult {
  ok: boolean;
  recovery_id: string;
  state: string;
  transitions: string[];
  summary: string;
  requires_fresh_authorization: boolean;
  confirmation_status: string;
  issues: Array<{ code: string; severity: string; message: string }>;
  safe_replacements: MealPlan[];
}

export interface NearbyRestaurant {
  restaurant_id: string;
  name: string;
  cuisine: string;
  rating: number;
  price_band: number;
  distance_km: number;
  travel_minutes: number;
  eta_minutes: number;
  safe_dish_count: number;
  min_safe_price: number;
}

export interface GroupSessionView {
  ok: boolean;
  session_id: string;
  title: string;
  city: string;
  status: string;
  version: number;
  is_host: boolean;
  budget_cap: number;
  restaurant: {
    restaurant_id: string;
    name: string;
    cuisine: string;
    is_open: boolean;
  } | null;
  invite_code: string | null;
  invite_expires_at: string | null;
  members: Array<{
    display_name: string;
    role: string;
    is_you: boolean;
    individual_subtotal: number;
    estimated_share_with_shared: number;
  }>;
  items: Array<{
    item_id: number;
    dish_id: string;
    name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
    is_shared: boolean;
    added_by: string;
    can_remove: boolean;
    veg_type: string;
    jain_friendly: boolean;
  }>;
  item_count: number;
  shared_subtotal: number;
  total_amount: number;
  budget_remaining: number;
  eta_minutes: number | null;
  requires_high_value_ack: boolean;
  pending_confirmation_id: string | null;
  order_id: string | null;
  privacy_note: string;
  simulation_note: string;
  code?: string;
  message?: string;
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
  express_fast_path?: boolean;
  tool_trace?: ToolTraceItem[];
  dishes?: DishCard[];
  meal_plans?: MealPlan[];
  what_if?: WhatIfPayload | null;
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
  personalization_enabled?: boolean;
  has_history: boolean;
  order_count: number;
  delivered_order_count?: number;
  active_placed_order_count?: number;
  cancelled_order_count?: number;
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
  repeated_combos?: Array<{
    restaurant_id: string;
    restaurant_name: string;
    items: Array<{ dish_id: string; name: string; price: number }>;
    total_amount: number;
    times_ordered: number;
    currently_safe: boolean;
  }>;
  preferred_spice_level: number | null;
  preferred_spice_label: string | null;
  typical_spend_inr: number | null;
  avg_spend_inr: number | null;
  reorder_suggestions: Array<DishCard & { times_ordered?: number }>;
  safety_note: string;
}
