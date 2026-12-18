import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Eye, Search, Users, X } from "lucide-react";

import { api } from "@/services/api";
import { formatCLP, formatDateCL } from "@/utils/format";
import { Badge, Button, Card, EmptyState, Input, Skeleton } from "@/components/ui/primitives";

export function SuppliersPage() {
  const [qInput, setQInput] = useState("");
  const [q, setQ] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const suppliersQuery = useQuery({
    queryKey: ["suppliers", q],
    queryFn: () => api.listSuppliers({ q: q || undefined }),
  });

  const detailQuery = useQuery({
    queryKey: ["supplier-detail", selectedId],
    queryFn: () => api.getSupplier(selectedId!),
    enabled: selectedId !== null,
  });

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    setQ(qInput.trim());
  };

  const suppliers = suppliersQuery.data ?? [];
  const detail = detailQuery.data;
  const detailOrders = detail?.purchase_orders ?? detail?.recent_orders ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-ink">Proveedores y competidores</h1>
        <p className="text-sm text-muted">
          Proveedores detectados en órdenes de compra históricas, volumen adjudicado y actividad comercial.
        </p>
      </div>

      <Card className="p-4">
        <form onSubmit={handleSearch} className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative flex-1 max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <Input
              value={qInput}
              onChange={(e) => setQInput(e.target.value)}
              placeholder="Buscar por nombre, RUT o giro..."
              className="pl-9"
            />
          </div>
          <Button type="submit" size="sm">
            Buscar
          </Button>
        </form>
      </Card>

      {suppliersQuery.isLoading ? (
        <Skeleton className="h-80 w-full rounded-xl" />
      ) : suppliersQuery.isError ? (
        <Card className="p-5 text-sm text-red-600">
          Error al cargar proveedores: {suppliersQuery.error.message}
        </Card>
      ) : suppliers.length === 0 ? (
        <EmptyState
          icon={<Users className="h-5 w-5" />}
          title="Sin proveedores registrados"
          description="Sincroniza Órdenes de Compra en Inteligencia de Mercado para descubrir proveedores adjudicados."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-canvas/70 text-[11px] font-semibold text-muted">
                <tr>
                  <th className="px-4 py-2.5">Proveedor</th>
                  <th className="px-4 py-2.5">RUT</th>
                  <th className="px-4 py-2.5">Giro / Actividad</th>
                  <th className="px-4 py-2.5">Región / Comuna</th>
                  <th className="px-4 py-2.5 text-right">OC totales</th>
                  <th className="px-4 py-2.5 text-right">Aceptadas</th>
                  <th className="px-4 py-2.5 text-right">Total OC CLP</th>
                  <th className="px-4 py-2.5 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {suppliers.map((s) => (
                  <tr key={s.id} className="hover:bg-canvas/40">
                    <td className="px-4 py-2.5 font-medium text-ink">
                      <button
                        type="button"
                        onClick={() => setSelectedId(s.id)}
                        className="text-left hover:text-blue-600 dark:hover:text-blue-400"
                      >
                        {s.name}
                      </button>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-muted tabular-nums whitespace-nowrap">
                      {s.rut || "—"}
                    </td>
                    <td className="px-4 py-2.5 text-muted max-w-[200px] truncate">
                      {s.activity || "No informada"}
                    </td>
                    <td className="px-4 py-2.5 text-muted">
                      {s.region_name || "No inf."}
                      {s.commune ? ` · ${s.commune}` : ""}
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{s.purchase_orders_count}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums">
                      <Badge variant="green" className="tabular-nums">
                        {s.accepted_orders_count}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-right font-semibold text-ink tabular-nums">
                      {formatCLP(s.total_amount_clp)}
                    </td>
                    <td className="px-4 py-2.5 text-right whitespace-nowrap">
                      <Button size="sm" variant="ghost" onClick={() => setSelectedId(s.id)}>
                        <Eye className="h-3.5 w-3.5" />
                        Detalle
                      </Button>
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
          aria-label="Detalle del proveedor"
        >
          <div className="flex h-full w-full max-w-2xl flex-col border-l border-border bg-surface shadow-2xl">
            <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
              <div className="min-w-0">
                <p className="text-xs font-mono text-muted tabular-nums">
                  {detail?.rut || "Proveedor"}
                </p>
                <h2 className="truncate text-sm font-semibold text-ink">
                  {detail?.name ?? "Cargando..."}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedId(null)}
                className="rounded-lg p-1.5 text-muted hover:bg-slate-100 dark:hover:bg-slate-800"
                aria-label="Cerrar"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-5 space-y-5">
              {detailQuery.isLoading || !detail ? (
                <Skeleton className="h-64 w-full" />
              ) : (
                <>
                  <Card className="p-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                    <div>
                      <span className="text-muted block">Región / Comuna</span>
                      <span className="font-medium text-ink">
                        {detail.region_name || "No inf."}
                        {detail.commune ? ` (${detail.commune})` : ""}
                      </span>
                    </div>
                    <div>
                      <span className="text-muted block">OC totales</span>
                      <span className="font-bold text-ink tabular-nums">
                        {detail.purchase_orders_count}
                      </span>
                    </div>
                    <div>
                      <span className="text-muted block">OC aceptadas</span>
                      <span className="font-bold text-emerald-700 dark:text-emerald-400 tabular-nums">
                        {detail.accepted_orders_count}
                      </span>
                    </div>
                    <div>
                      <span className="text-muted block">Total OC CLP</span>
                      <span className="font-bold text-ink tabular-nums">
                        {formatCLP(detail.total_amount_clp)}
                      </span>
                    </div>
                  </Card>

                  {detail.activity ? (
                    <Card className="p-4 text-xs">
                      <span className="text-muted block mb-1">Actividad / Giro</span>
                      <p className="text-ink">{detail.activity}</p>
                    </Card>
                  ) : null}

                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold text-ink">
                      Órdenes de compra recientes ({detailOrders.length})
                    </h3>
                    {detailOrders.length === 0 ? (
                      <p className="text-xs text-muted">Sin órdenes de compra asociadas.</p>
                    ) : (
                      <ul className="space-y-2">
                        {detailOrders.map((oc) => (
                          <li
                            key={oc.id}
                            className="rounded-lg border border-border p-3 text-xs flex items-center justify-between gap-3"
                          >
                            <div className="min-w-0">
                              <p className="font-medium text-ink truncate">{oc.title}</p>
                              <p className="text-[11px] text-muted tabular-nums">
                                <span className="font-mono">{oc.oc_code}</span> ·{" "}
                                {oc.buyer_name || "Comprador no inf."} ·{" "}
                                {formatDateCL(oc.accepted_at ?? oc.created_at_source, false)}
                              </p>
                            </div>
                            <div className="text-right shrink-0">
                              <p className="font-semibold text-ink tabular-nums">
                                {formatCLP(oc.total_amount_clp ?? oc.total_amount)}
                              </p>
                              <Badge variant="neutral">{oc.status_label || oc.status_code}</Badge>
                            </div>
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
