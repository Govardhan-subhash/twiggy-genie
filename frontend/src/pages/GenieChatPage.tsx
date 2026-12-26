import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Clock3,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CloudSun,
  Flame,
  Leaf,
  Mic,
  MicOff,
  Plus,
  Send,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Star,
  Store,
  UtensilsCrossed,
  UserRound,
  Volume2,
  VolumeX,
  Wallet,
  Wrench,
  XCircle,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import type { Cart, ChatMessage, ChatReply, ChatSessionSummary, Order, OrderPreview, RestaurantSummary, ToolTraceItem } from "../types";
import { DietBadge, DishArtwork, EmptyGenieHero, HighValueBanner, SpiceBadge } from "../components/Badges";

const QUICK_PROMPTS = [
  { label: "Spicy lunch", prompt: "Suggest spicy lunch", icon: Flame },
  { label: "Vegetarian picks", prompt: "Show me vegetarian meals", icon: Leaf },
  { label: "Under ₹200", prompt: "Suggest food under ₹200", icon: Wallet },
  { label: "Chicken biryani", prompt: "I want chicken biryani", icon: UtensilsCrossed },
  { label: "Something sweet", prompt: "Suggest something sweet", icon: Sparkles },
  { label: "Restaurants nearby", prompt: "Show open restaurants in my city", icon: Store },
  { label: "Show my cart", prompt: "Show my cart", icon: ShoppingBag },
];

const DIET_LABELS: Record<string, string> = {
  veg: "vegetarian",
  jain: "Jain",
  eggetarian: "eggetarian",
  nonveg: "non-vegetarian",
};

