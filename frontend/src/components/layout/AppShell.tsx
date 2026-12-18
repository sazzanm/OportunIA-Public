import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  BarChart3,
  Bell,
  Bookmark,
  Briefcase,
  Building2,
  Calculator,
  CalendarDays,
  CheckCheck,
  ChevronLeft,
  ChevronRight,
  Coins,
  FileText,
  Gavel,
  Info,
  LayoutDashboard,
  Loader2,
  Menu,
  Moon,
  Radar,
  RefreshCw,
  Search,
  Settings,
  Sparkles,
  Sun,
  Tags,
  UserCheck,
  Users,
  Zap,
} from "lucide-react";

import { api } from "@/services/api";
import type { NotificationItem } from "@/types/api";
import { formatDateCL } from "@/utils/format";
import { Badge, Button, cn } from "@/components/ui/primitives";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  badge?: string;
}

const NAV_GROUPS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: "Principal",
    items: [
      { to: "/", label: "Inicio", icon: <LayoutDashboard className="h-4 w-4" /> },
      { to: "/radar", label: "Radar de oportunidades", icon: <Radar className="h-4 w-4" /> },
      { to: "/compra-agil", label: "Compra Ágil", icon: <Zap className="h-4 w-4" /> },
      { to: "/licitaciones", label: "Licitaciones", icon: <Gavel className="h-4 w-4" /> },
      { to: "/sin-capital", label: "Sin capital", icon: <Coins className="h-4 w-4" /> },
    ],
  },
  {
    title: "Seguimiento",
    items: [
      { to: "/favoritos", label: "Favoritos", icon: <Bookmark className="h-4 w-4" /> },
      { to: "/postulaciones", label: "Mis postulaciones", icon: <Briefcase className="h-4 w-4" /> },
      { to: "/calendario", label: "Calendario", icon: <CalendarDays className="h-4 w-4" /> },
    ],
  },
  {
    title: "Inteligencia",
    items: [
      { to: "/inteligencia-mercado", label: "Inteligencia de mercado", icon: <BarChart3 className="h-4 w-4" /> },
      { to: "/compradores", label: "Organismos compradores", icon: <Building2 className="h-4 w-4" /> },
      { to: "/proveedores", label: "Proveedores", icon: <Users className="h-4 w-4" /> },
      { to: "/calculadora", label: "Calculadora", icon: <Calculator className="h-4 w-4" /> },
    ],
  },
  {
    title: "Sistema",
    items: [
      { to: "/palabras-clave", label: "Palabras clave", icon: <Tags className="h-4 w-4" /> },
      { to: "/documentos", label: "Documentos", icon: <FileText className="h-4 w-4" /> },
      { to: "/configuracion", label: "Configuración", icon: <Settings className="h-4 w-4" /> },
    ],
  },
];

const STAGE_LABELS: Record<string, string> = {
  starting: "Iniciando",
  compra_agil: "Compra Ágil",
  licitaciones: "Licitaciones",
  enriching: "Enriqueciendo detalles",
  analyzing: "Analizando compatibilidad y Capital $0",
  finished: "Finalizando",
};

