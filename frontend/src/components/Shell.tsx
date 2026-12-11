import { Activity, LayoutDashboard, LogOut, Moon, Server, Sun } from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router";
import { useLogout } from "../api/queries";
import { applyTheme, initialTheme, storeTheme, type Theme } from "../theme";

const NAV = [
  { to: "/", label: "Overview", Icon: LayoutDashboard, end: true },
  { to: "/servers", label: "Servers", Icon: Server, end: false },
];

export function Shell() {
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const logout = useLogout();
  const navigate = useNavigate();
  const next: Theme = theme === "dark" ? "light" : "dark";

  function toggleTheme() {
    applyTheme(next);
    storeTheme(next);
    setTheme(next);
  }

  return (
    <div className="oo-shell oo-shell--sidebar">
      <a className="oo-skip" href="#main">
        Skip to content
      </a>
      <aside className="oo-sidebar">
        <span className="oo-brand">
          <Activity aria-hidden="true" size={18} strokeWidth={2.5} />
          OpenOps
        </span>
        <nav aria-label="Main">
          <ul className="oo-nav">
            {NAV.map(({ to, label, Icon, end }) => (
              <li key={to}>
                <NavLink to={to} end={end} className="oo-nav__link">
                  <Icon aria-hidden="true" size={16} />
                  <span>{label}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="oo-sidebar__actions">
          <button type="button" className="oo-button" onClick={toggleTheme}>
            {next === "dark" ? (
              <Moon aria-hidden="true" size={14} />
            ) : (
              <Sun aria-hidden="true" size={14} />
            )}
            {next === "dark" ? "Dark theme" : "Light theme"}
          </button>
          <button
            type="button"
            className="oo-button"
            disabled={logout.isPending}
            onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login") })}
          >
            <LogOut aria-hidden="true" size={14} /> Sign out
          </button>
        </div>
      </aside>
      <main id="main" className="oo-main" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}
