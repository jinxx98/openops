import {
  Activity,
  Bell,
  LayoutDashboard,
  LogOut,
  Moon,
  ScrollText,
  Server,
  Sun,
} from "lucide-react";
import { useEffect } from "react";
import { NavLink, Outlet, useNavigate } from "react-router";
import { useLogout, useServers } from "../api/queries";
import { NewAlertNotices } from "../features/alerts/NewAlertNotices";
import { useTheme } from "../themeContext";

const NAV = [
  { to: "/", label: "Overview", Icon: LayoutDashboard, end: true },
  { to: "/servers", label: "Servers", Icon: Server, end: false },
  { to: "/alerts", label: "Alerts", Icon: Bell, end: false },
  { to: "/events", label: "Events", Icon: ScrollText, end: false },
];

/** Open alerts across the fleet, from the server list every view already polls. */
function useAlertCount() {
  const servers = useServers();
  const list = servers.data ?? [];
  return {
    open: list.reduce((sum, s) => sum + s.firing_alerts, 0),
    unverified: list.reduce((sum, s) => sum + s.stale_alerts, 0),
  };
}

export function Shell() {
  const { theme, toggle: toggleTheme } = useTheme();
  const logout = useLogout();
  const navigate = useNavigate();
  const next = theme === "dark" ? "light" : "dark";
  const count = useAlertCount();
  useEffect(() => {
    document.title = count.open ? `(${count.open}) OpenOps` : "OpenOps";
    return () => {
      document.title = "OpenOps";
    };
  }, [count.open]);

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
                  {to === "/alerts" && count.open > 0 && (
                    <>
                      <span className="oo-nav__count" aria-hidden="true">
                        {count.open}
                      </span>
                      <span className="oo-visually-hidden">
                        , {count.open} open
                        {count.unverified ? `, ${count.unverified} unverified` : ""}
                      </span>
                    </>
                  )}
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
            onClick={() => logout.mutate(undefined, { onSuccess: () => navigate("/login") })}
          >
            <LogOut aria-hidden="true" size={14} /> Sign out
          </button>
        </div>
      </aside>
      <main id="main" className="oo-main" tabIndex={-1}>
        {logout.error && (
          <p role="alert" className="oo-alert oo-tone-crit">
            Sign-out failed: {logout.error.message} You are still signed in.
          </p>
        )}
        <NewAlertNotices />
        <Outlet />
      </main>
    </div>
  );
}
