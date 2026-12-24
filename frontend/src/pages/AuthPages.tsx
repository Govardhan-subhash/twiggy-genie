import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ShieldCheck, Sparkles, UtensilsCrossed } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ALLERGENS, CITIES, DIETS } from "../components/Badges";
import FoodBackdrop from "../components/FoodBackdrop";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-scene min-h-screen flex items-center justify-center p-4">
      <FoodBackdrop />
      <div className="auth-decoration auth-decoration-one"><Sparkles className="w-8 h-8" /></div>
      <div className="auth-decoration auth-decoration-two"><UtensilsCrossed className="w-8 h-8" /></div>
      <div className="auth-card surface-card max-w-md w-full p-8">
        <div className="flex items-center gap-3 mb-6">
          <div className="brand-mark w-11 h-11 rounded-2xl bg-gradient-to-br from-orange-500 to-amber-500 flex items-center justify-center text-white">
            <UtensilsCrossed className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-stone-900">Twiggy Genie</h1>
            <p className="text-xs text-stone-500">AI food ordering powered by MCP</p>
          </div>
        </div>

        <h2 className="text-lg font-semibold text-stone-900 mb-1">Welcome back</h2>
        <p className="text-sm text-stone-500 mb-6">Sign in to access your diet profile, live cart, and Genie assistant.</p>

        {error && (
          <div className="alert-enter mb-4 p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="form-control w-full px-3.5 py-2.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="form-control w-full px-3.5 py-2.5 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="primary-action w-full py-2.5 rounded-xl text-white font-semibold text-sm disabled:opacity-60 cursor-pointer"
          >
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <div className="mt-6 pt-5 border-t border-stone-100 flex items-center justify-between text-xs text-stone-500">
          <span className="flex items-center gap-1"><ShieldCheck className="w-3.5 h-3.5 text-green-600" /> Backend guardrails</span>
          <span className="flex items-center gap-1"><Sparkles className="w-3.5 h-3.5 text-orange-500" /> Remote MCP tools</span>
          <span className="flex items-center gap-1"><UtensilsCrossed className="w-3.5 h-3.5 text-amber-600" /> 120 restaurants</span>
        </div>

        <p className="mt-5 text-center text-sm text-stone-600">
          New to Twiggy Genie?{" "}
          <Link to="/signup" className="text-orange-600 font-semibold hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}

export function SignupPage() {
  const { signup } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [budget, setBudget] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const toggleAllergen = (item: string) => {
    setAllergens((prev) => (prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await signup({
        name,
        email,
        password,
        city,
        diet,
        allergens,
        delivery_address: deliveryAddress || undefined,
        default_budget: budget ? Number(budget) : undefined,
      });
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Signup failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-scene min-h-screen flex items-center justify-center p-4 py-10">
      <FoodBackdrop />
      <div className="auth-decoration auth-decoration-one"><Sparkles className="w-8 h-8" /></div>
      <div className="auth-decoration auth-decoration-two"><UtensilsCrossed className="w-8 h-8" /></div>
      <div className="auth-card surface-card max-w-lg w-full p-8">
        <div className="flex items-center gap-3 mb-3">
          <div className="brand-mark w-11 h-11 rounded-2xl bg-gradient-to-br from-orange-500 to-amber-500 flex items-center justify-center text-white">
            <UtensilsCrossed className="w-5 h-5" />
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-orange-700">Your food, your rules</p>
            <h1 className="text-xl font-bold text-stone-900">Create your Twiggy Genie account</h1>
          </div>
        </div>
        <p className="text-sm text-stone-500 mt-1 mb-6">
          Your diet and allergen preferences are enforced directly in backend code on every search and order.
        </p>

        {error && (
          <div className="alert-enter mb-4 p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-stone-700 mb-1">Full Name</label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Aarav Sharma"
                className="form-control w-full px-3 py-2 text-sm"
              />
            </div>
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
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-stone-700 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="aarav@example.com"
                className="form-control w-full px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-stone-700 mb-1">Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Min 6 characters"
                className="form-control w-full px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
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
              <label className="block text-sm font-medium text-stone-700 mb-1">Default Budget (₹, optional)</label>
              <input
                type="number"
                min={50}
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                placeholder="e.g. 400"
                className="form-control w-full px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1.5">Allergens to strictly block</label>
            <div className="flex flex-wrap gap-2">
              {ALLERGENS.map((item) => {
                const selected = allergens.includes(item);
                return (
                  <button
                    type="button"
                    key={item}
                    onClick={() => toggleAllergen(item)}
                    className={`allergen-chip px-3 py-1 rounded-full text-xs font-medium border transition-colors cursor-pointer ${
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

          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Delivery Address (optional)</label>
            <input
              type="text"
              value={deliveryAddress}
              onChange={(e) => setDeliveryAddress(e.target.value)}
              placeholder="Street, Area, Landmark"
              className="form-control w-full px-3 py-2 text-sm"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="primary-action w-full py-2.5 rounded-xl text-white font-semibold text-sm disabled:opacity-60 cursor-pointer"
          >
            {submitting ? "Creating account..." : "Create account"}
          </button>
        </form>

        <p className="mt-5 text-center text-sm text-stone-600">
          Already have an account?{" "}
          <Link to="/login" className="text-orange-600 font-semibold hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
