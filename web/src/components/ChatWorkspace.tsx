"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  Columns2,
  Heart,
  LayoutGrid,
  Mic,
  MicOff,
  RotateCw,
  Send,
  ShieldAlert,
  Sparkles,
  Volume2,
  VolumeX,
  Wrench,
  X,
  Zap,
} from "lucide-react";
import { api, streamChat } from "@/lib/api";
import type {
  CartView,
  ChatTurnMessage,
  DishCard,
  MealPlan,
  OrderPreviewPayload,
  OrderView,
  Profile,
  ToolTraceItem,
  UserPreferences,
  WhatIfOption,
  WhatIfPayload,
} from "@/lib/types";
import {
  DishComparisonCard,
  DishRecommendationCard,
  LiveOrderInlineCard,
  MealPlanCard,
  OrderPreviewCard,
  WhatIfCard,
} from "./OrderCards";
import { RichText } from "./RichText";

const STARTER_PROMPTS = [
  "Bhai ₹300 ke andar kuch mast spicy veg khana hai, no peanuts",
  "Plan dinner for two under ₹700",
  "Jain-friendly dinner under ₹350",
  "Compare two light options under ₹350, no dairy",
];

const SMART_COMBO_CHIPS: Array<{ id: string; label: string }> = [
  { id: "best_value", label: "Best Value" },
  { id: "fastest", label: "Fastest" },
  { id: "top_rated", label: "Top Rated" },
  { id: "complete_meal", label: "Complete Meal" },
  { id: "spice_lover", label: "Spice Lover" },
  { id: "my_usual", label: "My Usual" },
];

const ROUTE_LABELS: Record<string, string> = {
  discovery_recommendation: "Discovery",
  cart_management: "Cart",
  order_tracking: "Tracking",
  general_concierge: "Concierge",
  yes_gate: "Yes Gate",
  duplicate_guard: "Dedup Guard",
  meal_planning: "Genie Optimizer",
  what_if_alternatives: "What-If Engine",
  express_view_cart: "Genie Express",
  express_profile: "Genie Express",
  express_track_order: "Genie Express",
  express_order_history: "Genie Express",
  express_usual: "Genie Express",
};

const BLOCK_CODE_LABELS: Record<string, string> = {
  ALLERGEN_CONFLICT: "Blocked: Allergen conflict",
  DIET_CONFLICT: "Blocked: Diet policy",
  JAIN_CONFLICT: "Blocked: Non-Jain",
  BUDGET_EXCEEDED: "Blocked: Over budget",
  ETA_EXCEEDED: "Blocked: Over ETA limit",
  CLOSED_RESTAURANT: "Blocked: Restaurant closed",
  HIGH_VALUE_ACK_REQUIRED: "Requires >₹2,000 confirmation",
  NOT_FOUND: "No exact match (showing safe alternatives)",
  CITY_MISMATCH: "Blocked: Different city",
  CART_RESTAURANT_CONFLICT: "Single-restaurant cart rule",
  PREVIOUS_PREVIEW_INVALIDATED: "Previous preview invalidated — fresh review required",
};

interface SpeechRecLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

interface ChatWorkspaceProps {
  profile: Profile;
  cart: CartView | null;
  preferences: UserPreferences | null;
  conversationId: string | null;
  messages: ChatTurnMessage[];
  setConversationId: (id: string | null) => void;
  setMessages: React.Dispatch<React.SetStateAction<ChatTurnMessage[]>>;
  onCartUpdated: (cart: CartView) => void;
  onOrderCreatedOrUpdated: (order: OrderView) => void;
  onOpenCartDrawer: () => void;
}

