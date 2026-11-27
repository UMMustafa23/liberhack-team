import { Home, List, LogOut, Sparkles } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth";

const APP_NAME = "LiberHack App"; // rename when you have a product name

const NAV = [
  { to: "/", label: "Home", icon: Home },
  { to: "/items", label: "Items", icon: List },
  { to: "/assistant", label: "Assistant", icon: Sparkles },
];

// Desktop: sidebar. Phone: bottom tab bar (feels like a native app when installed as a PWA).
export default function Layout() {
  const { user, logout } = useAuth();
  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium ${
      isActive ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-100"
    }`;

  return (
    <div className="min-h-screen md:flex">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-white p-4 md:flex">
        <div className="mb-6 px-3 text-lg font-semibold text-brand-700">{APP_NAME}</div>
        <nav className="flex flex-1 flex-col gap-1">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"} className={linkClass}>
              <Icon size={18} /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-100 pt-4">
          <div className="px-3 text-sm font-medium">{user?.name}</div>
          <button onClick={logout} className="mt-2 flex items-center gap-2 px-3 text-sm text-slate-500 hover:text-slate-800">
            <LogOut size={16} /> Log out
          </button>
        </div>
      </aside>

      <main className="mx-auto w-full max-w-4xl flex-1 px-4 pb-24 pt-6 md:px-8 md:pb-8">
        <Outlet />
      </main>

      <nav className="fixed inset-x-0 bottom-0 flex justify-around border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `flex flex-1 flex-col items-center gap-1 py-2.5 text-xs ${isActive ? "text-brand-600" : "text-slate-500"}`
            }
          >
            <Icon size={20} /> {label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
