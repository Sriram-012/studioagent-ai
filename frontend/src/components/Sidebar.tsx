"use client";

import { Clock, Layers, PanelLeftClose, PanelLeftOpen, Settings as SettingsIcon, Sparkles, X } from "lucide-react";

export type View = "workspace" | "history" | "settings";

const ITEMS: { id: View; label: string; icon: typeof Layers }[] = [
  { id: "workspace", label: "Workspace", icon: Layers },
  { id: "history", label: "History", icon: Clock },
  { id: "settings", label: "Settings", icon: SettingsIcon },
];

type Props = {
  view: View;
  onNavigate: (v: View) => void;
  collapsed: boolean;
  onToggle: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
};

export default function Sidebar({ view, onNavigate, collapsed, onToggle, mobileOpen, onCloseMobile }: Props) {
  return (
    <>
      {mobileOpen && <div className="fixed inset-0 z-30 bg-black/60 md:hidden" onClick={onCloseMobile} aria-hidden />}
      <aside
        aria-label="Primary"
        className={`fixed inset-y-0 left-0 z-40 flex shrink-0 flex-col border-r border-border bg-surface transition-all duration-200 md:static ${
          mobileOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        } ${collapsed ? "w-60 md:w-14" : "w-60"}`}
      >
        <div className="flex h-14 items-center gap-2 border-b border-border px-3">
          {!collapsed && (
            <>
              <Sparkles size={18} className="shrink-0 text-accent" />
              <span className="truncate text-sm font-semibold">StudioAgent AI</span>
            </>
          )}
          <button
            onClick={onToggle}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className={`hidden rounded-md p-1.5 text-muted transition-colors hover:bg-white/5 hover:text-text md:inline-flex ${
              collapsed ? "mx-auto" : "ml-auto"
            }`}
          >
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </button>
          <button className="ml-auto text-muted hover:text-text md:hidden" onClick={onCloseMobile} aria-label="Close navigation">
            <X size={16} />
          </button>
        </div>
        <nav className="flex-1 space-y-1 p-2">
          {ITEMS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => onNavigate(id)}
              title={label}
              aria-current={view === id ? "page" : undefined}
              className={`flex w-full items-center gap-3 rounded-md px-2.5 py-2 text-sm transition-colors ${
                view === id ? "bg-primary/15 text-text" : "text-muted hover:bg-white/5 hover:text-text"
              }`}
            >
              <Icon size={16} className={`shrink-0 ${view === id ? "text-accent" : ""}`} />
              {!collapsed && <span>{label}</span>}
            </button>
          ))}
        </nav>
      </aside>
    </>
  );
}