export function ChatWorkspace({
  profile,
  cart,
  preferences,
  conversationId,
  messages,
  setConversationId,
  setMessages,
  onCartUpdated,
  onOrderCreatedOrUpdated,
  onOpenCartDrawer,
}: ChatWorkspaceProps) {
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [addingDishId, setAddingDishId] = useState<string | null>(null);
  const [applyingPlanId, setApplyingPlanId] = useState<string | null>(null);
  const [whatIfBusyId, setWhatIfBusyId] = useState<string | null>(null);
  const [comboLoadingMode, setComboLoadingMode] = useState<string | null>(null);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [cancellingId, setCancellingId] = useState<string | null>(null);
  const [expandedTraces, setExpandedTraces] = useState<Record<string, boolean>>({});
  const [compareViews, setCompareViews] = useState<Record<string, boolean>>({});
  const [listening, setListening] = useState(false);
  const [voiceLang, setVoiceLang] = useState<"en-IN" | "hi-IN">("en-IN");
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const [actionBanner, setActionBanner] = useState<string | null>(null);
  const [mealGreeting, setMealGreeting] = useState<{ greeting: string; suggested_prompt: string } | null>(null);

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const recRef = useRef<SpeechRecLike | null>(null);

  useEffect(() => {
    api
      .getMeta()
      .then((m) => {
        if (m.meal_context) {
          setMealGreeting({
            greeting: m.meal_context.greeting,
            suggested_prompt: m.meal_context.suggested_prompt,
          });
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, streaming]);

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || streaming) return;

    setInput("");
    setActionBanner(null);
    setStreaming(true);

    const userMsgId = `u_${Date.now()}`;
    const asstMsgId = `a_${Date.now() + 1}`;
    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: text },
      {
        id: asstMsgId,
        role: "assistant",
        content: "",
        streaming: true,
        tool_trace: [],
        dishes: [],
        blocked_reasons: [],
      },
    ]);

    try {
      await streamChat(
        { message: text, conversation_id: conversationId },
        {
          onEvent: (event, data) => {
            if (event === "session" && typeof data.conversation_id === "string") {
              setConversationId(data.conversation_id);
            } else if (event === "route" && typeof data.route === "string") {
              setMessages((prev) =>
                prev.map((m) => (m.id === asstMsgId ? { ...m, route: String(data.route) } : m))
              );
            } else if (event === "error") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === asstMsgId ? { ...m, error: true, retryPrompt: text } : m
                )
              );
            } else if (event === "tool_start") {
              const runningItem: ToolTraceItem = {
                tool: String(data.tool || "tool"),
                status: "running",
                summary: String(data.label || `Running ${data.tool}...`),
                blocked_reasons: [],
              };
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === asstMsgId
                    ? { ...m, tool_trace: [...(m.tool_trace || []), runningItem] }
                    : m
                )
              );
            } else if (event === "tool_result") {
              const item = data as unknown as ToolTraceItem;
              setMessages((prev) =>
                prev.map((m) => {
                  if (m.id !== asstMsgId) return m;
                  const trace = [...(m.tool_trace || [])];
                  const idx = trace.findIndex((t) => t.status === "running" && t.tool === item.tool);
                  if (idx >= 0) trace[idx] = item;
                  else trace.push(item);
                  return { ...m, tool_trace: trace };
                })
              );
            } else if (event === "token" && typeof data.delta === "string") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === asstMsgId ? { ...m, content: m.content + data.delta } : m
                )
              );
            } else if (event === "cart_update") {
              onCartUpdated(data as unknown as CartView);
            } else if (event === "meal_plan_update") {
              const plans = (data.plans as MealPlan[]) || [];
              setMessages((prev) =>
                prev.map((m) => (m.id === asstMsgId ? { ...m, meal_plans: plans } : m))
              );
            } else if (event === "what_if_update") {
              const wi = data as unknown as WhatIfPayload;
              setMessages((prev) =>
                prev.map((m) => (m.id === asstMsgId ? { ...m, what_if: wi } : m))
              );
            } else if (event === "preview_update") {
              const previewPayload = data as unknown as OrderPreviewPayload;
              setMessages((prev) =>
                prev.map((m) => (m.id === asstMsgId ? { ...m, preview: previewPayload } : m))
              );
            } else if (event === "order_update") {
              const orderPayload = data as unknown as OrderView;
              onOrderCreatedOrUpdated(orderPayload);
              setMessages((prev) =>
                prev.map((m) => (m.id === asstMsgId ? { ...m, order: orderPayload } : m))
              );
            } else if (event === "done") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === asstMsgId
                    ? {
                        ...m,
                        streaming: false,
                        express_fast_path: Boolean(data.express_fast_path),
                        content: (data.message as string) || m.content,
                        tool_trace: (data.tool_trace as ToolTraceItem[]) || m.tool_trace,
                        dishes: (data.dishes as DishCard[]) || m.dishes,
                        meal_plans: (data.meal_plans as MealPlan[]) || m.meal_plans,
                        what_if: (data.what_if as WhatIfPayload | null) ?? m.what_if,
                        preview: (data.preview as OrderPreviewPayload | null) ?? m.preview,
                        order: (data.order as OrderView | null) ?? m.order,
                        blocked_reasons: (data.blocked_reasons as string[]) || m.blocked_reasons,
                        allergen_note: (data.allergen_note as string | null) ?? null,
                      }
                    : m
                )
              );
            }
          },
        }
      );
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === asstMsgId
            ? {
                ...m,
                streaming: false,
                error: true,
                retryPrompt: text,
                content:
                  err instanceof Error
                    ? `Connection issue: ${err.message}. Your cart state is preserved.`
                    : "Unable to complete request. Your cart state is preserved — please try again.",
              }
            : m
        )
      );
    } finally {
      setStreaming(false);
    }
  };

  const handleAddDish = async (dishId: string) => {
    setAddingDishId(dishId);
    setActionBanner(null);
    try {
      const res = await api.addToCart(dishId, 1);
      if (res.ok) {
        onCartUpdated(res);
      } else {
        setActionBanner(`Blocked (${res.code}): ${res.message}`);
      }
    } catch (err) {
      setActionBanner(err instanceof Error ? err.message : "Could not add dish");
    } finally {
      setAddingDishId(null);
    }
  };

  const handleQuickComboMode = async (modeId: string, modeLabel: string) => {
    if (streaming || comboLoadingMode) return;
    setComboLoadingMode(modeId);
    setActionBanner(null);
    try {
      const res = await api.optimizeMealPlan({
        mode: modeId,
        diners_count: 1,
        include_dessert: modeId === "complete_meal",
      });
      const userId = `u_${Date.now()}`;
      const asstId = `a_${Date.now() + 1}`;
      const hasPlans = res.plans && res.plans.length > 0;
      setMessages((prev) => [
        ...prev,
        { id: userId, role: "user", content: `Build a ${modeLabel} combo` },
        {
          id: asstId,
          role: "assistant",
          route: hasPlans ? "meal_planning" : "what_if_alternatives",
          express_fast_path: true,
          content: hasPlans
            ? `Here ${res.plans.length === 1 ? "is" : "are"} **${res.plans.length}** SafeCart-verified **${res.mode_label}** combo option(s) in **${res.city}** within your **₹${res.budget_limit}** budget. Adjust quantities if you like, then click **Apply Plan to Cart**.`
            : `No **${res.mode_label}** combo fit all active constraints within **₹${res.budget_limit}**. Review the minimal safe What-If options below.`,
          meal_plans: res.plans || [],
          what_if: res.what_if || null,
          allergen_note: res.allergen_note,
          tool_trace: [
            {
              tool: "genie_optimizer",
              status: hasPlans ? "completed" : "blocked",
              summary: `Smart Combo Builder (${res.mode_label}): ${res.plans?.length || 0} plan(s) solved deterministically`,
              blocked_reasons: [],
            },
          ],
        },
      ]);
    } catch (err) {
      setActionBanner(err instanceof Error ? err.message : "Could not generate smart combo");
    } finally {
      setComboLoadingMode(null);
    }
  };

  const handleApplyMealPlan = async (
    planId: string,
    items: Array<{ dish_id: string; quantity: number }>
  ) => {
    setApplyingPlanId(planId);
    setActionBanner(null);
    try {
      const res = await api.applyMealPlan(items, true);
      if (res.ok) {
        onCartUpdated(res);
        setActionBanner(
          `Applied ${res.item_count} item(s) to cart (₹${res.total_amount}). Click Preview Order in the cart when ready.`
        );
      } else {
        setActionBanner(`Blocked (${res.code}): ${res.message}. Your previous cart is unchanged.`);
      }
    } catch (err) {
      setActionBanner(err instanceof Error ? err.message : "Could not apply meal plan");
    } finally {
      setApplyingPlanId(null);
    }
  };

  const handleAuthorizeWhatIf = async (opt: WhatIfOption) => {
    setWhatIfBusyId(opt.id);
    setActionBanner(null);
    try {
      const act = opt.action;
      if (act.type === "set_budget" && act.max_budget) {
        const updatedCart = await api.setOrderBudget(act.max_budget);
        if (updatedCart.ok) onCartUpdated(updatedCart);
        if (act.dish_id) {
          const added = await api.addToCart(act.dish_id, act.quantity || 1);
          if (added.ok) {
            onCartUpdated(added);
            setActionBanner(`Authorized budget ₹${act.max_budget} and added safe item to your cart.`);
          } else {
            setActionBanner(`Budget updated to ₹${act.max_budget}, but add blocked: ${added.message}`);
          }
        }
      } else if (act.type === "accept_eta_and_add" && act.max_eta_minutes) {
        const updatedCart = await api.setOrderEta(act.max_eta_minutes);
        if (updatedCart.ok) onCartUpdated(updatedCart);
        if (act.dish_id) {
          const added = await api.addToCart(act.dish_id, act.quantity || 1);
          if (added.ok) {
            onCartUpdated(added);
            setActionBanner(`Authorized ${act.max_eta_minutes}-min ETA and added safe item to your cart.`);
          } else {
            setActionBanner(`ETA limit updated to ${act.max_eta_minutes}m, but add blocked: ${added.message}`);
          }
        }
      } else if (act.dish_id) {
        const added = await api.addToCart(act.dish_id, act.quantity || 1);
        if (added.ok) {
          onCartUpdated(added);
          setActionBanner(`Added safe alternative to your cart (₹${added.total_amount}).`);
        } else {
          setActionBanner(`Blocked (${added.code}): ${added.message}`);
        }
      }
    } catch (err) {
      setActionBanner(err instanceof Error ? err.message : "Could not apply What-If adjustment");
    } finally {
      setWhatIfBusyId(null);
    }
  };

  const handleConfirmPreview = async (
    msgId: string,
    confirmationId: string,
    isSecondStep: boolean
  ) => {
    setConfirmingId(confirmationId);
    setActionBanner(null);
    try {
      const res = await api.approveOrder({
        confirmation_id: confirmationId,
        conversation_id: conversationId,
        confirm_high_value_step: isSecondStep,
      });
      if (res.requires_second_confirmation) {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === msgId && m.preview
              ? { ...m, preview: { ...m.preview, high_value_step_two_ready: true } }
              : m
          )
        );
        setActionBanner(res.message || "High-value order requires a second confirmation.");
      } else if (res.ok && res.order) {
        onOrderCreatedOrUpdated(res.order);
        const freshCart = await api.getCart();
        onCartUpdated(freshCart);
        setMessages((prev) =>
          prev.map((m) => (m.id === msgId ? { ...m, order: res.order } : m))
        );
      } else {
        setActionBanner(res.message || "Confirmation rejected.");
      }
    } catch (err) {
      setActionBanner(err instanceof Error ? err.message : "Order confirmation failed");
    } finally {
      setConfirmingId(null);
    }
  };

  const handleCancelOrder = async (orderId: string) => {
    setCancellingId(orderId);
    try {
      const res = await api.cancelOrder(orderId);
      if (res.ok && res.order) {
        onOrderCreatedOrUpdated(res.order);
        setMessages((prev) =>
          prev.map((m) => (m.order?.order_id === orderId ? { ...m, order: res.order } : m))
        );
      } else {
        setActionBanner(res.message || "Order can no longer be cancelled.");
      }
    } finally {
      setCancellingId(null);
    }
  };

  const toggleVoiceInput = () => {
    if (listening && recRef.current) {
      recRef.current.stop();
      setListening(false);
      return;
    }
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecLike;
      webkitSpeechRecognition?: new () => SpeechRecLike;
    };
    const SR = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SR) {
      setVoiceNote(
        "Voice recognition is not supported in this browser — you can type naturally in English or Hinglish."
      );
      return;
    }
    const rec = new SR();
    rec.lang = voiceLang;
    rec.interimResults = false;
    rec.continuous = false;
    rec.onresult = (e) => {
      const transcript = e.results?.[0]?.[0]?.transcript || "";
      if (transcript) {
        setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
        setVoiceNote(
          "Transcript ready — edit if needed before sending. Voice uses the exact same SafeCart & ConfirmLock pipeline."
        );
      }
    };
    rec.onerror = () => {
      setListening(false);
      setVoiceNote(
        "Microphone access was denied or capture stopped. Check browser permissions or type naturally in English/Hinglish."
      );
    };
    rec.onend = () => setListening(false);
    recRef.current = rec;
    setListening(true);
    setVoiceNote(`Listening (${voiceLang === "hi-IN" ? "Hindi / Hinglish" : "English / Hinglish"})...`);
    rec.start();
  };

  const cancelVoiceInput = () => {
    if (recRef.current) {
      try {
        recRef.current.stop();
      } catch {
        // ignore
      }
    }
    setListening(false);
    setVoiceNote("Voice recording cancelled.");
  };

  const toggleSpeak = (msgId: string, text: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    if (speakingMsgId === msgId) {
      window.speechSynthesis.cancel();
      setSpeakingMsgId(null);
      return;
    }
    window.speechSynthesis.cancel();
    const utt = new SpeechSynthesisUtterance(text.replace(/[*#_`]/g, ""));
    utt.lang = "en-IN";
    utt.onend = () => setSpeakingMsgId(null);
    utt.onerror = () => setSpeakingMsgId(null);
    setSpeakingMsgId(msgId);
    window.speechSynthesis.speak(utt);
  };

  const welcomePrompts = preferences?.has_history
    ? ["Bhai mera usual order dikha", ...STARTER_PROMPTS.slice(0, 3)]
    : mealGreeting
      ? [mealGreeting.suggested_prompt, ...STARTER_PROMPTS.slice(0, 3)]
      : STARTER_PROMPTS;

  return (
    <div className="flex flex-col h-full bg-ivory">
      {/* Context strip */}
      <div className="px-4 py-2.5 bg-surface border-b border-borderWarm flex items-center justify-between gap-2 flex-wrap text-xs">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-semibold text-charcoal">{profile.city}</span>
          <span className="text-borderWarm">·</span>
          <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 capitalize font-medium">
            {cart?.active_constraints.diet || profile.diet}
          </span>
          <span className="px-2 py-0.5 rounded-full bg-sand text-charcoal font-medium">
            Budget ₹{cart?.active_constraints.effective_budget ?? profile.default_budget}
          </span>
          {(cart?.active_constraints.excluded_allergens || profile.allergens).map((a) => (
            <span
              key={a}
              className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-900 border border-amber-300 font-medium"
            >
              No {a.replace("_", " ")}
            </span>
          ))}
        </div>
        <button
          type="button"
          onClick={onOpenCartDrawer}
          className="hidden md:inline-flex lg:hidden px-3 py-1 rounded-full bg-accent text-white font-semibold text-xs"
        >
          Cart ({cart?.item_count ?? 0}) · ₹{cart?.total_amount ?? 0}
        </button>
      </div>

      {/* Chat message feed */}
      <div
        className="flex-1 overflow-y-auto thin-scroll px-4 py-5 space-y-5"
        role="log"
        aria-live="polite"
        aria-label="Twiggy Genie conversation"
      >
        {messages.length === 0 ? (
          <div className="max-w-2xl mx-auto py-6 text-center space-y-6 animate-fade-in-up">
            <div className="w-12 h-12 rounded-2xl bg-accent-soft border border-orange-200 text-accent flex items-center justify-center mx-auto shadow-sm">
              <Sparkles className="w-6 h-6" />
            </div>
            <div>
              <h2 className="font-display font-bold text-2xl tracking-tight text-charcoal">
                {mealGreeting ? `${mealGreeting.greeting}, ` : "What are you craving in "}
                {mealGreeting
                  ? `${profile.name.split(" ")[0]} — what's on your mind in ${profile.city}?`
                  : `${profile.city}, ${profile.name.split(" ")[0]}?`}
              </h2>
              <p className="text-sm text-stoneMuted mt-1.5 max-w-md mx-auto">
                Ask in English or Hinglish, plan multi-diner meals, or tap a Smart Combo mode below.
                SafeCart filters every dish and ConfirmLock protects every order.
              </p>
            </div>

            {/* Smart Combo Builder Mode Chips (Progressive Disclosure) */}
            <div className="flex flex-wrap items-center justify-center gap-1.5">
              {SMART_COMBO_CHIPS.map((chip) => (
                <button
                  key={chip.id}
                  type="button"
                  disabled={comboLoadingMode !== null || streaming}
                  onClick={() => handleQuickComboMode(chip.id, chip.label)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-surface hover:bg-accent hover:text-white border border-borderWarm text-xs font-semibold text-charcoal shadow-sm transition disabled:opacity-50"
                >
                  <Zap className="w-3 h-3 text-accent group-hover:text-white" />
                  {comboLoadingMode === chip.id ? "Solving..." : chip.label}
                </button>
              ))}
            </div>

            {/* Personalized "Your Usual" Quick-Reorder Strip (strictly SafeCart-validated) */}
            {preferences?.has_history && preferences.reorder_suggestions.length > 0 && (
              <div className="bg-surface border border-borderWarm rounded-2xl p-4 text-left shadow-sm space-y-3">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <Heart className="w-4 h-4 text-accent fill-orange-100" />
                    <div>
                      <div className="font-display font-bold text-sm text-charcoal">
                        Your Usual in {profile.city}
                      </div>
                      <div className="text-[11px] text-stoneMuted">
                        Learned from {preferences.order_count} past order
                        {preferences.order_count === 1 ? "" : "s"} · verified safe against current rules
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => sendMessage("Bhai mera usual order dikha")}
                    className="px-3 py-1 rounded-full bg-accent-soft hover:bg-orange-100 text-accent text-xs font-semibold border border-orange-200 transition"
                  >
                    Ask Genie for my usual
                  </button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  {preferences.reorder_suggestions.slice(0, 3).map((d) => (
                    <div
                      key={d.dish_id}
                      className="rounded-xl border border-borderWarm bg-ivory/80 p-2.5 flex flex-col justify-between gap-2"
                    >
                      <div>
                        <div className="text-xs font-semibold text-charcoal leading-snug">
                          {d.name}
                        </div>
                        <div className="text-[11px] text-stoneMuted truncate">
                          {d.restaurant_name} · ₹{d.price}
                        </div>
                        {d.times_ordered && (
                          <div className="text-[10px] text-accent font-medium mt-0.5">
                            Ordered {d.times_ordered}× before
                          </div>
                        )}
                      </div>
                      <button
                        type="button"
                        disabled={addingDishId === d.dish_id}
                        onClick={() => handleAddDish(d.dish_id)}
                        className="w-full py-1.5 rounded-lg bg-surface hover:bg-accent hover:text-white border border-borderWarm text-charcoal text-[11px] font-semibold transition disabled:opacity-50"
                      >
                        {addingDishId === d.dish_id ? "Adding..." : "+ Quick Add"}
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-left">
              {welcomePrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => sendMessage(prompt)}
                  className="p-3.5 rounded-xl border border-borderWarm bg-surface hover:border-accent hover:bg-accent-soft/40 text-xs text-charcoal leading-snug transition shadow-sm"
                >
                  &ldquo;{prompt}&rdquo;
                </button>
              ))}
            </div>

            <details className="rounded-2xl border border-borderWarm bg-surface/90 p-3.5 text-left text-xs text-stoneMuted">
              <summary className="cursor-pointer font-semibold text-charcoal select-none">
                Try Genie · Quick 5-Step Judge Walkthrough
              </summary>
              <ol className="mt-2.5 space-y-1.5 list-decimal pl-4 leading-relaxed">
                <li>
                  <strong className="text-charcoal">Profile &amp; Food Passport:</strong> Review or edit your city ({profile.city}), diet ({profile.diet}), allergens, and budget anytime in <em>Profile &amp; Safety</em>.
                </li>
                <li>
                  <strong className="text-charcoal">Natural-Language Discovery:</strong> Click any starter prompt above (English or Hinglish) to get grounded catalogue recommendations.
                </li>
                <li>
                  <strong className="text-charcoal">Deterministic SafeCart:</strong> Try asking for a restricted dish or run <em>Genie Shield</em> from the sidebar — conflicts are blocked server-side.
                </li>
                <li>
                  <strong className="text-charcoal">Cart &amp; ConfirmLock:</strong> Add dishes, click <em>Preview Order</em>, then explicitly confirm (orders &gt;₹2,000 require a second confirmation).
                </li>
                <li>
                  <strong className="text-charcoal">External MCP:</strong> Open <em>MCP Connect</em> to copy the live Streamable HTTP <code>/mcp</code> URL and mint a scoped personal token.
                </li>
              </ol>
            </details>
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-5">
            {messages.map((msg) => {
              const traceOpen = expandedTraces[msg.id] ?? Boolean(msg.streaming);
              const isCompare = Boolean(compareViews[msg.id]);
              const hasDishes = Boolean(msg.dishes && msg.dishes.length > 0);
              const hasNearMiss = Boolean(msg.dishes?.some((d) => d.is_near_miss));

              return (
                <div
                  key={msg.id}
                  className={`flex flex-col gap-2 animate-fade-in-up ${msg.role === "user" ? "items-end" : "items-start"}`}
                >
                  {/* Collapsible real MCP Tool Trace */}
                  {msg.role === "assistant" && msg.tool_trace && msg.tool_trace.length > 0 && (
                    <div className="w-full max-w-2xl rounded-xl border border-borderWarm bg-surface/90 text-xs overflow-hidden">
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedTraces((prev) => ({ ...prev, [msg.id]: !traceOpen }))
                        }
                        className="w-full px-3 py-2 flex items-center justify-between text-stoneMuted hover:text-charcoal bg-sand/50"
                      >
                        <span className="inline-flex items-center gap-1.5 font-medium flex-wrap">
                          <Wrench className="w-3.5 h-3.5 text-accent" />
                          Tool trace ({msg.tool_trace.length} MCP call
                          {msg.tool_trace.length === 1 ? "" : "s"})
                          {msg.route && ROUTE_LABELS[msg.route] && (
                            <span className="px-1.5 py-0.5 rounded bg-surface border border-borderWarm text-[10px] text-charcoal font-medium">
                              {ROUTE_LABELS[msg.route]}
                            </span>
                          )}
                        </span>
                        {traceOpen ? (
                          <ChevronDown className="w-3.5 h-3.5" />
                        ) : (
                          <ChevronRight className="w-3.5 h-3.5" />
                        )}
                      </button>
                      {traceOpen && (
                        <div className="px-3 py-2 space-y-1.5 border-t border-borderWarm">
                          {msg.tool_trace.map((t, idx) => (
                            <div key={idx} className="flex items-start justify-between gap-2 text-[11px]">
                              <div>
                                <span className="font-mono font-semibold text-charcoal">{t.tool}</span>
                                <span className="text-stoneMuted"> — {t.summary}</span>
                              </div>
                              <div className="flex items-center gap-1.5 shrink-0">
                                {t.duration_ms !== undefined && (
                                  <span className="font-mono text-[10px] text-stoneMuted">
                                    {t.duration_ms}ms
                                  </span>
                                )}
                                <span
                                  className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                                    t.status === "completed"
                                      ? "bg-emerald-100 text-emerald-800"
                                      : t.status === "running"
                                        ? "bg-orange-100 text-orange-800"
                                        : "bg-amber-100 text-amber-900"
                                  }`}
                                >
                                  {t.status}
                                </span>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Blocked-Because Chips (human-readable transparency) */}
                  {msg.role === "assistant" && msg.blocked_reasons && msg.blocked_reasons.length > 0 && (
                    <div className="w-full max-w-2xl flex items-center flex-wrap gap-1.5">
                      {msg.blocked_reasons.slice(0, 4).map((code) => (
                        <span
                          key={code}
                          className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-amber-50 border border-amber-300 text-amber-950 text-[11px] font-medium"
                        >
                          <ShieldAlert className="w-3 h-3 text-amber-700" />
                          {BLOCK_CODE_LABELS[code] || code}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Message bubble */}
                  <div
                    className={`rounded-2xl px-4 py-3 text-sm leading-relaxed max-w-2xl ${
                      msg.role === "user"
                        ? "bg-charcoal text-white rounded-br-sm"
                        : "bg-surface border border-borderWarm text-charcoal rounded-bl-sm shadow-sm"
                    }`}
                  >
                    {msg.content ? (
                      <RichText text={msg.content} inverse={msg.role === "user"} />
                    ) : msg.streaming ? (
                      <span className="inline-flex items-center gap-2 text-stoneMuted">
                        <span className="w-2 h-2 rounded-full bg-accent animate-pulse" />
                        Checking menus &amp; SafeCart policies...
                      </span>
                    ) : null}

                    {msg.role === "assistant" && !msg.streaming && msg.error && msg.retryPrompt && (
                      <div className="mt-2.5">
                        <button
                          type="button"
                          onClick={() => sendMessage(msg.retryPrompt)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-orange-300 bg-accent-soft hover:bg-orange-100 text-accent text-xs font-semibold transition"
                        >
                          <RotateCw className="w-3.5 h-3.5" />
                          Retry request
                        </button>
                      </div>
                    )}
                    {msg.role === "assistant" && !msg.streaming && msg.content && (
                      <div className="mt-2 pt-1.5 border-t border-borderWarm/60 flex items-center justify-between gap-2">
                        <span className="text-[10px] text-stoneMuted">
                          {msg.allergen_note || "Grounded in server-verified catalogue"}
                        </span>
                        <button
                          type="button"
                          onClick={() => toggleSpeak(msg.id, msg.content)}
                          aria-label={speakingMsgId === msg.id ? "Stop reading aloud" : "Read response aloud"}
                          className="p-1 rounded-md text-stoneMuted hover:text-accent hover:bg-sand transition"
                        >
                          {speakingMsgId === msg.id ? (
                            <VolumeX className="w-3.5 h-3.5 text-accent" />
                          ) : (
                            <Volume2 className="w-3.5 h-3.5" />
                          )}
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Interactive Dish Cards + Grounded Dish Comparison Toggle */}
                  {hasDishes && msg.dishes && (
                    <div className="w-full max-w-2xl space-y-2">
                      <div className="flex items-center justify-between gap-2 text-[11px] text-stoneMuted px-0.5">
                        <span>
                          {hasNearMiss
                            ? "Safe near-miss alternatives matching your diet & allergen rules"
                            : `Showing ${msg.dishes.length} SafeCart-verified option${msg.dishes.length === 1 ? "" : "s"}`}
                        </span>
                        {msg.dishes.length >= 2 && (
                          <button
                            type="button"
                            onClick={() =>
                              setCompareViews((prev) => ({ ...prev, [msg.id]: !isCompare }))
                            }
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-borderWarm bg-surface hover:bg-sand text-charcoal font-semibold transition"
                          >
                            {isCompare ? (
                              <>
                                <LayoutGrid className="w-3 h-3 text-accent" /> Card View
                              </>
                            ) : (
                              <>
                                <Columns2 className="w-3 h-3 text-accent" /> Compare {msg.dishes.length} Options
                              </>
                            )}
                          </button>
                        )}
                      </div>

                      {isCompare ? (
                        <DishComparisonCard
                          dishes={msg.dishes}
                          onAdd={handleAddDish}
                          addingDishId={addingDishId}
                        />
                      ) : (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                          {msg.dishes.map((dish, idx) => (
                            <DishRecommendationCard
                              key={dish.dish_id}
                              dish={dish}
                              index={idx}
                              onAdd={handleAddDish}
                              adding={addingDishId === dish.dish_id}
                            />
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Interactive Meal Plan Cards (Genie Optimizer & Smart Combo Builder) */}
                  {msg.meal_plans && msg.meal_plans.length > 0 && (
                    <div className="w-full max-w-2xl space-y-2.5">
                      {msg.meal_plans.map((plan) => (
                        <MealPlanCard
                          key={plan.plan_id}
                          plan={plan}
                          applying={applyingPlanId === plan.plan_id}
                          onApply={(items) => handleApplyMealPlan(plan.plan_id, items)}
                        />
                      ))}
                    </div>
                  )}

                  {/* Interactive Genie What-If Counterfactual Alternatives Card */}
                  {msg.what_if && msg.what_if.options && msg.what_if.options.length > 0 && (
                    <div className="w-full max-w-2xl">
                      <WhatIfCard
                        whatIf={msg.what_if}
                        busyId={whatIfBusyId}
                        onAuthorizeOption={handleAuthorizeWhatIf}
                      />
                    </div>
                  )}

                  {/* Inline ConfirmLock Order Preview Card */}
                  {msg.preview && (
                    <div className="w-full max-w-lg">
                      <OrderPreviewCard
                        preview={msg.preview}
                        currentCartVersion={cart?.cart_version}
                        currentProfileVersion={profile.version}
                        onConfirm={(cid, isStep2) => handleConfirmPreview(msg.id, cid, isStep2)}
                        onEdit={onOpenCartDrawer}
                        confirming={confirmingId === msg.preview.confirmation_id}
                        stepTwoReady={msg.preview.high_value_step_two_ready}
                        placedOrder={msg.order}
                      />
                    </div>
                  )}

                  {/* Inline Live Order Tracking Card */}
                  {msg.order && (
                    <div className="w-full max-w-lg">
                      <LiveOrderInlineCard
                        order={msg.order}
                        onCancel={handleCancelOrder}
                        cancelling={cancellingId === msg.order.order_id}
                      />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Composer */}
      <div className="p-3 sm:p-4 bg-surface border-t border-borderWarm">
        {actionBanner && (
          <div className="max-w-3xl mx-auto mb-2 rounded-xl bg-amber-50 border border-amber-300 px-3 py-2 text-xs text-amber-950">
            {actionBanner}
          </div>
        )}
        {voiceNote && (
          <div className="max-w-3xl mx-auto mb-2 flex items-center justify-between gap-2 text-[11px] text-stoneMuted px-1">
            <span>{voiceNote}</span>
            {listening && (
              <button
                type="button"
                onClick={cancelVoiceInput}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-red-50 border border-red-200 text-red-700 font-semibold"
              >
                <X className="w-3 h-3" /> Cancel recording
              </button>
            )}
          </div>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage();
          }}
          className="max-w-3xl mx-auto flex items-center gap-2"
        >
          <button
            type="button"
            onClick={() => setVoiceLang((l) => (l === "en-IN" ? "hi-IN" : "en-IN"))}
            title="Switch voice recognition language (English / Hindi)"
            className="hidden sm:inline-flex px-2 py-2.5 rounded-xl border border-borderWarm bg-ivory text-[11px] font-bold text-stoneMuted hover:text-charcoal shrink-0"
          >
            {voiceLang === "hi-IN" ? "HI" : "EN"}
          </button>
          <button
            type="button"
            onClick={toggleVoiceInput}
            aria-label={listening ? "Stop voice input" : "Start voice input"}
            className={`p-2.5 min-w-[44px] min-h-[44px] flex items-center justify-center rounded-xl border transition shrink-0 ${
              listening
                ? "bg-red-50 border-red-300 text-red-600 animate-pulse"
                : "bg-ivory border-borderWarm text-stoneMuted hover:text-charcoal"
            }`}
          >
            {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          </button>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask in English or Hinglish... e.g. 'spicy veg dinner under 300, no peanuts'"
            disabled={streaming}
            className="flex-1 rounded-xl border border-borderWarm bg-ivory px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-accent"
          />
          <button
            type="submit"
            disabled={!input.trim() || streaming}
            aria-label="Send message"
            className="px-4 py-2.5 rounded-xl bg-accent hover:bg-accent-hover disabled:opacity-40 text-white font-semibold text-sm inline-flex items-center gap-1.5 transition shrink-0"
          >
            <Send className="w-4 h-4" />
            <span className="hidden sm:inline">Send</span>
          </button>
        </form>
      </div>
    </div>
  );
}
