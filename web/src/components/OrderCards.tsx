"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Flame,
  Plus,
  ShieldCheck,
  Star,
  XCircle,
} from "lucide-react";
import type { DishCard, OrderPreviewPayload, OrderView } from "@/lib/types";

export function DishRecommendationCard({
  dish,
  onAdd,
  adding,
}: {
  dish: DishCard;
  onAdd: (dishId: string) => void;
  adding: boolean;
}) {
  const vegColor =
    dish.veg_type === "veg"
      ? "border-emerald-600 text-emerald-700 bg-emerald-50"
      : dish.veg_type === "egg"
        ? "border-amber-600 text-amber-800 bg-amber-50"
        : "border-red-600 text-red-700 bg-red-50";

  return (
    <div className="bg-surface border border-borderWarm rounded-xl p-3.5 flex flex-col justify-between gap-2.5 shadow-sm hover:border-orange-300 transition">
      <div>
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className={`text-[10px] font-bold uppercase px-1.5 py-0.5 rounded border ${vegColor}`}>
                {dish.veg_type}
              </span>
              {dish.jain_friendly && (
                <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800">
                  Jain
                </span>
              )}
              {dish.is_near_miss && (
                <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-100 text-amber-900">
                  Safe Alternative
                </span>
              )}
            </div>
            <h4 className="font-semibold text-sm text-charcoal mt-1 leading-snug">{dish.name}</h4>
            <p className="text-xs text-stoneMuted">
              {dish.restaurant_name} · {dish.cuisine}
            </p>
          </div>
          <span className="font-display font-bold text-sm text-charcoal shrink-0">
            ₹{dish.price}
          </span>
        </div>

        <div className="flex items-center flex-wrap gap-2.5 mt-2 text-[11px] text-stoneMuted">
          <span className="inline-flex items-center gap-1">
            <Star className="w-3 h-3 text-amber-500 fill-amber-500" />
            {dish.rating.toFixed(1)}
          </span>
          <span className="inline-flex items-center gap-1">
            <Clock className="w-3 h-3" />
            ~{dish.eta_minutes} min
          </span>
          <span className="inline-flex items-center gap-0.5">
            <Flame className="w-3 h-3 text-orange-500" />
            Spice {dish.spice_level}/5
          </span>
          <span className="text-[10px] text-stoneMuted font-mono">{dish.dish_id}</span>
        </div>

        <div className="mt-2 text-[11px]">
          {dish.allergens.length > 0 ? (
            <span className="text-amber-800 bg-amber-50 px-2 py-0.5 rounded-md">
              Declared allergens: {dish.allergens.join(", ")}
            </span>
          ) : (
            <span className="text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-md">
              No declared allergens listed
            </span>
          )}
        </div>
      </div>

      <button
        type="button"
        disabled={adding}
        onClick={() => onAdd(dish.dish_id)}
        className="w-full py-2 px-3 rounded-lg bg-accent-soft hover:bg-accent hover:text-white text-accent font-semibold text-xs flex items-center justify-center gap-1.5 border border-orange-200 transition disabled:opacity-50"
      >
        <Plus className="w-3.5 h-3.5" />
        {adding ? "Adding..." : "Add to Cart"}
      </button>
    </div>
  );
}

