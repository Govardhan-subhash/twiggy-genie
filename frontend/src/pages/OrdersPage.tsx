import React, { useEffect, useState } from "react";
import { Bike, CheckCircle2, ClipboardList, RefreshCw, Truck, XCircle } from "lucide-react";
import { api } from "../services/api";
import type { Order } from "../types";
import { DishArtwork, LoadingSpinner } from "../components/Badges";

export default function OrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const loadOrders = async (showSpinner = true) => {
    if (showSpinner) setLoading(true);
    else setRefreshing(true);
    setError("");
    try {
      const data = await api.listOrders();
      setOrders(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load orders.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    void loadOrders(true);
    const interval = window.setInterval(() => void loadOrders(false), 15000);
    return () => window.clearInterval(interval);
  }, []);

  const handleCancel = async (orderId: string) => {
    if (!window.confirm(`Cancel order ${orderId}?`)) return;
    setError("");
    try {
      await api.cancelOrder(orderId, "Cancelled by user from Orders page");
      await loadOrders(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not cancel order.");
    }
  };

  if (loading) return <LoadingSpinner label="Loading order history..." />;

  return (
    <div className="page-enter max-w-4xl mx-auto space-y-5">
      <div className="page-hero flex items-center justify-between gap-4 px-6 py-6 sm:px-8">
        <div className="relative z-10">
          <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-[0.14em] text-orange-700">
            <Truck className="w-4 h-4" />
            From kitchen to doorstep
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-bold text-stone-900">Orders & Live Tracking</h1>
          <p className="text-sm text-stone-600 mt-1">
            Order status advances deterministically from persisted PostgreSQL timestamps — survives server restarts.
          </p>
        </div>
        <button
          onClick={() => void loadOrders(false)}
          disabled={refreshing}
          className="relative z-10 inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl border border-stone-200 bg-white/80 text-sm font-semibold text-stone-700 hover:bg-white cursor-pointer"
        >
          <RefreshCw className={`w-4 h-4 ${refreshing ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="alert-enter p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">{error}</div>
      )}

      {orders.length === 0 ? (
        <div className="empty-state p-12 text-center">
          <div className="success-pop mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-orange-100 text-orange-600">
            <ClipboardList className="w-7 h-7" />
          </div>
          <h2 className="font-semibold text-stone-800">No orders yet</h2>
          <p className="text-sm text-stone-500 mt-1">Your confirmed orders will appear here with live status milestones.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {orders.map((order) => (
            <div key={order.order_id} className="surface-card order-card p-5 space-y-4">
              <div className={`order-status-banner flex items-center gap-3 rounded-2xl p-4 ${
                order.status === "CANCELLED"
                  ? "bg-red-50 text-red-700 border border-red-100"
                  : order.status === "DELIVERED"
                  ? "bg-emerald-50 text-emerald-800 border border-emerald-100"
                  : "bg-gradient-to-r from-orange-50 to-amber-50 text-orange-900 border border-orange-100"
              }`}>
                <div className="success-pop flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white/80 shadow-sm">
                  {order.status === "CANCELLED" ? (
                    <XCircle className="w-5 h-5" />
                  ) : order.status === "DELIVERED" ? (
                    <CheckCircle2 className="w-5 h-5" />
                  ) : order.status === "OUT_FOR_DELIVERY" ? (
                    <Bike className="delivery-motion w-6 h-6" />
                  ) : (
                    <ClipboardList className="w-5 h-5" />
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-bold">{order.status.replace(/_/g, " ")}</p>
                  <p className="text-xs opacity-80">
                    {order.status === "CANCELLED"
                      ? "This order was cancelled."
                      : order.status === "DELIVERED"
                      ? "Enjoy your meal!"
                      : order.status === "OUT_FOR_DELIVERY"
                      ? "Your order is on its way to you."
                      : "Your meal is being prepared with care."}
                  </p>
                </div>
                {order.status !== "CANCELLED" && order.status !== "DELIVERED" && (
                  <Truck className={`hidden sm:block w-6 h-6 opacity-75 ${order.status === "OUT_FOR_DELIVERY" ? "delivery-motion" : ""}`} />
                )}
              </div>
              <div className="flex items-start justify-between gap-4 flex-wrap">
                <div>
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h2 className="font-bold text-stone-900">{order.restaurant_name}</h2>
                    <span className="font-mono text-xs px-2 py-0.5 rounded bg-stone-100 text-stone-600">
                      {order.order_id}
                    </span>
                    <span
                      className={`text-xs font-semibold px-2.5 py-0.5 rounded-full ${
                        order.status === "CANCELLED"
                          ? "bg-red-100 text-red-700"
                          : order.status === "DELIVERED"
                          ? "bg-emerald-100 text-emerald-700"
                          : "bg-orange-100 text-orange-700"
                      }`}
                    >
                      {order.status.replace(/_/g, " ")}
                    </span>
                  </div>
                  <p className="text-xs text-stone-500 mt-1">
                    Placed {new Date(order.placed_at).toLocaleString()} · Total: ₹{order.total_amount.toFixed(2)}
                  </p>
                </div>

                {order.can_cancel && (
                  <button
                    onClick={() => void handleCancel(order.order_id)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-red-200 text-red-600 hover:bg-red-50 text-xs font-semibold cursor-pointer"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    Cancel order
                  </button>
                )}
              </div>

              {/* Status Timeline */}
              <div className="flex items-center gap-2 overflow-x-auto pb-1">
                {order.status_history.map((step, idx) => (
                  <React.Fragment key={step.status}>
                    <div
                      className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium whitespace-nowrap ${
                        step.status === "CANCELLED"
                          ? "bg-red-50 text-red-700 border border-red-200"
                          : step.reached
                          ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                          : "bg-stone-50 text-stone-400 border border-stone-200"
                      } ${step.status === order.status ? "timeline-current" : ""}`}
                    >
                      {step.reached && step.status !== "CANCELLED" && <CheckCircle2 className="w-3 h-3" />}
                      {step.status.replace(/_/g, " ")}
                    </div>
                    {idx < order.status_history.length - 1 && (
                      <div className={`h-0.5 w-4 shrink-0 ${step.reached ? "bg-emerald-300" : "bg-stone-200"}`} />
                    )}
                  </React.Fragment>
                ))}
              </div>

              {/* Items */}
              <div className="rounded-xl border border-stone-100 bg-stone-50/80 p-3 space-y-1 text-xs">
                {order.items.map((item, i) => (
                  <div key={`${item.dish_id}-${i}`} className="order-item-row flex items-center justify-between gap-3 py-1 text-stone-700">
                    <div className="flex min-w-0 items-center gap-2">
                      <DishArtwork vegType={item.veg_type} className="order-dish-art" />
                      <span className="truncate">
                        {item.quantity}x {item.dish_name}
                      </span>
                    </div>
                    <span className="font-medium shrink-0">₹{item.line_total.toFixed(2)}</span>
                  </div>
                ))}
                <div className="flex justify-between font-bold text-stone-900 pt-1.5 mt-1.5 border-t border-stone-200">
                  <span>Total (incl. delivery & tax)</span>
                  <span>₹{order.total_amount.toFixed(2)}</span>
                </div>
              </div>
              {order.eta_note && <p className="text-xs text-stone-500">{order.eta_note}</p>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
