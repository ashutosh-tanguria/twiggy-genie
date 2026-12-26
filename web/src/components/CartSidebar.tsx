"use client";

import React, { useState } from "react";
import {
  AlertCircle,
  Clock,
  Minus,
  Plus,
  RotateCcw,
  ShieldCheck,
  ShoppingBag,
  Trash2,
} from "lucide-react";
import type { CartView } from "@/lib/types";

interface CartSidebarProps {
  cart: CartView | null;
  busy: boolean;
  onUpdateQty: (dishId: string, qty: number) => void;
  onRemove: (dishId: string) => void;
  onPreview: () => void;
  onSetBudget: (newBudget: number) => void;
  onResetTempLimits: () => void;
}

export function CartSidebar({
  cart,
  busy,
  onUpdateQty,
  onRemove,
  onPreview,
  onSetBudget,
  onResetTempLimits,
}: CartSidebarProps) {
  const [editingBudget, setEditingBudget] = useState(false);
  const [budgetInput, setBudgetInput] = useState("");

  if (!cart) {
    return (
      <div className="p-5 text-sm text-stoneMuted">Loading cart...</div>
    );
  }

  const ac = cart.active_constraints;
  const budgetPct = Math.min(100, Math.round((cart.total_amount / Math.max(1, ac.effective_budget)) * 100));
  const hasTempLimits =
    ac.max_eta_minutes !== null ||
    ac.effective_budget !== ac.profile_budget ||
    Object.keys(ac.session_restrictions || {}).length > 0;

  return (
    <div className="flex flex-col h-full bg-surface">
      <div className="px-4 py-3.5 border-b border-borderWarm flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShoppingBag className="w-4 h-4 text-accent" />
          <h3 className="font-display font-bold text-sm text-charcoal">Live Cart</h3>
        </div>
        <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-sand text-charcoal">
          {cart.item_count} item{cart.item_count === 1 ? "" : "s"}
        </span>
      </div>

      {/* Active SafeCart Constraints */}
      <div className="px-4 py-3 bg-ivory border-b border-borderWarm space-y-2 text-xs">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-charcoal inline-flex items-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
            Active SafeCart Policy
          </span>
          {hasTempLimits && (
            <button
              type="button"
              onClick={onResetTempLimits}
              disabled={busy}
              className="text-[11px] text-accent hover:underline inline-flex items-center gap-1"
              title="Reset temporary budget/ETA limits (keeps permanent profile allergies)"
            >
              <RotateCcw className="w-3 h-3" /> Reset temp
            </button>
          )}
        </div>

        <div className="flex flex-wrap gap-1.5">
          <span className="px-2 py-0.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-800 capitalize">
            {ac.diet}
          </span>
          <span className="px-2 py-0.5 rounded-md bg-surface border border-borderWarm text-charcoal">
            Budget: ₹{ac.effective_budget}
          </span>
          {ac.max_eta_minutes && (
            <span className="px-2 py-0.5 rounded-md bg-surface border border-borderWarm text-charcoal">
              ≤ {ac.max_eta_minutes} min
            </span>
          )}
          {ac.excluded_allergens.map((a) => (
            <span
              key={a}
              className="px-2 py-0.5 rounded-md bg-amber-50 border border-amber-300 text-amber-900"
            >
              No {a.replace("_", " ")}
            </span>
          ))}
        </div>

        {!editingBudget ? (
          <button
            type="button"
            onClick={() => {
              setBudgetInput(String(ac.effective_budget));
              setEditingBudget(true);
            }}
            className="text-[11px] font-medium text-accent hover:underline"
          >
            Adjust order budget ceiling
          </button>
        ) : (
          <div className="flex items-center gap-1.5 pt-1">
            <input
              type="number"
              min={50}
              max={100000}
              value={budgetInput}
              onChange={(e) => setBudgetInput(e.target.value)}
              className="w-24 rounded-lg border border-borderWarm bg-surface px-2 py-1 text-xs"
            />
            <button
              type="button"
              onClick={() => {
                const n = Number(budgetInput);
                if (n >= 50) onSetBudget(n);
                setEditingBudget(false);
              }}
              className="px-2.5 py-1 rounded-lg bg-accent text-white text-xs font-semibold"
            >
              Apply
            </button>
            <button
              type="button"
              onClick={() => setEditingBudget(false)}
              className="px-2 py-1 text-xs text-stoneMuted"
            >
              Cancel
            </button>
          </div>
        )}
      </div>

      {/* Cart Items */}
      <div className="flex-1 overflow-y-auto thin-scroll p-4 space-y-3">
        {cart.restaurant && (
          <div className="text-xs text-stoneMuted">
            From <strong className="text-charcoal">{cart.restaurant.name}</strong> ({cart.restaurant.city})
          </div>
        )}

        {cart.blocked_items.length > 0 && (
          <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-800 space-y-1">
            <div className="font-bold flex items-center gap-1.5">
              <AlertCircle className="w-4 h-4 shrink-0" />
              Policy Conflict Detected
            </div>
            {cart.blocked_items.map((b) => (
              <p key={b.dish_id}>{b.message}</p>
            ))}
          </div>
        )}

        {cart.cart_blocks.map((b, i) => (
          <div key={i} className="rounded-xl bg-amber-50 border border-amber-300 p-2.5 text-xs text-amber-900">
            {b.message}
          </div>
        ))}

        {cart.items.length === 0 ? (
          <div className="text-center py-10 text-stoneMuted text-xs space-y-1.5">
            <ShoppingBag className="w-7 h-7 mx-auto opacity-30" />
            <p className="font-medium text-charcoal">Your cart is empty</p>
            <p>Ask Genie what you&apos;re craving or add a recommended dish.</p>
          </div>
        ) : (
          <div className="space-y-2.5">
            {cart.items.map((item) => (
              <div
                key={item.dish_id}
                className={`rounded-xl border p-3 ${
                  item.safe ? "border-borderWarm bg-ivory/60" : "border-red-300 bg-red-50/50"
                }`}
              >
                <div className="flex justify-between gap-2">
                  <div>
                    <div className="text-xs font-semibold text-charcoal">{item.name}</div>
                    <div className="text-[11px] text-stoneMuted">₹{item.unit_price} each</div>
                  </div>
                  <div className="text-xs font-bold text-charcoal">₹{item.line_total}</div>
                </div>
                {!item.safe && (
                  <div className="mt-1 text-[11px] text-red-700 font-medium">{item.block_message}</div>
                )}
                <div className="mt-2 flex items-center justify-between">
                  <div className="inline-flex items-center rounded-lg border border-borderWarm bg-surface">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                      aria-label={`Decrease quantity of ${item.name}`}
                      className="p-1.5 hover:bg-sand rounded-l-lg"
                    >
                      <Minus className="w-3 h-3" />
                    </button>
                    <span className="px-2.5 text-xs font-semibold">{item.quantity}</span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                      aria-label={`Increase quantity of ${item.name}`}
                      className="p-1.5 hover:bg-sand rounded-r-lg"
                    >
                      <Plus className="w-3 h-3" />
                    </button>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onRemove(item.dish_id)}
                    aria-label={`Remove ${item.name}`}
                    className="p-1.5 text-stoneMuted hover:text-red-600 transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Footer Totals + Preview CTA */}
      <div className="p-4 border-t border-borderWarm bg-ivory/80 space-y-2.5">
        <div>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-stoneMuted">Budget usage</span>
            <span className="font-semibold text-charcoal">
              ₹{cart.total_amount} / ₹{ac.effective_budget}
            </span>
          </div>
          <div className="h-1.5 rounded-full bg-sand overflow-hidden">
            <div
              className={`h-full rounded-full transition-all ${
                cart.total_amount > ac.effective_budget ? "bg-red-500" : "bg-emerald-500"
              }`}
              style={{ width: `${budgetPct}%` }}
            />
          </div>
        </div>

        {cart.eta_minutes !== null && (
          <div className="flex items-center justify-between text-xs text-stoneMuted">
            <span className="inline-flex items-center gap-1">
              <Clock className="w-3.5 h-3.5" /> Est. Delivery
            </span>
            <span className="font-semibold text-charcoal">~{cart.eta_minutes} min</span>
          </div>
        )}

        <button
          type="button"
          disabled={!cart.can_preview || busy}
          onClick={onPreview}
          className="w-full py-2.5 px-4 rounded-xl bg-accent hover:bg-accent-hover disabled:opacity-40 text-white font-semibold text-sm transition shadow-sm"
        >
          {cart.requires_high_value_ack
            ? `Preview High-Value Order · ₹${cart.total_amount}`
            : `Preview Order · ₹${cart.total_amount}`}
        </button>
      </div>
    </div>
  );
}
