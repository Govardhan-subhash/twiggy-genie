import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Check, Copy, Minus, Plus, ShoppingBag, Trash2, Users } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import type { Dish } from "../types";
import { DietBadge, LoadingSpinner } from "../components/Badges";

export default function GroupOrderPage({
  onCartUpdated,
}: {
  onCartUpdated: () => Promise<void>;
}) {
  const { shareCode = "" } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [group, setGroup] = useState<Awaited<ReturnType<typeof api.getGroupOrder>> | null>(null);
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);
  const [participantName, setParticipantName] = useState(user?.name || "");
  const [dishIdInput, setDishIdInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  const loadGroup = async () => {
    try {
      const data = await api.getGroupOrder(shareCode);
      setGroup(data);
      if (menuDishes.length === 0) {
        try {
          const dishes = await api.getGroupOrderMenu(shareCode);
          setMenuDishes(dishes);
        } catch {
          // fallback to manual dish ID input if menu unavailable
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Group order not found.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadGroup();
    const timer = window.setInterval(() => void loadGroup(), 8000);
    return () => window.clearInterval(timer);
  }, [shareCode]);

  const handleCopyLink = async () => {
    await navigator.clipboard.writeText(window.location.href);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  const handleAddItem = async (dishId: string) => {
    if (!participantName.trim()) {
      setError("Please enter your name first.");
      return;
    }
    setWorking(true);
    setError("");
    try {
      await api.addGroupItem(shareCode, participantName.trim(), dishId, 1);
      setDishIdInput("");
      await loadGroup();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add item.");
    } finally {
      setWorking(false);
    }
  };

  const handleUpdateItemQty = async (itemId: number, qty: number) => {
    setWorking(true);
    setError("");
    try {
      await api.updateGroupItem(shareCode, itemId, qty);
      await loadGroup();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update item.");
    } finally {
      setWorking(false);
    }
  };

  const handleImportToCart = async () => {
    setWorking(true);
    setError("");
    try {
      await api.importGroupOrder(shareCode);
      await onCartUpdated();
      navigate("/cart");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import group order.");
    } finally {
      setWorking(false);
    }
  };

  if (loading) return <LoadingSpinner label="Loading shared group order..." />;
  if (!group) {
    return (
      <div className="max-w-xl mx-auto bg-white rounded-2xl border border-stone-200 p-8 text-center">
        <p className="text-red-600 font-semibold">{error || "Group order not found."}</p>
      </div>
    );
  }

  const isHost = user?.user_id === group.host_user_id;

  return (
    <div className="max-w-4xl mx-auto space-y-5">
      <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm flex items-start justify-between gap-4 flex-wrap">
        <div>
          <div className="flex items-center gap-2">
            <Users className="w-5 h-5 text-orange-600" />
            <h1 className="text-xl font-bold text-stone-900">Group Order · {group.restaurant_name}</h1>
            <span className="font-mono text-xs px-2 py-0.5 rounded bg-orange-50 text-orange-700 border border-orange-200">
              {group.share_code}
            </span>
          </div>
          <p className="text-xs text-stone-500 mt-1">
            Hosted by <strong>{group.host_name}</strong> · Status: <strong>{group.status}</strong> ·{" "}
            {group.participants.length} participant(s)
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleCopyLink()}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-stone-200 bg-stone-50 hover:bg-stone-100 text-xs font-semibold text-stone-700 cursor-pointer"
        >
          {copied ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
          {copied ? "Link copied!" : "Copy share link"}
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm">{error}</div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
        <div className="lg:col-span-3 bg-white rounded-2xl border border-stone-200 p-5 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-stone-700 mb-1">Your Name</label>
            <input
              type="text"
              value={participantName}
              onChange={(e) => setParticipantName(e.target.value)}
              placeholder="e.g. Rohan"
              className="w-full px-3 py-2 rounded-lg border border-stone-300 text-sm"
            />
          </div>

          {menuDishes.length > 0 ? (
            <div className="space-y-2 max-h-96 overflow-y-auto pr-1">
              <p className="text-xs font-semibold text-stone-500 uppercase">Menu ({group.restaurant_name})</p>
              {menuDishes.map((d) => (
                <div key={d.id} className="p-3 rounded-xl border border-stone-200 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-sm text-stone-900 truncate">{d.name}</span>
                      <DietBadge vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                    </div>
                    <p className="text-xs text-stone-500">₹{d.price.toFixed(0)} · {d.id}</p>
                  </div>
                  <button
                    type="button"
                    disabled={working || group.status !== "OPEN"}
                    onClick={() => void handleAddItem(d.id)}
                    className="shrink-0 inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-orange-600 hover:bg-orange-700 text-white text-xs font-semibold disabled:opacity-50 cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Add
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex gap-2">
              <input
                type="text"
                value={dishIdInput}
                onChange={(e) => setDishIdInput(e.target.value)}
                placeholder="Dish ID (e.g. D0001)"
                className="flex-1 px-3 py-2 rounded-lg border border-stone-300 text-sm"
              />
              <button
                type="button"
                disabled={working || !dishIdInput.trim() || group.status !== "OPEN"}
                onClick={() => void handleAddItem(dishIdInput.trim())}
                className="px-4 py-2 rounded-lg bg-orange-600 text-white text-xs font-semibold cursor-pointer"
              >
                Add dish
              </button>
            </div>
          )}
        </div>

        <div className="lg:col-span-2 bg-white rounded-2xl border border-stone-200 p-5 space-y-4 h-fit">
          <h2 className="font-bold text-stone-900 flex items-center gap-2">
            <ShoppingBag className="w-4 h-4 text-orange-600" />
            Group Cart ({group.items.length})
          </h2>

          {group.items.length === 0 ? (
            <p className="text-xs text-stone-500 py-4 text-center border border-dashed border-stone-200 rounded-xl">
              No items yet. Share this link with friends so they can add their dishes!
            </p>
          ) : (
            <div className="space-y-2 text-xs">
              {group.items.map((item) => (
                <div key={item.id} className="flex items-center justify-between gap-2 py-2 border-b border-stone-100">
                  <div className="min-w-0">
                    <p className="font-medium text-stone-900 truncate">
                      {item.quantity}x {item.dish_name}
                    </p>
                    <p className="text-[11px] text-orange-700">Added by {item.participant_name}</p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {group.status === "OPEN" && (
                      <div className="flex items-center border border-stone-200 rounded-lg overflow-hidden">
                        <button
                          type="button"
                          disabled={working}
                          onClick={() => void handleUpdateItemQty(item.id, item.quantity - 1)}
                          className="p-1 hover:bg-stone-100 cursor-pointer"
                          aria-label="Decrease quantity"
                        >
                          <Minus className="w-3 h-3" />
                        </button>
                        <span className="px-2 text-[11px] font-semibold">{item.quantity}</span>
                        <button
                          type="button"
                          disabled={working}
                          onClick={() => void handleUpdateItemQty(item.id, item.quantity + 1)}
                          className="p-1 hover:bg-stone-100 cursor-pointer"
                          aria-label="Increase quantity"
                        >
                          <Plus className="w-3 h-3" />
                        </button>
                      </div>
                    )}
                    <span className="font-semibold text-stone-900 w-12 text-right">
                      ₹{item.line_total.toFixed(0)}
                    </span>
                    {group.status === "OPEN" && (
                      <button
                        type="button"
                        disabled={working}
                        onClick={() => void handleUpdateItemQty(item.id, 0)}
                        className="p-1 text-stone-400 hover:text-red-600 cursor-pointer"
                        aria-label="Remove item"
                        title="Remove item"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
              <div className="pt-2 space-y-1">
                <div className="flex justify-between text-stone-600">
                  <span>Subtotal</span>
                  <span>₹{group.subtotal.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-stone-600">
                  <span>Delivery + Tax</span>
                  <span>₹{(group.delivery_fee + group.tax).toFixed(2)}</span>
                </div>
                <div className="flex justify-between font-bold text-sm text-stone-900 pt-1 border-t border-stone-200">
                  <span>Total</span>
                  <span>₹{group.total_amount.toFixed(2)}</span>
                </div>
              </div>
            </div>
          )}

          {isHost && group.status === "OPEN" && group.items.length > 0 && (
            <button
              type="button"
              disabled={working}
              onClick={() => void handleImportToCart()}
              className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold cursor-pointer"
            >
              Load into My Cart & Preview Order
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
