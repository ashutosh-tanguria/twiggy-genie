"use client";

import React, { useEffect, useState } from "react";
import { Package, RefreshCw } from "lucide-react";
import { API_BASE, api, getStoredToken } from "@/lib/api";
import type { OrderView } from "@/lib/types";
import { LiveOrderInlineCard } from "./OrderCards";

export function OrdersScreen({
  orders,
  onRefresh,
  onOrderUpdated,
}: {
  orders: OrderView[];
  onRefresh: () => void;
  onOrderUpdated: (order: OrderView) => void;
}) {
  const [cancellingId, setCancellingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const activeOrder = orders.find(
    (o) => o.status !== "DELIVERED" && o.status !== "CANCELLED"
  );

  // Subscribe to real server SSE stream for active order
  useEffect(() => {
    if (!activeOrder) return;
    const token = getStoredToken();
    if (!token) return;
    const url = `${API_BASE}/api/orders/${encodeURIComponent(activeOrder.order_id)}/stream?token=${encodeURIComponent(token)}`;
    const es = new EventSource(url);
    es.addEventListener("order_status", (e) => {
      try {
        const parsed = JSON.parse((e as MessageEvent).data) as OrderView;
        onOrderUpdated(parsed);
      } catch {
        // ignore
      }
    });
    return () => es.close();
  }, [activeOrder?.order_id, onOrderUpdated]);

  const handleCancel = async (orderId: string) => {
    setCancellingId(orderId);
    setError(null);
    try {
      const res = await api.cancelOrder(orderId);
      if (res.ok && res.order) {
        onOrderUpdated(res.order);
      } else {
        setError(res.message || "Could not cancel order.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cancel failed");
    } finally {
      setCancellingId(null);
    }
  };

  return (
    <div className="max-w-3xl mx-auto p-4 sm:p-6 space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-display text-xl font-bold text-charcoal">Live Tracking & Orders</h2>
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

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-sm text-red-700">
          {error}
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
              />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