export function AppShell({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [syncNotice, setSyncNotice] = useState<string | null>(null);
  const [waitingForSync, setWaitingForSync] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const notifRef = useRef<HTMLDivElement | null>(null);
  const lastActiveRunIdRef = useRef<number | null>(null);

  const [darkMode, setDarkMode] = useState<boolean>(() => {
    return localStorage.getItem("oportunia_theme") === "dark";
  });

  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) {
      root.classList.add("dark");
      localStorage.setItem("oportunia_theme", "dark");
    } else {
      root.classList.remove("dark");
      localStorage.setItem("oportunia_theme", "light");
    }
  }, [darkMode]);

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: api.getHealth,
    refetchInterval: 60_000,
  });

  const syncStatusQuery = useQuery({
    queryKey: ["sync-status"],
    queryFn: api.getSyncStatus,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (data?.active_run || waitingForSync) {
        return 2000;
      }
      return 30_000;
    },
  });

  const unreadCountQuery = useQuery({
    queryKey: ["notifications-unread-count"],
    queryFn: api.getUnreadNotificationsCount,
    refetchInterval: 30_000,
  });

  const notificationsQuery = useQuery({
    queryKey: ["notifications-list"],
    queryFn: () => api.listNotifications(false, 30),
    enabled: notifOpen,
  });

  const markReadMutation = useMutation({
    mutationFn: (id: number) => api.markNotificationRead(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications-unread-count"] });
      queryClient.invalidateQueries({ queryKey: ["notifications-list"] });
    },
  });

  const markAllReadMutation = useMutation({
    mutationFn: api.markAllNotificationsRead,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications-unread-count"] });
      queryClient.invalidateQueries({ queryKey: ["notifications-list"] });
    },
  });

  const scanNotifMutation = useMutation({
    mutationFn: api.scanNotifications,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications-unread-count"] });
      queryClient.invalidateQueries({ queryKey: ["notifications-list"] });
    },
  });

  useEffect(() => {
    if (!notifOpen) return;
    const handleOutside = (event: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(event.target as Node)) {
        setNotifOpen(false);
      }
    };
    const handleEsc = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setNotifOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEsc);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEsc);
    };
  }, [notifOpen]);

  const handleNotificationClick = (item: NotificationItem) => {
    if (!item.is_read) {
      markReadMutation.mutate(item.id);
    }
    setNotifOpen(false);
    if (item.action_path) {
      navigate(item.action_path);
    }
  };

  const activeRun = syncStatusQuery.data?.active_run ?? null;

  useEffect(() => {
    if (activeRun) {
      lastActiveRunIdRef.current = activeRun.id;
      setWaitingForSync(false);
    } else if (lastActiveRunIdRef.current !== null && syncStatusQuery.data) {
      const finishedId = lastActiveRunIdRef.current;
      lastActiveRunIdRef.current = null;
      setWaitingForSync(false);

      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["favorites"] });
      queryClient.invalidateQueries({ queryKey: ["opportunity"] });

      const finishedRun =
        syncStatusQuery.data.recent_runs.find((r) => r.id === finishedId) ??
        syncStatusQuery.data.recent_runs[0];
      if (finishedRun) {
        if (finishedRun.status === "success" || finishedRun.status === "partial") {
          setSyncNotice(
            `Sincronización finalizada: ${finishedRun.records_created} nuevas, ${finishedRun.records_updated} actualizadas y ${finishedRun.details_enriched} detalles enriquecidos.`
          );
        } else {
          setSyncNotice(
            finishedRun.error_message ||
              `Sincronización finalizada con estado ${finishedRun.status}.`
          );
        }
      }
    }
  }, [activeRun, syncStatusQuery.data, queryClient]);

  const syncMutation = useMutation({
    mutationFn: () =>
      api.runSync({ source: "all", max_pages: 2, enrich_limit: 5 }),
    onMutate: () => {
      setSyncNotice(null);
      setWaitingForSync(true);
    },
    onSuccess: (run) => {
      if (run.status === "running") {
        lastActiveRunIdRef.current = run.id;
        queryClient.setQueryData(["sync-status"], (prev: typeof syncStatusQuery.data) =>
          prev ? { ...prev, active_run: run } : prev
        );
        queryClient.invalidateQueries({ queryKey: ["sync-status"] });
      } else {
        setWaitingForSync(false);
        queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
        queryClient.invalidateQueries({ queryKey: ["opportunities"] });
        queryClient.invalidateQueries({ queryKey: ["favorites"] });
        queryClient.invalidateQueries({ queryKey: ["sync-status"] });
        if (run.status === "success") {
          setSyncNotice(
            `Sincronización completada: ${run.records_created} nuevas, ${run.records_updated} actualizadas.`
          );
        } else {
          setSyncNotice(
            run.error_message || `Sincronización finalizada con estado ${run.status}.`
          );
        }
      }
    },
    onError: (err: Error) => {
      setWaitingForSync(false);
      setSyncNotice(err.message);
    },
  });

  const handleGlobalSearch = (e: FormEvent) => {
    e.preventDefault();
    const q = searchTerm.trim();
    navigate(q ? `/radar?q=${encodeURIComponent(q)}` : "/radar");
    setMobileOpen(false);
  };

  const quota = syncStatusQuery.data?.quota;
  const lastSync = syncStatusQuery.data?.last_effective_sync_at;
  const ticketOk = healthQuery.data?.ticket_configured ?? false;
  const isSyncRunning = Boolean(activeRun) || syncMutation.isPending || waitingForSync;

  return (
    <div className="flex min-h-screen bg-canvas text-ink">
      {/* Sidebar desktop */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex flex-col border-r border-border bg-surface transition-all duration-200 lg:static",
          collapsed ? "w-16" : "w-64",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-3.5">
          {!collapsed ? (
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
                <Radar className="h-4 w-4" />
              </div>
              <div className="leading-tight">
                <span className="block text-sm font-bold tracking-tight">OportunIA</span>
                <span className="block text-[11px] text-muted">Inteligencia Mercado Público</span>
              </div>
            </div>
          ) : (
            <div className="mx-auto flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
              <Radar className="h-4 w-4" />
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            className="hidden rounded-md p-1 text-muted hover:bg-slate-100 hover:text-ink dark:hover:bg-slate-800 lg:inline-flex"
            aria-label={collapsed ? "Expandir menú lateral" : "Colapsar menú lateral"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.title}>
              {!collapsed ? (
                <p className="mb-1 px-2.5 text-xs font-medium text-muted">
                  {group.title}
                </p>
              ) : null}
              <ul className="space-y-0.5">
                {group.items.map((item) => (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end={item.to === "/"}
                      onClick={() => setMobileOpen(false)}
                      title={collapsed ? item.label : undefined}
                      className={({ isActive }) =>
                        cn(
                          "flex items-center justify-between rounded-lg px-2.5 py-2 text-sm font-medium transition-colors",
                          isActive
                            ? "bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300"
                            : "text-muted hover:bg-slate-100 hover:text-ink dark:hover:bg-slate-800/70"
                        )
                      }
                    >
                      <span className="flex items-center gap-2.5 truncate">
                        {item.icon}
                        {!collapsed ? <span className="truncate">{item.label}</span> : null}
                      </span>
                      {!collapsed && item.badge ? (
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-muted dark:bg-slate-800">
                          {item.badge}
                        </span>
                      ) : null}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        {!collapsed ? (
          <div className="border-t border-border p-3 text-[11px] text-muted">
            <div className="flex items-center justify-between">
              <span>Modo local seguro</span>
              <span className="font-mono tabular-nums">127.0.0.1</span>
            </div>
          </div>
        ) : null}
      </aside>

      {mobileOpen ? (
        <div
          className="fixed inset-0 z-30 bg-slate-950/40 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      ) : null}

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-border bg-surface/95 px-4 backdrop-blur">
          <div className="flex items-center gap-2.5 flex-1 max-w-xl">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-1.5 text-muted hover:bg-slate-100 lg:hidden dark:hover:bg-slate-800"
              aria-label="Abrir navegación"
            >
              <Menu className="h-5 w-5" />
            </button>
            <form onSubmit={handleGlobalSearch} className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
              <input
                type="search"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Buscar oportunidades por palabra clave, código o institución..."
                className="h-9 w-full rounded-lg border border-border bg-canvas pl-9 pr-3 text-sm text-ink placeholder:text-muted focus:border-blue-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/30"
              />
            </form>
          </div>

          <div className="flex items-center gap-2">
            <div className="hidden items-center gap-2 md:flex">
              <Badge variant={ticketOk ? "green" : "amber"}>
                <Activity className="h-3 w-3" />
                {ticketOk ? "Ticket configurado" : "Sin ticket (.env)"}
              </Badge>
              {quota ? (
                <Badge
                  variant={quota.is_any_suspended ? "red" : "neutral"}
                  className="tabular-nums"
                >
                  Cuota: {quota.requests_used}/{quota.daily_budget}
                </Badge>
              ) : null}
              <span className="hidden text-xs text-muted tabular-nums xl:inline">
                Última sync: {lastSync ? formatDateCL(lastSync) : "Sin ejecuciones"}
              </span>
            </div>

            <Button
              size="sm"
              onClick={() => syncMutation.mutate()}
              disabled={isSyncRunning}
              title="Sincronizar Compra Ágil y Licitaciones activas"
            >
              <RefreshCw
                className={cn("h-3.5 w-3.5", isSyncRunning && "animate-spin")}
              />
              <span className="hidden sm:inline">
                {isSyncRunning ? "Sincronizando..." : "Sincronizar"}
              </span>
            </Button>

            <div ref={notifRef} className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                className={cn(
                  "relative rounded-lg p-2 text-muted hover:bg-slate-100 hover:text-ink dark:hover:bg-slate-800",
                  notifOpen && "bg-slate-100 text-ink dark:bg-slate-800"
                )}
                title="Centro de notificaciones y alertas"
                aria-label="Notificaciones y alertas"
                aria-expanded={notifOpen}
              >
                <Bell className="h-4 w-4" />
                {(unreadCountQuery.data?.unread_count ?? 0) > 0 ? (
                  <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white tabular-nums">
                    {unreadCountQuery.data!.unread_count > 99
                      ? "99+"
                      : unreadCountQuery.data!.unread_count}
                  </span>
                ) : null}
              </button>

              {notifOpen ? (
                <div
                  role="dialog"
                  aria-label="Centro de notificaciones"
                  className="absolute right-0 mt-2 w-96 sm:w-[440px] max-w-[calc(100vw-2rem)] rounded-xl border border-border bg-surface shadow-xl z-50 overflow-hidden"
                >
                  <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="text-sm font-semibold text-ink whitespace-nowrap">Notificaciones</span>
                      <Badge variant="neutral" className="tabular-nums whitespace-nowrap shrink-0">
                        {unreadCountQuery.data?.unread_count ?? 0} sin leer
                      </Badge>
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        onClick={() => scanNotifMutation.mutate()}
                        disabled={scanNotifMutation.isPending}
                        className="inline-flex items-center gap-1 whitespace-nowrap rounded-md px-2 py-1 text-[11px] font-medium text-blue-600 hover:bg-blue-50 dark:text-blue-400 dark:hover:bg-blue-950/50 disabled:opacity-50"
                        title="Escanear alertas ahora"
                      >
                        <Sparkles
                          className={cn(
                            "h-3 w-3 shrink-0",
                            scanNotifMutation.isPending && "animate-spin"
                          )}
                        />
                        Escanear
                      </button>
                      <button
                        type="button"
                        onClick={() => markAllReadMutation.mutate()}
                        disabled={markAllReadMutation.isPending}
                        className="inline-flex items-center gap-1 whitespace-nowrap rounded-md px-2 py-1 text-[11px] font-medium text-muted hover:bg-slate-100 hover:text-ink dark:hover:bg-slate-800 disabled:opacity-50"
                        title="Marcar todas como leídas"
                      >
                        <CheckCheck className="h-3.5 w-3.5 shrink-0" />
                        Marcar leídas
                      </button>
                    </div>
                  </div>

                  <div className="max-h-96 overflow-y-auto divide-y divide-border">
                    {notificationsQuery.isLoading ? (
                      <div className="p-4 text-xs text-muted flex items-center gap-2">
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Cargando notificaciones...
                      </div>
                    ) : notificationsQuery.isError ? (
                      <div className="p-4 text-xs text-red-600">
                        No se pudieron cargar las notificaciones.
                      </div>
                    ) : (notificationsQuery.data?.length ?? 0) === 0 ? (
                      <div className="p-6 text-center text-xs text-muted">
                        Sin notificaciones registradas. Usa «Escanear alertas» para verificar cierres y vencimientos.
                      </div>
                    ) : (
                      notificationsQuery.data!.map((item) => {
                        const SeverityIcon =
                          item.severity === "danger"
                            ? AlertCircle
                            : item.severity === "warning"
                              ? AlertTriangle
                              : Info;
                        const iconTone =
                          item.severity === "danger"
                            ? "text-red-600 dark:text-red-400"
                            : item.severity === "warning"
                              ? "text-amber-600 dark:text-amber-400"
                              : item.severity === "success"
                                ? "text-emerald-600 dark:text-emerald-400"
                                : "text-blue-600 dark:text-blue-400";

                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => handleNotificationClick(item)}
                            className={cn(
                              "w-full text-left px-4 py-3 transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/60 flex items-start gap-2.5",
                              !item.is_read && "bg-blue-50/40 dark:bg-blue-950/20"
                            )}
                          >
                            <SeverityIcon className={cn("h-4 w-4 mt-0.5 shrink-0", iconTone)} />
                            <div className="min-w-0 flex-1 space-y-0.5">
                              <div className="flex items-center justify-between gap-2">
                                <span
                                  className={cn(
                                    "text-xs truncate",
                                    item.is_read ? "font-medium text-ink" : "font-semibold text-ink"
                                  )}
                                >
                                  {item.title}
                                </span>
                                {!item.is_read ? (
                                  <span className="h-2 w-2 shrink-0 rounded-full bg-blue-600" />
                                ) : null}
                              </div>
                              <p className="text-[11px] text-muted line-clamp-2">{item.message}</p>
                              <p className="text-[10px] text-muted tabular-nums">
                                {formatDateCL(item.created_at)}
                              </p>
                            </div>
                          </button>
                        );
                      })
                    )}
                  </div>

                  <div className="border-t border-border bg-canvas/70 px-4 py-2 flex items-center justify-between text-[11px]">
                    <button
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        navigate("/configuracion?tab=connection");
                      }}
                      className="font-medium text-blue-600 hover:underline dark:text-blue-400"
                    >
                      Horarios silenciosos y programador
                    </button>
                    <button
                      type="button"
                      onClick={() => setNotifOpen(false)}
                      className="text-muted hover:text-ink"
                    >
                      Cerrar
                    </button>
                  </div>
                </div>
              ) : null}
            </div>

            <button
              type="button"
              onClick={() => setDarkMode((v) => !v)}
              className="rounded-lg p-2 text-muted hover:bg-slate-100 hover:text-ink dark:hover:bg-slate-800"
              title={darkMode ? "Cambiar a tema claro" : "Cambiar a tema oscuro"}
              aria-label="Cambiar tema"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <button
              type="button"
              onClick={() => navigate("/configuracion?tab=profile")}
              className="rounded-lg p-2 text-muted hover:bg-slate-100 hover:text-ink dark:hover:bg-slate-800"
              title="Perfil comercial y tributario"
              aria-label="Perfil comercial"
            >
              <UserCheck className="h-4 w-4" />
            </button>
          </div>
        </header>

        {/* Non-blocking live sync progress banner */}
        {activeRun ? (
          <div
            role="status"
            aria-live="polite"
            className="border-b border-blue-200 bg-blue-50/90 px-4 py-2.5 text-xs text-blue-950 dark:border-blue-900 dark:bg-blue-950/50 dark:text-blue-100"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <Loader2 className="h-4 w-4 shrink-0 animate-spin text-blue-600 dark:text-blue-400" />
                <div>
                  <span className="font-semibold">
                    Sincronización en curso
                    {activeRun.stage
                      ? `: ${STAGE_LABELS[activeRun.stage] ?? activeRun.stage}`
                      : ""}
                  </span>
                  {activeRun.progress_message ? (
                    <span className="ml-2 text-blue-800 dark:text-blue-200">
                      {activeRun.progress_message}
                    </span>
                  ) : null}
                </div>
              </div>
              <div className="flex items-center gap-3 text-[11px] font-medium tabular-nums text-blue-800 dark:text-blue-200">
                <span>Leídas: {activeRun.records_fetched}</span>
                <span>Nuevas: {activeRun.records_created}</span>
                <span>Actualizadas: {activeRun.records_updated}</span>
                <span>Detalles: {activeRun.details_enriched}</span>
              </div>
            </div>
          </div>
        ) : null}

        {!activeRun && syncNotice ? (
          <div className="border-b border-border bg-blue-50 px-4 py-2 text-xs text-blue-900 dark:bg-blue-950/40 dark:text-blue-200 flex items-center justify-between">
            <span>{syncNotice}</span>
            <button
              type="button"
              className="font-medium underline ml-4"
              onClick={() => setSyncNotice(null)}
            >
              Cerrar
            </button>
          </div>
        ) : null}

        <main className="flex-1 p-4 md:p-6">{children}</main>

        <footer className="border-t border-border bg-surface/60 px-6 py-3 text-xs text-muted flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
          <span>
            Datos oficiales de compras públicas obtenidos desde la{" "}
            <strong className="font-medium text-ink">Dirección ChileCompra / Mercado Público</strong>.
          </span>
          <span>
            OportunIA diferencia los datos oficiales de sus propios análisis y estimaciones locales.
          </span>
        </footer>
      </div>
    </div>
  );
}
