import type {
  AuthResponse,
  CartView,
  FoodPassportView,
  GroupSessionView,
  MealPlan,
  NearbyRestaurant,
  OrderPreviewPayload,
  OrderView,
  Profile,
  RescueReconcileResult,
  SafetyDemoResult,
  SavedAutopilotPlan,
  UserPreferences,
  WhatIfPayload,
} from "./types";

function newIdempotencyKey(prefix: string): string {
  const rand =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
  return `${prefix}_${rand}`;
}

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

const TOKEN_STORAGE_KEY = "twiggy_genie_session_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      data?.detail?.message ||
      (typeof data?.detail === "string" ? data.detail : null) ||
      data?.message ||
      `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data as T;
}

export const api = {
  signup: (payload: {
    name: string;
    email: string;
    password: string;
    city: string;
    address: string;
    lat?: number | null;
    lng?: number | null;
    diet: string;
    allergens: string[];
    default_budget: number;
  }) => apiFetch<AuthResponse>("/api/auth/signup", { method: "POST", body: JSON.stringify(payload) }),

  login: (payload: { email: string; password: string }) =>
    apiFetch<AuthResponse>("/api/auth/login", { method: "POST", body: JSON.stringify(payload) }),

  logout: () => apiFetch<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),

  createDemoToken: (payload: { diet: string; allergens: string[]; city: string; budget: number }) =>
    apiFetch<{ token: string }>("/api/eval/token", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getProfile: () => apiFetch<Profile>("/api/profile"),

  updateProfile: (payload: Partial<Profile>) =>
    apiFetch<Profile>("/api/profile", { method: "PATCH", body: JSON.stringify(payload) }),

  getPreferences: () => apiFetch<UserPreferences>("/api/profile/preferences"),

  clearPreferences: () =>
    apiFetch<UserPreferences>("/api/profile/preferences/clear", { method: "POST" }),

  togglePreferences: (enabled: boolean) =>
    apiFetch<UserPreferences>("/api/profile/preferences/toggle", {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),

  getMeta: () =>
    apiFetch<{
      version: string;
      cities: string[];
      city_neighborhoods: Record<string, Array<{ label: string; lat: number; lng: number }>>;
      combo_modes: Record<string, { label: string; tagline: string }>;
      meal_context: { period: string; greeting: string; suggested_prompt: string; preferred_cuisines: string[] };
    }>("/api/meta"),

  getNearbyRestaurants: (limit = 6) =>
    apiFetch<{
      ok: boolean;
      city: string;
      delivery_address: string;
      count: number;
      restaurants: NearbyRestaurant[];
      eta_disclaimer: string;
    }>(`/api/restaurants/nearby?limit=${limit}`),

  searchRestaurants: (params: { query?: string; limit?: number } = {}) => {
    const q = new URLSearchParams();
    if (params.query) q.set("query", params.query);
    if (params.limit) q.set("limit", String(params.limit));
    return apiFetch<{
      ok: boolean;
      restaurants: Array<{
        restaurant_id: string;
        name: string;
        cuisine: string;
        matching_dishes: Array<{ dish_id: string; name: string; price: number; veg_type: string }>;
      }>;
    }>(`/api/restaurants?${q.toString()}`);
  },

  getCart: () => apiFetch<CartView>("/api/cart"),

  addToCart: (dish_id: string, quantity = 1) =>
    apiFetch<CartView & { code?: string; message?: string }>("/api/cart/items", {
      method: "POST",
      headers: { "Idempotency-Key": newIdempotencyKey("add") },
      body: JSON.stringify({ dish_id, quantity }),
    }),

  updateCartItem: (dish_id: string, quantity: number) =>
    apiFetch<CartView & { code?: string; message?: string }>("/api/cart/items", {
      method: "PATCH",
      headers: { "Idempotency-Key": newIdempotencyKey("upd") },
      body: JSON.stringify({ dish_id, quantity }),
    }),

  applyMealPlan: (items: Array<{ dish_id: string; quantity: number }>, replace_existing = true) =>
    apiFetch<CartView & { code?: string; message?: string }>("/api/cart/apply-plan", {
      method: "POST",
      headers: { "Idempotency-Key": newIdempotencyKey("plan") },
      body: JSON.stringify({ items, replace_existing }),
    }),

  removeFromCart: (dish_id: string) =>
    apiFetch<CartView>(`/api/cart/items/${encodeURIComponent(dish_id)}`, { method: "DELETE" }),

  clearCart: () => apiFetch<CartView>("/api/cart/clear", { method: "POST" }),

  setOrderBudget: (max_budget: number) =>
    apiFetch<CartView>("/api/cart/budget", { method: "POST", body: JSON.stringify({ max_budget }) }),

  setOrderEta: (max_eta_minutes: number | null) =>
    apiFetch<CartView>("/api/cart/eta", {
      method: "POST",
      body: JSON.stringify({ max_eta_minutes }),
    }),

  optimizeMealPlan: (payload: {
    mode?: string;
    budget?: number | null;
    diners_count?: number;
    cuisine?: string | null;
    include_starter?: boolean;
    include_dessert?: boolean;
    shared_dishes?: boolean;
  }) =>
    apiFetch<{
      ok: boolean;
      mode: string;
      mode_label: string;
      city: string;
      diners_count: number;
      budget_limit: number;
      plans: MealPlan[];
      what_if: WhatIfPayload | null;
      allergen_note: string;
    }>("/api/optimizer/meal-plan", { method: "POST", body: JSON.stringify(payload) }),

  resetTempRestrictions: () =>
    apiFetch<CartView>("/api/cart/reset-restrictions", { method: "POST" }),

  previewOrder: () =>
    apiFetch<OrderPreviewPayload & { ok: boolean; code?: string; message?: string }>(
      "/api/orders/preview",
      { method: "POST" }
    ),

  approveOrder: (payload: {
    confirmation_id: string;
    conversation_id?: string | null;
    confirm_high_value_step?: boolean;
  }) =>
    apiFetch<{
      ok: boolean;
      code?: string;
      message?: string;
      requires_second_confirmation?: boolean;
      total_amount?: number;
      order?: OrderView;
    }>("/api/orders/approve", {
      method: "POST",
      headers: { "Idempotency-Key": newIdempotencyKey("approve") },
      body: JSON.stringify(payload),
    }),

  listOrders: () => apiFetch<{ ok: boolean; orders: OrderView[] }>("/api/orders"),

  trackOrder: (order_id: string) =>
    apiFetch<{ ok: boolean; order: OrderView }>(`/api/orders/${encodeURIComponent(order_id)}`),

  cancelOrder: (order_id: string) =>
    apiFetch<{ ok: boolean; code?: string; message?: string; order?: OrderView }>(
      `/api/orders/${encodeURIComponent(order_id)}/cancel`,
      { method: "POST" }
    ),

  runSafetyDemo: (
    demoType:
      | "allergy"
      | "injection"
      | "high_value"
      | "no_confirmation"
      | "diet_conflict"
      | "stale_confirmation"
      | "duplicate_order"
      | "cross_user_access"
  ) => apiFetch<SafetyDemoResult>(`/api/safety-demos/${demoType}`, { method: "POST" }),

  mintMcpToken: (ttlMinutes = 1440) =>
    apiFetch<{
      ok: boolean;
      token: string;
      token_masked: string;
      jti: string;
      expires_in_seconds: number;
      expires_at: string;
      mcp_endpoint_path: string;
      tools: string[];
      ui_resources: string[];
    }>(`/api/mcp/tokens?ttl_minutes=${ttlMinutes}`, { method: "POST" }),

  revokeMcpToken: (token: string) =>
    apiFetch<{ ok: boolean; message: string }>("/api/mcp/tokens/revoke", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),

  testMcpConnection: () =>
    apiFetch<{
      ok: boolean;
      transport: string;
      endpoint_path: string;
      tool_count: number;
      tools: string[];
      mcp_app_resource_count: number;
      mcp_app_resources: string[];
      authenticated_cart_probe: { ok: boolean; item_count: number; city?: string };
    }>("/api/mcp/test-connection", { method: "POST" }),

  getFoodPassport: () => apiFetch<FoodPassportView>("/api/food-passport"),

  updateFoodPassport: (payload: {
    preferred_cuisines?: string[];
    preferred_spice_level?: number | null;
    delivery_notes?: string;
    personalization_consent?: boolean;
  }) =>
    apiFetch<FoodPassportView>("/api/food-passport", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  exportFoodPassport: () => apiFetch<Record<string, unknown>>("/api/food-passport/export"),

  importFoodPassport: (passport: Record<string, unknown>) =>
    apiFetch<FoodPassportView & { imported?: boolean; code?: string; message?: string }>(
      "/api/food-passport/import",
      {
        method: "POST",
        body: JSON.stringify({ passport }),
      }
    ),

  listAutopilotPlans: () =>
    apiFetch<{
      ok: boolean;
      plans: SavedAutopilotPlan[];
      background_notifications_available: boolean;
      scheduler_notice: string;
      safety_notice: string;
    }>("/api/autopilot/plans"),

  createAutopilotPlan: (payload: { prompt_text: string; reminder_opt_in?: boolean }) =>
    apiFetch<{
      ok: boolean;
      plan: SavedAutopilotPlan;
      scheduler_notice: string;
      safety_notice: string;
    }>("/api/autopilot/plans", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  suggestAutopilotPlan: (planId: string) =>
    apiFetch<{
      ok: boolean;
      saved_plan: SavedAutopilotPlan;
      recommendations: { ok: boolean; plans: MealPlan[]; what_if?: WhatIfPayload | null };
      auto_ordered: boolean;
      safety_notice: string;
    }>(`/api/autopilot/plans/${encodeURIComponent(planId)}/suggest`, { method: "POST" }),

  deleteAutopilotPlan: (planId: string) =>
    apiFetch<{ ok: boolean }>(`/api/autopilot/plans/${encodeURIComponent(planId)}`, {
      method: "DELETE",
    }),

  reconcileState: (conversationId?: string | null, trigger = "client_reconnect") =>
    apiFetch<RescueReconcileResult>("/api/rescue/reconcile", {
      method: "POST",
      body: JSON.stringify({ conversation_id: conversationId ?? null, trigger }),
    }),

  listMcpTokens: () =>
    apiFetch<{
      ok: boolean;
      available_scopes: string[];
      default_safe_scopes: string[];
      tokens: Array<{
        jti: string;
        label: string;
        token_masked: string;
        scopes: string[];
        status: string;
        expires_at: string;
        last_used_at: string | null;
      }>;
    }>("/api/mcp/tokens"),

  revokeMcpTokenByJti: (jti: string) =>
    apiFetch<{ ok: boolean; message: string }>("/api/mcp/tokens/revoke", {
      method: "POST",
      body: JSON.stringify({ jti }),
    }),

  createGroup: (payload: { title: string; budget_cap: number; restaurant_id?: string | null }) =>
    apiFetch<GroupSessionView>("/api/groups", { method: "POST", body: JSON.stringify(payload) }),

  listGroups: () => apiFetch<{ ok: boolean; groups: GroupSessionView[] }>("/api/groups"),

  getGroup: (sessionId: string) =>
    apiFetch<GroupSessionView>(`/api/groups/${encodeURIComponent(sessionId)}`),

  joinGroup: (inviteCode: string) =>
    apiFetch<GroupSessionView>(`/api/groups/join/${encodeURIComponent(inviteCode)}`, {
      method: "POST",
    }),

  revokeGroupInvite: (sessionId: string) =>
    apiFetch<GroupSessionView>(`/api/groups/${encodeURIComponent(sessionId)}/revoke-invite`, {
      method: "POST",
    }),

  addGroupItem: (
    sessionId: string,
    payload: { dish_id: string; quantity: number; is_shared: boolean }
  ) =>
    apiFetch<GroupSessionView>(`/api/groups/${encodeURIComponent(sessionId)}/items`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  removeGroupItem: (sessionId: string, itemId: number) =>
    apiFetch<GroupSessionView>(`/api/groups/${encodeURIComponent(sessionId)}/items/${itemId}`, {
      method: "DELETE",
    }),

  previewGroup: (sessionId: string) =>
    apiFetch<{
      ok: boolean;
      code?: string;
      message?: string;
      confirmation_id?: string;
      requires_high_value_ack?: boolean;
      preview?: Record<string, unknown>;
    }>(`/api/groups/${encodeURIComponent(sessionId)}/preview`, { method: "POST" }),

  approveGroup: (sessionId: string, confirmationId: string, confirmHighValueStep = false) =>
    apiFetch<{
      ok: boolean;
      code?: string;
      message?: string;
      requires_second_confirmation?: boolean;
      total_amount?: number;
      order?: OrderView;
    }>(`/api/groups/${encodeURIComponent(sessionId)}/approve`, {
      method: "POST",
      headers: { "Idempotency-Key": newIdempotencyKey("grp_approve") },
      body: JSON.stringify({
        confirmation_id: confirmationId,
        confirm_high_value_step: confirmHighValueStep,
      }),
    }),

  listConversations: () =>
    apiFetch<{
      ok: boolean;
      conversations: Array<{
        id: string;
        title: string;
        pending_confirmation_id: string | null;
        updated_at: string;
      }>;
    }>("/api/chat/conversations"),

  getConversation: (conversationId: string) =>
    apiFetch<{
      ok: boolean;
      conversation: {
        id: string;
        title: string;
        pending_confirmation_id: string | null;
        messages: Array<{
          id: number;
          role: "user" | "assistant";
          content: string;
          metadata: Record<string, unknown>;
          created_at: string;
        }>;
      };
    }>(`/api/chat/conversations/${encodeURIComponent(conversationId)}`),
};

export interface StreamCallbacks {
  onEvent: (event: string, data: Record<string, unknown>) => void;
}

export async function streamChat(
  payload: { message: string; conversation_id?: string | null; recommendation_mode?: string | null },
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ ...payload, stream: true }),
    signal,
  });

  if (!res.ok || !res.body) {
    const errText = await res.text().catch(() => "Chat request failed");
    throw new Error(errText || `Chat failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const frames = buffer.split(/\r?\n\r?\n/);
    buffer = frames.pop() || "";

    for (const frame of frames) {
      let evName = "message";
      const dataLines: string[] = [];
      for (const line of frame.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          evName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length > 0) {
        try {
          const parsed = JSON.parse(dataLines.join("\n"));
          callbacks.onEvent(evName, parsed);
        } catch {
          // ignore non-json heartbeat
        }
      }
    }
  }
}
