"use client";

import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Copy,
  Link2Off,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Users,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { GroupSessionView, OrderView } from "@/lib/types";

interface GroupDiningModalProps {
  city: string;
  onClose: () => void;
  onOrderCreated: (order: OrderView) => void;
}

export function GroupDiningModal({ city, onClose, onOrderCreated }: GroupDiningModalProps) {
  const [groups, setGroups] = useState<GroupSessionView[]>([]);
  const [active, setActive] = useState<GroupSessionView | null>(null);
  const [title, setTitle] = useState("Team Dinner");
  const [budgetCap, setBudgetCap] = useState(1800);
  const [inviteInput, setInviteInput] = useState("");
  const [dishQuery, setDishQuery] = useState("");
  const [searchResults, setSearchResults] = useState<
    Array<{ dish_id: string; name: string; price: number; restaurant_name: string }>
  >([]);
  const [isSharedAdd, setIsSharedAdd] = useState(false);
  const [previewConfId, setPreviewConfId] = useState<string | null>(null);
  const [requiresSecondStep, setRequiresSecondStep] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [copiedInvite, setCopiedInvite] = useState(false);

  const loadGroups = async () => {
    try {
      const res = await api.listGroups();
      setGroups(res.groups || []);
      if (active) {
        const updated = (res.groups || []).find((g) => g.session_id === active.session_id);
        if (updated) setActive(updated);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadGroups();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.createGroup({ title: title.trim() || "Group Dining", budget_cap: budgetCap });
      if (res.ok) {
        setActive(res);
        setGroups((prev) => [res, ...prev]);
        setMsg({ kind: "ok", text: "Group session created. Share the expiring invite code with friends." });
      } else {
        setMsg({ kind: "err", text: res.message || "Could not create group." });
      }
    } catch (err) {
      setMsg({ kind: "err", text: err instanceof Error ? err.message : "Failed to create group" });
    } finally {
      setBusy(false);
    }
  };

  const handleJoin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteInput.trim()) return;
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.joinGroup(inviteInput.trim());
      if (res.ok) {
        setActive(res);
        setInviteInput("");
        await loadGroups();
        setMsg({ kind: "ok", text: `Joined "${res.title}". Your private allergies stay hidden.` });
      } else {
        setMsg({ kind: "err", text: res.message || "Invalid or expired invite code." });
      }
    } catch (err) {
      setMsg({ kind: "err", text: err instanceof Error ? err.message : "Join failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleSearchDishes = async () => {
    setBusy(true);
    try {
      const res = await api.searchRestaurants({ query: dishQuery.trim() || undefined, limit: 6 });
      const flat: Array<{ dish_id: string; name: string; price: number; restaurant_name: string }> = [];
      for (const r of res.restaurants || []) {
        if (active?.restaurant && r.restaurant_id !== active.restaurant.restaurant_id) continue;
        for (const d of r.matching_dishes || []) {
          flat.push({ dish_id: d.dish_id, name: d.name, price: d.price, restaurant_name: r.name });
        }
      }
      setSearchResults(flat.slice(0, 8));
    } finally {
      setBusy(false);
    }
  };

  const handleAddItem = async (dishId: string) => {
    if (!active) return;
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.addGroupItem(active.session_id, {
        dish_id: dishId,
        quantity: 1,
        is_shared: isSharedAdd,
      });
      if (res.ok) {
        setActive(res);
        setPreviewConfId(null);
        setRequiresSecondStep(false);
      } else {
        setMsg({ kind: "err", text: res.message || "Item blocked by group safety policy." });
      }
    } finally {
      setBusy(false);
    }
  };

  const handleRemoveItem = async (itemId: number) => {
    if (!active) return;
    setBusy(true);
    try {
      const res = await api.removeGroupItem(active.session_id, itemId);
      if (res.ok) {
        setActive(res);
        setPreviewConfId(null);
      }
    } finally {
      setBusy(false);
    }
  };

  const handleRevokeInvite = async () => {
    if (!active) return;
    setBusy(true);
    try {
      const res = await api.revokeGroupInvite(active.session_id);
      if (res.ok) {
        setActive(res);
        setMsg({ kind: "ok", text: "Invitation code revoked. No new members can join with it." });
      }
    } finally {
      setBusy(false);
    }
  };

  const handleHostPreview = async () => {
    if (!active) return;
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.previewGroup(active.session_id);
      if (res.ok && res.confirmation_id) {
        setPreviewConfId(res.confirmation_id);
        setRequiresSecondStep(false);
        setMsg({
          kind: "ok",
          text: res.requires_high_value_ack
            ? "Host preview ready (>₹2,000 — two confirmations required)."
            : "Host preview ready. Click Confirm Group Order to place.",
        });
      } else {
        setMsg({ kind: "err", text: res.message || "Preview failed." });
      }
    } finally {
      setBusy(false);
    }
  };

  const handleHostApprove = async () => {
    if (!active || !previewConfId) return;
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.approveGroup(active.session_id, previewConfId, requiresSecondStep);
      if (res.requires_second_confirmation) {
        setRequiresSecondStep(true);
        setMsg({ kind: "ok", text: res.message || "Second high-value confirmation required." });
      } else if (res.ok && res.order) {
        onOrderCreated(res.order);
        setPreviewConfId(null);
        setRequiresSecondStep(false);
        await loadGroups();
        setMsg({ kind: "ok", text: `Group order ${res.order.order_id} placed! (Simulated commerce)` });
      } else {
        setMsg({ kind: "err", text: res.message || "Approval failed." });
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Group Dining"
      className="fixed inset-0 z-50 bg-charcoal/45 backdrop-blur-[1px] flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="bg-surface border border-borderWarm rounded-2xl max-w-2xl w-full max-h-[88vh] overflow-y-auto thin-scroll p-5 shadow-2xl space-y-4 animate-fade-in-up">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-xl bg-accent-soft border border-orange-200 flex items-center justify-center text-accent">
              <Users className="w-4 h-4" />
            </div>
            <div>
              <h3 className="font-display font-bold text-sm text-charcoal">
                Group Dining · {city}
              </h3>
              <p className="text-[11px] text-stoneMuted">
                Single-restaurant shared cart · Private allergies protected · Host-only ConfirmLock checkout
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close group dining modal"
            className="p-1.5 rounded-lg text-stoneMuted hover:text-charcoal hover:bg-sand transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {msg && (
          <div
            className={`rounded-xl px-3 py-2 text-xs border ${
              msg.kind === "ok"
                ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                : "bg-red-50 border-red-200 text-red-800"
            }`}
          >
            {msg.text}
          </div>
        )}

        {!active ? (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <form onSubmit={handleCreate} className="rounded-xl border border-borderWarm bg-ivory p-3.5 space-y-2.5">
                <div className="text-xs font-bold text-charcoal">Start a New Group Session</div>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Session title"
                  className="w-full rounded-lg border border-borderWarm bg-surface px-2.5 py-1.5 text-xs"
                />
                <div className="flex items-center gap-2 text-xs">
                  <label className="text-stoneMuted shrink-0">Host Budget (₹)</label>
                  <input
                    type="number"
                    min={100}
                    max={100000}
                    value={budgetCap}
                    onChange={(e) => setBudgetCap(Number(e.target.value))}
                    className="w-full rounded-lg border border-borderWarm bg-surface px-2.5 py-1.5 text-xs"
                  />
                </div>
                <button
                  type="submit"
                  disabled={busy}
                  className="w-full py-2 rounded-lg bg-accent hover:bg-accent-hover text-white font-semibold text-xs transition"
                >
                  Create Group
                </button>
              </form>

              <form onSubmit={handleJoin} className="rounded-xl border border-borderWarm bg-ivory p-3.5 space-y-2.5 flex flex-col justify-between">
                <div className="space-y-2">
                  <div className="text-xs font-bold text-charcoal">Join via Invite Code</div>
                  <input
                    value={inviteInput}
                    onChange={(e) => setInviteInput(e.target.value)}
                    placeholder="e.g. JOIN-AB12CD"
                    className="w-full rounded-lg border border-borderWarm bg-surface px-2.5 py-1.5 text-xs font-mono"
                  />
                </div>
                <button
                  type="submit"
                  disabled={busy || !inviteInput.trim()}
                  className="w-full py-2 rounded-lg bg-charcoal hover:bg-stone-800 disabled:opacity-40 text-white font-semibold text-xs transition"
                >
                  Join Group
                </button>
              </form>
            </div>

            {groups.length > 0 && (
              <div className="space-y-2">
                <div className="text-xs font-bold text-charcoal">Your Group Sessions</div>
                {groups.map((g) => (
                  <button
                    key={g.session_id}
                    type="button"
                    onClick={() => setActive(g)}
                    className="w-full text-left rounded-xl border border-borderWarm bg-surface hover:border-accent p-3 flex items-center justify-between text-xs transition"
                  >
                    <div>
                      <div className="font-semibold text-charcoal">{g.title}</div>
                      <div className="text-[11px] text-stoneMuted">
                        {g.members.length} member(s) · {g.item_count} item(s) · ₹{g.total_amount} / ₹{g.budget_cap}
                      </div>
                    </div>
                    <span className="px-2 py-0.5 rounded-full bg-sand text-charcoal text-[10px] font-bold">
                      {g.status}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-2 flex-wrap border-b border-borderWarm pb-2.5">
              <div>
                <div className="font-display font-bold text-sm text-charcoal">{active.title}</div>
                <div className="text-[11px] text-stoneMuted">
                  {active.restaurant ? active.restaurant.name : "No restaurant locked yet"} · Budget ₹
                  {active.total_amount} / ₹{active.budget_cap}
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => api.getGroup(active.session_id).then(setActive)}
                  className="px-2.5 py-1 rounded-lg border border-borderWarm bg-ivory text-xs inline-flex items-center gap-1"
                >
                  <RefreshCw className="w-3 h-3" /> Sync
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setActive(null);
                    setPreviewConfId(null);
                  }}
                  className="px-2.5 py-1 rounded-lg border border-borderWarm bg-ivory text-xs"
                >
                  All Groups
                </button>
              </div>
            </div>

            {/* Host Invite Controls */}
            {active.is_host && active.status === "OPEN" && (
              <div className="rounded-xl bg-ivory border border-borderWarm p-3 flex items-center justify-between gap-2 flex-wrap text-xs">
                <div>
                  <div className="font-semibold text-charcoal">Expiring Invite Code</div>
                  <div className="font-mono text-accent font-bold">
                    {active.invite_code || "Revoked"}
                  </div>
                </div>
                {active.invite_code && (
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        navigator.clipboard?.writeText(active.invite_code || "");
                        setCopiedInvite(true);
                        setTimeout(() => setCopiedInvite(false), 1500);
                      }}
                      className="px-2.5 py-1 rounded-lg bg-surface border border-borderWarm text-xs inline-flex items-center gap-1"
                    >
                      <Copy className="w-3 h-3" /> {copiedInvite ? "Copied" : "Copy"}
                    </button>
                    <button
                      type="button"
                      onClick={handleRevokeInvite}
                      className="px-2.5 py-1 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs inline-flex items-center gap-1"
                    >
                      <Link2Off className="w-3 h-3" /> Revoke
                    </button>
                  </div>
                )}
              </div>
            )}

            {/* Members & Subtotals (Privacy-Safe) */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {active.members.map((m, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-borderWarm bg-ivory/70 px-3 py-2 text-xs flex items-center justify-between"
                >
                  <div>
                    <span className="font-semibold text-charcoal">{m.display_name}</span>
                    {m.is_you && <span className="ml-1 text-[10px] text-accent">(You)</span>}
                    <div className="text-[10px] text-stoneMuted capitalize">{m.role}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-bold text-charcoal">₹{m.estimated_share_with_shared}</div>
                    <div className="text-[10px] text-stoneMuted">Indiv: ₹{m.individual_subtotal}</div>
                  </div>
                </div>
              ))}
            </div>

            {/* Add Dishes */}
            {active.status === "OPEN" && (
              <div className="rounded-xl border border-borderWarm bg-ivory p-3 space-y-2.5">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span className="text-xs font-bold text-charcoal">Add Safe Dish to Group Cart</span>
                  <label className="inline-flex items-center gap-1.5 text-[11px] text-charcoal cursor-pointer">
                    <input
                      type="checkbox"
                      checked={isSharedAdd}
                      onChange={(e) => setIsSharedAdd(e.target.checked)}
                    />
                    Shared dish (checks all members&apos; safety rules)
                  </label>
                </div>
                <div className="flex gap-2">
                  <input
                    value={dishQuery}
                    onChange={(e) => setDishQuery(e.target.value)}
                    placeholder="Search safe dishes in city..."
                    className="flex-1 rounded-lg border border-borderWarm bg-surface px-2.5 py-1.5 text-xs"
                  />
                  <button
                    type="button"
                    onClick={handleSearchDishes}
                    disabled={busy}
                    className="px-3 py-1.5 rounded-lg bg-charcoal text-white text-xs font-semibold"
                  >
                    Find
                  </button>
                </div>
                {searchResults.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 max-h-40 overflow-y-auto thin-scroll">
                    {searchResults.map((d) => (
                      <div
                        key={d.dish_id}
                        className="rounded-lg border border-borderWarm bg-surface px-2.5 py-1.5 flex items-center justify-between gap-2 text-[11px]"
                      >
                        <div className="min-w-0">
                          <div className="font-semibold text-charcoal truncate">{d.name}</div>
                          <div className="text-stoneMuted truncate">
                            {d.restaurant_name} · ₹{d.price}
                          </div>
                        </div>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleAddItem(d.dish_id)}
                          className="p-1.5 rounded-md bg-accent-soft hover:bg-accent hover:text-white text-accent transition"
                        >
                          <Plus className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Group Cart Items */}
            <div className="space-y-1.5">
              <div className="text-xs font-bold text-charcoal">Group Cart ({active.item_count} items)</div>
              {active.items.length === 0 ? (
                <div className="text-xs text-stoneMuted bg-ivory rounded-xl p-3">No items added yet.</div>
              ) : (
                active.items.map((it) => (
                  <div
                    key={it.item_id}
                    className="rounded-xl border border-borderWarm bg-surface px-3 py-2 flex items-center justify-between text-xs"
                  >
                    <div>
                      <span className="font-semibold text-charcoal">
                        {it.quantity}× {it.name}
                      </span>{" "}
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-sand text-charcoal">
                        {it.is_shared ? "Shared" : it.added_by}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold">₹{it.line_total}</span>
                      {it.can_remove && active.status === "OPEN" && (
                        <button
                          type="button"
                          onClick={() => handleRemoveItem(it.item_id)}
                          className="text-stoneMuted hover:text-red-600"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>

            {/* Host-Only ConfirmLock Checkout */}
            {active.is_host && active.status === "OPEN" && active.items.length > 0 && (
              <div className="flex gap-2 pt-2 border-t border-borderWarm">
                {!previewConfId ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleHostPreview}
                    className="flex-1 py-2.5 rounded-xl bg-accent hover:bg-accent-hover text-white font-semibold text-xs transition"
                  >
                    Host Preview Order · ₹{active.total_amount}
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleHostApprove}
                    className={`flex-1 py-2.5 rounded-xl text-white font-semibold text-xs inline-flex items-center justify-center gap-1.5 transition ${
                      requiresSecondStep ? "bg-amber-700 hover:bg-amber-800" : "bg-emerald-700 hover:bg-emerald-800"
                    }`}
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    {requiresSecondStep
                      ? `Confirm High-Value Group Order (₹${active.total_amount})`
                      : `Confirm Group Order (₹${active.total_amount})`}
                  </button>
                )}
              </div>
            )}

            <div className="text-[10px] text-stoneMuted flex items-center gap-1.5">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
              <span>{active.privacy_note} {active.simulation_note}</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
