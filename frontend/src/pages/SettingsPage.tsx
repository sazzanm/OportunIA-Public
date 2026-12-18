import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  BellOff,
  CheckCircle2,
  Clock,
  Cpu,
  FlaskConical,
  KeyRound,
  Pause,
  Play,
  PlugZap,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldAlert,
  UserCog,
  Wrench,
} from "lucide-react";

import { api } from "@/services/api";
import type {
  ProfileScenarioSimulation,
  TestConnectionResponse,
  UserProfile,
} from "@/types/api";
import { CHILE_REGIONS, formatCLP, formatDateCL } from "@/utils/format";
import { Badge, Button, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { AiAndBackupsTab } from "@/components/settings/AiAndBackupsTab";

const profileFormSchema = z.object({
  display_name: z.string().min(1, "Requerido"),
  profession: z.string().min(2, "Requerido"),
  years_experience: z.coerce.number().int().min(0).max(60),
  region_code: z.coerce.number().int().min(1).max(16),
  commune: z.string().min(2, "Requerido"),
  employment_status: z.string().min(2, "Requerido"),
  available_capital_clp: z.coerce.number().min(0),
  merchandise_capital_clp: z.coerce.number().min(0),
  hourly_rate_target_clp: z.coerce.number().min(0),
  weekly_available_hours: z.coerce.number().int().min(1).max(100),
  prefers_individual_execution: z.boolean(),
  has_vehicle: z.boolean(),
  person_type: z.string().min(1),
  tax_regime: z.string().min(1),
  can_issue_boleta_honorarios: z.boolean(),
  can_issue_factura: z.boolean(),
  has_first_category: z.boolean(),
  has_emt_classification: z.boolean(),
  is_mp_registered: z.boolean(),
  is_mp_habil: z.boolean(),
  mp_accreditation_valid_until: z.string().optional().nullable(),
});

type ProfileFormValues = z.infer<typeof profileFormSchema>;

type SettingsTab = "connection" | "profile" | "params" | "ai_backups";

export function SettingsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = searchParams.get("tab");
  const initialTab: SettingsTab =
    rawTab === "profile" || rawTab === "params" || rawTab === "ai_backups"
      ? rawTab
      : "connection";
  const [activeTab, setActiveTab] = useState<SettingsTab>(initialTab);
  const queryClient = useQueryClient();
  const [connResult, setConnResult] = useState<TestConnectionResponse | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [simulations, setSimulations] = useState<ProfileScenarioSimulation[] | null>(null);

  useEffect(() => {
    const t = searchParams.get("tab");
    if (t === "connection" || t === "profile" || t === "params" || t === "ai_backups") {
      setActiveTab(t);
    }
  }, [searchParams]);

  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: api.getSettings,
  });

  const syncStatusQuery = useQuery({
    queryKey: ["sync-status"],
    queryFn: api.getSyncStatus,
  });

  const profileQuery = useQuery({
    queryKey: ["profile"],
    queryFn: api.getProfile,
  });

  const schedulerQuery = useQuery({
    queryKey: ["scheduler-status"],
    queryFn: api.getSchedulerStatus,
  });

  const notifPrefsQuery = useQuery({
    queryKey: ["notification-preferences"],
    queryFn: api.getNotificationPreferences,
  });

  const [quietEnabled, setQuietEnabled] = useState(false);
  const [quietStart, setQuietStart] = useState("22:00");
  const [quietEnd, setQuietEnd] = useState("08:00");

  useEffect(() => {
    if (notifPrefsQuery.data) {
      setQuietEnabled(notifPrefsQuery.data.quiet_hours_enabled);
      setQuietStart(notifPrefsQuery.data.quiet_hours_start || "22:00");
      setQuietEnd(notifPrefsQuery.data.quiet_hours_end || "08:00");
    }
  }, [notifPrefsQuery.data]);

  const pauseSchedulerMutation = useMutation({
    mutationFn: api.pauseScheduler,
    onSuccess: (updated) => {
      queryClient.setQueryData(["scheduler-status"], updated);
    },
  });

  const resumeSchedulerMutation = useMutation({
    mutationFn: api.resumeScheduler,
    onSuccess: (updated) => {
      queryClient.setQueryData(["scheduler-status"], updated);
    },
  });

  const saveNotifPrefsMutation = useMutation({
    mutationFn: () =>
      api.updateNotificationPreferences({
        quiet_hours_enabled: quietEnabled,
        quiet_hours_start: quietStart,
        quiet_hours_end: quietEnd,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["notification-preferences"], updated);
      setSaveMessage("Preferencias de horarios silenciosos guardadas.");
      setTimeout(() => setSaveMessage(null), 3500);
    },
  });

  const testConnMutation = useMutation({
    mutationFn: api.testConnections,
    onSuccess: (data) => {
      setConnResult(data);
      queryClient.invalidateQueries({ queryKey: ["sync-status"] });
      queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });

  const syncMutation = useMutation({
    mutationFn: (source: "all" | "compra_agil" | "licitaciones") =>
      api.runSync({ source, max_pages: 3, enrich_limit: 10 }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["sync-status"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
    },
  });

  const simulateMutation = useMutation({
    mutationFn: api.simulateProfileScenarios,
    onSuccess: (data) => {
      setSimulations(data);
    },
  });

  const resetFeedbackMutation = useMutation({
    mutationFn: api.resetFeedbackCalibration,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["opportunity"] });
      setSaveMessage("Calibración por retroalimentación restablecida a valores base.");
      setTimeout(() => setSaveMessage(null), 3500);
    },
  });

  // Formulario perfil
  const profileDefaults = useMemo<ProfileFormValues | undefined>(() => {
    const p = profileQuery.data;
    if (!p) return undefined;
    return {
      display_name: p.display_name,
      profession: p.profession,
      years_experience: p.years_experience,
      region_code: p.region_code,
      commune: p.commune,
      employment_status: p.employment_status,
      available_capital_clp: Number(p.available_capital_clp),
      merchandise_capital_clp: Number(p.merchandise_capital_clp),
      hourly_rate_target_clp: Number(p.hourly_rate_target_clp),
      weekly_available_hours: p.weekly_available_hours,
      prefers_individual_execution: p.prefers_individual_execution,
      has_vehicle: p.has_vehicle,
      person_type: p.person_type,
      tax_regime: p.tax_regime,
      can_issue_boleta_honorarios: p.can_issue_boleta_honorarios,
      can_issue_factura: p.can_issue_factura,
      has_first_category: p.has_first_category,
      has_emt_classification: p.has_emt_classification,
      is_mp_registered: p.is_mp_registered,
      is_mp_habil: p.is_mp_habil,
      mp_accreditation_valid_until: p.mp_accreditation_valid_until || "",
    };
  }, [profileQuery.data]);

  const profileForm = useForm<ProfileFormValues>({
    resolver: zodResolver(profileFormSchema),
    values: profileDefaults,
  });

  const updateProfileMutation = useMutation({
    mutationFn: (values: ProfileFormValues) => {
      const current = profileQuery.data as UserProfile;
      const selectedRegion = CHILE_REGIONS.find((r) => r.code === values.region_code);
      const payload: UserProfile = {
        ...current,
        ...values,
        region_name: selectedRegion?.name ?? current.region_name,
        mp_accreditation_valid_until: values.mp_accreditation_valid_until || null,
      };
      return api.updateProfile(payload);
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(["profile"], updated);
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      setSaveMessage("Perfil comercial y tributario actualizado correctamente.");
      setTimeout(() => setSaveMessage(null), 3500);
    },
  });

  // Parámetros cuota y retención SII
  const [dailyBudget, setDailyBudget] = useState(8000);
  const [manualReserve, setManualReserve] = useState(500);
  const [caMinutes, setCaMinutes] = useState(15);
  const [licMinutes, setLicMinutes] = useState(30);
  const [ret2026, setRet2026] = useState("15.25");
  const [ret2027, setRet2027] = useState("16.00");
  const [ret2028, setRet2028] = useState("17.00");

  useEffect(() => {
    if (settingsQuery.data) {
      setDailyBudget(settingsQuery.data.daily_request_budget);
      setManualReserve(settingsQuery.data.manual_request_reserve);
      setCaMinutes(settingsQuery.data.sync_compra_agil_minutes);
      setLicMinutes(settingsQuery.data.sync_licitaciones_minutes);
      setRet2026(settingsQuery.data.honorarios_retention_rates["2026"] || "15.25");
      setRet2027(settingsQuery.data.honorarios_retention_rates["2027"] || "16.00");
      setRet2028(settingsQuery.data.honorarios_retention_rates["2028"] || "17.00");
    }
  }, [settingsQuery.data]);

  const updateSettingsMutation = useMutation({
    mutationFn: () =>
      api.updateSettings({
        daily_request_budget: dailyBudget,
        manual_request_reserve: manualReserve,
        sync_compra_agil_minutes: caMinutes,
        sync_licitaciones_minutes: licMinutes,
        honorarios_retention_rates: {
          "2026": ret2026,
          "2027": ret2027,
          "2028": ret2028,
        },
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
      setSaveMessage("Parámetros de cuota y retenciones guardados.");
      setTimeout(() => setSaveMessage(null), 3500);
    },
  });

  const switchTab = (tab: SettingsTab) => {
    setActiveTab(tab);
    setSearchParams({ tab });
  };

  const ticketStatus = settingsQuery.data?.ticket;
  const quota = syncStatusQuery.data?.quota ?? settingsQuery.data?.quota_summary;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-ink">Configuración del sistema</h1>
        <p className="text-sm text-muted">
          Diagnóstico seguro de Mercado Público, perfil comercial editable, simulador futuro y parámetros tributarios.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-border pb-3">
        <Button
          size="sm"
          variant={activeTab === "connection" ? "primary" : "outline"}
          onClick={() => switchTab("connection")}
        >
          <PlugZap className="h-3.5 w-3.5" />
          Conexión API y Sincronización
        </Button>
        <Button
          size="sm"
          variant={activeTab === "profile" ? "primary" : "outline"}
          onClick={() => switchTab("profile")}
        >
          <UserCog className="h-3.5 w-3.5" />
          Perfil Comercial y Tributario
        </Button>
        <Button
          size="sm"
          variant={activeTab === "params" ? "primary" : "outline"}
          onClick={() => switchTab("params")}
        >
          <Wrench className="h-3.5 w-3.5" />
          Cuota y Retención SII
        </Button>
        <Button
          size="sm"
          variant={activeTab === "ai_backups" ? "primary" : "outline"}
          onClick={() => switchTab("ai_backups")}
        >
          <Cpu className="h-3.5 w-3.5" />
          IA Local y Respaldos
        </Button>
      </div>

      {saveMessage ? (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {saveMessage}
        </div>
      ) : null}

      {activeTab === "connection" ? (
        <div className="space-y-6">
          <Card className="p-5 space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-3">
                <KeyRound className="mt-0.5 h-5 w-5 text-blue-600" />
                <div>
                  <h2 className="text-sm font-semibold text-ink">
                    Estado del ticket de Mercado Público (.env)
                  </h2>
                  <p className="text-xs text-muted mt-0.5">
                    El ticket se lee exclusivamente en el backend desde{" "}
                    <code className="font-mono">.env</code> y nunca se expone al navegador ni en logs.
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={ticketStatus?.configured ? "green" : "amber"}>
                  {ticketStatus?.configured
                    ? `Configurado (${ticketStatus.masked_hint})`
                    : "No configurado"}
                </Badge>
                <Button
                  size="sm"
                  onClick={() => testConnMutation.mutate()}
                  disabled={testConnMutation.isPending}
                >
                  <PlugZap className="h-3.5 w-3.5" />
                  {testConnMutation.isPending ? "Probando..." : "Probar conexión"}
                </Button>
              </div>
            </div>

            {!ticketStatus?.configured ? (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-200">
                Copia <code className="font-mono">.env.example</code> a{" "}
                <code className="font-mono">.env</code> en la raíz del proyecto, agrega tu ticket en{" "}
                <code className="font-mono">MERCADO_PUBLICO_TICKET=tu-ticket</code> y reinicia el
                servidor backend.
              </div>
            ) : null}

            {connResult ? (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3 pt-2">
                {connResult.results.map((item) => (
                  <div
                    key={item.api_key_name}
                    className="rounded-lg border border-border bg-canvas/70 p-3.5 text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink">{item.label}</span>
                      <Badge
                        variant={
                          item.status === "ok"
                            ? "green"
                            : item.status === "missing_ticket"
                              ? "amber"
                              : "red"
                        }
                      >
                        {item.status === "ok"
                          ? "OK"
                          : item.status === "missing_ticket"
                            ? "Sin ticket"
                            : item.status}
                      </Badge>
                    </div>
                    <p className="text-muted">{item.message}</p>
                    <div className="flex items-center gap-3 pt-1 text-[11px] font-mono text-muted tabular-nums">
                      <span>HTTP: {item.http_status ?? "-"}</span>
                      <span>Latencia: {item.latency_ms ? `${item.latency_ms} ms` : "-"}</span>
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
          </Card>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">Consumo diario de cuota</h2>
                {quota ? (
                  <span className="text-xs font-mono text-muted tabular-nums">
                    {quota.requests_used} / {quota.daily_budget}
                  </span>
                ) : null}
              </div>
              {quota ? (
                <>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                    <div
                      className="h-full rounded-full bg-blue-600 transition-all"
                      style={{
                        width: `${Math.min(100, (quota.requests_used / Math.max(1, quota.daily_budget)) * 100)}%`,
                      }}
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-xs text-muted tabular-nums">
                    <div>Restantes: {quota.requests_remaining}</div>
                    <div>Reintentos: {quota.retries_count}</div>
                    <div>Errores: {quota.errors_count}</div>
                  </div>
                  {quota.is_any_suspended ? (
                    <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
                      <ShieldAlert className="h-4 w-4 shrink-0" />
                      Cuota suspendida temporalmente por límite 429 en alguna API.
                    </div>
                  ) : null}
                </>
              ) : (
                <Skeleton className="h-16 w-full" />
              )}

              <div className="flex flex-wrap gap-2 pt-2 border-t border-border">
                <Button
                  size="sm"
                  onClick={() => syncMutation.mutate("all")}
                  disabled={syncMutation.isPending}
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${syncMutation.isPending ? "animate-spin" : ""}`} />
                  Sincronizar todo
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => syncMutation.mutate("compra_agil")}
                  disabled={syncMutation.isPending}
                >
                  Solo Compra Ágil
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => syncMutation.mutate("licitaciones")}
                  disabled={syncMutation.isPending}
                >
                  Solo Licitaciones
                </Button>
              </div>
            </Card>

            <Card className="p-5 space-y-3">
              <h2 className="text-sm font-semibold text-ink">Últimas ejecuciones de sincronización</h2>
              {syncStatusQuery.data?.recent_runs.length ? (
                <ul className="space-y-2 text-xs">
                  {syncStatusQuery.data.recent_runs.slice(0, 6).map((run) => (
                    <li
                      key={run.id}
                      className="rounded-lg border border-border px-3 py-2 flex items-center justify-between gap-2"
                    >
                      <div>
                        <p className="font-medium text-ink tabular-nums">
                          {run.source} · {run.records_created} nuevas / {run.records_updated} act.
                        </p>
                        <p className="text-[11px] text-muted tabular-nums">
                          {formatDateCL(run.started_at)} · {run.api_requests_used} reqs
                        </p>
                        {run.error_message ? (
                          <p className="text-[11px] text-red-600 mt-0.5">{run.error_message}</p>
                        ) : null}
                      </div>
                      <Badge
                        variant={
                          run.status === "success"
                            ? "green"
                            : run.status === "running"
                              ? "blue"
                              : run.status === "partial"
                                ? "amber"
                                : "red"
                        }
                      >
                        {run.status}
                      </Badge>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-muted">Aún no se han ejecutado sincronizaciones.</p>
              )}
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Programador automático (APScheduler) */}
            <Card className="p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Clock className="h-4 w-4 text-blue-600" />
                  <h2 className="text-sm font-semibold text-ink">
                    Programador automático (APScheduler)
                  </h2>
                </div>
                {schedulerQuery.data ? (
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={
                        !schedulerQuery.data.running
                          ? "red"
                          : schedulerQuery.data.paused
                            ? "amber"
                            : "green"
                      }
                    >
                      {!schedulerQuery.data.running
                        ? "Detenido"
                        : schedulerQuery.data.paused
                          ? "Pausado"
                          : "Activo"}
                    </Badge>
                    {schedulerQuery.data.paused ? (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => resumeSchedulerMutation.mutate()}
                        disabled={resumeSchedulerMutation.isPending}
                      >
                        <Play className="h-3.5 w-3.5" />
                        Reanudar
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => pauseSchedulerMutation.mutate()}
                        disabled={pauseSchedulerMutation.isPending || !schedulerQuery.data.running}
                      >
                        <Pause className="h-3.5 w-3.5" />
                        Pausar
                      </Button>
                    )}
                  </div>
                ) : null}
              </div>

              {schedulerQuery.isLoading ? (
                <Skeleton className="h-24 w-full" />
              ) : schedulerQuery.isError ? (
                <p className="text-xs text-red-600">
                  No se pudo consultar el estado del programador.
                </p>
              ) : (schedulerQuery.data?.jobs.length ?? 0) === 0 ? (
                <p className="text-xs text-muted">No hay tareas programadas registradas.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {schedulerQuery.data!.jobs.map((job) => (
                    <li
                      key={job.id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2"
                    >
                      <div className="min-w-0">
                        <p className="font-medium text-ink truncate">{job.name}</p>
                        <p className="text-[11px] text-muted tabular-nums">
                          Intervalo:{" "}
                          {job.interval_minutes != null ? `${job.interval_minutes} min` : "—"}
                        </p>
                      </div>
                      <span className="shrink-0 text-[11px] text-muted tabular-nums">
                        Próx.: {job.next_run_time ? formatDateCL(job.next_run_time) : "Pausado"}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            {/* Horarios silenciosos de notificaciones */}
            <Card className="p-5 space-y-4">
              <div className="flex items-center gap-2">
                <BellOff className="h-4 w-4 text-blue-600" />
                <div>
                  <h2 className="text-sm font-semibold text-ink">
                    Horarios silenciosos de notificaciones
                  </h2>
                  <p className="text-xs text-muted">
                    Silencia la generación automática de alertas durante la noche o fuera de horario laboral (hora Santiago).
                  </p>
                </div>
              </div>

              <div className="space-y-3 text-xs">
                <label className="flex items-center gap-2 font-medium text-ink cursor-pointer">
                  <input
                    type="checkbox"
                    checked={quietEnabled}
                    onChange={(e) => setQuietEnabled(e.target.checked)}
                  />
                  Activar horario silencioso
                </label>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs text-muted">Inicio (HH:MM)</label>
                    <Input
                      type="time"
                      className="tabular-nums"
                      value={quietStart}
                      onChange={(e) => setQuietStart(e.target.value)}
                      disabled={!quietEnabled}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-muted">Término (HH:MM)</label>
                    <Input
                      type="time"
                      className="tabular-nums"
                      value={quietEnd}
                      onChange={(e) => setQuietEnd(e.target.value)}
                      disabled={!quietEnabled}
                    />
                  </div>
                </div>
              </div>

              <div className="flex justify-end pt-1">
                <Button
                  size="sm"
                  onClick={() => saveNotifPrefsMutation.mutate()}
                  disabled={saveNotifPrefsMutation.isPending}
                >
                  <Save className="h-3.5 w-3.5" />
                  {saveNotifPrefsMutation.isPending ? "Guardando..." : "Guardar preferencias"}
                </Button>
              </div>
            </Card>
          </div>
        </div>
      ) : activeTab === "profile" ? (
        profileQuery.isLoading || !profileQuery.data ? (
          <Skeleton className="h-96 w-full rounded-xl" />
        ) : (
          <div className="space-y-6">
            <form
              onSubmit={profileForm.handleSubmit((vals) => updateProfileMutation.mutate(vals))}
              className="space-y-6"
            >
              <Card className="p-5 space-y-4">
                <h2 className="text-sm font-semibold text-ink">Perfil profesional y ubicación</h2>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">Nombre perfil</label>
                    <Input {...profileForm.register("display_name")} />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">Profesión</label>
                    <Input {...profileForm.register("profession")} />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">Años de experiencia</label>
                    <Input type="number" className="tabular-nums" {...profileForm.register("years_experience")} />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">Región</label>
                    <Select {...profileForm.register("region_code")}>
                      {CHILE_REGIONS.map((r) => (
                        <option key={r.code} value={r.code}>
                          {r.name}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">Comuna base</label>
                    <Input {...profileForm.register("commune")} />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">Situación actual</label>
                    <Input {...profileForm.register("employment_status")} />
                  </div>
                </div>
              </Card>

              <Card className="p-5 space-y-4">
                <h2 className="text-sm font-semibold text-ink">
                  Situación financiera y tributaria (editable para futuros cambios)
                </h2>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">
                      Capital disponible (CLP)
                    </label>
                    <Input
                      type="number"
                      className="tabular-nums"
                      {...profileForm.register("available_capital_clp")}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">
                      Capital mercadería (CLP)
                    </label>
                    <Input
                      type="number"
                      className="tabular-nums"
                      {...profileForm.register("merchandise_capital_clp")}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">
                      Valor hora objetivo (CLP)
                    </label>
                    <Input
                      type="number"
                      className="tabular-nums"
                      {...profileForm.register("hourly_rate_target_clp")}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">
                      Horas semanales disponibles
                    </label>
                    <Input
                      type="number"
                      className="tabular-nums"
                      {...profileForm.register("weekly_available_hours")}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">Tipo de persona</label>
                    <Select {...profileForm.register("person_type")}>
                      <option value="persona_natural">Persona natural</option>
                      <option value="spa">SpA / Persona jurídica</option>
                      <option value="eirl">EIRL / Ltda</option>
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">Régimen tributario</label>
                    <Select {...profileForm.register("tax_regime")}>
                      <option value="segunda_categoria">Segunda categoría (Honorarios)</option>
                      <option value="primera_categoria">Primera categoría (Facturación)</option>
                      <option value="mixto">Mixto (1ª y 2ª categoría)</option>
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-muted">
                      Vencimiento acreditación MP
                    </label>
                    <Input
                      type="date"
                      className="tabular-nums"
                      {...profileForm.register("mp_accreditation_valid_until")}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 pt-2 sm:grid-cols-2 lg:grid-cols-4 text-xs">
                  <label className="flex items-center gap-2">
                    <input type="checkbox" {...profileForm.register("can_issue_boleta_honorarios")} />
                    Emite boletas de honorarios
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" {...profileForm.register("can_issue_factura")} />
                    Emite factura electrónica
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" {...profileForm.register("has_first_category")} />
                    Tiene Primera Categoría SII
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" {...profileForm.register("has_emt_classification")} />
                    Clasificación EMT verificada
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" {...profileForm.register("is_mp_habil")} />
                    Estado hábil en Mercado Público
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" {...profileForm.register("has_vehicle")} />
                    Dispone de vehículo propio
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" {...profileForm.register("prefers_individual_execution")} />
                    Prioriza ejecución individual
                  </label>
                </div>
              </Card>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <Card className="p-5 space-y-3">
                  <h2 className="text-sm font-semibold text-ink">
                    Actividades SII registradas ({profileQuery.data.tax_activities.length})
                  </h2>
                  <ul className="space-y-2 text-xs">
                    {profileQuery.data.tax_activities.map((act) => (
                      <li
                        key={act.sii_code}
                        className="flex items-center justify-between rounded-lg border border-border px-3 py-2"
                      >
                        <div>
                          <span className="font-mono font-semibold text-ink tabular-nums">
                            {act.sii_code}
                          </span>{" "}
                          <span className="text-muted">— {act.name}</span>
                        </div>
                        <Badge variant="neutral">
                          {act.vat_exempt ? "Exenta IVA" : "Afecta IVA"}
                        </Badge>
                      </li>
                    ))}
                  </ul>
                </Card>

                <Card className="p-5 space-y-3">
                  <h2 className="text-sm font-semibold text-ink">
                    Recursos y herramientas ({profileQuery.data.resources.length})
                  </h2>
                  <ul className="space-y-2 text-xs">
                    {profileQuery.data.resources.map((res) => (
                      <li
                        key={res.name}
                        className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2"
                      >
                        <span className="text-ink">{res.name}</span>
                        <Badge variant={res.is_available ? "green" : "amber"}>
                          {res.is_available ? "Disponible" : "No disponible"}
                        </Badge>
                      </li>
                    ))}
                  </ul>
                </Card>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => resetFeedbackMutation.mutate()}
                  disabled={resetFeedbackMutation.isPending}
                >
                  <RotateCcw className="h-4 w-4" />
                  {resetFeedbackMutation.isPending
                    ? "Restableciendo..."
                    : "Restablecer calibración de feedback"}
                </Button>
                <Button type="submit" disabled={updateProfileMutation.isPending}>
                  <Save className="h-4 w-4" />
                  {updateProfileMutation.isPending ? "Guardando..." : "Guardar perfil"}
                </Button>
              </div>
            </form>

            {/* Simulador de escenarios futuros (A / B / C) — solo lectura/simulación */}
            <Card className="p-5 space-y-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-start gap-2.5">
                  <FlaskConical className="mt-0.5 h-5 w-5 text-blue-600" />
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-sm font-semibold text-ink">
                        Simulador de escenarios futuros (A / B / C)
                      </h2>
                      <Badge variant="amber">Simulación — no modifica tu perfil real</Badge>
                    </div>
                    <p className="mt-0.5 text-xs text-muted">
                      Compara cuántas oportunidades actuales se desbloquearían si en el futuro
                      incorporas capital de trabajo, Primera Categoría SII o acreditación EMT.
                    </p>
                  </div>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => simulateMutation.mutate()}
                  disabled={simulateMutation.isPending}
                >
                  <FlaskConical className="h-3.5 w-3.5" />
                  {simulateMutation.isPending ? "Simulando..." : "Ejecutar simulación"}
                </Button>
              </div>

              {simulateMutation.isError ? (
                <p className="text-xs text-red-600">{simulateMutation.error.message}</p>
              ) : null}

              {simulations ? (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  {simulations.map((sc) => (
                    <div
                      key={sc.scenario_id}
                      className="rounded-xl border border-border bg-canvas/60 p-4 space-y-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-ink">{sc.name}</span>
                        <Badge variant="blue">{sc.scenario_id}</Badge>
                      </div>
                      <p className="text-muted leading-relaxed">{sc.description}</p>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge variant="neutral" className="tabular-nums">
                          Capital: {formatCLP(sc.capital_clp)}
                        </Badge>
                        <Badge variant={sc.has_first_category ? "green" : "neutral"}>
                          {sc.has_first_category ? "1ª Categoría" : "Solo 2ª Cat."}
                        </Badge>
                        <Badge variant={sc.has_emt ? "green" : "neutral"}>
                          {sc.has_emt ? "Con EMT" : "Sin EMT"}
                        </Badge>
                      </div>
                      <div className="grid grid-cols-2 gap-2 border-t border-border pt-3 tabular-nums">
                        <div>
                          <span className="block text-[11px] text-muted">Compatibles</span>
                          <span className="text-lg font-bold text-ink">{sc.compatible_count}</span>
                        </div>
                        <div>
                          <span className="block text-[11px] text-muted">Viables Capital $0</span>
                          <span className="text-lg font-bold text-emerald-700 dark:text-emerald-400">
                            {sc.capital_zero_count}
                          </span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : null}
            </Card>
          </div>
        )
      ) : activeTab === "ai_backups" ? (
        <AiAndBackupsTab />
      ) : (
        <Card className="p-5 space-y-5">
          <h2 className="text-sm font-semibold text-ink">
            Límites de consumo API y tasas de retención de honorarios (SII)
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Presupuesto diario (req/día)
              </label>
              <Input
                type="number"
                className="tabular-nums"
                value={dailyBudget}
                onChange={(e) => setDailyBudget(Number(e.target.value))}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Reserva consultas manuales
              </label>
              <Input
                type="number"
                className="tabular-nums"
                value={manualReserve}
                onChange={(e) => setManualReserve(Number(e.target.value))}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Frecuencia Compra Ágil (min)
              </label>
              <Input
                type="number"
                className="tabular-nums"
                value={caMinutes}
                onChange={(e) => setCaMinutes(Number(e.target.value))}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Frecuencia Licitaciones (min)
              </label>
              <Input
                type="number"
                className="tabular-nums"
                value={licMinutes}
                onChange={(e) => setLicMinutes(Number(e.target.value))}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 border-t border-border pt-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">Retención SII 2026 (%)</label>
              <Input className="tabular-nums" value={ret2026} onChange={(e) => setRet2026(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">Retención SII 2027 (%)</label>
              <Input className="tabular-nums" value={ret2027} onChange={(e) => setRet2027(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">Retención SII 2028 (%)</label>
              <Input className="tabular-nums" value={ret2028} onChange={(e) => setRet2028(e.target.value)} />
            </div>
          </div>

          <div className="flex justify-end">
            <Button
              onClick={() => updateSettingsMutation.mutate()}
              disabled={updateSettingsMutation.isPending}
            >
              <Save className="h-4 w-4" />
              {updateSettingsMutation.isPending ? "Guardando..." : "Guardar parámetros"}
            </Button>
          </div>
        </Card>
      )}
    </div>
  );
}
