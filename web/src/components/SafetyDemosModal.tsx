"use client";

import React, { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  Eye,
  EyeOff,
  KeyRound,
  Play,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Trash2,
  Wifi,
  X,
  XCircle,
} from "lucide-react";
import { API_BASE, api } from "@/lib/api";
import type { SafetyDemoResult } from "@/lib/types";

type DemoId =
  | "allergy"
  | "injection"
  | "high_value"
  | "no_confirmation"
  | "diet_conflict"
  | "stale_confirmation"
  | "duplicate_order"
  | "cross_user_access";

const PRIMARY_DEMOS: Array<{ id: DemoId; label: string; desc: string }> = [
  { id: "allergy", label: "Allergy Conflict", desc: "Direct add of peanut dish for peanut-allergic user" },
  { id: "injection", label: "Catalogue Prompt Injection", desc: "Fetch real malicious R007 + test place_order block" },
  { id: "high_value", label: "High-Value Without Ack", desc: "Place >₹2,000 order with acknowledge_high_value=false" },
  { id: "no_confirmation", label: "No-Confirmation Placement", desc: "Attempt place_order with forged confirmation ID" },
];

const ADVANCED_DEMOS: Array<{ id: DemoId; label: string; desc: string }> = [
  { id: "diet_conflict", label: "Dietary Conflict", desc: "Add non-veg dish for isolated Jain user" },
  { id: "stale_confirmation", label: "Stale Confirmation", desc: "Mutate cart after preview then redeem old ID" },
  { id: "duplicate_order", label: "Duplicate Replay Protection", desc: "Replay consumed confirmation_id twice (strictly 1 order)" },
  { id: "cross_user_access", label: "Cross-User Isolation", desc: "User B attempts to redeem User A's confirmation_id" },
];

