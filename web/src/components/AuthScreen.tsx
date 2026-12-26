"use client";

import React, { useState } from "react";
import { ShieldCheck, Sparkles, MapPin, UtensilsCrossed } from "lucide-react";
import { api, setStoredToken } from "@/lib/api";
import type { DietType, Profile } from "@/lib/types";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS: Array<{ value: DietType; label: string; desc: string }> = [
  { value: "veg", label: "Vegetarian", desc: "Veg dishes only" },
  { value: "jain", label: "Jain", desc: "Strict Jain-friendly" },
  { value: "eggetarian", label: "Eggetarian", desc: "Veg & egg dishes" },
  { value: "nonveg", label: "Non-Veg", desc: "All cuisines" },
];
const ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];

interface AuthScreenProps {
  onAuthenticated: (profile: Profile) => void;
}

export function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [mode, setMode] = useState<"signup" | "login">("signup");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("Indiranagar, 100 Feet Road");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [budget, setBudget] = useState(500);
  const [loading, setLoading] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleInstantDemo = async () => {
    setError(null);
    setDemoLoading(true);
    try {
      const { token } = await api.createDemoToken({
        diet: "veg",
        allergens: ["peanut"],
        city: "Bengaluru",
        budget: 600,
      });
      setStoredToken(token);
      const demoProfile = await api.getProfile();
      onAuthenticated(demoProfile);
    } catch (err) {
      setStoredToken(null);
      setError(err instanceof Error ? err.message : "Could not start isolated demo session");
    } finally {
      setDemoLoading(false);
    }
  };

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === "signup"
          ? await api.signup({
              name: name.trim() || "Twiggy Diner",
              email: email.trim(),
              password,
              city,
              address: address.trim() || `${city} City Centre`,
              lat: lat.trim() ? Number(lat) : null,
              lng: lng.trim() ? Number(lng) : null,
              diet,
              allergens,
              default_budget: Number(budget) || 500,
            })
          : await api.login({ email: email.trim(), password });

      setStoredToken(res.token);
      onAuthenticated(res.profile);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-ivory flex flex-col justify-center py-8 px-4">
      <div className="max-w-lg w-full mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-2.5">
            <div className="w-10 h-10 rounded-xl bg-accent flex items-center justify-center text-white shadow-sm">
              <UtensilsCrossed className="w-5 h-5" />
            </div>
            <div>
              <h1 className="font-display font-bold text-xl tracking-tight text-charcoal">
                Twiggy Genie
              </h1>
              <p className="text-xs text-stoneMuted">AI-native food concierge · MCP powered</p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
            <ShieldCheck className="w-3.5 h-3.5" />
            SafeCart Active
          </span>
        </div>

        <div className="bg-surface border border-borderWarm rounded-2xl shadow-sm p-6">
          <div className="flex rounded-xl bg-sand p-1 mb-5" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={mode === "signup"}
              onClick={() => {
                setMode("signup");
                setError(null);
              }}
              className={`flex-1 py-2 text-sm font-semibold rounded-lg transition ${
                mode === "signup"
                  ? "bg-surface text-charcoal shadow-sm"
                  : "text-stoneMuted hover:text-charcoal"
              }`}
            >
              Create Account
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "login"}
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`flex-1 py-2 text-sm font-semibold rounded-lg transition ${
                mode === "login"
                  ? "bg-surface text-charcoal shadow-sm"
                  : "text-stoneMuted hover:text-charcoal"
              }`}
            >
              Sign In
            </button>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-4 rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-sm text-red-700"
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "signup" && (
              <div>
                <label className="block text-xs font-semibold text-charcoal mb-1" htmlFor="name">
                  Full Name
                </label>
                <input
                  id="name"
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="w-full rounded-xl border border-borderWarm bg-ivory px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-accent"
                />
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-charcoal mb-1" htmlFor="email">
                  Email
                </label>
                <input
                  id="email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-xl border border-borderWarm bg-ivory px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-accent"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-charcoal mb-1" htmlFor="password">
                  Password
                </label>
                <input
                  id="password"
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Min 8 characters"
                  className="w-full rounded-xl border border-borderWarm bg-ivory px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-accent"
                />
              </div>
            </div>

            {mode === "signup" && (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-charcoal mb-1" htmlFor="city">
                      Delivery City
                    </label>
                    <select
                      id="city"
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full rounded-xl border border-borderWarm bg-ivory px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-accent"
                    >
                      {CITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-charcoal mb-1" htmlFor="budget">
                      Default Budget (₹)
                    </label>
                    <input
                      id="budget"
                      type="number"
                      min={50}
                      max={100000}
                      value={budget}
                      onChange={(e) => setBudget(Number(e.target.value))}
                      className="w-full rounded-xl border border-borderWarm bg-ivory px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-accent"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-charcoal mb-1" htmlFor="address">
                    Delivery Address
                  </label>
                  <div className="relative">
                    <MapPin className="w-4 h-4 text-stoneMuted absolute left-3 top-3" />
                    <input
                      id="address"
                      type="text"
                      required
                      value={address}
                      onChange={(e) => setAddress(e.target.value)}
                      placeholder="Street, area, landmark"
                      className="w-full rounded-xl border border-borderWarm bg-ivory pl-9 pr-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-accent"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2 mt-2">
                    <input
                      type="number"
                      step="any"
                      value={lat}
                      onChange={(e) => setLat(e.target.value)}
                      placeholder="Optional lat (uses city centre)"
                      aria-label="Latitude optional"
                      className="rounded-lg border border-borderWarm bg-ivory px-2.5 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-accent"
                    />
                    <input
                      type="number"
                      step="any"
                      value={lng}
                      onChange={(e) => setLng(e.target.value)}
                      placeholder="Optional lng (uses city centre)"
                      aria-label="Longitude optional"
                      className="rounded-lg border border-borderWarm bg-ivory px-2.5 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-accent"
                    />
                  </div>
                </div>

                <div>
                  <span className="block text-xs font-semibold text-charcoal mb-1.5">
                    Dietary Preference (server-enforced)
                  </span>
                  <div className="grid grid-cols-2 gap-2">
                    {DIETS.map((d) => (
                      <button
                        key={d.value}
                        type="button"
                        onClick={() => setDiet(d.value)}
                        className={`text-left px-3 py-2 rounded-xl border text-xs transition ${
                          diet === d.value
                            ? "border-accent bg-accent-soft text-charcoal font-semibold"
                            : "border-borderWarm bg-ivory text-stoneMuted hover:border-charcoal/30"
                        }`}
                      >
                        <div className="font-semibold text-charcoal">{d.label}</div>
                        <div className="text-[11px] text-stoneMuted">{d.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <span className="block text-xs font-semibold text-charcoal mb-1.5">
                    Declared Allergens to Exclude
                  </span>
                  <div className="flex flex-wrap gap-1.5">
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
                              : "bg-ivory border-borderWarm text-stoneMuted hover:border-charcoal/30"
                          }`}
                        >
                          {active ? `No ${a.replace("_", " ")}` : a.replace("_", " ")}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </>
            )}

            <button
              type="submit"
              disabled={loading || demoLoading}
              className="w-full py-2.5 px-4 rounded-xl bg-accent hover:bg-accent-hover disabled:opacity-60 text-white font-semibold text-sm flex items-center justify-center gap-2 transition shadow-sm"
            >
              <Sparkles className="w-4 h-4" />
              {loading
                ? "Please wait..."
                : mode === "signup"
                  ? "Start Ordering with Genie"
                  : "Sign In to Genie"}
            </button>
          </form>

          <div className="mt-4 pt-4 border-t border-borderWarm space-y-2">
            <button
              type="button"
              disabled={loading || demoLoading}
              onClick={handleInstantDemo}
              className="w-full py-2 px-4 rounded-xl border border-orange-300 bg-accent-soft/70 hover:bg-orange-100 disabled:opacity-60 text-accent font-semibold text-xs flex items-center justify-center gap-2 transition"
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              {demoLoading
                ? "Creating isolated demo session..."
                : "Try Genie Instantly (Isolated Demo Account · Veg, No Peanut, ₹600)"}
            </button>
            <p className="text-[11px] text-center text-stoneMuted">
              Creates a disposable isolated account — no LLM API key or shared credentials needed.
            </p>
          </div>

          <p className="mt-4 text-[11px] text-stoneMuted text-center leading-relaxed">
            Simulated commerce environment — no real money or live restaurant delivery. The AI
            recommends; the backend enforces safety; you authorize every order.
          </p>
        </div>
      </div>
    </div>
  );
}