export function OrderPreviewCard({
  preview,
  currentCartVersion,
  currentProfileVersion,
  onConfirm,
  onEdit,
  confirming,
  stepTwoReady,
  placedOrder,
}: {
  preview: OrderPreviewPayload;
  currentCartVersion?: number;
  currentProfileVersion?: number;
  onConfirm: (confirmationId: string, isSecondStep: boolean) => void;
  onEdit: () => void;
  confirming: boolean;
  stepTwoReady?: boolean;
  placedOrder?: OrderView | null;
}) {
  const [secondsLeft, setSecondsLeft] = useState<number>(() => {
    const diff = Math.floor((new Date(preview.expires_at).getTime() - Date.now()) / 1000);
    return Math.max(0, diff);
  });

  useEffect(() => {
    const id = setInterval(() => {
      const diff = Math.floor((new Date(preview.expires_at).getTime() - Date.now()) / 1000);
      setSecondsLeft(Math.max(0, diff));
    }, 1000);
    return () => clearInterval(id);
  }, [preview.expires_at]);

  const isExpired = secondsLeft <= 0;
  const isStale =
    !placedOrder &&
    ((currentCartVersion !== undefined && currentCartVersion !== preview.preview.cart_version) ||
      (currentProfileVersion !== undefined &&
        currentProfileVersion !== preview.preview.profile_version));

  const mins = Math.floor(secondsLeft / 60);
  const secs = String(secondsLeft % 60).padStart(2, "0");

  return (
    <div
      className={`rounded-2xl border p-4 shadow-sm ${
        placedOrder
          ? "bg-emerald-50/70 border-emerald-300"
          : isStale || isExpired
            ? "bg-sand/70 border-borderWarm opacity-80"
            : preview.requires_high_value_ack
              ? "bg-amber-50/60 border-amber-300"
              : "bg-surface border-orange-300"
      }`}
    >
      <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-borderWarm">
        <div>
          <div className="text-xs font-bold uppercase tracking-wide text-accent">
            {placedOrder ? "Order Authorized" : "Order Preview · ConfirmLock"}
          </div>
          <h4 className="font-display font-bold text-base text-charcoal">
            {preview.preview.restaurant_name}
          </h4>
        </div>
        {!placedOrder && (
          <span
            className={`text-xs font-mono font-semibold px-2.5 py-1 rounded-full ${
              isStale || isExpired
                ? "bg-red-100 text-red-700"
                : "bg-orange-100 text-orange-800"
            }`}
          >
            {isStale ? "STALE" : isExpired ? "EXPIRED" : `${mins}:${secs}`}
          </span>
        )}
      </div>

      <ul className="my-3 space-y-1.5 text-sm">
        {preview.preview.items.map((it) => (
          <li key={it.dish_id} className="flex justify-between">
            <span>
              {it.quantity}× {it.name}
            </span>
            <span className="font-semibold">₹{it.line_total}</span>
          </li>
        ))}
      </ul>

      <div className="flex justify-between items-center pt-2.5 border-t border-borderWarm text-sm font-bold">
        <span>Server-Verified Total</span>
        <span className="text-base">₹{preview.preview.total_amount}</span>
      </div>

      <div className="mt-2.5 text-xs text-stoneMuted space-y-1">
        <div>
          Deliver to: <span className="text-charcoal font-medium">{preview.preview.delivery_address}</span> ({preview.preview.city})
        </div>
        <div>
          Estimated delivery: <span className="text-charcoal font-medium">~{preview.preview.eta_minutes} min</span>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5 text-[11px]">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-medium">
          <ShieldCheck className="w-3 h-3" /> Diet: {preview.preview.constraints.diet}
        </span>
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-medium">
          <CheckCircle2 className="w-3 h-3" /> Budget ≤ ₹{preview.preview.constraints.effective_budget}
        </span>
        {preview.preview.constraints.excluded_allergens.length > 0 && (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 font-medium">
            No {preview.preview.constraints.excluded_allergens.join(", ")}
          </span>
        )}
      </div>

      {preview.requires_high_value_ack && !placedOrder && (
        <div className="mt-3 rounded-xl bg-amber-100/90 border border-amber-400 p-3 text-xs text-amber-950 flex gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0 text-amber-700 mt-0.5" />
          <div>
            <div className="font-bold">High-Value Order Protection (&gt; ₹2,000)</div>
            <p className="mt-0.5">
              {stepTwoReady
                ? `Step 1 approved. Please click "Confirm High-Value Order (₹${preview.preview.total_amount})" below as your second distinct acknowledgement.`
                : `Orders above ₹2,000 require two separate confirmations before placement.`}
            </p>
          </div>
        </div>
      )}

      {!placedOrder && (isStale || isExpired) && (
        <div className="mt-3 rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700 flex items-center gap-1.5">
          <XCircle className="w-4 h-4 shrink-0" />
          {isStale
            ? "Cart or profile changed since this preview. Please generate a fresh preview."
            : "This 5-minute preview expired. Click Preview Order in your cart to refresh."}
        </div>
      )}

      {!placedOrder && (
        <div className="mt-3.5 flex gap-2">
          <button
            type="button"
            onClick={onEdit}
            className="px-3.5 py-2.5 rounded-xl border border-borderWarm bg-surface hover:bg-sand text-xs font-semibold text-charcoal transition"
          >
            Edit Cart
          </button>
          <button
            type="button"
            disabled={isStale || isExpired || confirming}
            onClick={() => onConfirm(preview.confirmation_id, Boolean(stepTwoReady))}
            className={`flex-1 py-2.5 px-4 rounded-xl text-white font-semibold text-xs transition disabled:opacity-40 ${
              stepTwoReady
                ? "bg-amber-700 hover:bg-amber-800"
                : "bg-accent hover:bg-accent-hover"
            }`}
          >
            {confirming
              ? "Authorizing..."
              : stepTwoReady
                ? `Confirm High-Value Order (₹${preview.preview.total_amount})`
                : preview.requires_high_value_ack
                  ? `Review & Approve Step 1 (₹${preview.preview.total_amount})`
                  : `Confirm Order · ₹${preview.preview.total_amount}`}
          </button>
        </div>
      )}
    </div>
  );
}

