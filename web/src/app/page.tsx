"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  LogOut,
  Menu,
  MessageSquare,
  Package,
  PlusCircle,
  ShieldAlert,
  Terminal,
  User as UserIcon,
  Users,
  UtensilsCrossed,
  WifiOff,
  X,
} from "lucide-react";
import { AuthScreen } from "@/components/AuthScreen";
import { CartSidebar } from "@/components/CartSidebar";
import { ChatWorkspace } from "@/components/ChatWorkspace";
import { GroupDiningModal } from "@/components/GroupDiningModal";
import { OrdersScreen } from "@/components/OrdersScreen";
import { ProfilePanel } from "@/components/ProfilePanel";
import { ConnectMcpModal, SafetyDemosModal } from "@/components/SafetyDemosModal";
import { API_BASE, api, getStoredToken, setStoredToken } from "@/lib/api";
import type {
  CartView,
  ChatTurnMessage,
  DishCard,
  MealPlan,
  OrderPreviewPayload,
  OrderView,
  Profile,
  ToolTraceItem,
  UserPreferences,
  WhatIfPayload,
} from "@/lib/types";

type Tab = "chat" | "orders" | "profile";

export default function TwiggyGenieApp() {
  const [booting, setBooting] = useState(true);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<CartView | null>(null);
  const [orders, setOrders] = useState<OrderView[]>([]);
  const [preferences, setPreferences] = useState<UserPreferences | null>(null);
  const [tab, setTab] = useState<Tab>("chat");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatTurnMessage[]>([]);
  const [cartBusy, setCartBusy] = useState(false);
  const [cartError, setCartError] = useState<string | null>(null);

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [showSafetyModal, setShowSafetyModal] = useState(false);
  const [showMcpModal, setShowMcpModal] = useState(false);
  const [showGroupModal, setShowGroupModal] = useState(false);
  const [isOffline, setIsOffline] = useState(false);
  const [rescueNotice, setRescueNotice] = useState<string | null>(null);

  // Escape key closes open modals cleanly (WCAG 2.2 AA keyboard navigation)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setShowSafetyModal(false);
        setShowMcpModal(false);
        setShowGroupModal(false);
        setMobileNavOpen(false);
        setMobileCartOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  // Register safe shell-only PWA service worker + Genie Rescue reconnect reconciliation
  useEffect(() => {
    if (typeof window === "undefined") return;
    setIsOffline(!window.navigator.onLine);
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
    const onOffline = () => setIsOffline(true);
    const onOnline = () => {
      setIsOffline(false);
      if (getStoredToken()) {
        Promise.all([
          api.getCart(),
          api.listOrders(),
          api.reconcileState(null, "network_reconnect").catch(() => null),
        ])
          .then(([c, o, rec]) => {
            setCart(c);
            setOrders(o.orders || []);
            if (rec && rec.requires_fresh_authorization) {
              setRescueNotice(rec.summary);
            }
          })
          .catch(() => {});
      }
    };
    window.addEventListener("offline", onOffline);
    window.addEventListener("online", onOnline);
    return () => {
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("online", onOnline);
    };
  }, []);

  const loadWorkspaceData = useCallback(async () => {
    const [p, c, o, prefs, convs] = await Promise.all([
      api.getProfile(),
      api.getCart(),
      api.listOrders(),
      api.getPreferences().catch(() => null),
      api.listConversations().catch(() => ({ ok: true, conversations: [] })),
    ]);
    setProfile(p);
    setCart(c);
    setOrders(o.orders || []);
    setPreferences(prefs);

    // Restore the most recent conversation on page refresh so messages/cards persist
    const latest = convs.conversations?.[0];
    if (latest) {
      try {
        const detail = await api.getConversation(latest.id);
        setConversationId(detail.conversation.id);
        setMessages(
          detail.conversation.messages.map((m) => {
            const meta = m.metadata || {};
            return {
              id: `db_${m.id}`,
              role: m.role,
              content: m.content,
              route: (meta.route as string | null) ?? null,
              express_fast_path: Boolean(meta.express_fast_path),
              tool_trace: (meta.tool_trace as ToolTraceItem[]) || undefined,
              dishes: (meta.dishes as DishCard[]) || undefined,
              meal_plans: (meta.meal_plans as MealPlan[]) || undefined,
              what_if: (meta.what_if as WhatIfPayload | null) ?? null,
              preview: (meta.preview as OrderPreviewPayload | null) ?? null,
              order: (meta.order as OrderView | null) ?? null,
              blocked_reasons: (meta.blocked_reasons as string[]) || undefined,
              allergen_note: (meta.allergen_note as string | null) ?? null,
            };
          })
        );
      } catch {
        // ignore if conversation unavailable
      }
    }
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBooting(false);
      return;
    }
    loadWorkspaceData()
      .catch(() => setStoredToken(null))
      .finally(() => setBooting(false));
  }, [loadWorkspaceData]);

  // Bounded polling to reflect external MCP mutations to the live cart while tab is active
  useEffect(() => {
    if (!profile) return;
    const id = setInterval(() => {
      if (document.visibilityState === "visible") {
        api.getCart().then(setCart).catch(() => {});
      }
    }, 10000);
    return () => clearInterval(id);
  }, [profile]);

  const handleOrderCreatedOrUpdated = useCallback((order: OrderView) => {
    setOrders((prev) => {
      const idx = prev.findIndex((o) => o.order_id === order.order_id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = order;
        return next;
      }
      return [order, ...prev];
    });
    setMessages((prev) =>
      prev.map((m) => (m.order?.order_id === order.order_id ? { ...m, order } : m))
    );
    // Refresh PostgreSQL preference memory in background when order changes
    api.getPreferences().then(setPreferences).catch(() => {});
  }, []);

  // Single centralized SSE tracking stream for the active order (prevents duplicate connections)
  const activeOrderId = orders.find(
    (o) => o.status !== "DELIVERED" && o.status !== "CANCELLED"
  )?.order_id;

  useEffect(() => {
    if (!profile || !activeOrderId) return;
    const token = getStoredToken();
    if (!token) return;
    const url = `${API_BASE}/api/orders/${encodeURIComponent(activeOrderId)}/stream?token=${encodeURIComponent(token)}`;
    const es = new EventSource(url);
    es.addEventListener("order_status", (ev) => {
      try {
        const updated = JSON.parse((ev as MessageEvent).data) as OrderView;
        handleOrderCreatedOrUpdated(updated);
      } catch {
        // ignore malformed frame
      }
    });
    return () => es.close();
  }, [profile, activeOrderId, handleOrderCreatedOrUpdated]);

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    setStoredToken(null);
    setProfile(null);
    setCart(null);
    setOrders([]);
    setPreferences(null);
    setMessages([]);
    setConversationId(null);
  };

  const handleNewChat = () => {
    setConversationId(null);
    setMessages([]);
    setTab("chat");
    setMobileNavOpen(false);
  };

  const handleUpdateQty = async (dishId: string, qty: number) => {
    setCartBusy(true);
    setCartError(null);
    try {
      const res = await api.updateCartItem(dishId, qty);
      if (res.ok) setCart(res);
      else setCartError(res.message || "Could not update quantity.");
    } catch (err) {
      setCartError(err instanceof Error ? err.message : "Update failed");
    } finally {
      setCartBusy(false);
    }
  };

  const handleRemoveItem = async (dishId: string) => {
    setCartBusy(true);
    try {
      const res = await api.removeFromCart(dishId);
      if (res.ok) setCart(res);
    } finally {
      setCartBusy(false);
    }
  };

  const handlePreviewFromCart = async () => {
    setCartBusy(true);
    setCartError(null);
    try {
      const prev = await api.previewOrder();
      if (!prev.ok) {
        setCartError(prev.message || "Could not preview order.");
        return;
      }
      setTab("chat");
      setMobileCartOpen(false);
      setMessages((m) => [
        ...m,
        {
          id: `prev_${Date.now()}`,
          role: "assistant",
          content: prev.requires_high_value_ack
            ? `Order preview ready for **₹${prev.preview.total_amount}**. Because this exceeds ₹2,000, two separate confirmations are required.`
            : `Order preview ready for **₹${prev.preview.total_amount}**. Click **Confirm Order** on the card below when you're ready.`,
          preview: prev,
        },
      ]);
      const fresh = await api.getCart();
      setCart(fresh);
    } catch (err) {
      setCartError(err instanceof Error ? err.message : "Preview failed");
    } finally {
      setCartBusy(false);
    }
  };

  const handleSetBudget = async (maxBudget: number) => {
    setCartBusy(true);
    try {
      const res = await api.setOrderBudget(maxBudget);
      if (res.ok) setCart(res);
    } finally {
      setCartBusy(false);
    }
  };

  const handleResetTemp = async () => {
    setCartBusy(true);
    try {
      const res = await api.resetTempRestrictions();
      if (res.ok) setCart(res);
    } finally {
      setCartBusy(false);
    }
  };

  if (booting) {
    return (
      <div className="min-h-screen bg-ivory flex items-center justify-center text-sm text-stoneMuted">
        Loading Twiggy Genie...
      </div>
    );
  }

  if (!profile) {
    return (
      <AuthScreen
        onAuthenticated={async (p) => {
          setProfile(p);
          await loadWorkspaceData();
        }}
      />
    );
  }

  const navContent = (
    <div className="flex flex-col h-full bg-surface border-r border-borderWarm">
      <div className="p-4 border-b border-borderWarm flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-lg bg-accent flex items-center justify-center text-white shadow-sm">
            <UtensilsCrossed className="w-4 h-4" />
          </div>
          <div>
            <div className="font-display font-bold text-sm text-charcoal leading-tight">
              Twiggy Genie
            </div>
            <div className="text-[10px] text-stoneMuted">AI Food Concierge · v3.0.1</div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileNavOpen(false)}
          className="md:hidden p-1 text-stoneMuted"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="p-3 space-y-1 flex-1">
        <button
          type="button"
          onClick={handleNewChat}
          className="w-full py-2 px-3 rounded-xl bg-accent-soft hover:bg-orange-100 text-accent font-semibold text-xs flex items-center gap-2 border border-orange-200 transition mb-2.5"
        >
          <PlusCircle className="w-4 h-4" />
          New Order Chat
        </button>

        {[
          { id: "chat" as Tab, label: "Genie Chat", icon: MessageSquare },
          { id: "orders" as Tab, label: `Orders (${orders.length})`, icon: Package },
          { id: "profile" as Tab, label: "Profile & Safety", icon: UserIcon },
        ].map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setTab(item.id);
                setMobileNavOpen(false);
              }}
              className={`w-full py-2.5 px-3 rounded-xl text-xs font-semibold flex items-center gap-2.5 transition ${
                active
                  ? "bg-charcoal text-white shadow-sm"
                  : "text-stoneMuted hover:bg-sand hover:text-charcoal"
              }`}
            >
              <Icon className="w-4 h-4" />
              {item.label}
            </button>
          );
        })}

        {preferences?.has_history && (
          <div className="mt-4 pt-3 border-t border-borderWarm px-1 space-y-1.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-stoneMuted px-1">
              Taste Memory
            </div>
            <div className="rounded-xl bg-ivory border border-borderWarm p-2.5 text-[11px] space-y-1">
              <div className="font-semibold text-charcoal">
                {preferences.order_count} order{preferences.order_count === 1 ? "" : "s"} learned
              </div>
              {preferences.favourite_cuisines[0] && (
                <div className="text-stoneMuted">
                  Fav: {preferences.favourite_cuisines.slice(0, 2).map((c) => c.cuisine).join(", ")}
                </div>
              )}
              {preferences.typical_spend_inr && (
                <div className="text-stoneMuted">Typical spend: ~₹{preferences.typical_spend_inr}</div>
              )}
            </div>
          </div>
        )}
      </div>

      <div className="p-3 border-t border-borderWarm space-y-1.5">
        <button
          type="button"
          onClick={() => {
            setShowGroupModal(true);
            setMobileNavOpen(false);
          }}
          className="w-full py-2 px-3 rounded-xl bg-ivory hover:bg-sand border border-borderWarm text-xs font-semibold text-charcoal flex items-center justify-between transition"
        >
          <span className="inline-flex items-center gap-2">
            <Users className="w-3.5 h-3.5 text-accent" />
            Group Dining
          </span>
          <span className="text-[10px] text-stoneMuted">Shared</span>
        </button>

        <button
          type="button"
          onClick={() => {
            setShowSafetyModal(true);
            setMobileNavOpen(false);
          }}
          className="w-full py-2 px-3 rounded-xl bg-ivory hover:bg-sand border border-borderWarm text-xs font-semibold text-charcoal flex items-center justify-between transition"
        >
          <span className="inline-flex items-center gap-2">
            <ShieldAlert className="w-3.5 h-3.5 text-accent" />
            Genie Shield
          </span>
          <span className="text-[10px] text-stoneMuted">8 checks</span>
        </button>

        <button
          type="button"
          onClick={() => {
            setShowMcpModal(true);
            setMobileNavOpen(false);
          }}
          className="w-full py-2 px-3 rounded-xl border border-borderWarm bg-ivory hover:bg-sand text-xs font-semibold text-charcoal flex items-center gap-2 transition"
        >
          <Terminal className="w-3.5 h-3.5 text-accent" />
          Genie Connect (MCP)
        </button>

        <div className="flex items-center justify-between px-2 pt-1.5">
          <div className="min-w-0">
            <div className="text-xs font-semibold text-charcoal truncate">{profile.name}</div>
            <div className="text-[10px] text-stoneMuted truncate">{profile.email}</div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            aria-label="Sign out"
            className="p-1.5 rounded-lg text-stoneMuted hover:text-red-600 hover:bg-red-50 transition"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="h-screen flex flex-col bg-ivory overflow-hidden">
      {isOffline && (
        <div
          role="status"
          className="px-4 py-2 bg-amber-100 border-b border-amber-300 text-amber-950 text-xs font-semibold flex items-center justify-center gap-2"
        >
          <WifiOff className="w-3.5 h-3.5 shrink-0" />
          You are offline. Orders cannot be placed offline — your cart and orders will sync automatically when reconnected.
        </div>
      )}
      {/* Mobile Header */}
      <header className="md:hidden px-3 py-2.5 bg-surface border-b border-borderWarm flex items-center justify-between">
        <button
          type="button"
          onClick={() => setMobileNavOpen(true)}
          aria-label="Open menu"
          className="p-1.5 rounded-lg hover:bg-sand"
        >
          <Menu className="w-5 h-5" />
        </button>
        <span className="font-display font-bold text-sm text-charcoal">Twiggy Genie</span>
        <button
          type="button"
          onClick={() => setMobileCartOpen(true)}
          className="px-2.5 py-1 rounded-full bg-accent text-white text-xs font-semibold"
        >
          Cart ({cart?.item_count ?? 0})
        </button>
      </header>

      <div className="flex-1 flex min-h-0">
        {/* Desktop Left Rail */}
        <aside className="hidden md:block w-64 shrink-0 h-full">{navContent}</aside>

        {/* Mobile Left Drawer */}
        {mobileNavOpen && (
          <div className="fixed inset-0 z-40 md:hidden flex">
            <div className="w-72 max-w-[85vw] h-full shadow-xl">{navContent}</div>
            <div className="flex-1 bg-charcoal/40" onClick={() => setMobileNavOpen(false)} />
          </div>
        )}

        {/* Main Center Workspace */}
        <main className="flex-1 min-w-0 h-full overflow-hidden flex flex-col">
          {rescueNotice && (
            <div
              role="status"
              className="mx-3 mt-2 rounded-xl bg-amber-50 border border-amber-300 px-3.5 py-2 text-xs text-amber-950 flex items-center justify-between gap-2"
            >
              <span>
                <strong>Genie Rescue:</strong> {rescueNotice}
              </span>
              <button
                type="button"
                onClick={() => setRescueNotice(null)}
                className="text-amber-800 hover:underline font-semibold shrink-0"
              >
                Dismiss
              </button>
            </div>
          )}
          {tab === "chat" && (
            <ChatWorkspace
              profile={profile}
              cart={cart}
              preferences={preferences}
              conversationId={conversationId}
              messages={messages}
              setConversationId={setConversationId}
              setMessages={setMessages}
              onCartUpdated={setCart}
              onOrderCreatedOrUpdated={handleOrderCreatedOrUpdated}
              onOpenCartDrawer={() => setMobileCartOpen(true)}
            />
          )}
          {tab === "orders" && (
            <div className="flex-1 overflow-y-auto thin-scroll">
              <OrdersScreen
                orders={orders}
                onRefresh={() => api.listOrders().then((r) => setOrders(r.orders || []))}
                onOrderUpdated={handleOrderCreatedOrUpdated}
                onCartUpdated={setCart}
                onSwitchToChat={() => setTab("chat")}
              />
            </div>
          )}
          {tab === "profile" && (
            <div className="flex-1 overflow-y-auto thin-scroll">
              <ProfilePanel
                profile={profile}
                preferences={preferences}
                onUpdated={async (updated) => {
                  setProfile(updated);
                  const [freshCart, freshPrefs] = await Promise.all([
                    api.getCart(),
                    api.getPreferences().catch(() => null),
                  ]);
                  setCart(freshCart);
                  if (freshPrefs) setPreferences(freshPrefs);
                }}
                onPreferencesCleared={setPreferences}
              />
            </div>
          )}
        </main>

        {/* Desktop Right Live Cart */}
        <aside className="hidden lg:flex w-80 shrink-0 h-full border-l border-borderWarm flex-col">
          {cartError && (
            <div className="px-4 py-2 bg-red-50 border-b border-red-200 text-xs text-red-700">
              {cartError}
            </div>
          )}
          <div className="flex-1 min-h-0">
            <CartSidebar
              cart={cart}
              busy={cartBusy}
              onUpdateQty={handleUpdateQty}
              onRemove={handleRemoveItem}
              onPreview={handlePreviewFromCart}
              onSetBudget={handleSetBudget}
              onResetTempLimits={handleResetTemp}
            />
          </div>
        </aside>

        {/* Mobile Bottom-Sheet Cart */}
        {mobileCartOpen && (
          <div className="fixed inset-0 z-40 lg:hidden flex flex-col justify-end">
            <div className="flex-1 bg-charcoal/40" onClick={() => setMobileCartOpen(false)} />
            <div className="h-[80vh] bg-surface rounded-t-2xl overflow-hidden shadow-2xl flex flex-col">
              <div className="px-4 py-2 border-b border-borderWarm flex justify-end">
                <button
                  type="button"
                  onClick={() => setMobileCartOpen(false)}
                  className="p-1 text-stoneMuted"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
              {cartError && (
                <div className="px-4 py-2 bg-red-50 border-b border-red-200 text-xs text-red-700">
                  {cartError}
                </div>
              )}
              <div className="flex-1 min-h-0">
                <CartSidebar
                  cart={cart}
                  busy={cartBusy}
                  onUpdateQty={handleUpdateQty}
                  onRemove={handleRemoveItem}
                  onPreview={handlePreviewFromCart}
                  onSetBudget={handleSetBudget}
                  onResetTempLimits={handleResetTemp}
                />
              </div>
            </div>
          </div>
        )}
      </div>

      {showSafetyModal && <SafetyDemosModal onClose={() => setShowSafetyModal(false)} />}
      {showMcpModal && <ConnectMcpModal onClose={() => setShowMcpModal(false)} />}
      {showGroupModal && (
        <GroupDiningModal
          city={profile.city}
          onClose={() => setShowGroupModal(false)}
          onOrderCreated={handleOrderCreatedOrUpdated}
        />
      )}
    </div>
  );
}
