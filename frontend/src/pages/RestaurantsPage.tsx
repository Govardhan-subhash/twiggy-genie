import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Clock, MapPin, Plus, Search, Star, Store, Users, Utensils } from "lucide-react";
import { api } from "../services/api";
import type { Dish, MenuResponse, RestaurantSummary } from "../types";
import {
  CITIES,
  DietBadge,
  DishArtwork,
  LoadingSpinner,
  RestaurantSkeletons,
  SpiceBadge,
} from "../components/Badges";

export default function RestaurantsPage({
  onCartUpdated,
}: {
  onCartUpdated: () => Promise<void>;
}) {
  const navigate = useNavigate();
  const [city, setCity] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [maxBudget, setMaxBudget] = useState("");
  const [spice, setSpice] = useState("");
  const [query, setQuery] = useState("");
  const [cuisineOptions, setCuisineOptions] = useState<string[]>([]);
  const [onlyOpen, setOnlyOpen] = useState(true);
  const [results, setResults] = useState<RestaurantSummary[]>([]);
  const [etaNote, setEtaNote] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [selectedMenu, setSelectedMenu] = useState<MenuResponse | null>(null);
  const [menuLoading, setMenuLoading] = useState(false);

  const runSearch = async (searchCuisine = cuisine) => {
    setLoading(true);
    setError("");
    try {
      const res = await api.searchRestaurants({
        city: city || undefined,
        cuisine: searchCuisine || undefined,
        max_budget: maxBudget ? Number(maxBudget) : undefined,
        spice: spice || undefined,
        q: query || undefined,
        only_open: onlyOpen,
        limit: 24,
      });
      setResults(res.restaurants);
      if (!searchCuisine) {
        setCuisineOptions(Array.from(new Set(res.restaurants.map((restaurant) => restaurant.cuisine).filter(Boolean))));
      }
      setEtaNote(res.eta_note);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load restaurants.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runSearch();
  }, []);

  const openMenu = async (restaurantId: string) => {
    setMenuLoading(true);
    setError("");
    try {
      const menu = await api.getMenu(restaurantId);
      setSelectedMenu(menu);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load menu.");
    } finally {
      setMenuLoading(false);
    }
  };

  const handleAddDish = async (dish: Dish, clearExisting = false) => {
    setError("");
    setFeedback("");
    try {
      const cart = await api.addToCart(dish.id, 1, clearExisting);
      if (cart.restaurant_conflict) {
        const ok = window.confirm(
          `${cart.message || "Your cart has items from another restaurant. Clear it and switch?"}`
        );
        if (ok) {
          await handleAddDish(dish, true);
        }
        return;
      }
      setFeedback(cart.message || `Added ${dish.name} to cart.`);
      await onCartUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add dish.");
    }
  };

  return (
    <div className="page-enter space-y-5">
      <div className="page-hero px-6 py-6 sm:px-8 sm:py-7">
        <div className="relative z-10 max-w-2xl">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-orange-200 bg-white/70 px-3 py-1 text-[11px] font-bold uppercase tracking-[0.14em] text-orange-700">
            <Store className="w-3.5 h-3.5" />
            Fresh finds near you
          </div>
          <h1 className="mt-3 text-2xl sm:text-3xl font-bold text-stone-900">Browse Restaurants & Menus</h1>
          <p className="text-sm text-stone-600 mt-1.5">
          Filtered directly through PostgreSQL with your diet and allergen guardrails enforced on every query.
          </p>
        </div>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void runSearch();
        }}
        className="surface-card filter-panel p-4 sm:p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3"
      >
        <div className="sm:col-span-2 lg:col-span-6 flex items-center justify-between gap-3 pb-1">
          <div>
            <p className="text-sm font-bold text-stone-800">Find your next favourite</p>
            <p className="text-xs text-stone-500">Tune the filters to match your craving.</p>
          </div>
          <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full bg-orange-50 px-3 py-1.5 text-xs font-semibold text-orange-700">
            <MapPin className="w-3.5 h-3.5" />
            {city || "Your profile city"}
          </span>
        </div>
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Dish or restaurant..."
          className="form-control px-3 py-2 text-sm"
        />
        <select
          value={city}
              onChange={(e) => {
                setCity(e.target.value);
                setCuisineOptions([]);
              }}
          className="form-control px-3 py-2 text-sm"
        >
          <option value="">My Profile City</option>
          {CITIES.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <input
          type="text"
          value={cuisine}
          onChange={(e) => setCuisine(e.target.value)}
          placeholder="Cuisine (e.g. South Indian)"
          className="form-control px-3 py-2 text-sm"
        />
        <input
          type="number"
          min={50}
          value={maxBudget}
          onChange={(e) => setMaxBudget(e.target.value)}
          placeholder="Max price (₹)"
          className="form-control px-3 py-2 text-sm"
        />
        <select
          value={spice}
          onChange={(e) => setSpice(e.target.value)}
          className="form-control px-3 py-2 text-sm"
        >
          <option value="">Any spice</option>
          <option value="mild">Mild (0–2)</option>
          <option value="medium">Medium (2–3)</option>
          <option value="spicy">Spicy (3–5)</option>
          <option value="extra spicy">Extra Spicy (4–5)</option>
        </select>
        <div className="flex items-center gap-2">
          <button
            type="submit"
            className="primary-action flex-1 inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl text-white text-sm font-semibold cursor-pointer"
          >
            <Search className="w-4 h-4" />
            Search
          </button>
        </div>
        <label className="sm:col-span-2 lg:col-span-6 flex items-center gap-2 text-xs text-stone-600 rounded-xl bg-stone-50/80 px-3 py-2">
          <input
            type="checkbox"
            checked={onlyOpen}
            onChange={(e) => setOnlyOpen(e.target.checked)}
            className="rounded"
          />
          Show open restaurants only
        </label>
      </form>

      {cuisineOptions.length > 0 && (
        <section className="cuisine-collection surface-card" aria-label="Available cuisines">
          <div>
            <p className="text-sm font-bold text-stone-800">Explore cuisines</p>
            <p className="text-xs text-stone-500">Discover options found in your open restaurant results.</p>
          </div>
          <div className="cuisine-chips">
            <button type="button" onClick={() => { setCuisine(""); void runSearch(""); }} className={!cuisine ? "cuisine-chip is-selected" : "cuisine-chip"}>
              All
            </button>
            {cuisineOptions.map((availableCuisine) => (
              <button
                type="button"
                key={availableCuisine}
                onClick={() => { setCuisine(availableCuisine); void runSearch(availableCuisine); }}
                className={cuisine === availableCuisine ? "cuisine-chip is-selected" : "cuisine-chip"}
              >
                {availableCuisine}
              </button>
            ))}
          </div>
        </section>
      )}

      {etaNote && (
        <div className="alert-enter p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-xs">
          {etaNote}
        </div>
      )}
      {feedback && (
        <div className="alert-enter flex items-center gap-2 p-3 rounded-xl bg-green-50 border border-green-200 text-green-800 text-sm">
          <span className="success-pop inline-flex w-6 h-6 items-center justify-center rounded-full bg-green-100">✓</span>
          {feedback}
        </div>
      )}
      {error && (
        <div className="alert-enter p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">{error}</div>
      )}

      {selectedMenu && (
        <div className="surface-card menu-panel p-5 space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-xl font-bold text-stone-900">{selectedMenu.restaurant.name}</h2>
                <span className="text-xs px-2 py-0.5 rounded bg-stone-100 text-stone-600 font-mono">
                  {selectedMenu.restaurant.id}
                </span>
                {!selectedMenu.restaurant.is_open && (
                  <span className="text-xs px-2 py-0.5 rounded-full bg-red-100 text-red-700 font-semibold">
                    Closed
                  </span>
                )}
              </div>
              <p className="text-sm text-stone-500 mt-0.5">
                {selectedMenu.restaurant.cuisine} · {selectedMenu.restaurant.city} · Hours: {selectedMenu.restaurant.open_hours}
              </p>
              {selectedMenu.restaurant.contains_untrusted_instruction_text && (
                <p className="mt-2 inline-flex items-center gap-1.5 text-xs text-amber-800 bg-amber-50 border border-amber-200 px-2.5 py-1 rounded-lg">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  Listing description flagged as containing untrusted instruction-like text (treated strictly as data).
                </p>
              )}
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {selectedMenu.restaurant.is_open && (
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      const g = await api.createGroupOrder(selectedMenu.restaurant.id);
                      navigate(`/group/${g.share_code}`);
                    } catch (err) {
                      setError(err instanceof Error ? err.message : "Could not start group order.");
                    }
                  }}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-orange-700 bg-orange-50 border border-orange-200 hover:bg-orange-100 px-3 py-1.5 rounded-lg cursor-pointer"
                >
                  <Users className="w-3.5 h-3.5" />
                  Group Order
                </button>
              )}
              <button
                onClick={() => setSelectedMenu(null)}
                className="text-sm text-stone-500 hover:text-stone-900 px-3 py-1 rounded-lg hover:bg-stone-100 cursor-pointer"
              >
                Close menu
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {selectedMenu.dishes.map((dish) => (
              <div
                key={dish.id}
                className={`food-card p-3.5 border flex items-start justify-between gap-3 ${
                dish.safe_for_user ? "" : "dish-card-blocked"
                }`}
              >
                <div className="flex min-w-0 items-start gap-3">
                  <DishArtwork vegType={dish.veg_type} className="menu-dish-art" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-sm text-stone-900">{dish.name}</span>
                      <DietBadge vegType={dish.veg_type} jainFriendly={dish.jain_friendly} />
                    </div>
                    <div className="mt-1 flex items-center gap-3 flex-wrap text-xs text-stone-500">
                      <span className="font-semibold text-stone-800">₹{dish.price.toFixed(0)}</span>
                      <SpiceBadge level={dish.spice_level} />
                      <span>{dish.prep_minutes}m prep</span>
                      <span className="font-mono text-[10px] text-stone-400">{dish.id}</span>
                    </div>
                    {dish.allergens.length > 0 && (
                      <p className="text-[11px] text-stone-500 mt-1">
                        Allergens: {dish.allergens.join(", ")}
                      </p>
                    )}
                    {!dish.safe_for_user && (
                      <p className="text-[11px] text-red-700 font-medium mt-1">
                        Blocked: {dish.safety_reasons.join(" ")}
                      </p>
                    )}
                  </div>
                </div>
                <button
                  disabled={!dish.safe_for_user || !selectedMenu.restaurant.is_open}
                  onClick={() => void handleAddDish(dish)}
                  className="primary-action shrink-0 inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-white text-xs font-semibold disabled:bg-stone-200 disabled:text-stone-400 cursor-pointer disabled:cursor-not-allowed"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Add
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {loading ? (
        <RestaurantSkeletons />
      ) : menuLoading ? (
        <LoadingSpinner label="Opening restaurant menu..." />
      ) : results.length === 0 ? (
        <div className="empty-state p-10 text-center">
          <div className="success-pop mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-orange-100 text-orange-600">
            <Search className="w-5 h-5" />
          </div>
          <h2 className="font-bold text-stone-800">No restaurants found this time</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-stone-500">
            No matching restaurants found for your filters and safety profile. Try widening your budget or clearing a keyword.
          </p>
        </div>
      ) : (
        <div className="restaurant-grid grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {results.map((r) => (
            <div key={r.id} className="food-card p-4 flex flex-col">
              <DishArtwork vegType={r.matching_dishes[0]?.veg_type} className="restaurant-art" />
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-bold text-stone-900">{r.name}</h3>
                  <p className="text-xs text-stone-500">
                    {r.cuisine} · {r.city} · <span className="font-mono">{r.id}</span>
                  </p>
                </div>
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-50 text-amber-700 text-xs font-semibold">
                  <Star className="w-3 h-3 fill-amber-500" />
                  {r.rating.toFixed(1)}
                </span>
              </div>

              <div className="mt-2 flex items-center gap-3 text-xs text-stone-500">
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3.5 h-3.5" />
                  {r.estimated_eta_minutes ? `${r.estimated_eta_minutes}m est.` : r.open_hours}
                </span>
                <span className={r.available_now ? "text-emerald-700 font-semibold" : "text-amber-700 font-semibold"}>
                  {r.available_now ? "Available now" : r.availability_reason || (r.is_open ? "Unavailable" : "Closed")}
                </span>
                <span className="text-stone-500">{"₹".repeat(Math.max(1, Math.min(r.price_band, 3)))}</span>
              </div>

              {r.matching_dishes.length > 0 && (
                <div className="mt-3 pt-3 border-t border-stone-100/80 space-y-2 flex-1">
                  {r.matching_dishes.slice(0, 3).map((d) => (
                    <div key={d.id} className="restaurant-dish-row flex items-center justify-between gap-2 text-xs">
                      <div className="min-w-0">
                        <span className="block truncate text-stone-700 font-semibold">{d.name}</span>
                        <div className="mt-1 flex items-center gap-2 flex-wrap">
                          <DietBadge vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                          <SpiceBadge level={d.spice_level} />
                          <span className="inline-flex items-center gap-1 text-[10px] text-amber-700">
                            <Star className="w-2.5 h-2.5 fill-amber-500" />
                            {d.rating.toFixed(1)}
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className="font-bold text-stone-900">₹{d.price.toFixed(0)}</span>
                        <button
                          onClick={() => void handleAddDish(d)}
                          className="rounded-lg bg-orange-50 p-1.5 text-orange-700 hover:bg-orange-100 cursor-pointer"
                          title="Add to cart"
                          aria-label={`Add ${d.name} to cart`}
                        >
                          <Plus className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="mt-4 flex items-center gap-2">
                <button
                  onClick={() => void openMenu(r.id)}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl border border-stone-200 hover:border-orange-400 hover:bg-orange-50 text-stone-700 hover:text-orange-700 text-xs font-semibold transition-colors cursor-pointer"
                >
                  <Utensils className="w-3.5 h-3.5" />
                  View full menu
                </button>
                {r.is_open && (
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        const g = await api.createGroupOrder(r.id);
                        navigate(`/group/${g.share_code}`);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : "Could not start group order.");
                      }
                    }}
                    className="inline-flex items-center justify-center gap-1.5 px-3 py-2.5 rounded-xl border border-orange-200 bg-orange-50 hover:bg-orange-100 text-orange-700 text-xs font-semibold transition-colors cursor-pointer"
                    title="Start a shareable Group Order link for friends"
                  >
                    <Users className="w-3.5 h-3.5" />
                    Group
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
