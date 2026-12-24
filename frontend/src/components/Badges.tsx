import React from "react";
import {
  ArrowRight,
  Egg,
  Flame,
  Leaf,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Store,
  UtensilsCrossed,
} from "lucide-react";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS = [
  { value: "veg", label: "Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-Veg" },
];
const ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];

export { CITIES, DIETS, ALLERGENS };

export function DishArtwork({
  vegType,
  className = "",
}: {
  vegType?: string;
  className?: string;
}) {
  const tone = vegType === "veg" ? "veg" : vegType === "egg" ? "egg" : vegType === "nonveg" ? "nonveg" : "mixed";
  return (
    <div className={`dish-art dish-art-${tone} ${className}`} aria-hidden="true">
      <span className="dish-art-glow" />
      <span className="dish-art-ring dish-art-ring-one" />
      <span className="dish-art-ring dish-art-ring-two" />
      <span className="dish-art-plate">
        <UtensilsCrossed className="dish-art-icon" />
      </span>
      <Sparkles className="dish-art-sparkle" />
      <span className="dish-art-dot" />
    </div>
  );
}

export function DietBadge({ vegType, jainFriendly }: { vegType: string; jainFriendly?: boolean }) {
  if (jainFriendly) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
        <Leaf className="w-3 h-3" />
        Jain
      </span>
    );
  }
  const styles =
    vegType === "veg"
      ? "bg-green-50 text-green-700 border-green-200"
      : vegType === "egg"
      ? "bg-amber-50 text-amber-700 border-amber-200"
      : "bg-red-50 text-red-700 border-red-200";
  const label = vegType === "veg" ? "Veg" : vegType === "egg" ? "Egg" : "Non-Veg";
  const Icon = vegType === "veg" ? Leaf : vegType === "egg" ? Egg : UtensilsCrossed;
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border ${styles}`}>
      <Icon className="w-3 h-3" />
      {label}
    </span>
  );
}

export function SpiceBadge({ level }: { level: number }) {
  if (level <= 0) return <span className="text-[11px] text-stone-400">No spice</span>;
  const label = level >= 4 ? "Very Spicy" : level === 3 ? "Spicy" : level === 2 ? "Medium" : "Mild";
  const color = level >= 4 ? "text-red-600" : level === 3 ? "text-orange-600" : "text-amber-600";
  return (
    <span className={`inline-flex items-center gap-1 text-[11px] font-medium ${color}`}>
      <Flame className="w-3.5 h-3.5" />
      {label} ({level}/5)
    </span>
  );
}

export function LoadingSpinner({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-8 text-stone-500 text-sm">
      <div className="w-5 h-5 border-2 border-orange-200 border-t-orange-600 rounded-full animate-spin" />
      <span>{label}</span>
    </div>
  );
}

export function RestaurantSkeletons() {
  return (
    <div className="restaurant-skeleton-grid" role="status" aria-label="Loading restaurants">
      {Array.from({ length: 6 }, (_, index) => (
        <div key={index} className="surface-card restaurant-skeleton">
          <span className="skeleton-block skeleton-art" />
          <span className="skeleton-block skeleton-title" />
          <span className="skeleton-block skeleton-subtitle" />
          <span className="skeleton-block skeleton-row" />
          <span className="skeleton-block skeleton-button" />
        </div>
      ))}
      <span className="sr-only">Loading restaurants...</span>
    </div>
  );
}

export function HighValueBanner({ message }: { message?: string | null }) {
  return (
    <div className="alert-enter flex items-start gap-2.5 p-3 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 text-xs">
      <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
      <div>
        <p className="font-semibold">Extra Approval Required (&gt; ₹2,000)</p>
        <p className="mt-0.5">
          {message || "This order exceeds ₹2,000. Please review every item carefully and explicitly confirm."}
        </p>
      </div>
    </div>
  );
}

export function EmptyGenieHero({ onExplore }: { onExplore: () => void }) {
  return (
    <div className="genie-hero relative overflow-hidden">
      <div className="genie-hero-copy">
        <span className="genie-eyebrow">
          <Sparkles className="w-3.5 h-3.5" />
          Your AI food concierge
        </span>
        <h2>Cravings? We&apos;ll find your perfect match.</h2>
        <p>
          Discover delicious meals, explore local menus, and order exactly what you&apos;re craving.
          Your preferences and safety rules stay in the picture.
        </p>
        <div className="genie-hero-actions">
          <button type="button" onClick={onExplore} className="primary-action">
            <Store className="w-4 h-4" />
            Explore menus
            <ArrowRight className="w-4 h-4" />
          </button>
          <span className="genie-safety-note">
            <ShieldCheck className="w-4 h-4" />
            Your food, your rules
          </span>
        </div>
      </div>
      <div className="genie-hero-visual" aria-hidden="true">
        <DishArtwork className="genie-hero-art" />
        <span className="genie-floating-icon genie-floating-icon-one"><Flame className="w-5 h-5" /></span>
        <span className="genie-floating-icon genie-floating-icon-two"><Leaf className="w-5 h-5" /></span>
        <span className="genie-hero-orbit" />
      </div>
    </div>
  );
}
