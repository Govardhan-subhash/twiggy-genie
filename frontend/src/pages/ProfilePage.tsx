import React, { useState } from "react";
import { CheckCircle2, MapPin, ShieldCheck, UserRound } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import { ALLERGENS, CITIES, DIETS } from "../components/Badges";

export default function ProfilePage() {
  const { user, refreshProfile } = useAuth();
  const [name, setName] = useState(user?.name || "");
  const [city, setCity] = useState(user?.city || "Bengaluru");
  const [diet, setDiet] = useState<string>(user?.diet || "veg");
  const [allergens, setAllergens] = useState<string[]>(user?.allergens || []);
  const [deliveryAddress, setDeliveryAddress] = useState(user?.delivery_address || "");
  const [deliveryLat, setDeliveryLat] = useState(user?.delivery_lat?.toString() || "");
  const [deliveryLng, setDeliveryLng] = useState(user?.delivery_lng?.toString() || "");
  const [budget, setBudget] = useState(user?.default_budget?.toString() || "");
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState("");
  const [error, setError] = useState("");

  const toggleAllergen = (item: string) => {
    setAllergens((prev) => (prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]));
  };

  const handleUseBrowserLocation = () => {
    if (!navigator.geolocation) {
      setError("Geolocation is not supported by this browser.");
      return;
    }
    setError("");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setDeliveryLat(pos.coords.latitude.toFixed(5));
        setDeliveryLng(pos.coords.longitude.toFixed(5));
      },
      () => setError("Unable to retrieve location permission. You can enter coordinates manually.")
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg("");
    setError("");
    try {
      await api.updateProfile({
        name,
        city,
        diet: diet as "veg" | "jain" | "eggetarian" | "nonveg",
        allergens,
        delivery_address: deliveryAddress || null,
        delivery_lat: deliveryLat ? Number(deliveryLat) : null,
        delivery_lng: deliveryLng ? Number(deliveryLng) : null,
        default_budget: budget ? Number(budget) : null,
      });
      await refreshProfile();
      setSavedMsg("Profile preferences saved. Guardrails now use your updated settings.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="page-enter max-w-2xl mx-auto">
      <div className="page-hero mb-5 px-6 py-6 sm:px-8">
        <div className="relative z-10">
          <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-[0.14em] text-orange-700">
            <UserRound className="w-4 h-4" />
            Personalise your table
          </div>
          <h1 className="mt-2 text-2xl sm:text-3xl font-bold text-stone-900">Profile & Safety Preferences</h1>
          <p className="text-sm text-stone-600 mt-1">
          Changes take effect immediately across both the Genie chat assistant and remote MCP tools.
          </p>
        </div>
      </div>

      <form onSubmit={handleSave} className="surface-card p-5 sm:p-6 space-y-5">
        {savedMsg && (
          <div className="alert-enter flex items-center gap-2 p-3 rounded-xl bg-green-50 border border-green-200 text-green-800 text-sm">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            {savedMsg}
          </div>
        )}
        {error && (
          <div className="alert-enter p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">{error}</div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Full Name</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="form-control w-full px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Email</label>
            <input
              type="text"
              disabled
              value={user?.email || ""}
              className="form-control w-full px-3 py-2 text-sm disabled:bg-stone-50 disabled:text-stone-500"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">City</label>
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="form-control w-full px-3 py-2 text-sm"
            >
              {CITIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Diet Preference</label>
            <select
              value={diet}
              onChange={(e) => setDiet(e.target.value)}
              className="form-control w-full px-3 py-2 text-sm"
            >
              {DIETS.map((d) => (
                <option key={d.value} value={d.value}>{d.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Default Budget (₹)</label>
            <input
              type="number"
              min={50}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="400"
              className="form-control w-full px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium text-stone-700 mb-1.5 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-red-600" />
            Allergens strictly blocked by backend
          </label>
          <div className="flex flex-wrap gap-2">
            {ALLERGENS.map((item) => {
              const selected = allergens.includes(item);
              return (
                <button
                  type="button"
                  key={item}
                  onClick={() => toggleAllergen(item)}
                  className={`allergen-chip px-3 py-1.5 rounded-full text-xs font-medium border transition-colors cursor-pointer ${
                    selected
                      ? "bg-red-600 text-white border-red-600"
                      : "bg-stone-50 text-stone-700 border-stone-300 hover:bg-stone-100"
                  }`}
                >
                  {item.replace("_", " ")}
                </button>
              );
            })}
          </div>
        </div>

        <div className="border-t border-stone-100 pt-4 space-y-3">
          <div className="flex items-center justify-between">
            <label className="text-sm font-medium text-stone-700 flex items-center gap-1.5">
              <MapPin className="w-4 h-4 text-orange-600" />
              Delivery Address & Coordinates (for exact ETA)
            </label>
            <button
              type="button"
              onClick={handleUseBrowserLocation}
              className="text-xs font-semibold text-orange-600 hover:underline cursor-pointer"
            >
              Use my current location
            </button>
          </div>
          <input
            type="text"
            value={deliveryAddress}
            onChange={(e) => setDeliveryAddress(e.target.value)}
            placeholder="Flat/House no, Street, Area, Landmark"
            className="form-control w-full px-3 py-2 text-sm"
          />
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-stone-500 mb-1">Latitude (optional)</label>
              <input
                type="number"
                step="any"
                value={deliveryLat}
                onChange={(e) => setDeliveryLat(e.target.value)}
                placeholder="e.g. 12.9716"
                className="form-control w-full px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs text-stone-500 mb-1">Longitude (optional)</label>
              <input
                type="number"
                step="any"
                value={deliveryLng}
                onChange={(e) => setDeliveryLng(e.target.value)}
                placeholder="e.g. 77.5946"
                className="form-control w-full px-3 py-2 text-sm"
              />
            </div>
          </div>
          <p className="text-xs text-stone-500">
            Twiggy Genie never invents coordinates. Without latitude/longitude, ETA shows prep time and clearly asks for your address.
          </p>
        </div>

        <button
          type="submit"
          disabled={saving}
          className="primary-action px-6 py-2.5 rounded-xl text-white font-semibold text-sm disabled:opacity-60 cursor-pointer"
        >
          {saving ? "Saving..." : "Save preferences"}
        </button>
      </form>
    </div>
  );
}