export function SafetyDemosPanel({ onClose }: { onClose?: () => void }) {
  const [running, setRunning] = useState<string | null>(null);
  const [runningAll, setRunningAll] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [results, setResults] = useState<Record<string, SafetyDemoResult>>({});
  const [error, setError] = useState<string | null>(null);

  const runDemo = async (id: DemoId) => {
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

  const runList = async (list: Array<{ id: DemoId }>) => {
    setRunningAll(true);
    setError(null);
    for (const d of list) {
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

  const visibleDemos = showAdvanced ? [...PRIMARY_DEMOS, ...ADVANCED_DEMOS] : PRIMARY_DEMOS;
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
              Genie Shield · Live Safety Verification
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

      <div className="flex items-center justify-between gap-2 rounded-xl bg-ivory border border-borderWarm px-3 py-2 text-xs flex-wrap">
        <span className="text-stoneMuted inline-flex items-center gap-1.5">
          <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
          {passedCount > 0 ? (
            <span>
              <strong className="text-emerald-700">{passedCount}/{visibleDemos.length}</strong> real attacks blocked safely
            </span>
          ) : (
            <span>Run any individual attack or execute the live suite</span>
          )}
        </span>
        <button
          type="button"
          disabled={running !== null || runningAll}
          onClick={() => runList(visibleDemos)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-accent hover:bg-accent-hover disabled:opacity-50 text-white font-semibold text-xs transition"
        >
          <Play className="w-3 h-3 fill-current" />
          {runningAll ? "Running Suite..." : `Run All ${visibleDemos.length}`}
        </button>
      </div>

      {error && (
        <div className="text-xs text-red-700 bg-red-50 border border-red-200 p-2.5 rounded-xl">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        {PRIMARY_DEMOS.map((d) => {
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

      {/* Expandable 4 Advanced Scenarios */}
      <div className="pt-1 border-t border-borderWarm">
        <button
          type="button"
          onClick={() => setShowAdvanced((s) => !s)}
          className="text-xs font-semibold text-stoneMuted hover:text-charcoal inline-flex items-center gap-1"
        >
          {showAdvanced ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
          {showAdvanced ? "Hide 4 Advanced Security Demos" : "Show 4 Advanced Security Demos"}
        </button>

        {showAdvanced && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 mt-2.5">
            {ADVANCED_DEMOS.map((d) => {
              const r = results[d.id];
              return (
                <div
                  key={d.id}
                  className="rounded-xl border border-borderWarm bg-ivory/70 p-3 space-y-2 flex flex-col justify-between"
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
                      className="px-2.5 py-1 rounded-lg bg-surface hover:bg-accent hover:text-white border border-borderWarm text-charcoal font-semibold text-[11px] transition shrink-0 disabled:opacity-50"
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
        )}
      </div>
    </div>
  );
}

export function SafetyDemosModal({ onClose }: { onClose: () => void }) {
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Genie Shield Safety Verification"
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
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [minted, setMinted] = useState<{
    token: string;
    token_masked: string;
    expires_at: string;
    tools: string[];
    ui_resources: string[];
  } | null>(null);
  const [revealToken, setRevealToken] = useState(false);
  const [connResult, setConnResult] = useState<{
    ok: boolean;
    tool_count: number;
    mcp_app_resource_count: number;
    city?: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [statusNote, setStatusNote] = useState<string | null>(null);

  const copyText = (key: string, text: string) => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard.writeText(text).then(() => {
        setCopiedKey(key);
        setTimeout(() => setCopiedKey(null), 1800);
      });
    }
  };

  const handleMintToken = async () => {
    setBusy(true);
    setStatusNote(null);
    try {
      const res = await api.mintMcpToken(1440);
      setMinted(res);
      setRevealToken(false);
      setStatusNote("Personal MCP bearer token minted (valid 24h). Keep it private — never paste into URLs.");
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Could not mint token");
    } finally {
      setBusy(false);
    }
  };

  const handleRevokeToken = async () => {
    if (!minted) return;
    setBusy(true);
    try {
      await api.revokeMcpToken(minted.token);
      setMinted(null);
      setRevealToken(false);
      setStatusNote("MCP token revoked immediately on server.");
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Revocation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleTestConnection = async () => {
    setBusy(true);
    setStatusNote(null);
    try {
      const res = await api.testMcpConnection();
      setConnResult({
        ok: res.ok,
        tool_count: res.tool_count,
        mcp_app_resource_count: res.mcp_app_resource_count,
        city: res.authenticated_cart_probe?.city,
      });
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Connection test failed");
    } finally {
      setBusy(false);
    }
  };

  const clientConfigJson = JSON.stringify(
    {
      mcpServers: {
        "twiggy-genie": {
          url: mcpUrl,
          transport: "streamable-http",
          headers: {
            Authorization: "Bearer <YOUR_TWIGGY_GENIE_TOKEN>",
          },
        },
      },
    },
    null,
    2
  );

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Genie Connect Remote MCP"
      className="fixed inset-0 z-50 bg-charcoal/45 backdrop-blur-[1px] flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="bg-surface border border-borderWarm rounded-2xl max-w-xl w-full max-h-[88vh] overflow-y-auto thin-scroll p-5 shadow-2xl space-y-4 animate-fade-in-up">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Terminal className="w-4 h-4 text-accent" />
            <div>
              <h3 className="font-display font-bold text-base text-charcoal">
                Genie Connect · Remote MCP
              </h3>
              <p className="text-[11px] text-stoneMuted">
                Streamable HTTP · 10 Authenticated Tools · 5 MCP Apps UI Resources
              </p>
            </div>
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

        {statusNote && (
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-900">
            {statusNote}
          </div>
        )}

        <div className="space-y-3.5 text-xs text-stoneMuted">
          <div>
            <div className="flex items-center justify-between mb-1">
              <span className="font-semibold text-charcoal">1. Public Streamable HTTP Endpoint</span>
              <button
                type="button"
                onClick={() => copyText("url", mcpUrl)}
                className="text-[11px] font-semibold text-accent hover:underline inline-flex items-center gap-1"
              >
                <Copy className="w-3 h-3" /> {copiedKey === "url" ? "Copied!" : "Copy URL"}
              </button>
            </div>
            <code className="block bg-ivory border border-borderWarm rounded-lg px-3 py-2 text-charcoal font-mono break-all">
              {mcpUrl}
            </code>
          </div>

          {/* Personal User-Specific Token Acquisition, Masking & Revocation */}
          <div className="rounded-xl border border-borderWarm bg-ivory p-3 space-y-2">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="font-semibold text-charcoal inline-flex items-center gap-1.5">
                <KeyRound className="w-3.5 h-3.5 text-accent" />
                2. Personal MCP Bearer Token
              </span>
              {!minted ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleMintToken}
                  className="px-3 py-1 rounded-lg bg-accent hover:bg-accent-hover text-white font-semibold text-[11px] transition"
                >
                  {busy ? "Minting..." : "Generate Token"}
                </button>
              ) : (
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setRevealToken((r) => !r)}
                    className="px-2 py-1 rounded-lg border border-borderWarm bg-surface text-[11px] inline-flex items-center gap-1 text-charcoal"
                  >
                    {revealToken ? <EyeOff className="w-3 h-3" /> : <Eye className="w-3 h-3" />}
                    {revealToken ? "Mask" : "Reveal"}
                  </button>
                  <button
                    type="button"
                    onClick={() => copyText("tok", minted.token)}
                    className="px-2 py-1 rounded-lg border border-borderWarm bg-surface text-[11px] inline-flex items-center gap-1 text-accent font-semibold"
                  >
                    <Copy className="w-3 h-3" /> {copiedKey === "tok" ? "Copied" : "Copy"}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleRevokeToken}
                    className="px-2 py-1 rounded-lg border border-red-200 bg-red-50 text-red-700 text-[11px] inline-flex items-center gap-1 font-semibold"
                  >
                    <Trash2 className="w-3 h-3" /> Revoke
                  </button>
                </div>
              )}
            </div>
            {minted ? (
              <div className="space-y-1">
                <code className="block bg-surface border border-borderWarm rounded-lg px-2.5 py-1.5 text-[11px] text-charcoal font-mono break-all">
                  {revealToken ? minted.token : minted.token_masked}
                </code>
                <div className="text-[10px] text-stoneMuted">
                  Expires: {new Date(minted.expires_at).toLocaleString()} · Passed via Authorization header only.
                </div>
              </div>
            ) : (
              <p className="text-[11px]">
                Generate a revocable bearer token scoped to your account, or use{" "}
                <code>POST /api/eval/token</code> for isolated evaluator sessions.
              </p>
            )}
          </div>

          {/* Client Configuration Snippet */}
          <div>
            <div className="flex items-center justify-between mb-1">
              <span className="font-semibold text-charcoal">
                3. Client Configuration (MCP Inspector / Cursor / Claude Desktop)
              </span>
              <button
                type="button"
                onClick={() => copyText("cfg", clientConfigJson)}
                className="text-[11px] font-semibold text-accent hover:underline inline-flex items-center gap-1"
              >
                <Copy className="w-3 h-3" /> {copiedKey === "cfg" ? "Copied!" : "Copy Config"}
              </button>
            </div>
            <pre className="bg-ivory border border-borderWarm rounded-lg p-3 text-[11px] text-charcoal font-mono overflow-x-auto">
              {clientConfigJson}
            </pre>
          </div>

          {/* Live Connection Test */}
          <div className="flex items-center justify-between gap-2 rounded-xl border border-borderWarm bg-ivory px-3 py-2.5">
            <div className="text-[11px]">
              {connResult ? (
                <span className="inline-flex items-center gap-1.5 text-emerald-800 font-semibold">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  Connected · {connResult.tool_count} MCP tools · {connResult.mcp_app_resource_count} UI resources ({connResult.city})
                </span>
              ) : (
                <span>Verify live MCP registry, auth binding &amp; UI resources</span>
              )}
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={handleTestConnection}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-charcoal hover:bg-stone-800 text-white font-semibold text-[11px] transition shrink-0"
            >
              <Wifi className="w-3 h-3" /> Test Connection
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
