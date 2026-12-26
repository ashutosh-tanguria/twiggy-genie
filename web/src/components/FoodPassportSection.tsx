"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Download,
  FileJson,
  Lock,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import type { FoodPassportView, MealPlan, SavedAutopilotPlan } from "@/lib/types";

export function FoodPassportSection({
  onProfileMutated,
}: {
  onProfileMutated: () => void;
}) {
  const [passport, setPassport] = useState<FoodPassportView | null>(null);
  const [plans, setPlans] = useState<SavedAutopilotPlan[]>([]);
  const [schedulerNotice, setSchedulerNotice] = useState<string>("");
  const [autopilotPrompt, setAutopilotPrompt] = useState(
    "Suggest vegetarian lunch under ₹300 every weekday"
  );
  const [suggestedPlans, setSuggestedPlans] = useState<MealPlan[]>([]);
  const [importOpen, setImportOpen] = useState(false);
  const [importText, setImportText] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    try {
      const [fp, ap] = await Promise.all([
        api.getFoodPassport(),
        api.listAutopilotPlans().catch(() => null),
      ]);
      setPassport(fp);
      if (ap) {
        setPlans(ap.plans || []);
        setSchedulerNotice(ap.scheduler_notice || "");
      }
    } catch {
      // ignore initial load error
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleExport = async () => {
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const data = await api.exportFoodPassport();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `twiggy-food-passport-v${passport?.passport_version ?? 1}.json`;
      a.click();
      URL.revokeObjectURL(url);
      setFeedback(
        "Exported Food Passport JSON (excludes street address, GPS coordinates, email, and tokens)."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setBusy(false);
    }
  };

  const handleImport = async () => {
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const parsed = JSON.parse(importText);
      const res = await api.importFoodPassport(parsed);
      if (!res.ok) {
        setError(res.message || "Food Passport import failed validation.");
      } else {
        setPassport(res);
        setImportOpen(false);
        setImportText("");
        const preserved = res.safety_protections_preserved?.length
          ? ` ${res.safety_protections_preserved.join(" ")}`
          : "";
        setFeedback(`Imported Food Passport v${res.passport_version}.${preserved}`);
        onProfileMutated();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid JSON payload");
    } finally {
      setBusy(false);
    }
  };

  const handleCreateAutopilot = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!autopilotPrompt.trim()) return;
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await api.createAutopilotPlan({
        prompt_text: autopilotPrompt.trim(),
        reminder_opt_in: true,
      });
      setPlans((prev) => [res.plan, ...prev]);
      setFeedback(
        `Saved recurring plan "${res.plan.title}". Genie Autopilot only suggests meals — never places orders automatically.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save plan");
    } finally {
      setBusy(false);
    }
  };

  const handleRunSuggestion = async (planId: string) => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.suggestAutopilotPlan(planId);
      setSuggestedPlans(res.recommendations?.plans || []);
      setFeedback(
        `Generated ${res.recommendations?.plans?.length ?? 0} safe meal proposal(s) for "${res.saved_plan.title}" (no order placed).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate suggestion");
    } finally {
      setBusy(false);
    }
  };

  const handleDeletePlan = async (planId: string) => {
    setBusy(true);
    try {
      await api.deleteAutopilotPlan(planId);
      setPlans((prev) => prev.filter((p) => p.id !== planId));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Compact Genie Food Passport Section */}
      <div className="bg-surface border border-borderWarm rounded-2xl p-5 shadow-sm space-y-3">
        <div className="flex items-start justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2">
            <FileJson className="w-4 h-4 text-accent" />
            <div>
              <h3 className="font-display font-bold text-sm text-charcoal">
                Genie Food Passport{" "}
                {passport && (
                  <span className="ml-1 text-[11px] font-mono text-stoneMuted">
                    v{passport.passport_version}
                  </span>
                )}
              </h3>
              <p className="text-xs text-stoneMuted">
                Portable 4-layer dietary identity · Safe JSON export &amp; non-weakening import
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <button
              type="button"
              disabled={busy}
              onClick={handleExport}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-borderWarm bg-ivory hover:bg-sand text-charcoal text-xs font-semibold transition"
            >
              <Download className="w-3.5 h-3.5 text-accent" /> Export JSON
            </button>
            <button
              type="button"
              onClick={() => setImportOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-borderWarm bg-ivory hover:bg-sand text-charcoal text-xs font-semibold transition"
            >
              <Upload className="w-3.5 h-3.5 text-accent" /> Import JSON
            </button>
          </div>
        </div>

        {feedback && (
          <div
            role="status"
            className="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-900 flex items-start gap-2"
          >
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{feedback}</span>
          </div>
        )}
        {error && (
          <div
            role="alert"
            className="rounded-xl bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700"
          >
            {error}
          </div>
        )}

        {passport && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
            <div className="rounded-xl bg-ivory border border-borderWarm p-3 space-y-1">
              <div className="text-[10px] font-bold uppercase tracking-wide text-emerald-800 flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5" /> 1. Hard Safety Rules
              </div>
              <div className="text-charcoal font-medium capitalize">
                Diet: {passport.layers.hard_safety_restrictions.permanent_diet}
              </div>
              <div className="text-[11px] text-stoneMuted">
                Allergens:{" "}
                {passport.layers.hard_safety_restrictions.declared_allergens.length > 0
                  ? passport.layers.hard_safety_restrictions.declared_allergens.join(", ")
                  : "None declared"}
              </div>
            </div>

            <div className="rounded-xl bg-ivory border border-borderWarm p-3 space-y-1">
              <div className="text-[10px] font-bold uppercase tracking-wide text-accent flex items-center gap-1">
                <Lock className="w-3.5 h-3.5" /> 2. Active Session Rules
              </div>
              <div className="text-charcoal font-medium">
                {passport.layers.explicit_session_constraints.diet_override ||
                passport.layers.explicit_session_constraints.max_budget ||
                passport.layers.explicit_session_constraints.max_eta_minutes
                  ? [
                      passport.layers.explicit_session_constraints.diet_override
                        ? `Diet: ${passport.layers.explicit_session_constraints.diet_override}`
                        : null,
                      passport.layers.explicit_session_constraints.max_budget
                        ? `Max ₹${passport.layers.explicit_session_constraints.max_budget}`
                        : null,
                      passport.layers.explicit_session_constraints.max_eta_minutes
                        ? `≤ ${passport.layers.explicit_session_constraints.max_eta_minutes} min`
                        : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")
                  : "No temporary overrides active"}
              </div>
              <div className="text-[11px] text-stoneMuted">
                Enforced across Genie chat and external MCP clients
              </div>
            </div>
          </div>
        )}

        {passport && passport.conflicts.length > 0 && (
          <div className="rounded-xl bg-amber-50 border border-amber-300 p-3 space-y-1 text-xs text-amber-950">
            <div className="font-semibold flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 text-amber-700" /> Detected Preference Tensions
            </div>
            {passport.conflicts.map((c, idx) => (
              <p key={idx} className="text-[11px]">
                {c.message}
              </p>
            ))}
          </div>
        )}

        {importOpen && (
          <div className="rounded-xl bg-ivory border border-borderWarm p-3 space-y-2">
            <label htmlFor="passport-import-json" className="block text-xs font-semibold text-charcoal">
              Paste Food Passport JSON (existing allergy protections are never silently removed)
            </label>
            <textarea
              id="passport-import-json"
              rows={4}
              value={importText}
              onChange={(e) => setImportText(e.target.value)}
              placeholder='{"schema_version":"twiggy.food_passport.v1","hard_safety_restrictions":{"permanent_diet":"veg","declared_allergens":["peanut"]},"soft_preferences":{}}'
              className="w-full rounded-xl border border-borderWarm bg-surface p-2 text-xs font-mono focus:outline-none focus:border-accent"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setImportOpen(false)}
                className="px-3 py-1.5 rounded-lg border border-borderWarm text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={busy || !importText.trim()}
                onClick={handleImport}
                className="px-3 py-1.5 rounded-lg bg-accent hover:bg-accent-hover text-white text-xs font-semibold disabled:opacity-50"
              >
                Validate &amp; Import
              </button>
            </div>
          </div>
        )}

        <p className="text-[11px] text-stoneMuted">
          Privacy notice: Profile preferences &amp; simulated orders are stored in PostgreSQL for this
          simulation environment only. Exports exclude precise addresses, coordinates, emails, and tokens.
        </p>
      </div>

      {/* Compact Genie Autopilot Saved Meal Plans */}
      <div className="bg-surface border border-borderWarm rounded-2xl p-5 shadow-sm space-y-3">
        <div className="flex items-center gap-2">
          <CalendarClock className="w-4 h-4 text-accent" />
          <div>
            <h3 className="font-display font-bold text-sm text-charcoal">
              Genie Autopilot · Saved Meal Plans
            </h3>
            <p className="text-xs text-stoneMuted">
              Recurring meal ideas only — Autopilot never places orders automatically.
            </p>
          </div>
        </div>

        <form onSubmit={handleCreateAutopilot} className="flex flex-col sm:flex-row gap-2">
          <input
            type="text"
            aria-label="Recurring meal preference"
            value={autopilotPrompt}
            onChange={(e) => setAutopilotPrompt(e.target.value)}
            placeholder="e.g., Suggest vegetarian lunch under ₹250 every weekday"
            className="flex-1 px-3 py-2 rounded-xl border border-borderWarm bg-ivory text-xs focus:outline-none focus:border-accent"
          />
          <button
            type="submit"
            disabled={busy}
            className="px-3.5 py-2 rounded-xl bg-accent hover:bg-accent-hover text-white text-xs font-semibold transition shrink-0 disabled:opacity-50"
          >
            Save Plan
          </button>
        </form>

        {plans.length > 0 && (
          <div className="space-y-2">
            {plans.map((p) => (
              <div
                key={p.id}
                className="rounded-xl bg-ivory border border-borderWarm px-3 py-2.5 flex items-center justify-between gap-2 flex-wrap text-xs"
              >
                <div className="min-w-0">
                  <div className="font-semibold text-charcoal">{p.title}</div>
                  <div className="text-[11px] text-stoneMuted">
                    {p.schedule_type} · {p.meal_slot.replace("_", " ")} · Max ₹{p.budget_cap} ·{" "}
                    <span className="text-emerald-700 font-medium">Manual confirmation required</span>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleRunSuggestion(p.id)}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-accent-soft hover:bg-accent hover:text-white text-accent text-[11px] font-semibold transition"
                  >
                    <Sparkles className="w-3 h-3" /> Suggest Now
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete ${p.title}`}
                    disabled={busy}
                    onClick={() => handleDeletePlan(p.id)}
                    className="p-1.5 rounded-lg border border-borderWarm hover:bg-red-50 hover:text-red-700 text-stoneMuted transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {suggestedPlans.length > 0 && (
          <div className="rounded-xl bg-ivory border border-orange-200 p-3 space-y-1.5 text-xs">
            <div className="font-semibold text-charcoal">Latest Safe Autopilot Proposals</div>
            {suggestedPlans.slice(0, 2).map((sp) => (
              <div key={sp.plan_id} className="flex justify-between gap-2 text-[11px]">
                <span>
                  <span className="font-semibold text-accent">[{sp.pareto_label || sp.mode_label}]</span>{" "}
                  {sp.restaurant.name} ({sp.items.map((i) => i.name).join(" + ")})
                </span>
                <span className="font-semibold shrink-0">
                  ₹{sp.total_amount} · ~{sp.eta_minutes}m
                </span>
              </div>
            ))}
          </div>
        )}

        {schedulerNotice && (
          <p className="text-[11px] text-stoneMuted">{schedulerNotice}</p>
        )}
      </div>
    </div>
  );
}
