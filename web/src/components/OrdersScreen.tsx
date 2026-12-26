"use client";

import React, { useState } from "react";
import { Package, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import type { CartView, OrderView } from "@/lib/types";
import { LiveOrderInlineCard } from "./OrderCards";

export function OrdersScreen({
  orders,
  onRefresh,
  onOrderUpdated,
  onCartUpdated,
  onSwitchToChat,
}: {
  orders: OrderView[];
  onRefresh: () => void;
  onOrderUpdated: (order: OrderView) => void;
  onCartUpdated?: (cart: CartView) => void;
  onSwitchToChat?: () => void;
}) {
  const [cancellingId, setCancellingId] = useState<string | null>(null);
  const [reorderingId, setReorderingId] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const handleCancel = async (orderId: string) => {
    setCancellingId(orderId);
    setBanner(null);
    try {
      const res = await api.cancelOrder(orderId);
      if (res.ok && res.order) {
        onOrderUpdated(res.order);
      } else {
        setBanner({ kind: "err", text: res.message || "Could not cancel order." });
      }
    } catch (err) {
      setBanner({ kind: "err", text: err instanceof Error ? err.message : "Cancel failed" });
    } finally {
      setCancellingId(null);
    }
  };

  const handleReorder = async (order: OrderView) => {
    if (!order.items?.length) return;
    setReorderingId(order.order_id);
    setBanner(null);
    try {
      let latestCart: CartView | null = null;
      const blocked: string[] = [];
      for (const it of order.items) {
        const res = await api.addToCart(it.dish_id, it.quantity);
        if (res.ok) {
          latestCart = res;
        } else {
          blocked.push(`${it.name}: ${res.message || res.code}`);
        }
      }
      if (latestCart) {
        onCartUpdated?.(latestCart);
      }
      if (blocked.length > 0) {
        setBanner({ kind: "err", text: `SafeCart blocked reorder item(s): ${blocked.join(" · ")}` });
      } else {
        setBanner({
          kind: "ok",
          text: `Added items from ${order.restaurant_name} to your cart. Preview & confirm when ready.`,
        });
        onSwitchToChat?.();
      }
    } catch (err) {
      setBanner({ kind: "err", text: err instanceof Error ? err.message : "Reorder failed" });
    } finally {
      setReorderingId(null);
    }
  };

  return (
    <div className="max-w-3xl mx-auto p-4 sm:p-6 space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-display text-xl font-bold text-charcoal">Live Tracking &amp; Orders</h2>
          <p className="text-sm text-stoneMuted">
            Timestamp-persisted 5-minute demo lifecycle (cancellation allowed before PREPARING).
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-borderWarm bg-surface hover:bg-sand text-xs font-semibold"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {banner && (
        <div
          className={`rounded-xl px-3.5 py-2.5 text-sm border ${
            banner.kind === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          {banner.text}
        </div>
      )}

      {orders.length === 0 ? (
        <div className="bg-surface border border-borderWarm rounded-2xl p-10 text-center text-stoneMuted">
          <Package className="w-8 h-8 mx-auto opacity-30 mb-2" />
          <p className="font-semibold text-charcoal text-sm">No orders placed yet</p>
          <p className="text-xs mt-1">Ask Genie to prepare a meal and confirm your order preview.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {orders.map((order) => (
            <div key={order.order_id} className="space-y-2">
              <LiveOrderInlineCard
                order={order}
                onCancel={handleCancel}
                cancelling={cancellingId === order.order_id}
                onReorder={handleReorder}
                reordering={reorderingId === order.order_id}
              />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
