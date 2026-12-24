import {
  CakeSlice,
  Coffee,
  CookingPot,
  Drumstick,
  Pizza,
  Sandwich,
} from "lucide-react";

export default function FoodBackdrop() {
  return (
    <div className="food-backdrop" aria-hidden="true">
      <Pizza className="food-floater food-floater-pizza" />
      <Sandwich className="food-floater food-floater-burger" />
      <CookingPot className="food-floater food-floater-biryani" />
      <Drumstick className="food-floater food-floater-chicken" />
      <CakeSlice className="food-floater food-floater-dessert" />
      <Coffee className="food-floater food-floater-coffee" />
    </div>
  );
}