export function LiveOrderInlineCard({
  order,
  onCancel,
  cancelling,
}: {
  order: OrderView;
  onCancel: (orderId: string) => void;
  cancelling: boolean;
}) {
  return (
    <div className="rounded-2xl border border-emerald-300 bg-surface p-4 shadow-sm">
      <div className="flex items-center justify-between gap-2 mb-2">
        <div>
          <span className="text-[11px] font-mono text-stoneMuted">{order.order_id}</span>
          <h4 className="font-display font-bold text-sm text-charcoal">{order.restaurant_name}</h4>
        </div>
        <span
          className={`text-xs font-bold px-2.5 py-1 rounded-full ${
            order.status === "CANCELLED"
              ? "bg-red-100 text-red-700"
              : order.status === "DELIVERED"
                ? "bg-emerald-100 text-emerald-800"
                : "bg-orange-100 text-orange-800"
          }`}
        >
          {order.status.replaceAll("_", " ")}
        </span>
      </div>

      <div className="flex items-center gap-1 my-3">
        {order.timeline.map((step) => (
          <div key={step.status} className="flex-1">
            <div
              className={`h-1.5 rounded-full ${
                step.status === "CANCELLED"
                  ? "bg-red-500"
                  : step.reached
                    ? "bg-emerald-500"
                    : "bg-sand"
              }`}
            />
            <div className="text-[10px] text-stoneMuted mt-1 truncate">{step.label}</div>
          </div>
        ))}
      </div>

      <div className="flex items-center justify-between text-xs text-stoneMuted pt-2 border-t border-borderWarm">
        <span>
          Total <strong className="text-charcoal">₹{order.total_amount}</strong> · Catalogue ETA ~
          {order.catalogue_eta_minutes} min
        </span>
        {order.cancellable && order.status !== "CANCELLED" && (
          <button
            type="button"
            disabled={cancelling}
            onClick={() => onCancel(order.order_id)}
            className="px-2.5 py-1 rounded-lg border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 font-semibold text-xs transition"
          >
            {cancelling ? "Cancelling..." : "Cancel Order"}
          </button>
        )}
      </div>
      <p className="mt-1.5 text-[10px] text-stoneMuted">{order.simulation_note}</p>
    </div>
  );
}
