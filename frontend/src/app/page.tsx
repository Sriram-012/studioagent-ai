"use client";

import { useCallback, useEffect, useState } from "react";
import { Menu } from "lucide-react";
import Sidebar, { type View } from "@/components/Sidebar";
import Workspace from "@/components/Workspace";
import History from "@/components/History";
import Settings from "@/components/Settings";
import { api, type AppConfig, type Generation, type Health, type Metrics } from "@/lib/api";

const TITLES: Record<View, string> = { workspace: "Workspace", history: "History", settings: "Settings" };

export default function Home() {
  const [view, setView] = useState<View>("workspace");
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<Generation | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [c, h, m] = await Promise.all([api.config(), api.health(), api.metrics()]);
      setConfig(c);
      setHealth(h);
      setMetrics(m);
      setBackendError(null);
    } catch (e) {
      setBackendError(e instanceof Error ? e.message : "Backend unavailable");
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const openGeneration = (g: Generation) => {
    setLoaded(g);
    setView("workspace");
  };

  return (
    <div className="flex h-screen overflow-hidden bg-bg">
      <Sidebar
        view={view}
        onNavigate={(v) => {
          setView(v);
          setMobileOpen(false);
        }}
        collapsed={collapsed}
        onToggle={() => setCollapsed((c) => !c)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border px-4">
          <button className="btn-ghost !p-2 md:hidden" aria-label="Open navigation" onClick={() => setMobileOpen(true)}>
            <Menu size={16} />
          </button>
          <h1 className="text-sm font-semibold">{TITLES[view]}</h1>
          <div className="ml-auto flex items-center gap-3 text-xs text-muted">
            {backendError ? (
              <span className="text-danger">Backend offline</span>
            ) : config ? (
              <span className={config.generation_enabled ? "text-success" : "text-warn"}>
                {config.generation_enabled ? "Providers ready" : "Configuration required"}
              </span>
            ) : (
              <span>Connecting</span>
            )}
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto">
          {backendError && (
            <div role="alert" className="m-4 rounded-md border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-danger">
              {backendError}. Start the backend and reload, or set NEXT_PUBLIC_API_URL.
            </div>
          )}
          <div className={view === "workspace" ? "" : "hidden"}>
            <Workspace config={config} metrics={metrics} loaded={loaded} onChanged={refresh} />
          </div>
          {view === "history" && <History onOpen={openGeneration} onChanged={refresh} />}
          {view === "settings" && <Settings config={config} health={health} onChanged={refresh} />}
        </main>
      </div>
    </div>
  );
}
