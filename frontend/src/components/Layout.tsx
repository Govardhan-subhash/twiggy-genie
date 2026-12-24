import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  ClipboardList,
  LogOut,
  MapPin,
  Menu,
  MessageSquareHeart,
  ShoppingBag,
  Store,
  UtensilsCrossed,
  User,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import FoodBackdrop from "./FoodBackdrop";

const navItems = [
  { to: "/", label: "Genie Chat", icon: MessageSquareHeart },
  { to: "/restaurants", label: "Restaurants", icon: Store },
  { to: "/cart", label: "Cart", icon: ShoppingBag },
  { to: "/orders", label: "Orders", icon: ClipboardList },
  { to: "/profile", label: "Profile", icon: User },
];

export default function Layout({
  children,
  cartCount = 0,
}: {
  children: React.ReactNode;
  cartCount?: number;
}) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <div className="app-shell min-h-screen flex flex-col">
      <FoodBackdrop />
      <header className="app-header sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="brand-mark w-9 h-9 rounded-xl bg-gradient-to-br from-orange-500 to-amber-500 flex items-center justify-center text-white">
              <UtensilsCrossed className="w-5 h-5" />
            </div>
            <div>
              <span className="font-bold text-lg tracking-tight text-stone-900">Twiggy Genie</span>
              <span className="hidden sm:inline-block ml-2 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-orange-50 text-orange-700 border border-orange-200">
                MCP + AI
              </span>
            </div>
          </Link>

          <nav className="hidden md:flex items-center gap-1">
            {navItems.map(({ to, label, icon: Icon }) => {
              const active = location.pathname === to;
              return (
                <Link
                  key={to}
                  to={to}
                  aria-current={active ? "page" : undefined}
                  className={`app-nav-link flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm font-medium transition-colors ${
                    active
                      ? "bg-orange-50 text-orange-700"
                      : "text-stone-600 hover:text-stone-900 hover:bg-stone-100"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {label}
                  {to === "/cart" && cartCount > 0 && (
                    <span key={`cart-${cartCount}`} className="cart-count ml-0.5 px-1.5 py-0.5 text-[11px] font-semibold rounded-full bg-orange-600 text-white">
                      {cartCount}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-3">
            {user && (
              <div className="hidden lg:flex items-center gap-2 text-xs text-stone-600 bg-white/70 px-3 py-1.5 rounded-full border border-stone-200/80 shadow-sm">
                <span className="w-2 h-2 rounded-full bg-green-500 shadow-[0_0_0_3px_rgba(34,197,94,0.12)]" />
                <span className="font-medium capitalize">{user.diet}</span>
                <span>·</span>
                <MapPin className="w-3.5 h-3.5 text-orange-600" />
                <span>{user.city}</span>
                {user.allergens.length > 0 && (
                  <>
                    <span>·</span>
                    <span className="text-red-600 font-medium">No {user.allergens.join(", ")}</span>
                  </>
                )}
              </div>
            )}
            <button
              onClick={handleLogout}
              className="hidden md:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium text-stone-600 hover:text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
              Sign out
            </button>
            <button
              onClick={() => setMobileOpen(!mobileOpen)}
              className="md:hidden p-2 rounded-lg text-stone-600 hover:bg-stone-100"
              aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={mobileOpen}
              aria-controls="mobile-navigation"
            >
              {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
          </div>
        </div>

        {mobileOpen && (
          <div id="mobile-navigation" className="md:hidden border-t border-stone-200/80 bg-white/95 px-4 py-3 space-y-1">
            {user && (
              <div className="mb-2 flex items-center gap-2 rounded-xl bg-orange-50/80 px-3 py-2.5 text-xs text-stone-600">
                <MapPin className="w-4 h-4 shrink-0 text-orange-600" />
                <span>
                  Delivering in <strong className="text-stone-800">{user.city}</strong>
                  <span className="mx-1.5 text-stone-300">·</span>
                  <span className="capitalize">{user.diet}</span>
                </span>
              </div>
            )}
            {navItems.map(({ to, label, icon: Icon }) => {
              const active = location.pathname === to;
              return (
                <Link
                  key={to}
                  to={to}
                  onClick={() => setMobileOpen(false)}
                  aria-current={active ? "page" : undefined}
                  className={`flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium ${
                    active ? "bg-orange-50 text-orange-700" : "text-stone-700"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {label}
                  {to === "/cart" && cartCount > 0 && (
                    <span key={`mobile-cart-${cartCount}`} className="cart-count ml-auto px-2 py-0.5 text-xs rounded-full bg-orange-600 text-white">
                      {cartCount}
                    </span>
                  )}
                </Link>
              );
            })}
            <button
              onClick={() => {
                setMobileOpen(false);
                handleLogout();
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium text-red-600 hover:bg-red-50"
            >
              <LogOut className="w-4 h-4" />
              Sign out
            </button>
          </div>
        )}
      </header>

      <main className="app-main flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-5">{children}</main>

      <nav className="mobile-bottom-nav" aria-label="Primary navigation">
        {navItems.map(({ to, label, icon: Icon }) => {
          const active = location.pathname === to;
          const mobileLabel = to === "/" ? "Genie" : to === "/restaurants" ? "Explore" : label;
          return (
            <Link
              key={to}
              to={to}
              aria-current={active ? "page" : undefined}
              aria-label={to === "/cart" && cartCount > 0 ? `Cart, ${cartCount} items` : mobileLabel}
              className={`mobile-bottom-nav-link ${active ? "is-active" : ""}`}
            >
              <span className="mobile-bottom-nav-icon">
                <Icon className="w-5 h-5" aria-hidden="true" />
                {to === "/cart" && cartCount > 0 && (
                  <span key={`bottom-cart-${cartCount}`} className="cart-count mobile-cart-count" aria-hidden="true">
                    {cartCount}
                  </span>
                )}
              </span>
              <span className="mobile-bottom-nav-label">{mobileLabel}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