function ToolTraceCard({ tools }: { tools: ToolTraceItem[] }) {
  const [open, setOpen] = useState(false);
  if (!tools || tools.length === 0) return null;
  return (
    <div className="mt-2 rounded-xl border border-stone-200 bg-stone-50/90 overflow-hidden text-xs">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-3 py-2 text-stone-600 hover:bg-stone-100 font-medium cursor-pointer"
      >
        <span className="inline-flex items-center gap-1.5">
          <Wrench className="w-3.5 h-3.5 text-orange-600" />
          Tool activity ({tools.length})
        </span>
        {open ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
      </button>
      {open && (
        <div className="divide-y divide-stone-200/70 border-t border-stone-200">
          {tools.map((t, idx) => (
            <div key={idx} className="px-3 py-2 flex items-start gap-2">
              <span
                className={`mt-0.5 w-2 h-2 rounded-full shrink-0 ${
                  t.status === "success"
                    ? "bg-emerald-500"
                    : t.status === "blocked"
                    ? "bg-amber-500"
                    : "bg-red-500"
                }`}
              />
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <code className="font-mono text-[11px] font-semibold text-stone-900 bg-white px-1.5 py-0.5 rounded border border-stone-200">
                    {t.tool_name}
                  </code>
                  <span
                    className={`text-[10px] font-semibold uppercase ${
                      t.status === "success"
                        ? "text-emerald-700"
                        : t.status === "blocked"
                        ? "text-amber-700"
                        : "text-red-700"
                    }`}
                  >
                    {t.status}
                  </span>
                </div>
                <p className="text-stone-600 mt-0.5">{t.summary}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function renderInlineMarkdown(text: string): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={index} className="rounded bg-stone-100 px-1 py-0.5 text-[0.9em]">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={index}>{part}</React.Fragment>;
  });
}

function AssistantMessageContent({ content }: { content: string }) {
  return (
    <div className="space-y-2">
      {content.split(/\n{2,}/).map((block, blockIndex) => {
        const lines = block.split("\n");
        const isList = lines.length > 0 && lines.every((line) => /^\s*[-*]\s+/.test(line));
        if (isList) {
          return (
            <ul key={blockIndex} className="space-y-1.5 pl-4 list-disc marker:text-orange-500">
              {lines.map((line, lineIndex) => (
                <li key={lineIndex}>{renderInlineMarkdown(line.replace(/^\s*[-*]\s+/, ""))}</li>
              ))}
            </ul>
          );
        }
        return (
          <p key={blockIndex}>
            {lines.map((line, lineIndex) => (
              <React.Fragment key={lineIndex}>
                {lineIndex > 0 && <br />}
                {renderInlineMarkdown(line)}
              </React.Fragment>
            ))}
          </p>
        );
      })}
    </div>
  );
}

export default function GenieChatPage({
  onCartUpdated,
}: {
  onCartUpdated: () => Promise<void>;
}) {
  const navigate = useNavigate();
  const { user } = useAuth();
  const sessionStorageKey = `twiggy_genie_chat_session_${user?.user_id ?? "anon"}`;
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [cart, setCart] = useState<Cart | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [aiProvider, setAiProvider] = useState<string | null>(null);
  const [dietaryConfirmation, setDietaryConfirmation] = useState<ChatReply["dietary_confirmation"]>(null);
  const [error, setError] = useState("");
  const [highValueConfirmed, setHighValueConfirmed] = useState(false);
  const [activeAssistantId, setActiveAssistantId] = useState<number | null>(null);
  const [streamStatus, setStreamStatus] = useState("");
  const [trackedOrder, setTrackedOrder] = useState<Order | null>(null);
  const [listening, setListening] = useState(false);
  const [voiceReply, setVoiceReply] = useState(false);
  const [contextHint, setContextHint] = useState<{ reason: string; suggested_prompt: string } | null>(null);
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const endRef = useRef<HTMLDivElement | null>(null);

  const refreshCart = async () => {
    try {
      const c = await api.getCart();
      setCart(c);
      await onCartUpdated();
    } catch {
      // handled elsewhere
    }
  };

  useEffect(() => {
    void refreshCart();
    void api
      .getContextSuggestion()
      .then((res) => setContextHint({ reason: res.reason, suggested_prompt: res.suggested_prompt }))
      .catch(() => {});
  }, []);

  const loadSessionById = async (targetId: string) => {
    const detail = await api.getChatSession(targetId);
    setSessionId(detail.id);
    localStorage.setItem(sessionStorageKey, detail.id);
    setMessages(detail.messages || []);
    setDietaryConfirmation(null);
    const ws = detail.workflow_state || {};
    setRestaurants(Array.isArray(ws.last_restaurants) ? (ws.last_restaurants as RestaurantSummary[]) : []);
    if (ws.pending_confirmation_id && ws.pending_preview) {
      setPreview(ws.pending_preview as OrderPreview);
    } else {
      setPreview(null);
    }
    if (typeof ws.last_order_id === "string" && ws.last_order_id) {
      try {
        const ord = await api.trackOrder(ws.last_order_id);
        setTrackedOrder(ord);
      } catch {
        setTrackedOrder(null);
      }
    } else {
      setTrackedOrder(null);
    }
  };

  useEffect(() => {
    let cancelled = false;
    const restoreSession = async () => {
      try {
        const list = await api.listChatSessions();
        if (!cancelled) setSessions(list);
        let targetId = localStorage.getItem(sessionStorageKey);
        if (!targetId && list.length > 0) {
          targetId = list[0].id;
        }
        if (!targetId || cancelled) return;
        await loadSessionById(targetId);
      } catch {
        localStorage.removeItem(sessionStorageKey);
      }
    };
    void restoreSession();
    return () => {
      cancelled = true;
    };
  }, [sessionStorageKey]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending, trackedOrder]);

  useEffect(() => {
    if (!trackedOrder) return;
    if (trackedOrder.status === "DELIVERED" || trackedOrder.status === "CANCELLED") return;
    return api.streamOrderTracking(trackedOrder.order_id, (updated) => {
      setTrackedOrder(updated);
    });
  }, [trackedOrder?.order_id, trackedOrder?.status]);

  const sendMessage = async (textOverride?: string, displayOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;
    const displayContent = (displayOverride ?? text).trim();
    setError("");
    setInput("");
    setSending(true);

    const assistantId = Date.now() + 1;
    const optimisticUserMsg: ChatMessage = {
      id: Date.now(),
      role: "user",
      content: displayContent,
      tool_calls: [],
      preview_data: null,
      created_at: new Date().toISOString(),
    };
    const optimisticAssistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      tool_calls: [],
      preview_data: null,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUserMsg, optimisticAssistantMsg]);
    setActiveAssistantId(assistantId);
    setStreamStatus("Checking your request and live menus...");

    try {
      const reply = await api.streamChatMessage(text, sessionId, {
        onStatus: setStreamStatus,
        onToolStart: (toolName) => {
          setStreamStatus(`Running MCP tool: ${toolName}...`);
        },
        onToolResult: (toolItem) => {
          setMessages((prev) =>
            prev.map((message) =>
              message.id === assistantId
                ? { ...message, tool_calls: [...message.tool_calls, toolItem] }
                : message,
            ),
          );
        },
        onToken: (chunk) => {
          setStreamStatus("Writing your reply...");
          setMessages((prev) =>
            prev.map((message) =>
              message.id === assistantId
                ? { ...message, content: message.content + chunk }
                : message,
            ),
          );
        },
      });
      setSessionId(reply.session_id);
      localStorage.setItem(sessionStorageKey, reply.session_id);
      void api.listChatSessions().then(setSessions).catch(() => {});
      setAiProvider(reply.ai_provider);
      setDietaryConfirmation(reply.dietary_confirmation);
      setRestaurants(reply.restaurants || []);
      if (reply.cart) {
        setCart(reply.cart);
        await onCartUpdated();
      } else {
        await refreshCart();
      }

      if (reply.preview) {
        setPreview(reply.preview);
        setHighValueConfirmed(false);
      } else if (!reply.pending_approval) {
        setPreview(null);
      }

      setMessages((prev) =>
        prev.map((message) =>
          message.id === assistantId
            ? {
                ...message,
                content: reply.reply,
                tool_calls: reply.tool_calls || [],
                preview_data: reply.preview,
              }
            : message,
        ),
      );

      if (reply.order) {
        setPreview(null);
        setTrackedOrder(reply.order);
      }
      if (voiceReply && typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(reply.reply.replace(/[*_`#]/g, ""));
        utter.lang = "en-IN";
        window.speechSynthesis.speak(utter);
      }
    } catch (err) {
      setMessages((prev) => prev.filter((message) => message.id !== assistantId));
      setError(err instanceof Error ? err.message : "Failed to reach Genie assistant.");
    } finally {
      setActiveAssistantId(null);
      setStreamStatus("");
      setSending(false);
    }
  };

  const handleConfirmApproval = async () => {
    if (!preview) return;
    if (preview.high_value_approval_required && !highValueConfirmed) return;
    if (preview.high_value_approval_required) {
      await sendMessage("Confirm high-value order — yes, place the order");
    } else {
      await sendMessage("Yes, place the order");
    }
  };

  const handleCancelPreview = async () => {
    await sendMessage("Actually, I changed my mind. Cancel the preview.");
  };

  const handleStartNewChat = () => {
    localStorage.removeItem(sessionStorageKey);
    setSessionId(null);
    setMessages([]);
    setRestaurants([]);
    setDietaryConfirmation(null);
    setPreview(null);
    setTrackedOrder(null);
    setError("");
  };

  const handleQuickAdd = async (dishId: string, dishName: string) => {
    await sendMessage(`Add ${dishId} to cart`, `Add ${dishName} to cart`);
  };

  const handleGeneratePreview = async () => {
    await sendMessage("Preview my order");
  };

  const handleVoiceInput = () => {
    type SpeechRecCtor = new () => {
      lang: string;
      interimResults: boolean;
      maxAlternatives: number;
      onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
      onerror: (() => void) | null;
      onend: (() => void) | null;
      start: () => void;
    };
    const w = window as unknown as { SpeechRecognition?: SpeechRecCtor; webkitSpeechRecognition?: SpeechRecCtor };
    const SpeechRec = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SpeechRec) {
      setError("Voice recognition is not supported in this browser. Try Chrome or Edge.");
      return;
    }
    const recognition = new SpeechRec();
    recognition.lang = "en-IN";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    setListening(true);
    setError("");
    recognition.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || "";
      if (transcript.trim()) {
        setInput((prev) => (prev.trim() ? `${prev.trim()} ${transcript.trim()}` : transcript.trim()));
      }
    };
    recognition.onerror = () => {
      setListening(false);
      setError("Could not capture voice input. Please check microphone permissions.");
    };
    recognition.onend = () => setListening(false);
    recognition.start();
  };

  return (
    <div className="page-enter grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      {/* LEFT PANEL: Chat Conversation */}
      <section className="surface-card chat-panel lg:col-span-8 flex flex-col min-h-[600px] lg:h-[calc(100vh-120px)]">
        <div className="chat-topbar px-5 py-3.5 border-b border-stone-200 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="brand-mark w-9 h-9 rounded-xl bg-gradient-to-br from-orange-500 to-amber-500 text-white flex items-center justify-center">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <h1 className="font-bold text-sm text-stone-900">Twiggy Genie Assistant</h1>
              <p className="text-[11px] text-stone-500 flex items-center gap-1.5 flex-wrap">
                <span className={`w-1.5 h-1.5 rounded-full ${sending ? "bg-amber-500 animate-pulse" : "bg-emerald-500"}`} />
                LangGraph workflow · Live MCP Streamable HTTP tools
                {aiProvider && (
                  <span className="ml-1.5 px-1.5 py-0.5 rounded bg-stone-100 text-stone-600 font-medium">
                    {aiProvider === "gemini"
                      ? "Gemini AI"
                      : aiProvider === "groq_fallback"
                      ? "Groq Fallback"
                      : "Deterministic Parser"}
                  </span>
                )}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                if (voiceReply && "speechSynthesis" in window) window.speechSynthesis.cancel();
                setVoiceReply(!voiceReply);
              }}
              className={`inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1.5 rounded-lg cursor-pointer ${
                voiceReply ? "bg-orange-100 text-orange-700" : "text-stone-600 hover:bg-stone-100"
              }`}
              title="Toggle voice replies (Speech-out)"
            >
              {voiceReply ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
              <span className="hidden sm:inline">{voiceReply ? "Voice On" : "Voice Off"}</span>
            </button>
            {sessions.length > 0 && (
              <select
                value={sessionId || ""}
                onChange={(e) => {
                  const id = e.target.value;
                  if (id) void loadSessionById(id);
                }}
                disabled={sending}
                aria-label="Past chat sessions"
                className="max-w-[140px] sm:max-w-[180px] text-xs font-medium text-stone-700 bg-stone-50 border border-stone-200 rounded-lg px-2 py-1.5 cursor-pointer"
              >
                <option value="" disabled>
                  History ({sessions.length})
                </option>
                {sessions.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              onClick={handleStartNewChat}
              disabled={sending}
              className="text-xs font-semibold text-stone-600 hover:text-orange-600 px-3 py-1.5 rounded-lg hover:bg-orange-50 disabled:opacity-50 cursor-pointer"
            >
              New chat
            </button>
          </div>
        </div>

        {contextHint && (
          <div className="px-5 py-2 border-b border-amber-100 bg-amber-50/70 flex items-center justify-between gap-2 flex-wrap">
            <button
              type="button"
              onClick={() => void sendMessage(contextHint.suggested_prompt)}
              disabled={sending}
              className="flex items-center gap-2 text-xs text-amber-900 hover:text-orange-700 font-medium cursor-pointer text-left"
            >
              <CloudSun className="w-4 h-4 text-amber-600 shrink-0" />
              <span>{contextHint.reason}</span>
              <span className="ml-1 px-2 py-0.5 rounded-full bg-white border border-amber-200 text-[11px] font-semibold text-orange-700 shrink-0">
                Try it
              </span>
            </button>
          </div>
        )}

        <div className="chat-transcript flex-1 overflow-y-auto px-5 py-4 space-y-4">
          {messages.length === 0 ? (
            <div>
              <EmptyGenieHero onExplore={() => navigate("/restaurants")} />
              <div className="quick-prompts mt-4">
                {QUICK_PROMPTS.map(({ label, prompt, icon: Icon }) => (
                  <button
                    key={label}
                    type="button"
                    onClick={() => void sendMessage(prompt)}
                    className="suggestion-chip"
                  >
                    <Icon className="w-3.5 h-3.5" />
                    {label}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`chat-message-row ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                {msg.role === "assistant" && (
                  <span className="message-avatar assistant-avatar" aria-label="Genie">
                    <Sparkles className="w-4 h-4" />
                  </span>
                )}
                <div
                  className={`chat-bubble rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    msg.role === "user"
                      ? "user-bubble bg-orange-600 text-white rounded-br-sm whitespace-pre-wrap"
                      : "assistant-bubble border border-stone-200 bg-white text-stone-800 shadow-sm rounded-bl-sm"
                  }`}
                >
                  {msg.role === "user" ? (
                    msg.content
                  ) : msg.content ? (
                    <>
                      <AssistantMessageContent content={msg.content} />
                      {sending && activeAssistantId === msg.id && (
                        <span className="ml-0.5 inline-block h-4 w-1 animate-pulse rounded-full bg-orange-500 align-middle" />
                      )}
                    </>
                  ) : (
                    <div className="flex items-center gap-2 text-stone-500">
                      <span className="flex gap-1">
                        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-orange-500 [animation-delay:-0.2s]" />
                        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-orange-500 [animation-delay:-0.1s]" />
                        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-orange-500" />
                      </span>
                      <span>{streamStatus}</span>
                    </div>
                  )}
                </div>
                {msg.role === "user" && (
                  <span className="message-avatar user-avatar" aria-label="You">
                    <UserRound className="w-4 h-4" />
                  </span>
                )}
                {msg.role === "assistant" && msg.tool_calls.length > 0 && (
                  <div className="message-tools w-full">
                    <ToolTraceCard tools={msg.tool_calls} />
                  </div>
                )}
              </div>
            ))
          )}

          {dietaryConfirmation && !sending && (
            <div className="dietary-confirmation alert-enter mx-auto max-w-lg rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm">
              <p className="flex items-center gap-2 font-semibold text-stone-900">
                <Leaf className="w-4 h-4 text-emerald-700" />
                One quick check
              </p>
              <p className="mt-1 text-stone-700">
                Your saved preference is{" "}
                <strong>{DIET_LABELS[dietaryConfirmation.saved_diet] || dietaryConfirmation.saved_diet}</strong>,
                but you asked for{" "}
                <strong>{DIET_LABELS[dietaryConfirmation.requested_diet] || dietaryConfirmation.requested_diet}</strong>{" "}
                options. If you add one, this choice applies to this cart only; your saved preference will not change.
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => void sendMessage("Yes, continue")}
                  className="primary-action rounded-xl px-4 py-2.5 text-xs font-semibold text-white cursor-pointer"
                >
                  Yes, show {DIET_LABELS[dietaryConfirmation.requested_diet] || "requested"} options
                </button>
                <button
                  type="button"
                  onClick={() => void sendMessage("No, keep my saved preference")}
                  className="rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-xs font-semibold text-stone-700 hover:bg-stone-100 cursor-pointer"
                >
                  No, keep {DIET_LABELS[dietaryConfirmation.saved_diet] || "my saved preference"}
                </button>
              </div>
            </div>
          )}

          {/* Inline Dish Suggestions from last search */}
          {restaurants.length > 0 && !sending && (
            <div className="pt-2 space-y-2">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                Top picks
              </p>
              <div className="recommendation-grid">
                {restaurants.slice(0, 4).flatMap((r) =>
                  (r.matching_dishes || []).slice(0, 1).map((d) => (
                    <div
                      key={d.id}
                      className="food-card recommendation-card flex items-start gap-2.5"
                    >
                      <DishArtwork vegType={d.veg_type} className="recommendation-art" />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-start justify-between gap-1.5">
                          <p className="font-semibold text-xs text-stone-900 line-clamp-2">{d.name}</p>
                          <span className="shrink-0 text-xs font-extrabold text-stone-900">₹{d.price.toFixed(0)}</span>
                        </div>
                        <p className="text-[11px] text-stone-500 truncate">{r.name} · {r.cuisine}</p>
                        <div className="flex items-center gap-1.5 mt-1.5 flex-wrap">
                          <DietBadge vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                          <SpiceBadge level={d.spice_level} />
                        </div>
                        <div className="recommendation-meta">
                          <span className="inline-flex items-center gap-1 text-amber-700">
                            <Star className="w-3 h-3 fill-amber-500" />
                            {d.rating.toFixed(1)}
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <Clock3 className="w-3 h-3" />
                            {d.prep_minutes} min
                          </span>
                          <span className={r.available_now ? "text-emerald-700" : "text-stone-500"}>
                            {r.available_now ? "Available" : r.availability_reason || "Unavailable"}
                          </span>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => void handleQuickAdd(d.id, d.name)}
                        className="primary-action add-dish-action shrink-0 p-2 rounded-xl text-white cursor-pointer"
                        title={`Add ${d.name} via MCP`}
                        aria-label={`Add ${d.name} to cart`}
                      >
                        <Plus className="w-4 h-4" />
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {error && (
            <div className="alert-enter p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>
          )}
          {trackedOrder && (
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs space-y-2">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="font-bold text-stone-900">
                  Live Order Tracking · <span className="font-mono">{trackedOrder.order_id}</span>
                </span>
                <span className="px-2 py-0.5 rounded-full bg-emerald-600 text-white font-semibold">
                  {trackedOrder.status.replace(/_/g, " ")}
                </span>
              </div>
              <p className="text-stone-600">
                {trackedOrder.restaurant_name} · Total ₹{trackedOrder.total_amount.toFixed(2)}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {trackedOrder.status_history.map((step) => (
                  <span
                    key={step.status}
                    className={`px-2 py-0.5 rounded-full border text-[11px] font-medium ${
                      step.reached
                        ? "bg-emerald-100 text-emerald-800 border-emerald-300"
                        : "bg-white text-stone-400 border-stone-200"
                    }`}
                  >
                    {step.status.replace(/_/g, " ")}
                  </span>
                ))}
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        {listening && (
          <div className="px-4 py-2 border-t border-red-200 bg-red-50/80 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 text-xs font-semibold text-red-700">
              <div className="flex items-center gap-1 h-4" aria-hidden="true">
                <span className="voice-wave-bar" />
                <span className="voice-wave-bar" />
                <span className="voice-wave-bar" />
                <span className="voice-wave-bar" />
              </div>
              <span>Listening... Speak your order in English or Hinglish</span>
            </div>
            <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-ping" />
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendMessage();
          }}
          className="chat-composer p-3.5 border-t border-stone-200 flex items-center gap-2.5"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask Genie for spicy veg under ₹300, make it two, preview my order..."
            disabled={sending}
            className="form-control flex-1 px-4 py-2.5 text-sm"
          />
          <button
            type="button"
            onClick={handleVoiceInput}
            disabled={sending || listening}
            title="Speak your order (Voice input)"
            className={`p-2.5 rounded-xl border text-xs font-semibold cursor-pointer ${
              listening
                ? "bg-red-50 border-red-300 text-red-600 animate-pulse"
                : "border-stone-200 text-stone-600 hover:bg-stone-100"
            }`}
          >
            {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          </button>
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="primary-action inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl text-white text-sm font-semibold disabled:opacity-50 cursor-pointer"
          >
            <Send className="w-4 h-4" />
            Send
          </button>
        </form>
      </section>

      {/* RIGHT PANEL: Live Cart & Explicit Order Approval */}
      <aside className="lg:col-span-4 space-y-4">
        <div className="surface-card live-cart-panel p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-stone-900 flex items-center gap-2">
              <ShoppingBag className="w-4 h-4 text-orange-600" />
              Live Cart
            </h2>
            {cart && cart.item_count > 0 && (
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-orange-100 text-orange-700">
                {cart.item_count} item{cart.item_count > 1 ? "s" : ""}
              </span>
            )}
          </div>

          {!cart || cart.items.length === 0 ? (
            <p className="empty-state text-xs text-stone-500 py-4 text-center">
              Your cart is empty. Ask Genie to search or add a dish to get started.
            </p>
          ) : (
            <>
              <div className="text-xs bg-stone-50/90 border border-stone-100 rounded-xl px-3 py-2.5 flex items-center justify-between">
                <span className="font-semibold text-stone-800">{cart.restaurant_name}</span>
                <span className="text-stone-500">v{cart.cart_version}</span>
              </div>
              {cart.dietary_override && (
                <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                  This cart uses your one-time {DIET_LABELS[cart.dietary_override] || cart.dietary_override} choice. Your saved preference is unchanged.
                </p>
              )}

              <div className="space-y-2.5 max-h-52 overflow-y-auto pr-1">
                {cart.items.map((item) => (
                  <div key={item.dish_id} className="flex items-center justify-between text-xs gap-2">
                    <div className="min-w-0">
                      <p className="font-medium text-stone-900 truncate">
                        {item.quantity}x {item.dish_name}
                      </p>
                      <p className="text-stone-400">₹{item.unit_price.toFixed(0)} each</p>
                    </div>
                    <span className="font-semibold text-stone-900 shrink-0">
                      ₹{item.line_total.toFixed(0)}
                    </span>
                  </div>
                ))}
              </div>

              <div className="border-t border-stone-100 pt-3 space-y-1.5 text-xs">
                <div className="flex justify-between text-stone-600">
                  <span>Subtotal</span>
                  <span>₹{cart.subtotal.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-stone-600">
                  <span>Delivery</span>
                  <span>₹{cart.delivery_fee.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-stone-600">
                  <span>Tax (5%)</span>
                  <span>₹{cart.tax.toFixed(2)}</span>
                </div>
                <div className="flex justify-between font-bold text-sm text-stone-900 pt-1.5 border-t border-stone-200">
                  <span>Total</span>
                  <span>₹{cart.total_amount.toFixed(2)}</span>
                </div>
              </div>

              {cart.eta_note && (
                <p className="text-[11px] text-stone-500 bg-stone-50 p-2 rounded-lg">{cart.eta_note}</p>
              )}

              {!preview && (
                <button
                  type="button"
                  onClick={() => void handleGeneratePreview()}
                  disabled={sending}
                  className="primary-action w-full py-2.5 rounded-xl text-white text-xs font-semibold disabled:opacity-50 cursor-pointer"
                >
                  Preview Order (No Charge Yet)
                </button>
              )}
            </>
          )}
        </div>

        {/* Explicit Human Approval Card */}
        {preview && (
          <div className="surface-card approval-card alert-enter p-5 space-y-3">
            <div className="flex items-center gap-2 text-emerald-700">
              <ShieldCheck className="w-5 h-5" />
              <h3 className="font-bold text-sm">Approval Required Before Ordering</h3>
            </div>
            <p className="text-xs text-stone-600">
              Review the backend-validated preview. Nothing is placed until you explicitly confirm.
            </p>
            <div className="text-[11px] font-mono bg-stone-50 border border-stone-200 rounded-lg px-2.5 py-1.5 text-stone-700">
              Confirmation: {preview.confirmation_id}
            </div>
            <div className="text-xs flex justify-between font-bold text-stone-900">
              <span>Final Total</span>
              <span>₹{preview.total_amount.toFixed(2)}</span>
            </div>

            {preview.high_value_approval_required && (
              <>
                <HighValueBanner message={preview.high_value_message} />
                <label className="flex items-start gap-2 text-xs text-stone-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={highValueConfirmed}
                    onChange={(e) => setHighValueConfirmed(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>I have verified all items and approve this order over ₹2,000.</span>
                </label>
              </>
            )}

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void handleConfirmApproval()}
                disabled={sending || (preview.high_value_approval_required && !highValueConfirmed)}
                className="confirm-action flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-50 cursor-pointer"
              >
                <CheckCircle2 className="w-4 h-4" />
                Confirm & Place
              </button>
              <button
                type="button"
                onClick={() => void handleCancelPreview()}
                disabled={sending}
                className="inline-flex items-center justify-center gap-1 px-3 py-2.5 rounded-xl border border-stone-300 text-stone-700 hover:bg-stone-50 text-xs font-semibold cursor-pointer"
              >
                <XCircle className="w-4 h-4" />
                Cancel
              </button>
            </div>
          </div>
        )}

        <div className="safety-card alert-enter bg-amber-50/75 border border-amber-200 rounded-2xl p-4 text-[11px] text-amber-900 space-y-1">
          <p className="font-semibold flex items-center gap-1.5">
            <ShieldAlert className="w-3.5 h-3.5 text-amber-600" />
            Safety Guarantees Active
          </p>
          <p>
            Diet rules, allergen exclusions, restaurant status, totals, and one-time confirmation IDs are enforced on the backend — never trusted to AI output alone.
          </p>
          <button
            type="button"
            onClick={() => navigate("/orders")}
            className="text-orange-700 font-semibold hover:underline pt-1 cursor-pointer"
          >
            Track existing orders →
          </button>
        </div>
      </aside>
    </div>
  );
}
