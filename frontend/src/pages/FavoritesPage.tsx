import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, Clock, ExternalLink, Eye, Trash2 } from "lucide-react";

import { api } from "@/services/api";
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
  ScorePill,
  Skeleton,
} from "@/components/ui/primitives";
import { OpportunityDrawer } from "@/components/opportunities/OpportunityDrawer";

export function FavoritesPage() {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const favoritesQuery = useQuery({
    queryKey: ["favorites"],
    queryFn: api.listFavorites,
  });

  const removeFavoriteMutation = useMutation({
    mutationFn: (id: number) => api.toggleFavorite(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["favorites"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
  });

  const items = favoritesQuery.data ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink">
            Oportunidades favoritas
          </h1>
          <p className="text-sm text-muted">
            Seguimiento rápido de procesos guardados con evaluación de compatibilidad y Capital $0.
          </p>
        </div>
        <Link
          to="/radar"
          className="inline-flex h-8 items-center rounded-lg border border-border bg-surface px-3 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
        >
          Explorar radar
        </Link>
      </div>

      {favoritesQuery.isLoading ? (
        <Skeleton className="h-64 w-full rounded-xl" />
      ) : favoritesQuery.isError ? (
        <Card className="p-6 text-sm text-red-600">{favoritesQuery.error.message}</Card>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Bookmark className="h-5 w-5" />}
          title="No tienes oportunidades guardadas en favoritos"
          description="Marca oportunidades desde el Dashboard o el Radar para hacer seguimiento de sus plazos, notas y costos."
          action={
            <Link
              to="/radar"
              className="inline-flex h-8 items-center rounded-lg bg-blue-600 px-3 text-xs font-medium text-white hover:bg-blue-700"
            >
              Ir al Radar
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {items.map((opp) => (
            <Card key={opp.id} className="p-4 flex flex-col justify-between gap-4">
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <ScorePill score={opp.analysis?.total_score} />
                    <CapitalStatusBadge status={opp.analysis?.capital_status} />
                    <EligibilityBadge status={opp.analysis?.eligibility_status} />
                  </div>
                  <button
                    type="button"
                    onClick={() => removeFavoriteMutation.mutate(opp.id)}
                    disabled={removeFavoriteMutation.isPending}
                    className="rounded-md p-1.5 text-muted hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                    title="Quitar de favoritos"
                    aria-label="Quitar de favoritos"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                <Link
                  to={`/oportunidades/${opp.id}`}
                  className="block text-sm font-semibold text-ink hover:text-blue-600 line-clamp-2"
                >
                  {opp.title}
                </Link>

                <p className="text-xs text-muted">
                  {opp.buyer_name || "Organismo sin nombre"} ·{" "}
                  <span className="font-mono tabular-nums">{opp.external_code}</span>
                </p>

                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge variant={opp.mechanism === "compra_agil" ? "blue" : "neutral"}>
                    {opp.mechanism === "compra_agil" ? "Compra Ágil" : "Licitación"}
                  </Badge>
                  {opp.mechanism === "compra_agil" ? (
                    <Badge variant="neutral">
                      {formatCallLabel(opp.mechanism, opp.call_number)}
                    </Badge>
                  ) : null}
                  {opp.analysis?.primary_category ? (
                    <Badge variant="neutral">
                      {formatCategoryLabel(opp.analysis.primary_category)}
                    </Badge>
                  ) : null}
                  {opp.analysis?.modality ? (
                    <Badge variant="neutral">
                      {formatModalityLabel(opp.analysis.modality)}
                    </Badge>
                  ) : null}
                </div>
              </div>

              <div className="space-y-3 border-t border-border pt-3 text-xs">
                <div className="flex items-center justify-between tabular-nums">
                  <div>
                    <span className="block text-muted">Presupuesto</span>
                    <span className="font-semibold text-ink">
                      {formatCLP(opp.budget_amount_clp ?? opp.budget_amount, opp.currency || "CLP")}
                    </span>
                  </div>
                  <div className="text-right">
                    <span className="block text-muted">Cierre</span>
                    <span className="inline-flex items-center gap-1 font-semibold text-ink">
                      <Clock className="h-3 w-3 text-muted" />
                      {formatRemainingTime(opp.closing_at)}
                    </span>
                    <span className="block text-[11px] text-muted">
                      {formatDateCL(opp.closing_at)}
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setSelectedId(opp.id)}
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Vista rápida
                  </Button>
                  <Link
                    to={`/oportunidades/${opp.id}`}
                    className="inline-flex h-8 flex-1 items-center justify-center rounded-lg bg-blue-600 px-3 text-xs font-medium text-white hover:bg-blue-700"
                  >
                    Abrir ficha
                  </Link>
                  <a
                    href={opp.official_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex h-8 items-center rounded-lg border border-border px-2.5 text-muted hover:text-blue-600"
                    title="Publicación oficial"
                    aria-label="Abrir publicación oficial"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      <OpportunityDrawer
        opportunityId={selectedId}
        onClose={() => setSelectedId(null)}
      />
    </div>
  );
}
