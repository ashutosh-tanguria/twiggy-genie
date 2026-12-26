"use client";

import React, { useState } from "react";
import { CheckCircle2, Flame, Heart, Save, ShieldAlert, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import type { DietType, Profile, UserPreferences } from "@/lib/types";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS: DietType[] = ["veg", "jain", "eggetarian", "nonveg"];
const ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];

interface ProfilePanelProps {
  profile: Profile;
  preferences?: UserPreferences | null;
  onUpdated: (profile: Profile) => void;
  onPreferencesCleared?: (prefs: UserPreferences) => void;
}

export function ProfilePanel({
  profile,
  preferences,
  onUpdated,
  onPreferencesCleared,
}: ProfilePanelProps) {
  const [name, setName] = useState(profile.name);
  const [city, setCity] = useState(profile.city);
  const [address, setAddress] = useState(profile.address);
  const [lat, setLat] = useState(String(profile.lat));
  const [lng, setLng] = useState(String(profile.lng));
  const [diet, setDiet] = useState<DietType>(profile.diet);
  const [allergens, setAllergens] = useState<string[]>(profile.allergens);
  const [budget, setBudget] = useState(profile.default_budget);
  const [saving, setSaving] = useState(false);
  const [clearingPrefs, setClearingPrefs] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setStatusMsg(null);
    try {
      const payload: Partial<Profile> = {
        name: name.trim(),
        city,
        address: address.trim(),
        diet,
        allergens,
        default_budget: Number(budget),
      };
      if (city === profile.city && lat.trim() && lng.trim()) {
        payload.lat = Number(lat);
        payload.lng = Number(lng);
      }
      const updated = await api.updateProfile(payload);
      setLat(String(updated.lat));
      setLng(String(updated.lng));
      onUpdated(updated);
      setStatusMsg(
        `Profile v${updated.version} saved. Active cart revalidated and any previous previews invalidated.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  };

  const handleClearPreferences = async () => {
    setClearingPrefs(true);
    setError(null);
    setStatusMsg(null);
    try {
      const cleared = await api.clearPreferences();
      onPreferencesCleared?.(cleared);
      setStatusMsg(
        "Personalization history cleared. Your order receipts and permanent dietary/allergen settings are unchanged."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to clear personalization history");
    } finally {
      setClearingPrefs(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto p-4 sm:p-6 space-y-5">
      <div>
        <h2 className="font-display text-xl font-bold text-charcoal">Dietary &amp; Delivery Profile</h2>
        <p className="text-sm text-stoneMuted">
          Server-enforced rules applied to both Genie chat and external MCP clients.
        </p>
      </div>

      <div className="bg-surface border border-borderWarm rounded-2xl p-5 shadow-sm">
        {statusMsg && (
          <div className="mb-4 rounded-xl bg-emerald-50 border border-emerald-200 px-3.5 py-2.5 text-sm text-emerald-800 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            {statusMsg}
          </div>
        )}
        {error && (
          <div className="mb-4 rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-sm text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold mb-1" htmlFor="p-name">
                Name
              </label>
              <input
                id="p-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-xl border border-borderWarm bg-ivory px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1" htmlFor="p-budget">
                Default Order Budget (₹)
              </label>
              <input
                id="p-budget"
                type="number"
                min={50}
                max={100000}
                value={budget}
                onChange={(e) => setBudget(Number(e.target.value))}
                className="w-full rounded-xl border border-borderWarm bg-ivory px-3.5 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold mb-1" htmlFor="p-city">
                City
              </label>
              <select
                id="p-city"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full rounded-xl border border-borderWarm bg-ivory px-3.5 py-2 text-sm"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1" htmlFor="p-addr">
                Delivery Address
              </label>
              <input
                id="p-addr"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                className="w-full rounded-xl border border-borderWarm bg-ivory px-3.5 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold mb-1" htmlFor="p-lat">
                Latitude (ETA approximation)
              </label>
              <input
                id="p-lat"
                type="number"
                step="any"
                value={lat}
                onChange={(e) => setLat(e.target.value)}
                className="w-full rounded-xl border border-borderWarm bg-ivory px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1" htmlFor="p-lng">
                Longitude (ETA approximation)
              </label>
              <input
                id="p-lng"
                type="number"
                step="any"
                value={lng}
                onChange={(e) => setLng(e.target.value)}
                className="w-full rounded-xl border border-borderWarm bg-ivory px-3 py-2 text-xs"
              />
            </div>
          </div>

          <div>
            <span className="block text-xs font-semibold mb-1.5">Diet</span>
            <div className="flex flex-wrap gap-2">
              {DIETS.map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => setDiet(d)}
                  className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold border capitalize transition ${
                    diet === d
                      ? "bg-accent text-white border-accent"
                      : "bg-ivory text-charcoal border-borderWarm hover:border-charcoal/30"
                  }`}
                >
                  {d}
                </button>
              ))}
            </div>
          </div>

          <div>
            <span className="block text-xs font-semibold mb-1.5">
              Permanent Excluded Allergens
            </span>
            <div className="flex flex-wrap gap-2">
              {ALLERGENS.map((a) => {
                const active = allergens.includes(a);
                return (
                  <button
                    key={a}
                    type="button"
                    onClick={() => toggleAllergen(a)}
                    className={`px-3 py-1.5 rounded-full text-xs font-medium border transition ${
                      active
                        ? "bg-amber-100 border-amber-400 text-amber-900"
                        : "bg-ivory border-borderWarm text-stoneMuted"
                    }`}
                  >
                    {active ? `Excluded: ${a.replace("_", " ")}` : a.replace("_", " ")}
                  </button>
                );
              })}
            </div>
            <p className="mt-2 text-[11px] text-stoneMuted flex items-center gap-1.5">
              <ShieldAlert className="w-3.5 h-3.5 text-amber-600 shrink-0" />
              Allergies mentioned in chat are saved here durably so they cannot be accidentally lost.
            </p>
          </div>

          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-accent hover:bg-accent-hover text-white text-sm font-semibold transition"
          >
            <Save className="w-4 h-4" />
            {saving ? "Saving..." : "Save Profile"}
          </button>
        </form>
      </div>

      {/* PostgreSQL-backed Preference Memory ("Genie remembers your usual") */}
      <div className="bg-surface border border-borderWarm rounded-2xl p-5 shadow-sm space-y-3">
        <div className="flex items-start justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2">
            <Heart className="w-4 h-4 text-accent" />
            <div>
              <h3 className="font-display font-bold text-sm text-charcoal">
                Taste &amp; Order Memory (Soft Preferences)
              </h3>
              <p className="text-xs text-stoneMuted">
                Derived from your completed orders in PostgreSQL — never overrides safety rules.
              </p>
            </div>
          </div>
          {preferences?.has_history && (
            <button
              type="button"
              disabled={clearingPrefs}
              onClick={handleClearPreferences}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 text-xs font-semibold transition disabled:opacity-50"
            >
              <Trash2 className="w-3.5 h-3.5" />
              {clearingPrefs ? "Clearing..." : "Clear Personalization"}
            </button>
          )}
        </div>

        {!preferences?.has_history ? (
          <p className="text-xs text-stoneMuted bg-ivory border border-borderWarm rounded-xl p-3">
            No taste memory learned yet. Once you place orders, Genie remembers your usual dishes,
            preferred spice level, and typical spend — try asking{" "}
            <span className="font-medium text-charcoal">&ldquo;Bhai mera usual order dikha&rdquo;</span>.
          </p>
        ) : (
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              <div className="rounded-xl bg-ivory border border-borderWarm p-2.5">
                <div className="text-[10px] text-stoneMuted uppercase font-semibold">Orders Learned</div>
                <div className="font-display font-bold text-sm text-charcoal mt-0.5">
                  {preferences.order_count}
                </div>
              </div>
              <div className="rounded-xl bg-ivory border border-borderWarm p-2.5">
                <div className="text-[10px] text-stoneMuted uppercase font-semibold">Typical Spend</div>
                <div className="font-display font-bold text-sm text-charcoal mt-0.5">
                  ₹{preferences.typical_spend_inr ?? "—"}
                </div>
              </div>
              <div className="rounded-xl bg-ivory border border-borderWarm p-2.5">
                <div className="text-[10px] text-stoneMuted uppercase font-semibold">Spice Preference</div>
                <div className="font-display font-bold text-sm text-charcoal mt-0.5 inline-flex items-center gap-1 capitalize">
                  <Flame className="w-3.5 h-3.5 text-orange-500" />
                  {preferences.preferred_spice_label ?? "varied"}
                  {preferences.preferred_spice_level !== null && (
                    <span className="text-[11px] font-normal text-stoneMuted">
                      ({preferences.preferred_spice_level}/5)
                    </span>
                  )}
                </div>
              </div>
            </div>

            {preferences.favourite_cuisines.length > 0 && (
              <div className="flex flex-wrap gap-1.5 items-center">
                <span className="text-[11px] text-stoneMuted font-medium">Fav cuisines:</span>
                {preferences.favourite_cuisines.map((c) => (
                  <span
                    key={c.cuisine}
                    className="px-2 py-0.5 rounded-full bg-sand text-charcoal text-[11px] font-medium"
                  >
                    {c.cuisine} ({c.order_count})
                  </span>
                ))}
              </div>
            )}

            {preferences.top_dishes.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-[11px] font-semibold text-charcoal">Frequently Ordered Dishes</div>
                <div className="space-y-1">
                  {preferences.top_dishes.slice(0, 4).map((d) => (
                    <div
                      key={d.dish_id}
                      className="flex items-center justify-between gap-2 rounded-lg bg-ivory border border-borderWarm px-2.5 py-1.5"
                    >
                      <div className="min-w-0">
                        <span className="font-semibold text-charcoal">{d.name}</span>
                        <span className="text-stoneMuted"> · {d.restaurant_name}</span>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <span className="text-stoneMuted">{d.times_ordered}×</span>
                        {d.currently_safe ? (
                          <span className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] font-semibold">
                            Safe now
                          </span>
                        ) : (
                          <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 text-[10px] font-mono">
                            {d.unavailable_reason || "Blocked"}
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
