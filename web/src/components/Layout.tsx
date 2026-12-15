import { useQueryClient } from "@tanstack/react-query";
import { NavLink, Outlet } from "react-router";
import { useStatus } from "../api/hooks";
import { clearSession } from "../auth/session";
import { fmtMinutes } from "../lib/format";
import { Button, cx } from "./ui";

const NAV = [
  ["/", "Today"],
  ["/emergency", "Emergency"],
  ["/rules", "Rules"],
  ["/settings", "Settings"],
  ["/contacts", "Contacts"],
  ["/devices", "Devices"],
  ["/history", "History"],
] as const;

function LockPill() {
  const { data } = useStatus();
  if (!data) return null;
  const { locked } = data.lock;
  return (
    <span
      className={cx(
        "rounded-full px-3 py-1 text-xs font-medium tabular-nums",
        locked
          ? "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300"
          : "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
      )}
    >
      {locked ? "🔒 Phone locked" : "🔓 Phone unlocked"} ·{" "}
      {fmtMinutes(data.progress.verified_minutes)} / {fmtMinutes(data.progress.required_minutes)}
    </span>
  );
}

export function Layout() {
  const qc = useQueryClient();
  const logout = () => {
    clearSession("logout");
    qc.clear();
  };
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <span className="text-lg font-semibold tracking-tight">FocusLock</span>
          <div className="flex items-center gap-3">
            <LockPill />
            <Button variant="ghost" onClick={logout}>Log out</Button>
          </div>
        </div>
        <nav className="mx-auto flex max-w-5xl gap-1 overflow-x-auto px-2 pb-2" aria-label="Main">
          {NAV.map(([to, label]) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                cx(
                  "rounded-lg px-3 py-1.5 text-sm whitespace-nowrap",
                  isActive
                    ? "bg-indigo-50 font-medium text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"
                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800",
                )
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8">
        <Outlet />
      </main>
    </div>
  );
}
