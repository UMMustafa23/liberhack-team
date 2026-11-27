import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import Layout from "./components/Layout";
import AiChat from "./pages/AiChat";
import Home from "./pages/Home";
import Items from "./pages/Items";
import Login from "./pages/Login";

// Add a page: create src/pages/YourPage.tsx, add a <Route> here and a link in components/Layout.tsx.
export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <div className="grid h-screen place-items-center text-slate-400">Loading…</div>;
  if (!user) return <Login />;

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="items" element={<Items />} />
        <Route path="assistant" element={<AiChat />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
