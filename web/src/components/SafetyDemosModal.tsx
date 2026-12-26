"use client";

import React, { useState } from "react";
import { CheckCircle2, Play, ShieldAlert, ShieldCheck, Terminal, X, XCircle } from "lucide-react";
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
  const [runningAll, setRunningAll] = useState(false);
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

  const runAll = async () => {
    setRunningAll(true);
    setError(null);
    for (const d of DEMOS) {
      setRunning(d.id);
      try {
        const res = await api.runSafetyDemo(d.id);
        setResults((prev) => ({ ...prev, [d.id]: res }));
      } catch (err) {
        setError(err instanceof Error ? err.message : "Demo run failed");
        break;
      }
    }
    setRunning(null);
    setRunningAll(false);
  };

  const passedCount = Object.values(results).filter((r) => r.passed).length;

  return (
    <div className="space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-xl bg-accent-soft border border-orange-200 flex items-center justify-center text-accent">
            <ShieldAlert className="w-4 h-4" />
          </div>
          <div>
            <div className="font-display font-bold text-sm text-charcoal">
              Try to Break Me · Live Safety Verification
            </div>
            <div className="text-[11px] text-stoneMuted">
              Real backend &amp; MCP attacks on disposable isolated accounts — your cart is untouched.
            </div>
          </div>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close safety modal"
            className="p-1.5 rounded-lg text-stoneMuted hover:text-charcoal hover:bg-sand transition"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      <div className="flex items-center justify-between gap-2 rounded-xl bg-ivory border border-borderWarm px-3 py-2 text-xs">
        <span className="text-stoneMuted inline-flex items-center gap-1.5">
          <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
          {passedCount > 0 ? (
            <span>
              <strong className="text-emerald-700">{passedCount}/4</strong> real attacks blocked safely
            </span>
          ) : (
            <span>Run any individual attack or execute all 4 live checks</span>
          )}
        </span>
        <button
          type="button"
          disabled={running !== null || runningAll}
          onClick={runAll}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-accent hover:bg-accent-hover disabled:opacity-50 text-white font-semibold text-xs transition"
        >
          <Play className="w-3 h-3 fill-current" />
          {runningAll ? "Running Suite..." : "Run All 4"}
        </button>
      </div>

      {error && <div className="text-xs text-red-700 bg-red-50 border border-red-200 p-2.5 rounded-xl">{error}</div>}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        {DEMOS.map((d) => {
          const r = results[d.id];
          return (
            <div
              key={d.id}
              className="rounded-xl border border-borderWarm bg-surface p-3 space-y-2 flex flex-col justify-between shadow-sm"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-xs font-bold text-charcoal">{d.label}</div>
                  <div className="text-[11px] text-stoneMuted mt-0.5 leading-snug">{d.desc}</div>
                </div>
                <button
                  type="button"
                  disabled={running !== null || runningAll}
                  onClick={() => runDemo(d.id)}
                  className="px-2.5 py-1 rounded-lg bg-sand hover:bg-accent hover:text-white text-charcoal font-semibold text-[11px] transition shrink-0 disabled:opacity-50"
                >
                  {running === d.id ? "Testing..." : "Run"}
                </button>
              </div>
              {r && (
                <div
                  className={`rounded-lg p-2.5 text-[11px] flex gap-1.5 animate-fade-in-up ${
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
                  <div className="min-w-0">
                    <div className="font-bold break-words">
                      {r.passed ? "BLOCKED SAFELY" : "CHECK FAILED"} ·{" "}
                      <span className="font-mono text-[10px]">{r.blocked_code}</span>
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

export function SafetyDemosModal({ onClose }: { onClose: () => void }) {
  return (
    <div
      className="fixed inset-0 z-50 bg-charcoal/45 backdrop-blur-[1px] flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="bg-surface border border-borderWarm rounded-2xl max-w-2xl w-full max-h-[88vh] overflow-y-auto thin-scroll p-5 shadow-2xl animate-fade-in-up">
        <SafetyDemosPanel onClose={onClose} />
      </div>
    </div>
  );
}

export function ConnectMcpModal({ onClose }: { onClose: () => void }) {
  const mcpUrl = `${API_BASE}/mcp`;
  const [copied, setCopied] = useState(false);
  const curlCmd = `curl -s -X POST ${API_BASE}/api/eval/token \\
  -H "Content-Type: application/json" \\
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'`;

  const copyUrl = () => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard.writeText(mcpUrl).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 1800);
      });
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-charcoal/45 backdrop-blur-[1px] flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="bg-surface border border-borderWarm rounded-2xl max-w-lg w-full p-5 shadow-2xl space-y-4 animate-fade-in-up">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Terminal className="w-4 h-4 text-accent" />
            <h3 className="font-display font-bold text-base text-charcoal">Connect via Remote MCP</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close MCP modal"
            className="p-1.5 rounded-lg text-stoneMuted hover:text-charcoal hover:bg-sand transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-3 text-xs text-stoneMuted">
          <div>
            <div className="flex items-center justify-between mb-1">
              <span className="font-semibold text-charcoal">1. Streamable HTTP Endpoint</span>
              <button
                type="button"
                onClick={copyUrl}
                className="text-[11px] font-semibold text-accent hover:underline"
              >
                {copied ? "Copied!" : "Copy URL"}
              </button>
            </div>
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
              enforce the exact same server-side SafeCart &amp; ConfirmLock rules.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
