import React, { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  FolderLock,
  ScanSearch,
  ScrollText,
  FileText,
  PanelLeftClose,
  PanelLeftOpen,
  UserCheck,
  Wifi,
  WifiOff,
  Upload,
} from "lucide-react";
import { Logo } from "../components/Logo";
import { api } from "../services/api";
import type { HealthResponse } from "../types";

interface AppLayoutProps {
  onOpenUpload: () => void;
  health: HealthResponse | null;
  backendOnline: boolean;
  onRefreshHealth: () => void;
}

const navItems = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/vault", label: "Evidence Vault", icon: FolderLock },
  { to: "/workspace", label: "Analysis Workspace", icon: ScanSearch },
  { to: "/audit-logs", label: "Audit Logs", icon: ScrollText },
  { to: "/reports", label: "Reports", icon: FileText },
];

const pageTitles: Record<string, { title: string; subtitle: string }> = {
  "/": {
    title: "Investigation Dashboard",
    subtitle: "Local Demonstration Workspace • Live SQLite Telemetry",
  },
  "/vault": {
    title: "Evidence Vault",
    subtitle: "AES-256-GCM Encrypted Storage & SHA-256 Integrity Ledger",
  },
  "/workspace": {
    title: "Analysis Workspace",
    subtitle: "Inspect Evidence, Verify Integrity & Review Rule-Based Findings",
  },
  "/audit-logs": {
    title: "Chain-of-Custody Audit Logs",
    subtitle: "Append-Only Chronological Investigation History",
  },
  "/reports": {
    title: "Forensic Reports",
    subtitle: "Generate & Download Verifiable PDF Investigation Reports",
  },
};

export const AppLayout: React.FC<AppLayoutProps> = ({
  onOpenUpload,
  health,
  backendOnline,
  onRefreshHealth,
}) => {
  const [collapsed, setCollapsed] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const timer = window.setInterval(onRefreshHealth, 15000);
    return () => window.clearInterval(timer);
  }, [onRefreshHealth]);

  const currentMeta = pageTitles[location.pathname] || pageTitles["/"];

  return (
    <div className="flex h-screen w-full overflow-hidden bg-canvas text-textPrimary">
      {/* Sidebar */}
      <aside
        className={`flex shrink-0 flex-col border-r border-borderSubtle bg-sidebar transition-all duration-200 ${
          collapsed ? "w-[72px]" : "w-[252px]"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-borderSubtle px-3.5">
          <Logo compact={collapsed} />
          {!collapsed && (
            <button
              type="button"
              onClick={() => setCollapsed(true)}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-cardHover hover:text-textPrimary"
              title="Collapse sidebar"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        {collapsed && (
          <div className="flex justify-center border-b border-borderSubtle py-2">
            <button
              type="button"
              onClick={() => setCollapsed(false)}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-cardHover hover:text-textPrimary"
              title="Expand sidebar"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          </div>
        )}

        <nav className="flex-1 space-y-1 p-3 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                title={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                    isActive
                      ? "bg-accent/15 text-accent border border-accent/25"
                      : "text-textSecondary border border-transparent hover:bg-cardHover hover:text-textPrimary"
                  } ${collapsed ? "justify-center px-2" : ""}`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        {/* Investigator Profile (Local Demo Workspace) */}
        <div className="border-t border-borderSubtle p-3">
          <div
            className={`flex items-center gap-2.5 rounded-lg border border-borderSubtle bg-[#0a1220] p-2.5 ${
              collapsed ? "justify-center" : ""
            }`}
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-ai/15 text-ai border border-ai/30">
              <UserCheck className="h-4 w-4" />
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-textPrimary">
                  {health?.investigator || "Dr. Elena Vance"}
                </p>
                <p className="truncate text-[10px] text-textSecondary">
                  Local Demo Workspace
                </p>
              </div>
            )}
          </div>
        </div>
      </aside>

      {/* Main content area */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Top bar */}
        <header className="flex h-16 shrink-0 items-center justify-between gap-4 border-b border-borderSubtle bg-sidebar/80 px-5 backdrop-blur">
          <div className="min-w-0">
            <h1 className="truncate text-base font-semibold tracking-tight text-textPrimary">
              {currentMeta.title}
            </h1>
            <p className="truncate text-xs text-textSecondary">{currentMeta.subtitle}</p>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            {/* Backend Status Pill */}
            <button
              type="button"
              onClick={onRefreshHealth}
              title="Click to re-check backend connection"
              className={`hidden sm:inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition ${
                backendOnline
                  ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                  : "border-red-500/40 bg-red-500/10 text-red-300"
              }`}
            >
              {backendOnline ? (
                <>
                  <Wifi className="h-3.5 w-3.5" />
                  <span>Backend Connected</span>
                </>
              ) : (
                <>
                  <WifiOff className="h-3.5 w-3.5" />
                  <span>Backend Offline</span>
                </>
              )}
            </button>

            <button type="button" onClick={onOpenUpload} className="btn-primary">
              <Upload className="h-4 w-4" />
              <span className="hidden md:inline">Upload Evidence</span>
            </button>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 overflow-y-auto p-5">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
