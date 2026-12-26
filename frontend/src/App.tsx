import React, { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import Layout from "./components/Layout";
import { LoadingSpinner } from "./components/Badges";
import { LoginPage, SignupPage } from "./pages/AuthPages";
import GenieChatPage from "./pages/GenieChatPage";
import RestaurantsPage from "./pages/RestaurantsPage";
import CartPage from "./pages/CartPage";
import OrdersPage from "./pages/OrdersPage";
import ProfilePage from "./pages/ProfilePage";
import GroupOrderPage from "./pages/GroupOrderPage";
import { api } from "./services/api";
import FoodBackdrop from "./components/FoodBackdrop";

function ProtectedRoutes() {
  const { user, loading } = useAuth();
  const [cartCount, setCartCount] = useState(0);

  const refreshCartCount = async () => {
    try {
      const c = await api.getCart();
      setCartCount(c.item_count);
    } catch {
      setCartCount(0);
    }
  };

  useEffect(() => {
    if (user) {
      void refreshCartCount();
    }
  }, [user]);

  if (loading) {
    return (
      <div className="auth-scene min-h-screen flex items-center justify-center">
        <FoodBackdrop />
        <LoadingSpinner label="Loading Twiggy Genie..." />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return (
    <Layout cartCount={cartCount}>
      <Routes>
        <Route path="/" element={<GenieChatPage onCartUpdated={refreshCartCount} />} />
        <Route path="/restaurants" element={<RestaurantsPage onCartUpdated={refreshCartCount} />} />
        <Route path="/cart" element={<CartPage onCartUpdated={refreshCartCount} />} />
        <Route path="/orders" element={<OrdersPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/group/:shareCode" element={<GroupOrderPage onCartUpdated={refreshCartCount} />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/signup" element={<SignupPage />} />
          <Route path="/*" element={<ProtectedRoutes />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
