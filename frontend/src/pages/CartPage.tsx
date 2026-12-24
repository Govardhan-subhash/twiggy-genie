import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Minus, Plus, ShieldCheck, ShoppingBag, Trash2 } from "lucide-react";
import { api } from "../services/api";
import type { Cart, OrderPreview } from "../types";
import { DietBadge, DishArtwork, HighValueBanner, LoadingSpinner } from "../components/Badges";

export default function CartPage({
  onCartUpdated,
}: {
  onCartUpdated: () => Promise<void>;
}) {
  const navigate = useNavigate();
  const [cart, setCart] = useState<Cart | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [highValueChecked, setHighValueChecked] = useState(false);

  const loadCart = async () => {
    setLoading(true);
    try {
      const data = await api.getCart();
      setCart(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cart.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadCart();
  }, []);

  const updateQty = async (dishId: string, qty: number) => {
    setWorking(true);
    setError("");
    setPreview(null); // Cart changed -> invalidate preview visibly
    try {
      const updated = await api.updateCartItem(dishId, qty);
      setCart(updated);
      await onCartUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update quantity.");
    } finally {
      setWorking(false);
    }
  };

  const handleClear = async () => {
    setWorking(true);
    setPreview(null);
    try {
      const updated = await api.clearCart();
      setCart(updated);
      await onCartUpdated();
    } finally {
      setWorking(false);
    }
  };

  const handlePreview = async () => {
    setWorking(true);
    setError("");
    setHighValueChecked(false);
    try {
      const p = await api.previewOrder();
      setPreview(p);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate preview.");
    } finally {
      setWorking(false);
    }
  };

  const handleConfirmOrder = async () => {
    if (!preview) return;
    setWorking(true);
    setError("");
    try {
      await api.placeOrder(preview.confirmation_id);
      await onCartUpdated();
      navigate("/orders");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to place order.");
      setPreview(null);
    } finally {
      setWorking(false);
    }
  };

  if (loading) return <LoadingSpinner label="Loading your cart..." />;

  return (
    <div className="page-enter max-w-3xl mx-auto space-y-5">
      <div className="page-hero flex items-center justify-between gap-4 px-6 py-6 sm:px-8">
        <div className="relative z-10">
          <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-[0.14em] text-orange-700">
            <ShoppingBag className="w-4 h-4" />
            Ready when you are
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-bold text-stone-900">Your Cart & Order Preview</h1>
          <p className="text-sm text-stone-600 mt-1">
            All totals are computed authoritatively by the backend. Every order requires a preview confirmation ID.
          </p>
        </div>
        {cart && cart.items.length > 0 && (
          <button
            onClick={() => void handleClear()}
            disabled={working}
            className="relative z-10 text-xs font-semibold text-red-600 hover:bg-red-50 px-3 py-2 rounded-xl cursor-pointer"
          >
            Clear cart
          </button>
        )}
      </div>

      {error && (
        <div className="alert-enter p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">{error}</div>
      )}

      {!cart || cart.items.length === 0 ? (
        <div className="empty-state p-12 text-center">
          <div className="success-pop mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-orange-100 text-orange-600">
            <ShoppingBag className="w-7 h-7" />
          </div>
          <h2 className="font-semibold text-stone-800">Your cart is empty</h2>
          <p className="text-sm text-stone-500 mt-1">
            Ask Genie to find dishes or browse restaurants to add items.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
          <div className="surface-card lg:col-span-3 p-5 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-stone-100">
              <div>
                <h2 className="font-bold text-stone-900">{cart.restaurant_name}</h2>
                <p className="text-xs text-stone-500">Cart version #{cart.cart_version} · Single restaurant cart</p>
              </div>
              <span className={`text-xs px-2.5 py-1 rounded-full font-semibold ${cart.restaurant_is_open ? "bg-green-50 text-green-700" : "bg-red-50 text-red-700"}`}>
                {cart.restaurant_is_open ? "Open" : "Closed"}
              </span>
            </div>

            {cart.items.map((item) => (
              <div key={item.dish_id} className="cart-line flex items-center justify-between gap-3 py-3 border-b border-stone-100 last:border-0">
                <div className="cart-item-info flex min-w-0 items-center gap-3">
                  <DishArtwork vegType={item.veg_type} className="cart-dish-art" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-medium text-sm text-stone-900">{item.dish_name}</span>
                      <DietBadge vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                    </div>
                    <p className="text-xs text-stone-500 mt-0.5">₹{item.unit_price.toFixed(0)} each</p>
                  </div>
                </div>

                <div className="cart-item-controls flex items-center gap-3 shrink-0">
                  <div className="flex items-center border border-stone-200 bg-white rounded-xl overflow-hidden shadow-sm">
                    <button
                      onClick={() => void updateQty(item.dish_id, item.quantity - 1)}
                      disabled={working}
                      className="p-1.5 hover:bg-stone-100 cursor-pointer"
                      aria-label="Decrease quantity"
                    >
                      <Minus className="w-3.5 h-3.5" />
                    </button>
                    <span className="px-3 text-sm font-semibold">{item.quantity}</span>
                    <button
                      onClick={() => void updateQty(item.dish_id, item.quantity + 1)}
                      disabled={working}
                      className="p-1.5 hover:bg-stone-100 cursor-pointer"
                      aria-label="Increase quantity"
                    >
                      <Plus className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <span className="text-sm font-semibold text-stone-900 w-16 text-right">
                    ₹{item.line_total.toFixed(0)}
                  </span>
                  <button
                    onClick={() => void updateQty(item.dish_id, 0)}
                    disabled={working}
                    className="p-1.5 text-stone-400 hover:text-red-600 cursor-pointer"
                    aria-label="Remove item"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="surface-card bill-card lg:col-span-2 p-5 space-y-4 h-fit">
            <h3 className="font-bold text-stone-900">Bill Summary</h3>
            <div className="space-y-2 text-sm">
              <div className="flex justify-between text-stone-600">
                <span>Subtotal</span>
                <span>₹{cart.subtotal.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-stone-600">
                <span>Delivery Fee</span>
                <span>₹{cart.delivery_fee.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-stone-600">
                <span>Taxes (5%)</span>
                <span>₹{cart.tax.toFixed(2)}</span>
              </div>
              <div className="flex justify-between font-bold text-base text-stone-900 pt-2 border-t border-stone-200">
                <span>Total</span>
                <span>₹{cart.total_amount.toFixed(2)}</span>
              </div>
            </div>

            {cart.eta_note && (
              <p className="text-xs text-stone-600 bg-stone-50/90 border border-stone-100 p-3 rounded-xl">{cart.eta_note}</p>
            )}

            {!preview ? (
              <button
                onClick={() => void handlePreview()}
                disabled={working}
                className="primary-action w-full py-2.5 rounded-xl text-white font-semibold text-sm disabled:opacity-60 cursor-pointer"
              >
                {working ? "Validating..." : "Generate Order Preview"}
              </button>
            ) : (
              <div className="alert-enter space-y-3 pt-3 border-t border-orange-200">
                <div className="flex items-center gap-2 text-xs font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 p-3 rounded-xl">
                  <ShieldCheck className="w-4 h-4 shrink-0" />
                  <span>Preview ready · ID: {preview.confirmation_id}</span>
                </div>

                {preview.high_value_approval_required && (
                  <>
                    <HighValueBanner message={preview.high_value_message} />
                    <label className="flex items-start gap-2 text-xs text-stone-700 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={highValueChecked}
                        onChange={(e) => setHighValueChecked(e.target.checked)}
                        className="mt-0.5"
                      />
                      <span>I explicitly approve this order exceeding ₹2,000.</span>
                    </label>
                  </>
                )}

                <button
                  onClick={() => void handleConfirmOrder()}
                  disabled={working || (preview.high_value_approval_required && !highValueChecked)}
                  className="confirm-action w-full inline-flex items-center justify-center gap-2 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-sm disabled:opacity-50 cursor-pointer"
                >
                  <CheckCircle2 className="w-4 h-4" />
                  {working ? "Placing order..." : "Confirm & Place Order"}
                </button>
                <button
                  onClick={() => setPreview(null)}
                  className="w-full py-2.5 rounded-xl border border-stone-200 text-stone-600 text-xs font-semibold hover:bg-stone-50 cursor-pointer"
                >
                  Cancel preview
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
