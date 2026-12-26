import type {
  AuthResponse,
  CartView,
  OrderPreviewPayload,
  OrderView,
  Profile,
  SafetyDemoResult,
  UserPreferences,
} from "./types";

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

  getProfile: () => apiFetch<Profile>("/api/profile"),

  updateProfile: (payload: Partial<Profile>) =>
    apiFetch<Profile>("/api/profile", { method: "PATCH", body: JSON.stringify(payload) }),

  getPreferences: () => apiFetch<UserPreferences>("/api/profile/preferences"),

  clearPreferences: () =>
    apiFetch<UserPreferences>("/api/profile/preferences/clear", { method: "POST" }),

  getCart: () => apiFetch<CartView>("/api/cart"),

  addToCart: (dish_id: string, quantity = 1) =>
    apiFetch<CartView & { code?: string; message?: string }>("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity }),
    }),

  updateCartItem: (dish_id: string, quantity: number) =>
    apiFetch<CartView & { code?: string; message?: string }>("/api/cart/items", {
      method: "PATCH",
      body: JSON.stringify({ dish_id, quantity }),
    }),

  removeFromCart: (dish_id: string) =>
    apiFetch<CartView>(`/api/cart/items/${encodeURIComponent(dish_id)}`, { method: "DELETE" }),

  clearCart: () => apiFetch<CartView>("/api/cart/clear", { method: "POST" }),

  setOrderBudget: (max_budget: number) =>
    apiFetch<CartView>("/api/cart/budget", { method: "POST", body: JSON.stringify({ max_budget }) }),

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
    }>("/api/orders/approve", { method: "POST", body: JSON.stringify(payload) }),

  listOrders: () => apiFetch<{ ok: boolean; orders: OrderView[] }>("/api/orders"),

  trackOrder: (order_id: string) =>
    apiFetch<{ ok: boolean; order: OrderView }>(`/api/orders/${encodeURIComponent(order_id)}`),

  cancelOrder: (order_id: string) =>
    apiFetch<{ ok: boolean; code?: string; message?: string; order?: OrderView }>(
      `/api/orders/${encodeURIComponent(order_id)}/cancel`,
      { method: "POST" }
    ),

  runSafetyDemo: (demoType: "allergy" | "injection" | "high_value" | "no_confirmation") =>
    apiFetch<SafetyDemoResult>(`/api/safety-demos/${demoType}`, { method: "POST" }),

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
  payload: { message: string; conversation_id?: string | null },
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
