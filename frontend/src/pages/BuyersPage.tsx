import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Eye, Search, Star, X } from "lucide-react";

import { api } from "@/services/api";
import { formatCLP, formatDateCL } from "@/utils/format";
import { Badge, Button, Card, EmptyState, Input, Skeleton, cn } from "@/components/ui/primitives";

export function BuyersPage() {
  const queryClient = useQueryClient();
  const [qInput, setQInput] = useState("");
  const [q, setQ] = useState("");
  const [watchedOnly, setWatchedOnly] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const buyersQuery = useQuery({
    queryKey: ["buyers", q, watchedOnly],
    queryFn: () => api.listBuyers({ q: q || undefined, watched_only: watchedOnly }),
  });

  const detailQuery = useQuery({
    queryKey: ["buyer-detail", selectedId],
    queryFn: () => api.getBuyer(selectedId!),
    enabled: selectedId !== null,
  });

  const watchMutation = useMutation({
    mutationFn: (id: number) => api.toggleBuyerWatch(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["buyers"] });
      queryClient.invalidateQueries({ queryKey: ["buyer-detail"] });
    },
  });

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    setQ(qInput.trim());
  };

  const buyers = buyersQuery.data ?? [];
  const detail = detailQuery.data;
  const detailOpportunities = detail?.opportunities ?? detail?.recent_opportunities ?? [];
  const detailOrders = detail?.purchase_orders ?? detail?.recent_orders ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-ink">Organismos compradores</h1>
        <p className="text-sm text-muted">
          Municipalidades, servicios de salud y entidades públicas con seguimiento prioritario e historial de compras.
        </p>
      </div>

      <Card className="p-4">
        <form onSubmit={handleSearch} className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <Input
              value={qInput}
              onChange={(e) => setQInput(e.target.value)}
              placeholder="Buscar por nombre, RUT o comuna..."
              className="pl-9"
            />
          </div>
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 text-xs font-medium text-ink cursor-pointer">
              <input
                type="checkbox"
                checked={watchedOnly}
                onChange={(e) => setWatchedOnly(e.target.checked)}
              />
              Solo seguidos
            </label>
            <Button type="submit" size="sm">
              Buscar
            </Button>
          </div>
        </form>
      </Card>

      {buyersQuery.isLoading ? (
        <Skeleton className="h-80 w-full rounded-xl" />
      ) : buyersQuery.isError ? (
        <Card className="p-5 text-sm text-red-600">
          Error al cargar compradores: {buyersQuery.error.message}
        </Card>
      ) : buyers.length === 0 ? (
        <EmptyState
          icon={<Building2 className="h-5 w-5" />}
          title="Sin organismos compradores encontrados"
          description="Sincroniza oportunidades o quita el filtro «Solo seguidos» para ver el directorio completo."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-canvas/70 text-[11px] font-semibold text-muted">
                <tr>
                  <th className="px-4 py-2.5">Organismo</th>
                  <th className="px-4 py-2.5">RUT</th>
                  <th className="px-4 py-2.5">Región / Comuna</th>
                  <th className="px-4 py-2.5 text-right">Oportunidades</th>
                  <th className="px-4 py-2.5 text-right">OC</th>
                  <th className="px-4 py-2.5 text-right">Total OC CLP</th>
                  <th className="px-4 py-2.5 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {buyers.map((b) => (
                  <tr key={b.id} className="hover:bg-canvas/40">
                    <td className="px-4 py-2.5 font-medium text-ink">
                      <button
                        type="button"
                        onClick={() => setSelectedId(b.id)}
                        className="text-left hover:text-blue-600 dark:hover:text-blue-400"
                      >
                        {b.name}
                      </button>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-muted tabular-nums whitespace-nowrap">
                      {b.rut || "—"}
                    </td>
                    <td className="px-4 py-2.5 text-muted">
                      {b.region_name || "No inf."}
                      {b.commune ? ` · ${b.commune}` : ""}
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{b.opportunities_count}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{b.purchase_orders_count}</td>
                    <td className="px-4 py-2.5 text-right font-semibold text-ink tabular-nums">
                      {formatCLP(b.total_amount_clp)}
                    </td>
                    <td className="px-4 py-2.5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5">
                        <Button
                          size="sm"
                          variant={b.is_watched ? "primary" : "outline"}
                          onClick={() => watchMutation.mutate(b.id)}
                          disabled={watchMutation.isPending}
                          aria-pressed={b.is_watched}
                        >
                          <Star className={cn("h-3.5 w-3.5", b.is_watched && "fill-current")} />
                          {b.is_watched ? "Seguido" : "Seguir"}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setSelectedId(b.id)}
                        >
                          <Eye className="h-3.5 w-3.5" />
                          Detalle
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {selectedId !== null ? (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-label="Detalle del organismo comprador"
        >
          <div className="flex h-full w-full max-w-2xl flex-col border-l border-border bg-surface shadow-2xl">
            <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
              <div className="min-w-0">
                <p className="text-xs font-mono text-muted tabular-nums">
                  {detail?.rut || "Organismo comprador"}
                </p>
                <h2 className="truncate text-sm font-semibold text-ink">
                  {detail?.name ?? "Cargando..."}
                </h2>
              </div>
              <div className="flex items-center gap-2">
                {detail ? (
                  <Button
                    size="sm"
                    variant={detail.is_watched ? "primary" : "outline"}
                    onClick={() => watchMutation.mutate(detail.id)}
                  >
                    <Star className={cn("h-3.5 w-3.5", detail.is_watched && "fill-current")} />
                    {detail.is_watched ? "Seguido" : "Seguir"}
                  </Button>
                ) : null}
                <button
                  type="button"
                  onClick={() => setSelectedId(null)}
                  className="rounded-lg p-1.5 text-muted hover:bg-slate-100 dark:hover:bg-slate-800"
                  aria-label="Cerrar"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-5 space-y-5">
              {detailQuery.isLoading || !detail ? (
                <Skeleton className="h-64 w-full" />
              ) : (
                <>
                  <Card className="p-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                    <div>
                      <span className="text-muted block">Región</span>
                      <span className="font-medium text-ink">{detail.region_name || "No inf."}</span>
                    </div>
                    <div>
                      <span className="text-muted block">Comuna</span>
                      <span className="font-medium text-ink">{detail.commune || "No inf."}</span>
                    </div>
                    <div>
                      <span className="text-muted block">Oportunidades</span>
                      <span className="font-bold text-ink tabular-nums">{detail.opportunities_count}</span>
                    </div>
                    <div>
                      <span className="text-muted block">Total OC CLP</span>
                      <span className="font-bold text-ink tabular-nums">
                        {formatCLP(detail.total_amount_clp)}
                      </span>
                    </div>
                  </Card>

                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold text-ink">
                      Oportunidades recientes ({detailOpportunities.length})
                    </h3>
                    {detailOpportunities.length === 0 ? (
                      <p className="text-xs text-muted">Sin oportunidades registradas para este comprador.</p>
                    ) : (
                      <ul className="space-y-2">
                        {detailOpportunities.map((opp) => (
                          <li key={opp.id} className="rounded-lg border border-border p-3 text-xs">
                            <div className="flex items-center justify-between gap-2">
                              <Link
                                to={`/oportunidades/${opp.id}`}
                                className="font-semibold text-blue-600 hover:underline dark:text-blue-400"
                              >
                                {opp.title}
                              </Link>
                              <Badge variant="neutral">{opp.status_label || opp.status_code}</Badge>
                            </div>
                            <p className="mt-1 text-[11px] text-muted tabular-nums">
                              {opp.external_code} · Presupuesto:{" "}
                              {formatCLP(opp.budget_amount_clp ?? opp.budget_amount)} · Cierre:{" "}
                              {formatDateCL(opp.closing_at)}
                            </p>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold text-ink">
                      Órdenes de compra recientes ({detailOrders.length})
                    </h3>
                    {detailOrders.length === 0 ? (
                      <p className="text-xs text-muted">Sin órdenes de compra sincronizadas aún.</p>
                    ) : (
                      <ul className="space-y-2">
                        {detailOrders.map((oc) => (
                          <li key={oc.id} className="rounded-lg border border-border p-3 text-xs flex items-center justify-between gap-3">
                            <div className="min-w-0">
                              <p className="font-medium text-ink truncate">{oc.title}</p>
                              <p className="text-[11px] text-muted font-mono tabular-nums">
                                {oc.oc_code} · {oc.supplier_name || "Proveedor no inf."}
                              </p>
                            </div>
                            <span className="shrink-0 font-semibold text-ink tabular-nums">
                              {formatCLP(oc.total_amount_clp ?? oc.total_amount)}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
