"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Flame,
  Minus,
  Plus,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Star,
  UtensilsCrossed,
  XCircle,
  Zap,
} from "lucide-react";
import type {
  DishCard,
  MealPlan,
  OrderPreviewPayload,
  OrderView,
  WhatIfOption,
  WhatIfPayload,
} from "@/lib/types";

export function DishRecommendationCard({
  dish,
  index,
  onAdd,
  adding,
}: {
  dish: DishCard;
  index?: number;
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
    <div className="bg-surface border border-borderWarm rounded-xl p-3.5 flex flex-col justify-between gap-2.5 shadow-sm hover:border-orange-300 hover:shadow transition animate-fade-in-up">
      <div>
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 flex-wrap">
              {index !== undefined && (
                <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-sand text-charcoal font-mono">
                  #{index + 1}
                </span>
              )}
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
            <p className="text-xs text-stoneMuted truncate">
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

        <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px]">
          {dish.allergens.length > 0 ? (
            <span className="text-amber-800 bg-amber-50 px-2 py-0.5 rounded-md inline-block">
              Declared allergens: {dish.allergens.join(", ")}
            </span>
          ) : (
            <span className="text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-md inline-block">
              No conflicting allergens declared
            </span>
          )}
          {dish.trust_label && (
            <span
              title={dish.trust_message || "Catalogue-declared metadata only."}
              className="text-[10px] px-1.5 py-0.5 rounded bg-ivory border border-borderWarm text-stoneMuted"
            >
              {dish.trust_label}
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

export function DishComparisonCard({
  dishes,
  onAdd,
  addingDishId,
}: {
  dishes: DishCard[];
  onAdd: (dishId: string) => void;
  addingDishId: string | null;
}) {
  if (dishes.length < 2) return null;
  const shown = dishes.slice(0, 4);
  const minPrice = Math.min(...shown.map((d) => d.price));
  const minEta = Math.min(...shown.map((d) => d.eta_minutes));
  const maxRating = Math.max(...shown.map((d) => d.rating));

  return (
    <div className="bg-surface border border-borderWarm rounded-2xl overflow-hidden shadow-sm animate-fade-in-up">
      <div className="px-3.5 py-2.5 bg-sand/60 border-b border-borderWarm flex items-center justify-between text-xs">
        <span className="font-display font-bold text-charcoal">Grounded Dish Comparison</span>
        <span className="text-[11px] text-stoneMuted">Server-verified prices, ETA &amp; allergens</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs border-collapse">
          <thead>
            <tr className="border-b border-borderWarm text-[11px] text-stoneMuted bg-ivory/70">
              <th className="py-2 px-3 font-semibold">Option</th>
              <th className="py-2 px-2.5 font-semibold">Price</th>
              <th className="py-2 px-2.5 font-semibold">ETA</th>
              <th className="py-2 px-2.5 font-semibold">Rating</th>
              <th className="py-2 px-2.5 font-semibold">Spice</th>
              <th className="py-2 px-2.5 font-semibold">Allergens</th>
              <th className="py-2 px-3 font-semibold text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderWarm/70">
            {shown.map((d, idx) => (
              <tr key={d.dish_id} className="hover:bg-ivory/60 transition">
                <td className="py-2.5 px-3">
                  <div className="font-semibold text-charcoal flex items-center gap-1.5 flex-wrap">
                    <span className="font-mono text-[10px] text-stoneMuted">#{idx + 1}</span>
                    <span>{d.name}</span>
                    {d.jain_friendly && (
                      <span className="text-[9px] px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 font-semibold">
                        Jain
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-stoneMuted">{d.restaurant_name}</div>
                </td>
                <td className="py-2.5 px-2.5 whitespace-nowrap">
                  <span className="font-bold text-charcoal">₹{d.price}</span>
                  {d.price === minPrice && (
                    <span className="ml-1 inline-flex items-center px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[9px] font-semibold">
                      Best value
                    </span>
                  )}
                </td>
                <td className="py-2.5 px-2.5 whitespace-nowrap">
                  <span>~{d.eta_minutes}m</span>
                  {d.eta_minutes === minEta && (
                    <span className="ml-1 inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-orange-50 text-accent text-[9px] font-semibold">
                      <Zap className="w-2.5 h-2.5" /> Fastest
                    </span>
                  )}
                </td>
                <td className="py-2.5 px-2.5 whitespace-nowrap">
                  <span className="inline-flex items-center gap-0.5 font-medium">
                    <Star className="w-3 h-3 text-amber-500 fill-amber-500" />
                    {d.rating.toFixed(1)}
                  </span>
                  {d.rating === maxRating && (
                    <Award className="w-3 h-3 inline ml-1 text-amber-600" />
                  )}
                </td>
                <td className="py-2.5 px-2.5 whitespace-nowrap text-stoneMuted">
                  {d.spice_level}/5
                </td>
                <td className="py-2.5 px-2.5 text-[11px] text-stoneMuted">
                  {d.allergens.length > 0 ? d.allergens.join(", ") : "None listed"}
                </td>
                <td className="py-2.5 px-3 text-right whitespace-nowrap">
                  <button
                    type="button"
                    disabled={addingDishId === d.dish_id}
                    onClick={() => onAdd(d.dish_id)}
                    className="px-2.5 py-1 rounded-lg bg-accent-soft hover:bg-accent hover:text-white text-accent font-semibold text-[11px] border border-orange-200 transition disabled:opacity-50"
                  >
                    {addingDishId === d.dish_id ? "..." : "+ Add"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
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
      className={`rounded-2xl border p-4 shadow-sm animate-fade-in-up ${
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

export function MealPlanCard({
  plan,
  onApply,
  applying,
}: {
  plan: MealPlan;
  onApply: (items: Array<{ dish_id: string; quantity: number }>) => void;
  applying: boolean;
}) {
  const [quantities, setQuantities] = useState<Record<string, number>>(() => {
    const init: Record<string, number> = {};
    for (const it of plan.items) init[it.dish_id] = it.quantity;
    return init;
  });

  const activeItems = plan.items
    .map((it) => ({ ...it, quantity: quantities[it.dish_id] ?? it.quantity }))
    .filter((it) => it.quantity > 0);
  const currentTotal = activeItems.reduce((sum, it) => sum + it.unit_price * it.quantity, 0);

  return (
    <div className="bg-surface border border-orange-200 rounded-2xl p-4 shadow-sm space-y-3 animate-fade-in-up">
      <div className="flex items-start justify-between gap-2 pb-2.5 border-b border-borderWarm">
        <div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-accent-soft text-accent text-[10px] font-bold uppercase tracking-wide">
              <UtensilsCrossed className="w-3 h-3" /> {plan.pareto_label || plan.mode_label}
            </span>
            <span className="px-2 py-0.5 rounded-full bg-sand text-charcoal text-[10px] font-semibold">
              {plan.diners_count} diner{plan.diners_count === 1 ? "" : "s"}
            </span>
            {plan.trust?.provenance_label && (
              <span className="px-2 py-0.5 rounded-full bg-ivory border border-borderWarm text-stoneMuted text-[10px]">
                {plan.trust.provenance_label}
              </span>
            )}
          </div>
          <h4 className="font-display font-bold text-sm text-charcoal mt-1">
            {plan.restaurant.name}
          </h4>
          <p className="text-[11px] text-stoneMuted">
            {plan.restaurant.cuisine} · ★ {plan.restaurant.rating.toFixed(1)} · ~{plan.eta_minutes} min simulated ETA
          </p>
        </div>
        <div className="text-right shrink-0">
          <div className="font-display font-bold text-base text-charcoal">₹{currentTotal}</div>
          <div className="text-[10px] text-emerald-700 font-medium">
            Limit ₹{plan.budget_limit}
          </div>
        </div>
      </div>

      <p className="text-xs text-charcoal/90 leading-snug">{plan.reason}</p>
      {plan.tradeoff_summary && (
        <div className="rounded-lg bg-ivory border border-borderWarm px-3 py-1.5 text-[11px] text-charcoal">
          <span className="font-semibold text-accent">Trade-off: </span>
          {plan.tradeoff_summary}
        </div>
      )}

      <div className="space-y-1.5">
        {plan.items.map((it) => {
          const q = quantities[it.dish_id] ?? it.quantity;
          return (
            <div
              key={it.dish_id}
              className="rounded-xl border border-borderWarm bg-ivory/70 px-3 py-2 flex items-center justify-between gap-2 text-xs"
            >
              <div className="min-w-0">
                <div className="font-semibold text-charcoal flex items-center gap-1.5 flex-wrap">
                  <span>{it.name}</span>
                  <span className="text-[9px] uppercase px-1.5 py-0.5 rounded bg-sand text-stoneMuted font-semibold">
                    {it.course}
                  </span>
                  {plan.diners_count > 1 && (
                    <span className="text-[9px] px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 font-medium">
                      {it.is_shared ? "Shared" : it.assigned_to}
                    </span>
                  )}
                </div>
                <div className="text-[11px] text-stoneMuted">
                  ₹{it.unit_price} each · Spice {it.spice_level}/5
                  {it.allergens.length > 0 ? ` · Contains: ${it.allergens.join(", ")}` : ""}
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <div className="inline-flex items-center rounded-lg border border-borderWarm bg-surface">
                  <button
                    type="button"
                    aria-label={`Decrease ${it.name}`}
                    onClick={() =>
                      setQuantities((prev) => ({
                        ...prev,
                        [it.dish_id]: Math.max(0, (prev[it.dish_id] ?? it.quantity) - 1),
                      }))
                    }
                    className="p-1 hover:bg-sand rounded-l-lg"
                  >
                    <Minus className="w-3 h-3" />
                  </button>
                  <span className="px-2 text-xs font-semibold">{q}</span>
                  <button
                    type="button"
                    aria-label={`Increase ${it.name}`}
                    onClick={() =>
                      setQuantities((prev) => ({
                        ...prev,
                        [it.dish_id]: Math.min(10, (prev[it.dish_id] ?? it.quantity) + 1),
                      }))
                    }
                    className="p-1 hover:bg-sand rounded-r-lg"
                  >
                    <Plus className="w-3 h-3" />
                  </button>
                </div>
                <span className="font-bold text-charcoal w-12 text-right">₹{it.unit_price * q}</span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="flex flex-wrap gap-1.5 text-[10px]">
        {plan.constraints_satisfied.map((c, idx) => (
          <span
            key={idx}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 font-medium"
          >
            <ShieldCheck className="w-3 h-3" /> {c}
          </span>
        ))}
      </div>

      <button
        type="button"
        disabled={applying || activeItems.length === 0}
        onClick={() =>
          onApply(activeItems.map((it) => ({ dish_id: it.dish_id, quantity: it.quantity })))
        }
        className="w-full py-2.5 px-4 rounded-xl bg-accent hover:bg-accent-hover disabled:opacity-40 text-white font-semibold text-xs transition shadow-sm"
      >
        {applying
          ? "Validating & Applying to Cart..."
          : `Apply Plan to Cart · ₹${currentTotal} (${activeItems.reduce((s, i) => s + i.quantity, 0)} items)`}
      </button>
    </div>
  );
}

export function WhatIfCard({
  whatIf,
  onAuthorizeOption,
  busyId,
}: {
  whatIf: WhatIfPayload;
  onAuthorizeOption: (opt: WhatIfOption) => void;
  busyId: string | null;
}) {
  if (!whatIf?.options?.length) return null;
  return (
    <div className="bg-amber-50/60 border border-amber-300 rounded-2xl p-4 shadow-sm space-y-3 animate-fade-in-up">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-accent shrink-0" />
          <div>
            <h4 className="font-display font-bold text-sm text-charcoal">
              Genie What-If Alternatives
            </h4>
            <p className="text-[11px] text-stoneMuted">
              {whatIf.blocking_summary ||
                "Smallest relaxable adjustments — your diet & allergy rules remain strictly enforced."}
            </p>
          </div>
        </div>
      </div>

      {whatIf.technical_details && (
        <details className="text-[11px] text-stoneMuted bg-surface/80 border border-amber-200 rounded-xl px-3 py-1.5">
          <summary className="cursor-pointer font-medium text-charcoal">
            Why no exact match? (Technical details)
          </summary>
          <div className="mt-1.5 space-y-1">
            <div>
              Immutable safety rules:{" "}
              {(whatIf.technical_details.non_relaxable_dimensions || []).join(", ")}
            </div>
            <div>
              Evaluated {whatIf.technical_details.evaluated_restaurants ?? 0} city restaurants.
            </div>
          </div>
        </details>
      )}

      <div className="space-y-2">
        {whatIf.options.slice(0, 3).map((opt) => (
          <div
            key={opt.id}
            className="rounded-xl border border-amber-200 bg-surface p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5"
          >
            <div className="min-w-0 space-y-0.5">
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900">
                  {opt.delta_label}
                </span>
                <span className="text-xs font-bold text-charcoal">{opt.title}</span>
              </div>
              <p className="text-[11px] text-stoneMuted leading-snug">{opt.explanation}</p>
            </div>
            <button
              type="button"
              disabled={busyId === opt.id}
              onClick={() => onAuthorizeOption(opt)}
              className="px-3 py-2 rounded-xl bg-accent hover:bg-accent-hover disabled:opacity-50 text-white font-semibold text-xs shrink-0 transition"
            >
              {busyId === opt.id ? "Applying..." : opt.action.label}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

export function LiveOrderInlineCard({
  order,
  onCancel,
  cancelling,
  onReorder,
  reordering,
}: {
  order: OrderView;
  onCancel: (orderId: string) => void;
  cancelling: boolean;
  onReorder?: (order: OrderView) => void;
  reordering?: boolean;
}) {
  const [receiptOpen, setReceiptOpen] = useState(false);
  const receipt = order.decision_receipt as Record<string, Record<string, unknown>> | undefined;
  const hasReceipt = Boolean(receipt && Object.keys(receipt).length > 0);

  return (
    <div className="rounded-2xl border border-emerald-300 bg-surface p-4 shadow-sm animate-fade-in-up">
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

      {order.items && order.items.length > 0 && (
        <div className="mb-2.5 flex flex-wrap gap-1.5 text-[11px] text-charcoal">
          {order.items.map((it) => (
            <span
              key={it.dish_id}
              className="px-2 py-0.5 rounded-md bg-ivory border border-borderWarm"
            >
              {it.quantity}× {it.name} (₹{it.line_total})
            </span>
          ))}
        </div>
      )}

      <div className="flex items-center gap-1 my-3">
        {order.timeline.map((step) => (
          <div key={step.status} className="flex-1 min-w-0">
            <div
              className={`h-1.5 rounded-full transition-colors ${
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

      <div className="flex items-center justify-between gap-2 flex-wrap text-xs text-stoneMuted pt-2 border-t border-borderWarm">
        <span>
          Total <strong className="text-charcoal">₹{order.total_amount}</strong> · Catalogue ETA ~
          {order.catalogue_eta_minutes} min
        </span>
        <div className="flex items-center gap-1.5">
          {onReorder && (
            <button
              type="button"
              disabled={reordering}
              onClick={() => onReorder(order)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-orange-200 bg-accent-soft hover:bg-accent hover:text-white text-accent font-semibold text-xs transition disabled:opacity-50"
            >
              <RotateCcw className="w-3 h-3" />
              {reordering ? "Adding..." : "Reorder"}
            </button>
          )}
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
      </div>

      {/* Collapsible Evidence-Backed Order Decision Receipt */}
      {hasReceipt && receipt && (
        <div className="mt-2.5 pt-2 border-t border-borderWarm/70">
          <button
            type="button"
            onClick={() => setReceiptOpen((o) => !o)}
            className="w-full flex items-center justify-between text-[11px] font-semibold text-charcoal hover:text-accent transition"
          >
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
              Order Decision Receipt (Server-Verified Checks)
            </span>
            {receiptOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
          </button>
          {receiptOpen && (
            <div className="mt-2 rounded-xl bg-ivory border border-borderWarm p-2.5 space-y-1.5 text-[11px] text-charcoal">
              {[
                {
                  label: "Profile & City",
                  ok: Boolean(receipt.user_profile_check?.passed),
                  detail: `${String(receipt.user_profile_check?.city || "")} (profile v${String(receipt.user_profile_check?.profile_version || receipt.user_profile_check?.host_profile_version || 1)})`,
                },
                {
                  label: "Dietary Compatibility",
                  ok: Boolean(receipt.dietary_check?.passed),
                  detail: String(receipt.dietary_check?.effective_diet || receipt.dietary_check?.mode || "verified"),
                },
                {
                  label: "Declared Allergens",
                  ok: Boolean(receipt.allergen_check?.passed),
                  detail: Array.isArray(receipt.allergen_check?.excluded_allergens) &&
                    (receipt.allergen_check?.excluded_allergens as string[]).length > 0
                    ? `Excluded: ${(receipt.allergen_check?.excluded_allergens as string[]).join(", ")}`
                    : "No conflicting declared allergens",
                },
                {
                  label: "Server Budget Validation",
                  ok: Boolean(receipt.budget_check?.passed),
                  detail: `₹${String(receipt.budget_check?.server_total_inr ?? order.total_amount)} ≤ ₹${String(receipt.budget_check?.effective_budget_inr ?? "—")}`,
                },
                {
                  label: "Restaurant Availability",
                  ok: Boolean(receipt.availability_check?.passed),
                  detail: `${String(receipt.availability_check?.restaurant_name || order.restaurant_name)} (open)`,
                },
                {
                  label: "Cart Snapshot & ConfirmLock",
                  ok: Boolean(receipt.confirmation_check?.passed),
                  detail: `Single-use ${String(receipt.confirmation_check?.confirmation_id_prefix || "")}... · hash ${String(receipt.cart_snapshot_check?.snapshot_hash_prefix || "")}`,
                },
                {
                  label: "High-Value Protection",
                  ok: true,
                  detail: receipt.high_value_check?.required
                    ? `Required (>₹${String(receipt.high_value_check?.threshold_inr || 2000)}) · Acknowledged: ${String(receipt.high_value_check?.acknowledged)}`
                    : `Standard order (≤ ₹${String(receipt.high_value_check?.threshold_inr || 2000)})`,
                },
              ].map((row) => (
                <div key={row.label} className="flex items-start justify-between gap-2">
                  <span className="inline-flex items-center gap-1 font-medium text-charcoal">
                    {row.ok ? (
                      <CheckCircle2 className="w-3 h-3 text-emerald-600 shrink-0" />
                    ) : (
                      <XCircle className="w-3 h-3 text-red-600 shrink-0" />
                    )}
                    {row.label}
                  </span>
                  <span className="text-stoneMuted text-right">{row.detail}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <p className="mt-1.5 text-[10px] text-stoneMuted">{order.simulation_note}</p>
    </div>
  );
}
