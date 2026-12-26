/**
 * Thin API client wrapping fetch with JWT Bearer authentication.
 */

import type {
  AuthResponse,
  Cart,
  ChatMessage,
  ChatReply,
  ChatSessionSummary,
  Dish,
  MenuResponse,
  Order,
  OrderPreview,
  SearchRestaurantsResponse,
  UserProfile,
} from "../types";

type ChatStreamHandlers = {
  onStatus?: (message: string) => void;
  onToolStart?: (toolName: string, args: Record<string, unknown>) => void;
  onToolResult?: (item: { tool_name: string; arguments: Record<string, unknown>; summary: string; status: "success" | "error" | "blocked" }) => void;
  onToken?: (text: string) => void;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isChatReply(value: unknown): value is ChatReply {
  if (!isRecord(value)) return false;
  return (
    typeof value.session_id === "string" &&
    typeof value.reply === "string" &&
    Array.isArray(value.tool_calls) &&
    Array.isArray(value.restaurants)
  );
}

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const TOKEN_KEY = "twiggy_genie_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = body.detail || body.error || body.message || message;
    } catch {
      // keep fallback message
    }
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

export const api = {
  signup(data: {
    name: string;
    email: string;
    password: string;
    city: string;
    diet: string;
    allergens: string[];
    delivery_address?: string;
    default_budget?: number;
  }) {
    return apiRequest<AuthResponse>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  login(email: string, password: string) {
    return apiRequest<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },

  getProfile() {
    return apiRequest<UserProfile>("/api/profile");
  },

  updateProfile(data: Partial<UserProfile>) {
    return apiRequest<UserProfile>("/api/profile", {
      method: "PUT",
      body: JSON.stringify(data),
    });
  },

  searchRestaurants(params: Record<string, string | number | boolean | undefined>) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) {
        query.set(k, String(v));
      }
    });
    return apiRequest<SearchRestaurantsResponse>(`/api/restaurants?${query.toString()}`);
  },

  getMenu(restaurantId: string) {
    return apiRequest<MenuResponse>(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu`);
  },

  getCart() {
    return apiRequest<Cart>("/api/cart");
  },

  addToCart(dishId: string, quantity = 1, clearExistingCart = false) {
    return apiRequest<Cart>("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({
        dish_id: dishId,
        quantity,
        clear_existing_cart: clearExistingCart,
      }),
    });
  },

  updateCartItem(dishId: string, quantity: number) {
    return apiRequest<Cart>(`/api/cart/items/${encodeURIComponent(dishId)}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    });
  },

  removeCartItem(dishId: string) {
    return apiRequest<Cart>(`/api/cart/items/${encodeURIComponent(dishId)}`, {
      method: "DELETE",
    });
  },

  clearCart() {
    return apiRequest<Cart>("/api/cart", { method: "DELETE" });
  },

  previewOrder() {
    return apiRequest<OrderPreview>("/api/orders/preview", { method: "POST" });
  },

  placeOrder(confirmationId: string) {
    return apiRequest<Order>("/api/orders", {
      method: "POST",
      body: JSON.stringify({ confirmation_id: confirmationId }),
    });
  },

  listOrders() {
    return apiRequest<Order[]>("/api/orders");
  },

  trackOrder(orderId: string) {
    return apiRequest<Order>(`/api/orders/${encodeURIComponent(orderId)}`);
  },

  cancelOrder(orderId: string, reason = "Cancelled by user") {
    return apiRequest<{ order_id: string; status: string; cancelled: boolean; message: string; order: Order }>(
      `/api/orders/${encodeURIComponent(orderId)}/cancel`,
      {
        method: "POST",
        body: JSON.stringify({ reason }),
      }
    );
  },

  sendChatMessage(message: string, sessionId?: string | null) {
    return apiRequest<ChatReply>("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message, session_id: sessionId || undefined }),
    });
  },

  async streamChatMessage(
    message: string,
    sessionId: string | null | undefined,
    handlers: ChatStreamHandlers,
  ): Promise<ChatReply> {
    const token = getStoredToken();
    const response = await fetch(`${BASE_URL}/api/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ message, session_id: sessionId || undefined }),
    });

    if (!response.ok) {
      let message = `Request failed (${response.status})`;
      try {
        const body = await response.json();
        message = body.detail || body.error || body.message || message;
      } catch {
        // Keep the HTTP fallback message.
      }
      throw new Error(message);
    }

    if (!response.body) {
      throw new Error("The chat stream is unavailable in this browser.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let result: ChatReply | undefined;

    const handleFrame = (frame: string) => {
      let event = "message";
      const dataLines: string[] = [];
      for (const line of frame.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          event = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trimStart());
        }
      }
      if (dataLines.length === 0) return;

      const data: unknown = JSON.parse(dataLines.join("\n"));
      if (!isRecord(data)) {
        throw new Error("The chat stream returned an invalid event.");
      }
      if (event === "status" && typeof data.message === "string") {
        handlers.onStatus?.(data.message);
      } else if (event === "tool_start" && typeof data.tool_name === "string") {
        handlers.onToolStart?.(
          data.tool_name,
          isRecord(data.arguments) ? data.arguments : {},
        );
      } else if (event === "tool_result" && typeof data.tool_name === "string") {
        handlers.onToolResult?.({
          tool_name: data.tool_name,
          arguments: isRecord(data.arguments) ? data.arguments : {},
          summary: typeof data.summary === "string" ? data.summary : "Completed",
          status:
            data.status === "blocked" || data.status === "error"
              ? data.status
              : "success",
        });
      } else if (event === "token" && typeof data.text === "string") {
        handlers.onToken?.(data.text);
      } else if (event === "complete") {
        if (!isChatReply(data)) {
          throw new Error("The chat stream returned an incomplete response.");
        }
        result = data;
      } else if (event === "error") {
        throw new Error(
          typeof data.message === "string" ? data.message : "The chat stream failed.",
        );
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop() || "";
      frames.forEach(handleFrame);
      if (done) break;
    }
    if (buffer.trim()) handleFrame(buffer);
    if (!result) {
      throw new Error("The chat stream ended before a complete response was received.");
    }
    return result;
  },

  listChatSessions() {
    return apiRequest<ChatSessionSummary[]>("/api/chat/sessions");
  },

  getChatSession(sessionId: string) {
    return apiRequest<{ id: string; title: string; workflow_state: Record<string, unknown>; messages: ChatMessage[] }>(
      `/api/chat/sessions/${encodeURIComponent(sessionId)}`
    );
  },

  streamOrderTracking(
    orderId: string,
    onUpdate: (order: Order) => void,
  ): () => void {
    const controller = new AbortController();
    const token = getStoredToken();

    (async () => {
      try {
        const response = await fetch(
          `${BASE_URL}/api/orders/${encodeURIComponent(orderId)}/stream`,
          {
            method: "GET",
            headers: {
              Accept: "text/event-stream",
              ...(token ? { Authorization: `Bearer ${token}` } : {}),
            },
            signal: controller.signal,
          },
        );
        if (!response.ok || !response.body) return;

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (true) {
          const { value, done } = await reader.read();
          buffer += decoder.decode(value, { stream: !done });
          const frames = buffer.split(/\r?\n\r?\n/);
          buffer = frames.pop() || "";
          for (const frame of frames) {
            const dataLines: string[] = [];
            for (const line of frame.split(/\r?\n/)) {
              if (line.startsWith("data:")) {
                dataLines.push(line.slice(5).trimStart());
              }
            }
            if (dataLines.length > 0) {
              try {
                const parsed = JSON.parse(dataLines.join("\n")) as Order;
                if (parsed && parsed.order_id) {
                  onUpdate(parsed);
                }
              } catch {
                // ignore malformed keepalive
              }
            }
          }
          if (done) break;
        }
      } catch {
        // aborted or disconnected
      }
    })();

    return () => controller.abort();
  },

  getContextSuggestion() {
    return apiRequest<{
      city: string;
      meal_slot: string;
      weather: { temperature_c: number; condition: string } | null;
      recommended_cuisine: string;
      reason: string;
      suggested_prompt: string;
    }>("/api/restaurants/suggestions/context");
  },

  createGroupOrder(restaurantId: string) {
    return apiRequest<{
      share_code: string;
      restaurant_id: string;
      restaurant_name: string;
    }>("/api/group-orders", {
      method: "POST",
      body: JSON.stringify({ restaurant_id: restaurantId }),
    });
  },

  getGroupOrder(shareCode: string) {
    return apiRequest<{
      share_code: string;
      host_user_id: number;
      host_name: string;
      restaurant_id: string;
      restaurant_name: string;
      status: string;
      participants: string[];
      items: {
        id: number;
        participant_name: string;
        dish_id: string;
        dish_name: string;
        unit_price: number;
        quantity: number;
        line_total: number;
      }[];
      subtotal: number;
      delivery_fee: number;
      tax: number;
      total_amount: number;
    }>(`/api/group-orders/${encodeURIComponent(shareCode)}`);
  },

  getGroupOrderMenu(shareCode: string) {
    return apiRequest<Dish[]>(`/api/group-orders/${encodeURIComponent(shareCode)}/menu`);
  },

  addGroupItem(shareCode: string, participantName: string, dishId: string, quantity = 1) {
    return apiRequest(`/api/group-orders/${encodeURIComponent(shareCode)}/items`, {
      method: "POST",
      body: JSON.stringify({
        participant_name: participantName,
        dish_id: dishId,
        quantity,
      }),
    });
  },

  updateGroupItem(shareCode: string, itemId: number, quantity: number) {
    return apiRequest(`/api/group-orders/${encodeURIComponent(shareCode)}/items/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    });
  },

  removeGroupItem(shareCode: string, itemId: number) {
    return apiRequest(`/api/group-orders/${encodeURIComponent(shareCode)}/items/${itemId}`, {
      method: "DELETE",
    });
  },

  importGroupOrder(shareCode: string) {
    return apiRequest<{ group: unknown; cart: Cart }>(
      `/api/group-orders/${encodeURIComponent(shareCode)}/import`,
      { method: "POST" },
    );
  },
};
