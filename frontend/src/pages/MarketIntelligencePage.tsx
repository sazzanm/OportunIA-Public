import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BarChart3,
  Building2,
  RefreshCw,
  Search,
  Users,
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
import type { PurchaseOrderSummary } from "@/types/api";
import { CHILE_REGIONS, formatCLP, formatDateCL } from "@/utils/format";
import { Badge, Button, Card, EmptyState, Input, Select, Skeleton } from "@/components/ui/primitives";

function toDDMMAAAA(yyyyMmDd: string): string | null {
  if (!yyyyMmDd) return null;
  const parts = yyyyMmDd.split("-");
  if (parts.length !== 3) return null;
  return `${parts[2]}${parts[1]}${parts[0]}`;
}

function getOrderStatusBadge(order: PurchaseOrderSummary): {
  label: string;
  variant: "green" | "amber" | "red" | "neutral";
} {
  const code = String(order.status_code || "");
  const labelRaw = (order.status_label || "").toLowerCase();
  if (code === "6" || labelRaw.includes("acept")) {
    return { label: order.status_label || "Aceptada", variant: "green" };
  }
  if (code === "9" || code === "13" || labelRaw.includes("cancel") || labelRaw.includes("anul")) {
    return { label: order.status_label || "Cancelada", variant: "red" };
  }
  if (code === "4" || code === "5" || labelRaw.includes("envi") || labelRaw.includes("pend")) {
    return { label: order.status_label || "Pendiente", variant: "amber" };
  }
  return { label: order.status_label || `Estado ${code}`, variant: "neutral" };
}

