import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  Coins,
  ExternalLink,
  Eye,
  Inbox,
  Layers,
  MapPin,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Target,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { api } from "@/services/api";
import type { ReanalyzeResponse } from "@/types/api";
import {
  formatCLP,
  formatCallLabel,
  formatCategoryLabel,
  formatDateCL,
  formatModalityLabel,
  formatRemainingTime,
} from "@/utils/format";
import {
  Badge,
  Button,
  CapitalStatusBadge,
  Card,
  EligibilityBadge,
  EmptyState,
  FavoriteButton,
  ScorePill,
  Skeleton,
} from "@/components/ui/primitives";
import { OpportunityDrawer } from "@/components/opportunities/OpportunityDrawer";

export function DashboardPage() {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [reanalyzeResult, setReanalyzeResult] = useState<ReanalyzeResponse | null>(null);

  const summaryQuery = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: api.getDashboardSummary,
  });

  const reanalyzeMutation = useMutation({
    mutationFn: api.reanalyzeOpportunities,
    onSuccess: (res) => {
      setReanalyzeResult(res);
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["favorites"] });
    },
  });

  const favoriteMutation = useMutation({
    mutationFn: (id: number) => api.toggleFavorite(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["favorites"] });
    },
  });

  if (summaryQuery.isLoading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((n) => (
            <Skeleton key={n} className="h-24 w-full rounded-xl" />
          ))}
        </div>
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  if (summaryQuery.isError || !summaryQuery.data) {
    return (
      <Card className="p-6">
        <p className="text-sm text-red-600">
          No se pudo conectar con el backend local ({summaryQuery.error?.message}).
        </p>
      </Card>
    );
  }

  const data = summaryQuery.data;
  const kpis = data.kpis;
  const priorityList = (data.today_priority ?? []).slice(0, 5);
  const categoryChartData = (data.charts.by_category ?? []).map((item) => ({
    ...item,
    label: formatCategoryLabel(item.category),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink">
            Resumen ejecutivo de oportunidades
          </h1>
          <p className="text-sm text-muted">
            Priorización comercial y filtro estricto de liquidez Capital $0 sobre Mercado Público.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {kpis.days_to_accreditation !== null ? (
            <span className="text-xs text-muted tabular-nums">
              Acreditación vigente:{" "}
              <strong className="text-ink">{kpis.days_to_accreditation} días restantes</strong>
            </span>
          ) : null}
          <Button
            size="sm"
            variant="outline"
            onClick={() => reanalyzeMutation.mutate()}
            disabled={reanalyzeMutation.isPending}
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${reanalyzeMutation.isPending ? "animate-spin" : ""}`}
            />
            {reanalyzeMutation.isPending ? "Reanalizando..." : "Reanalizar ahora"}
          </Button>
        </div>
      </div>

      {reanalyzeResult ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-2.5 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-200">
          <span className="tabular-nums">
            Análisis actualizado: <strong>{reanalyzeResult.analyzed}</strong> evaluadas,{" "}
            <strong>{reanalyzeResult.relevant}</strong> compatibles y{" "}
            <strong>{reanalyzeResult.capital_zero}</strong> confirmadas Capital $0.
          </span>
          <button
            type="button"
            className="font-medium underline"
            onClick={() => setReanalyzeResult(null)}
          >
            Cerrar
          </button>
        </div>
      ) : null}

      {reanalyzeMutation.isError ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
          {reanalyzeMutation.error.message}
        </div>
      ) : null}

      {!data.ticket_configured ? (
        <div className="flex flex-col gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-900 dark:bg-amber-950/30 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-600 dark:text-amber-400" />
            <div>
              <h2 className="text-sm font-semibold text-amber-950 dark:text-amber-200">
                Configura tu ticket de Mercado Público para recibir datos reales
              </h2>
              <p className="text-xs text-amber-800 dark:text-amber-300 mt-0.5">
                Ingresa <code className="font-mono font-semibold">MERCADO_PUBLICO_TICKET</code> en el
                archivo <code className="font-mono">.env</code> de la raíz del proyecto y prueba la
                conectividad desde Configuración.
              </p>
            </div>
          </div>
          <Link
            to="/configuracion"
            className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg bg-amber-600 px-3 text-xs font-medium text-white hover:bg-amber-700"
          >
            Probar conexión
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      ) : null}

      {/* Executive KPI strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4">
          <p className="text-xs font-medium text-muted">Nuevas hoy</p>
          <p className="mt-1.5 text-2xl font-bold tracking-tight text-ink tabular-nums">
            {kpis.new_today.toLocaleString("es-CL")}
          </p>
          <p className="mt-1 text-xs text-muted tabular-nums">
            {kpis.total_opportunities.toLocaleString("es-CL")} almacenadas ·{" "}
            {kpis.active_count.toLocaleString("es-CL")} activas
          </p>
        </Card>

        <Card className="p-4">
          <p className="text-xs font-medium text-muted">Compatibles con tu perfil</p>
          <p className="mt-1.5 text-2xl font-bold tracking-tight text-blue-600 dark:text-blue-400 tabular-nums">
            {(kpis.compatible_count ?? 0).toLocaleString("es-CL")}
          </p>
          <p className="mt-1 text-xs text-muted tabular-nums">
            {kpis.compra_agil_active.toLocaleString("es-CL")} Compra Ágil ·{" "}
            {kpis.licitaciones_active.toLocaleString("es-CL")} Licitaciones
          </p>
        </Card>

        <Card className="border-emerald-200 bg-emerald-50/30 p-4 dark:border-emerald-900/60 dark:bg-emerald-950/20">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold text-emerald-800 dark:text-emerald-300">
              Capital $0 confirmadas
            </p>
            <Coins className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
          </div>
          <p className="mt-1.5 text-2xl font-bold tracking-tight text-emerald-700 dark:text-emerald-300 tabular-nums">
            {kpis.capital_zero_count ?? 0}
          </p>
          <Link
            to="/sin-capital"
            className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-emerald-700 hover:underline dark:text-emerald-400"
          >
            Ver procesos sin capital previo
            <ArrowRight className="h-3 w-3" />
          </Link>
        </Card>

        <Card className="p-4">
          <p className="text-xs font-medium text-muted">Vencen en 24h / 72h</p>
          <p className="mt-1.5 text-2xl font-bold tracking-tight text-ink tabular-nums">
            {kpis.closing_24h} / {kpis.closing_72h}
          </p>
          <p className="mt-1 text-xs text-muted tabular-nums">
            {kpis.pending_detail} pendientes de detalle completo
          </p>
        </Card>
      </div>

      {/* Tu prioridad de hoy */}
      <Card className="p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Target className="h-4 w-4 text-blue-600" />
            <h2 className="text-sm font-semibold text-ink">Tu prioridad de hoy</h2>
          </div>
          <Link
            to="/radar?sort_by=score_desc"
            className="text-xs font-medium text-blue-600 hover:underline flex items-center gap-1"
          >
            Ver ranking completo
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        {priorityList.length === 0 ? (
          <p className="text-xs text-muted">
            Sincroniza oportunidades y ejecuta el análisis para destacar tus mejores opciones del día.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
            {priorityList.slice(0, 3).map((opp) => (
              <div
                key={opp.id}
                className="flex flex-col justify-between gap-3 rounded-xl border border-border bg-canvas/50 p-4"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <ScorePill score={opp.analysis?.total_score} />
                      <CapitalStatusBadge status={opp.analysis?.capital_status} />
                    </div>
                    <Badge variant="neutral">
                      <MapPin className="h-3 w-3" />
                      {formatModalityLabel(opp.analysis?.modality)}
                    </Badge>
                  </div>

                  <Link
                    to={`/oportunidades/${opp.id}`}
                    className="block text-sm font-semibold leading-snug text-ink hover:text-blue-600 line-clamp-2"
                  >
                    {opp.title}
                  </Link>

                  <p className="text-xs text-muted truncate">
                    {opp.buyer_name || "Organismo pendiente de detalle"} ·{" "}
                    <span className="font-mono tabular-nums">{opp.external_code}</span>
                  </p>

                  {opp.analysis?.explanation_summary ? (
                    <p className="text-xs text-ink/85 leading-relaxed line-clamp-2">
                      {opp.analysis.explanation_summary}
                    </p>
                  ) : null}
                </div>

                <div className="space-y-3 border-t border-border pt-3">
                  <div className="flex items-center justify-between text-xs tabular-nums">
                    <span className="font-semibold text-ink">
                      {formatCLP(opp.budget_amount_clp ?? opp.budget_amount, opp.currency || "CLP")}
                    </span>
                    <span className="inline-flex items-center gap-1 text-muted">
                      <Clock className="h-3 w-3" />
                      {formatRemainingTime(opp.closing_at)}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      to={`/oportunidades/${opp.id}`}
                      className="inline-flex h-8 flex-1 items-center justify-center rounded-lg bg-blue-600 px-3 text-xs font-medium text-white hover:bg-blue-700"
                    >
                      Ver ficha
                    </Link>
                    <FavoriteButton
                      isFavorite={opp.is_favorite}
                      onToggle={() => favoriteMutation.mutate(opp.id)}
                      disabled={favoriteMutation.isPending}
                    />
                    <a
                      href={opp.official_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex h-8 items-center rounded-lg border border-border bg-surface px-2.5 text-muted hover:text-blue-600"
                      title="Publicación oficial"
                      aria-label="Abrir publicación oficial"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Main grid: Recomendadas + Requieren atención */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2 overflow-hidden">
          <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-blue-600" />
              <h2 className="text-sm font-semibold text-ink">Recomendadas para ti</h2>
            </div>
            <Link
              to="/radar"
              className="text-xs font-medium text-blue-600 hover:underline flex items-center gap-1"
            >
              Abrir radar completo
              <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {data.recommended.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={<Inbox className="h-5 w-5" />}
                title="Aún no hay oportunidades sincronizadas"
                description="Configura tu ticket en .env y presiona 'Sincronizar' en la barra superior para descargar Compras Ágiles y Licitaciones activas reales."
                action={
                  <Link
                    to="/configuracion"
                    className="inline-flex h-8 items-center rounded-lg bg-blue-600 px-3 text-xs font-medium text-white hover:bg-blue-700"
                  >
                    Ir a Conexión API
                  </Link>
                }
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-canvas/70 text-[11px] font-semibold text-muted">
                  <tr>
                    <th className="px-4 py-2.5">Score</th>
                    <th className="px-4 py-2.5">Proceso</th>
                    <th className="px-4 py-2.5">Capital $0</th>
                    <th className="px-4 py-2.5">Elegibilidad</th>
                    <th className="px-4 py-2.5">Presupuesto</th>
                    <th className="px-4 py-2.5">Cierre</th>
                    <th className="px-4 py-2.5 text-right">Acciones</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {data.recommended.map((opp) => (
                    <tr
                      key={opp.id}
                      className="hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition-colors"
                    >
                      <td className="px-4 py-3 whitespace-nowrap">
                        <ScorePill score={opp.analysis?.total_score} />
                      </td>
                      <td className="px-4 py-3 max-w-xs">
                        <Link
                          to={`/oportunidades/${opp.id}`}
                          className="font-medium text-ink hover:text-blue-600 line-clamp-2"
                        >
                          {opp.title}
                        </Link>
                        <p className="mt-0.5 text-[11px] text-muted truncate">
                          {opp.buyer_name || "Organismo sin nombre"} ·{" "}
                          <span className="font-mono tabular-nums">{opp.external_code}</span>
                          {opp.mechanism === "compra_agil"
                            ? ` · ${formatCallLabel(opp.mechanism, opp.call_number)}`
                            : ""}
                        </p>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <CapitalStatusBadge status={opp.analysis?.capital_status} />
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <EligibilityBadge status={opp.analysis?.eligibility_status} />
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap font-medium text-ink tabular-nums">
                        {formatCLP(opp.budget_amount_clp ?? opp.budget_amount, opp.currency || "CLP")}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap tabular-nums">
                        <span className="inline-flex items-center gap-1 font-medium text-ink">
                          <Clock className="h-3 w-3 text-muted" />
                          {formatRemainingTime(opp.closing_at)}
                        </span>
                        <span className="block text-[11px] text-muted">
                          {formatDateCL(opp.closing_at)}
                        </span>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <FavoriteButton
                            isFavorite={opp.is_favorite}
                            onToggle={() => favoriteMutation.mutate(opp.id)}
                            disabled={favoriteMutation.isPending}
                          />
                          <button
                            type="button"
                            onClick={() => setSelectedId(opp.id)}
                            className="rounded-md border border-border p-1.5 text-muted hover:text-ink hover:bg-slate-100 dark:hover:bg-slate-800"
                            title="Vista rápida"
                            aria-label="Vista rápida"
                          >
                            <Eye className="h-3.5 w-3.5" />
                          </button>
                          <a
                            href={opp.official_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="rounded-md border border-border p-1.5 text-muted hover:text-blue-600 hover:bg-slate-100 dark:hover:bg-slate-800"
                            title="Abrir publicación oficial"
                            aria-label="Abrir publicación oficial"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                          </a>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-amber-600" />
            <h2 className="text-sm font-semibold text-ink">Requieren tu atención</h2>
          </div>
          {data.attention_items.length === 0 ? (
            <p className="text-xs text-muted">Sin alertas críticas pendientes por ahora.</p>
          ) : (
            <ul className="space-y-3">
              {data.attention_items.map((item) => (
                <li
                  key={item.title}
                  className="rounded-lg border border-border bg-canvas/70 p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-ink">{item.title}</span>
                    <Badge
                      variant={
                        item.severity === "danger"
                          ? "red"
                          : item.severity === "warning"
                            ? "amber"
                            : "blue"
                      }
                    >
                      {item.severity === "danger"
                        ? "Urgente"
                        : item.severity === "warning"
                          ? "Revisar"
                          : "Info"}
                    </Badge>
                  </div>
                  <p className="mt-1 text-muted">{item.description}</p>
                  <Link
                    to={item.action_path}
                    className="mt-2 inline-flex items-center gap-1 font-medium text-blue-600 hover:underline"
                  >
                    Revisar
                    <ArrowRight className="h-3 w-3" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {/* Gráficos por categoría, mecanismo y región */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="p-5">
          <div className="mb-4 flex items-center gap-2">
            <Layers className="h-4 w-4 text-blue-600" />
            <h2 className="text-sm font-semibold text-ink">Oportunidades por categoría</h2>
          </div>
          {categoryChartData.length === 0 ? (
            <p className="py-10 text-center text-xs text-muted">
              Sin categorías clasificadas aún.
            </p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={categoryChartData} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#94a3b833" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                  <YAxis dataKey="label" type="category" width={130} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Procesos" fill="#2563EB" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card className="p-5">
          <div className="mb-4 flex items-center gap-2">
            <Layers className="h-4 w-4 text-slate-600 dark:text-slate-300" />
            <h2 className="text-sm font-semibold text-ink">Distribución por mecanismo</h2>
          </div>
          {data.charts.by_mechanism.length === 0 ? (
            <p className="py-10 text-center text-xs text-muted">
              Sin registros aún para graficar.
            </p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.charts.by_mechanism}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#94a3b833" />
                  <XAxis dataKey="mechanism" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Procesos" fill="#0F172A" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card className="p-5">
          <div className="mb-4 flex items-center gap-2">
            <Layers className="h-4 w-4 text-emerald-600" />
            <h2 className="text-sm font-semibold text-ink">Distribución por región (Top 8)</h2>
          </div>
          {data.charts.by_region.length === 0 ? (
            <p className="py-10 text-center text-xs text-muted">
              Sin registros aún para graficar.
            </p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.charts.by_region} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#94a3b833" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                  <YAxis dataKey="region" type="category" width={110} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Procesos" fill="#16A34A" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <OpportunityDrawer
        opportunityId={selectedId}
        onClose={() => setSelectedId(null)}
      />
    </div>
  );
}
