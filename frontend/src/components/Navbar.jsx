import { NavLink } from "react-router-dom";
import { Home, Sparkles } from "lucide-react";

export default function Navbar() {
  const linkClass = ({ isActive }) =>
    `flex items-center gap-1.5 px-3 py-1.5 rounded text-sm font-medium ${
      isActive ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
    }`;

  return (
    <header className="border-b bg-white">
      <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
        <span className="font-semibold text-slate-900">
          Exterior Renovation
        </span>
        <nav className="flex gap-2">
          <NavLink to="/" end className={linkClass}>
            <Home className="h-4 w-4" /> Home
          </NavLink>
          <NavLink to="/studio" className={linkClass}>
            <Sparkles className="h-4 w-4" /> Studio
          </NavLink>
        </nav>
      </div>
    </header>
  );
}