export function MarketIntelligencePage() {
  const queryClient = useQueryClient();
  const [qInput, setQInput] = useState("");
  const [q, setQ] = useState("");
  const [regionCode, setRegionCode] = useState("");
  const [year, setYear] = useState("");
  const [includeCancelled, setIncludeCancelled] = useState(false);

  const [syncDateInput, setSyncDateInput] = useState("");
  const [syncMessage, setSyncMessage] = useState<string | null>(null);

  const marketQuery = useQuery({
    queryKey: ["market-intelligence", q, regionCode, year, includeCancelled],
    queryFn: () =>
      api.getMarketIntelligence({
        q: q || undefined,
        region_code: regionCode || undefined,
        year: year || undefined,
        include_cancelled: includeCancelled,
      }),
  });

  const syncOcMutation = useMutation({
    mutationFn: () =>
      api.syncPurchaseOrders({
        fecha_ddmmaaaa: toDDMMAAAA(syncDateInput),
        enrich_limit: 20,
      }),
    onSuccess: (res) => {
      setSyncMessage(
        `Sincronización OC (${res.fecha}): ${res.fetched} leídas, ${res.created} creadas, ${res.updated} actualizadas y ${res.enriched} enriquecidas.`
      );
      queryClient.invalidateQueries({ queryKey: ["market-intelligence"] });
      queryClient.invalidateQueries({ queryKey: ["buyers"] });
      queryClient.invalidateQueries({ queryKey: ["suppliers"] });
    },
  });

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    setQ(qInput.trim());
  };

  const data = marketQuery.data;
  const chartData = (data?.monthly_trend ?? []).map((item) => ({
    month: item.month,
    median: Number(item.median_clp ?? item.average_clp ?? 0),
    count: item.order_count,
  }));

  const currentYear = new Date().getFullYear();
  const years = [currentYear, currentYear - 1, currentYear - 2, currentYear - 3];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink">
            Inteligencia de mercado e historial de OC
          </h1>
          <p className="text-sm text-muted">
            Precios reales de Órdenes de Compra (Mercado Público), mediana, percentiles P25/P75 y ranking de compradores y proveedores.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5">
            <label htmlFor="sync-oc-date" className="text-xs text-muted whitespace-nowrap">
              Fecha OC:
            </label>
            <Input
              id="sync-oc-date"
              type="date"
              className="h-8 w-40 text-xs tabular-nums"
              value={syncDateInput}
              onChange={(e) => setSyncDateInput(e.target.value)}
            />
          </div>
          <Button
            size="sm"
            onClick={() => syncOcMutation.mutate()}
            disabled={syncOcMutation.isPending}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncOcMutation.isPending ? "animate-spin" : ""}`} />
            {syncOcMutation.isPending ? "Sincronizando OC..." : "Sincronizar OC"}
          </Button>
        </div>
      </div>

      {syncMessage ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-2.5 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-200 tabular-nums">
          {syncMessage}
        </div>
      ) : null}
      {syncOcMutation.isError ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
          {syncOcMutation.error.message}
        </div>
      ) : null}

      {/* Search & Filters */}
      <Card className="p-4">
        <form onSubmit={handleSearch} className="grid grid-cols-1 gap-3 md:grid-cols-12 items-end">
          <div className="md:col-span-5">
            <label className="mb-1 block text-xs font-medium text-muted">
              Buscar por servicio, producto o código OC
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
              <Input
                value={qInput}
                onChange={(e) => setQInput(e.target.value)}
                placeholder="Ej: soporte, web, notebook, cámaras..."
                className="pl-9"
              />
            </div>
          </div>
          <div className="md:col-span-3">
            <label className="mb-1 block text-xs font-medium text-muted">Región</label>
            <Select value={regionCode} onChange={(e) => setRegionCode(e.target.value)}>
              <option value="">Todas las regiones</option>
              {CHILE_REGIONS.map((r) => (
                <option key={r.code} value={String(r.code)}>
                  {r.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="md:col-span-2">
            <label className="mb-1 block text-xs font-medium text-muted">Año</label>
            <Select value={year} onChange={(e) => setYear(e.target.value)}>
              <option value="">Todos</option>
              {years.map((y) => (
                <option key={y} value={String(y)}>
                  {y}
                </option>
              ))}
            </Select>
          </div>
          <div className="md:col-span-2 flex flex-col gap-2">
            <label className="flex items-center gap-2 text-xs text-ink cursor-pointer">
              <input
                type="checkbox"
                checked={includeCancelled}
                onChange={(e) => setIncludeCancelled(e.target.checked)}
              />
              Incluir canceladas
            </label>
            <Button type="submit" size="sm" className="w-full">
              Analizar mercado
            </Button>
          </div>
        </form>
      </Card>

      {marketQuery.isLoading ? (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            {[1, 2, 3, 4, 5].map((i) => (
              <Skeleton key={i} className="h-24 w-full rounded-xl" />
            ))}
          </div>
          <Skeleton className="h-72 w-full rounded-xl" />
        </div>
      ) : marketQuery.isError || !data ? (
        <Card className="p-6 text-sm text-red-600">
          Error al consultar inteligencia de mercado: {marketQuery.error?.message}
        </Card>
      ) : (
        <>
          {data.insufficient_sample ? (
            <div className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50/80 px-4 py-3 text-xs text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600 dark:text-amber-400" />
              <div>
                <p className="font-semibold">Muestra estadística reducida</p>
                <p className="mt-0.5">
                  {data.sample_warning ||
                    "Hay pocas órdenes de compra comparables para este filtro. Sincroniza más fechas de OC o amplía la búsqueda antes de fijar precios."}
                </p>
              </div>
            </div>
          ) : null}

          {/* Statistical summary cards */}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted">Muestra comparable</p>
              <p className="text-2xl font-bold text-ink tabular-nums">{data.sample_size}</p>
              <p className="text-[11px] text-muted tabular-nums">
                {data.accepted_count} acept. · {data.pending_count} pend. · {data.cancelled_count} canc.
              </p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted">Mediana CLP</p>
              <p className="text-xl font-bold text-emerald-700 dark:text-emerald-400 tabular-nums">
                {formatCLP(data.median_clp)}
              </p>
              <p className="text-[11px] text-muted">Valor central de referencia</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted">Promedio CLP</p>
              <p className="text-xl font-bold text-ink tabular-nums">
                {formatCLP(data.average_clp)}
              </p>
              <p className="text-[11px] text-muted">Media aritmética</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted">Mín / Máx</p>
              <p className="text-sm font-bold text-ink tabular-nums">
                {formatCLP(data.min_clp)}
              </p>
              <p className="text-xs font-semibold text-muted tabular-nums">
                a {formatCLP(data.max_clp)}
              </p>
            </Card>
            <Card className="p-4 space-y-1 col-span-2 lg:col-span-1">
              <p className="text-xs text-muted">Percentiles P25 / P75</p>
              <p className="text-sm font-bold text-ink tabular-nums">
                {formatCLP(data.p25_clp)}
              </p>
              <p className="text-xs font-semibold text-muted tabular-nums">
                a {formatCLP(data.p75_clp)}
              </p>
            </Card>
          </div>

          {/* Trend chart + Top buyers/suppliers */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <Card className="p-5 lg:col-span-3 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">
                  Tendencia mensual de mediana CLP
                </h2>
                <span className="text-xs text-muted tabular-nums">
                  {chartData.length} meses con datos
                </span>
              </div>
              {chartData.length === 0 ? (
                <EmptyState
                  icon={<BarChart3 className="h-5 w-5" />}
                  title="Sin datos históricos suficientes para graficar"
                  description="Sincroniza Órdenes de Compra por fecha para poblar la serie mensual."
                />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 8, right: 16, left: 16, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.25)" />
                      <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                      <YAxis
                        tick={{ fontSize: 11 }}
                        tickFormatter={(v) =>
                          v >= 1_000_000 ? `$${(v / 1_000_000).toFixed(1)}M` : `$${Math.round(v / 1000)}k`
                        }
                      />
                      <Tooltip
                        formatter={(value: number, name: string) =>
                          name === "median"
                            ? [formatCLP(value), "Mediana CLP"]
                            : [value, "Órdenes"]
                        }
                      />
                      <Bar dataKey="median" fill="#2563EB" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-3 lg:col-span-1">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
                  <Building2 className="h-4 w-4 text-blue-600" />
                  Principales compradores
                </h2>
                <Link to="/compradores" className="text-xs font-medium text-blue-600 hover:underline">
                  Ver directorio
                </Link>
              </div>
              {data.top_buyers.length === 0 ? (
                <p className="text-xs text-muted">Sin organismos compradores en esta muestra.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {data.top_buyers.map((b, idx) => (
                    <li
                      key={`${b.buyer_id ?? b.buyer_name}-${idx}`}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-ink">{b.buyer_name}</p>
                        <p className="text-[11px] text-muted tabular-nums">{b.order_count} OC</p>
                      </div>
                      <span className="shrink-0 font-semibold text-ink tabular-nums">
                        {formatCLP(b.total_clp)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card className="p-5 space-y-3 lg:col-span-2">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
                  <Users className="h-4 w-4 text-blue-600" />
                  Principales proveedores adjudicados
                </h2>
                <Link to="/proveedores" className="text-xs font-medium text-blue-600 hover:underline">
                  Ver directorio
                </Link>
              </div>
              {data.top_suppliers.length === 0 ? (
                <p className="text-xs text-muted">Sin proveedores en esta muestra.</p>
              ) : (
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {data.top_suppliers.map((s, idx) => (
                    <div
                      key={`${s.supplier_id ?? s.supplier_rut ?? s.supplier_name}-${idx}`}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-ink">{s.supplier_name}</p>
                        <p className="text-[11px] text-muted font-mono tabular-nums">
                          {s.supplier_rut || "RUT no inf."} · {s.order_count} OC
                        </p>
                      </div>
                      <span className="shrink-0 font-semibold text-ink tabular-nums">
                        {formatCLP(s.total_clp)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          {/* Comparable Purchase Orders Table */}
          <Card className="overflow-hidden">
            <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
              <h2 className="text-sm font-semibold text-ink">
                Órdenes de compra comparables ({data.orders.length})
              </h2>
              <span className="text-xs text-muted">
                Distinción explícita entre Aceptadas, Pendientes y Canceladas
              </span>
            </div>
            {data.orders.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon={<BarChart3 className="h-5 w-5" />}
                  title="No hay órdenes de compra para estos filtros"
                  description="Sincroniza una fecha con «Sincronizar OC» o limpia los filtros de búsqueda."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-canvas/70 text-[11px] font-semibold text-muted">
                    <tr>
                      <th className="px-4 py-2.5">Código OC</th>
                      <th className="px-4 py-2.5">Título / Descripción</th>
                      <th className="px-4 py-2.5">Comprador</th>
                      <th className="px-4 py-2.5">Proveedor</th>
                      <th className="px-4 py-2.5">Estado</th>
                      <th className="px-4 py-2.5">Fecha</th>
                      <th className="px-4 py-2.5 text-right">Monto CLP</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {data.orders.map((oc) => {
                      const status = getOrderStatusBadge(oc);
                      return (
                        <tr key={oc.id} className="hover:bg-canvas/40">
                          <td className="px-4 py-2.5 font-mono font-medium text-ink tabular-nums whitespace-nowrap">
                            {oc.oc_code}
                          </td>
                          <td className="px-4 py-2.5 max-w-xs">
                            <p className="font-medium text-ink line-clamp-2">{oc.title}</p>
                          </td>
                          <td className="px-4 py-2.5 text-muted max-w-[180px] truncate">
                            {oc.buyer_name || "No informado"}
                          </td>
                          <td className="px-4 py-2.5 text-muted max-w-[180px]">
                            <p className="truncate text-ink">{oc.supplier_name || "No informado"}</p>
                            {oc.supplier_rut ? (
                              <p className="font-mono text-[10px] text-muted tabular-nums">
                                {oc.supplier_rut}
                              </p>
                            ) : null}
                          </td>
                          <td className="px-4 py-2.5 whitespace-nowrap">
                            <Badge variant={status.variant}>{status.label}</Badge>
                          </td>
                          <td className="px-4 py-2.5 text-muted tabular-nums whitespace-nowrap">
                            {formatDateCL(oc.accepted_at ?? oc.created_at_source ?? oc.sent_at, false)}
                          </td>
                          <td className="px-4 py-2.5 text-right font-semibold text-ink tabular-nums whitespace-nowrap">
                            {formatCLP(oc.total_amount_clp ?? oc.total_amount, oc.currency || "CLP")}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
