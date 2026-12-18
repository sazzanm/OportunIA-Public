import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ExternalLink, RefreshCw, X } from "lucide-react";

import { api } from "@/services/api";
import {
  formatCLP,
  formatCallLabel,
  formatDateCL,
  formatRemainingTime,
} from "@/utils/format";
import {
  Badge,
  Button,
  CapitalStatusBadge,
  EligibilityBadge,
  FavoriteButton,
  ScorePill,
  Skeleton,
  cn,
} from "@/components/ui/primitives";
import {
  EvidenceListPanel,
  FeedbackPanel,
  FinancialAnalysisEditor,
  NotesPanel,
  ScoreBreakdownPanel,
} from "@/components/opportunities/OpportunityIntelligencePanels";

type DrawerTab = "resumen" | "finanzas" | "notas";

export function OpportunityDrawer({
  opportunityId,
  onClose,
}: {
  opportunityId: number | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<DrawerTab>("resumen");

  const detailQuery = useQuery({
    queryKey: ["opportunity", opportunityId],
    queryFn: () => api.getOpportunity(opportunityId!),
    enabled: opportunityId !== null,
  });

  const enrichMutation = useMutation({
    mutationFn: () => api.enrichOpportunity(opportunityId!),
    onSuccess: (updated) => {
      queryClient.setQueryData(["opportunity", opportunityId], updated);
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
  });

  const favoriteMutation = useMutation({
    mutationFn: () => api.toggleFavorite(opportunityId!),
    onSuccess: (res) => {
      queryClient.setQueryData(["opportunity", opportunityId], (prev: typeof detailQuery.data) =>
        prev ? { ...prev, is_favorite: res.is_favorite } : prev
      );
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["favorites"] });
    },
  });

  if (opportunityId === null) {
    return null;
  }

  const opp = detailQuery.data;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Vista rápida de oportunidad"
    >
      <div className="flex h-full w-full max-w-2xl flex-col border-l border-border bg-surface shadow-2xl">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <div>
            <p className="text-xs font-mono text-muted tabular-nums">
              {opp ? opp.external_code : "Cargando..."}
            </p>
            <h2 className="text-sm font-semibold text-ink">Vista rápida de oportunidad</h2>
          </div>
          <div className="flex items-center gap-2">
            {opp ? (
              <FavoriteButton
                isFavorite={opp.is_favorite}
                onToggle={() => favoriteMutation.mutate()}
                disabled={favoriteMutation.isPending}
                showLabel
              />
            ) : null}
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1.5 text-muted hover:bg-slate-100 hover:text-ink dark:hover:bg-slate-800"
              aria-label="Cerrar panel"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {opp ? (
          <div className="flex gap-1 border-b border-border bg-canvas/50 px-5 py-2 text-xs">
            {(
              [
                { id: "resumen", label: "Resumen y Score" },
                { id: "finanzas", label: "Finanzas Capital $0" },
                { id: "notas", label: "Notas, Evidencia y Feedback" },
              ] as Array<{ id: DrawerTab; label: string }>
            ).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={cn(
                  "rounded-md px-3 py-1.5 font-medium transition-colors",
                  tab === t.id
                    ? "bg-blue-600 text-white"
                    : "text-muted hover:bg-slate-200/60 hover:text-ink dark:hover:bg-slate-800"
                )}
              >
                {t.label}
              </button>
            ))}
          </div>
        ) : null}

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {detailQuery.isLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-6 w-3/4" />
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-32 w-full" />
            </div>
          ) : detailQuery.isError || !opp ? (
            <p className="text-sm text-red-600">
              No se pudo cargar el detalle de esta oportunidad.
            </p>
          ) : (
            <>
              <div>
                <div className="flex flex-wrap items-center gap-1.5 mb-2">
                  <ScorePill score={opp.analysis?.total_score} />
                  <CapitalStatusBadge status={opp.analysis?.capital_status} />
                  <EligibilityBadge status={opp.analysis?.eligibility_status} />
                  <Badge variant={opp.mechanism === "compra_agil" ? "blue" : "neutral"}>
                    {opp.mechanism === "compra_agil"
                      ? "Compra Ágil"
                      : `Licitación ${opp.process_type ?? ""}`}
                  </Badge>
                  {opp.mechanism === "compra_agil" ? (
                    <Badge
                      variant={
                        opp.call_number === 2
                          ? "green"
                          : opp.call_number === 1
                            ? "red"
                            : "amber"
                      }
                    >
                      {formatCallLabel(opp.mechanism, opp.call_number)}
                    </Badge>
                  ) : null}
                </div>
                <h3 className="text-base font-semibold leading-snug text-ink">{opp.title}</h3>
                <p className="mt-1 text-xs text-muted">
                  {opp.buyer_name || "Organismo no informado"} ·{" "}
                  {opp.region_name || "Región no informada"}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-canvas p-3 text-xs sm:grid-cols-3">
                <div>
                  <span className="block text-muted">Presupuesto oficial</span>
                  <span className="mt-0.5 block text-sm font-semibold text-ink tabular-nums">
                    {formatCLP(opp.budget_amount_clp ?? opp.budget_amount, opp.currency || "CLP")}
                  </span>
                </div>
                <div>
                  <span className="block text-muted">Ganancia probable est.</span>
                  <span className="mt-0.5 block text-sm font-semibold text-emerald-700 dark:text-emerald-400 tabular-nums">
                    {formatCLP(opp.analysis?.estimated_profit_likely_clp)}
                  </span>
                </div>
                <div className="col-span-2 sm:col-span-1">
                  <span className="block text-muted">Cierre</span>
                  <span className="mt-0.5 block text-sm font-semibold text-ink tabular-nums">
                    {formatRemainingTime(opp.closing_at)}
                  </span>
                  <span className="block text-[11px] text-muted tabular-nums">
                    {formatDateCL(opp.closing_at)}
                  </span>
                </div>
              </div>

              {tab === "resumen" ? (
                <div className="space-y-4">
                  <ScoreBreakdownPanel analysis={opp.analysis} compact />

                  {opp.description ? (
                    <div>
                      <h4 className="text-xs font-semibold text-muted mb-1">
                        Descripción oficial
                      </h4>
                      <p className="whitespace-pre-line text-sm text-ink/90 leading-relaxed">
                        {opp.description}
                      </p>
                    </div>
                  ) : null}

                  {opp.missing_fields.length > 0 ? (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 dark:border-amber-900 dark:bg-amber-950/30">
                      <h4 className="text-xs font-semibold text-amber-900 dark:text-amber-300">
                        Información pendiente o no informada por la API
                      </h4>
                      <ul className="mt-1.5 list-disc pl-4 text-xs text-amber-800 dark:text-amber-200 space-y-0.5">
                        {opp.missing_fields.map((field) => (
                          <li key={field}>{field}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  <div>
                    <h4 className="text-xs font-semibold text-muted mb-2">
                      Ítems solicitados ({opp.items.length})
                    </h4>
                    {opp.items.length === 0 ? (
                      <p className="text-xs text-muted">
                        {opp.detail_fetched
                          ? "El proceso no detalla ítems adicionales."
                          : "Carga el detalle desde la API para obtener los ítems."}
                      </p>
                    ) : (
                      <ul className="space-y-1.5 text-xs">
                        {opp.items.slice(0, 8).map((item) => (
                          <li
                            key={item.id}
                            className="rounded-md border border-border px-3 py-2 flex items-start justify-between gap-2"
                          >
                            <div>
                              <p className="font-medium text-ink">{item.name}</p>
                              {item.description ? (
                                <p className="text-muted line-clamp-2">{item.description}</p>
                              ) : null}
                            </div>
                            <span className="shrink-0 font-mono text-muted tabular-nums">
                              {item.quantity ?? "-"} {item.unit_of_measure ?? ""}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
              ) : null}

              {tab === "finanzas" ? (
                <FinancialAnalysisEditor
                  opportunityId={opp.id}
                  estimate={opp.financial_estimate}
                  analysis={opp.analysis}
                  compact
                />
              ) : null}

              {tab === "notas" ? (
                <div className="space-y-4">
                  <EvidenceListPanel evidences={opp.evidences} />
                  <NotesPanel opportunityId={opp.id} notes={opp.notes} />
                  <FeedbackPanel opportunityId={opp.id} feedbacks={opp.feedbacks} />
                </div>
              ) : null}

              {enrichMutation.isError ? (
                <p className="text-xs text-red-600">{enrichMutation.error.message}</p>
              ) : null}
            </>
          )}
        </div>

        {opp ? (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-5 py-3.5 bg-canvas/60">
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => enrichMutation.mutate()}
                disabled={enrichMutation.isPending}
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${enrichMutation.isPending ? "animate-spin" : ""}`}
                />
                {opp.detail_fetched ? "Actualizar detalle" : "Cargar detalle API"}
              </Button>
              <a
                href={opp.official_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-3 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Publicación oficial
              </a>
            </div>
            <Link
              to={`/oportunidades/${opp.id}`}
              onClick={onClose}
              className="inline-flex h-8 items-center rounded-lg bg-blue-600 px-3 text-xs font-medium text-white hover:bg-blue-700"
            >
              Ver ficha completa
            </Link>
          </div>
        ) : null}
      </div>
    </div>
  );
}
