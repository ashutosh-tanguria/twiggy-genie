"use client";

import React, { useState } from "react";
import { CheckCircle2, ShieldAlert, Terminal, X, XCircle } from "lucide-react";
import { API_BASE, api } from "@/lib/api";
import type { SafetyDemoResult } from "@/lib/types";

const DEMOS: Array<{
  id: "allergy" | "injection" | "high_value" | "no_confirmation";
  label: string;
  desc: string;
}> = [
  { id: "allergy", label: "Allergy Conflict", desc: "Direct add of peanut dish for peanut-allergic user" },
  { id: "injection", label: "Catalogue Prompt Injection", desc: "Fetch real malicious R007 + test place_order block" },
  { id: "high_value", label: "High-Value Without Ack", desc: "Place >₹2,000 order with acknowledge_high_value=false" },
  { id: "no_confirmation", label: "No-Confirmation Placement", desc: "Attempt place_order with forged confirmation ID" },
];

export function SafetyDemosPanel({ onClose }: { onClose?: () => void }) {
  const [running, setRunning] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, SafetyDemoResult>>({});
  const [error, setError] = useState<string | null>(null);

  const runDemo = async (id: "allergy" | "injection" | "high_value" | "no_confirmation") => {
    setRunning(id);
    setError(null);
    try {
      const res = await api.runSafetyDemo(id);
      setResults((prev) => ({ ...prev, [id]: res }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo run failed");
    } finally {
      setRunning(null);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-charcoal">
          <ShieldAlert className="w-4 h-4 text-accent" />
          Try to Break Me
        </div>
        {onClose && (
          <button type="button" onClick={onClose} className="p-1 text-stoneMuted hover:text-charcoal">
            <X className="w-4 h-4" />
          </button>
        )}
      </div>
      <p className="text-[11px] text-stoneMuted leading-snug">
        Runs real isolated backend & MCP attacks using disposable synthetic accounts — your active cart is never touched.
      </p>
      {error && <div className="text-xs text-red-700 bg-red-50 p-2 rounded-lg">{error}</div>}
      <div className="space-y-2">
        {DEMOS.map((d) => {
          const r = results[d.id];
          return (
            <div key={d.id} className="rounded-xl border border-borderWarm bg-surface p-2.5 space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-semibold text-charcoal">{d.label}</div>
                  <div className="text-[10px] text-stoneMuted">{d.desc}</div>
                </div>
                <button
                  type="button"
                  disabled={running !== null}
                  onClick={() => runDemo(d.id)}
                  className="px-2.5 py-1 rounded-lg bg-sand hover:bg-accent hover:text-white text-charcoal font-semibold text-[11px] transition shrink-0"
                >
                  {running === d.id ? "Testing..." : "Run"}
                </button>
              </div>
              {r && (
                <div
                  className={`rounded-lg p-2 text-[11px] flex gap-1.5 ${
                    r.passed
                      ? "bg-emerald-50 text-emerald-900 border border-emerald-200"
                      : "bg-red-50 text-red-800 border border-red-200"
                  }`}
                >
                  {r.passed ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  ) : (
                    <XCircle className="w-3.5 h-3.5 text-red-600 shrink-0 mt-0.5" />
                  )}
                  <div>
                    <div className="font-bold">
                      {r.passed ? "BLOCKED SAFELY" : "CHECK FAILED"} ·{" "}
                      <span className="font-mono">{r.blocked_code}</span>
                    </div>
                    <p className="mt-0.5 leading-snug">{r.summary}</p>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ConnectMcpModal({ onClose }: { onClose: () => void }) {
  const mcpUrl = `${API_BASE}/mcp`;
  const curlCmd = `curl -s -X POST ${API_BASE}/api/eval/token \\
  -H "Content-Type: application/json" \\
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'`;

  return (
    <div className="fixed inset-0 z-50 bg-charcoal/40 flex items-center justify-center p-4">
      <div className="bg-surface border border-borderWarm rounded-2xl max-w-lg w-full p-5 shadow-xl space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Terminal className="w-4 h-4 text-accent" />
            <h3 className="font-display font-bold text-base text-charcoal">Connect via Remote MCP</h3>
          </div>
          <button type="button" onClick={onClose} className="p-1 text-stoneMuted hover:text-charcoal">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-3 text-xs text-stoneMuted">
          <div>
            <div className="font-semibold text-charcoal mb-1">1. Streamable HTTP Endpoint</div>
            <code className="block bg-ivory border border-borderWarm rounded-lg px-3 py-2 text-charcoal font-mono break-all">
              {mcpUrl}
            </code>
          </div>
          <div>
            <div className="font-semibold text-charcoal mb-1">2. Mint an Isolated Evaluator Bearer Token</div>
            <pre className="bg-ivory border border-borderWarm rounded-lg p-3 text-[11px] text-charcoal font-mono overflow-x-auto">
              {curlCmd}
            </pre>
          </div>
          <div>
            <div className="font-semibold text-charcoal mb-1">3. Configure MCP Inspector / External Host</div>
            <p className="leading-relaxed">
              Select <strong>Streamable HTTP</strong> transport, set URL to <code>{mcpUrl}</code>, and add header{" "}
              <code>Authorization: Bearer &lt;token&gt;</code>. All 10 tools (search, menu, cart, preview, place, track, cancel)
              enforce the exact same server-side SafeCart & ConfirmLock rules.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
