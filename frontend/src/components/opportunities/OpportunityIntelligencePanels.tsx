import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  Calculator,
  CheckCircle2,
  MessageSquarePlus,
  ShieldCheck,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
} from "lucide-react";

import { api } from "@/services/api";
import type {
  FeedbackType,
  FinancialEstimate,
  FinancialScenario,
  OpportunityAnalysis,
  OpportunityEvidence,
  PersonalNote,
  UserFeedback,
} from "@/types/api";
import {
  formatCategoryLabel,
  formatCLP,
  formatDateCL,
  formatModalityLabel,
} from "@/utils/format";
import {
  Badge,
  Button,
  CapitalStatusBadge,
  Card,
  EligibilityBadge,
  Input,
  ScorePill,
  Select,
  cn,
} from "@/components/ui/primitives";

const SCORE_DIMENSIONS: Array<{
  key: keyof Pick<
    OpportunityAnalysis,
    | "technical_score"
    | "financial_score"
    | "admin_tax_score"
    | "individual_score"
    | "profitability_score"
    | "location_score"
    | "time_score"
  >;
  label: string;
  max: number;
}> = [
  { key: "technical_score", label: "Compatibilidad técnica", max: 25 },
  { key: "financial_score", label: "Viabilidad financiera y Capital $0", max: 25 },
  { key: "admin_tax_score", label: "Requisitos admin y tributarios", max: 20 },
  { key: "individual_score", label: "Ejecución individual", max: 10 },
  { key: "profitability_score", label: "Rentabilidad estimada", max: 10 },
  { key: "location_score", label: "Ubicación y modalidad", max: 5 },
  { key: "time_score", label: "Plazo y oportunidad", max: 5 },
];

export function ScoreBreakdownPanel({
  analysis,
  compact = false,
}: {
  analysis: OpportunityAnalysis | null | undefined;
  compact?: boolean;
}) {
  if (!analysis) {
    return (
      <Card className="p-4 text-xs text-muted">
        Esta oportunidad aún no ha sido analizada por el motor de compatibilidad. Usa{" "}
        <strong className="text-ink">Reanalizar ahora</strong> en el Dashboard para calcular su puntaje.
      </Card>
    );
  }

  return (
    <Card className={cn("space-y-4", compact ? "p-4" : "p-5")}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-ink">Evaluación de compatibilidad</h3>
            <ScorePill score={analysis.total_score} />
            <CapitalStatusBadge status={analysis.capital_status} />
            <EligibilityBadge status={analysis.eligibility_status} />
          </div>
          <p className="text-xs text-muted">
            Categoría principal:{" "}
            <strong className="font-medium text-ink">
              {formatCategoryLabel(analysis.primary_category)}
            </strong>{" "}
            · Modalidad:{" "}
            <strong className="font-medium text-ink">
              {formatModalityLabel(analysis.modality)}
            </strong>
            {analysis.estimated_hours_likely ? (
              <>
                {" "}
                · Esfuerzo est.:{" "}
                <strong className="font-medium text-ink tabular-nums">
                  {Math.round(analysis.estimated_hours_likely)} h
                </strong>
              </>
            ) : null}
          </p>
        </div>
      </div>

      {analysis.explanation_summary ? (
        <p className="rounded-lg border border-border bg-canvas/70 px-3 py-2 text-xs text-ink leading-relaxed">
          {analysis.explanation_summary}
        </p>
      ) : null}

      {analysis.blockers.length > 0 ? (
        <div className="rounded-lg border border-red-200 bg-red-50/70 p-3 dark:border-red-900 dark:bg-red-950/30">
          <p className="flex items-center gap-1.5 text-xs font-semibold text-red-800 dark:text-red-300">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            Bloqueos detectados ({analysis.blockers.length})
          </p>
          <ul className="mt-1.5 list-disc pl-4 text-xs text-red-700 dark:text-red-200 space-y-0.5">
            {analysis.blockers.map((b, idx) => (
              <li key={idx}>{b}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {analysis.warnings.length > 0 ? (
        <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 dark:border-amber-900 dark:bg-amber-950/30">
          <p className="flex items-center gap-1.5 text-xs font-semibold text-amber-900 dark:text-amber-300">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            Puntos por verificar ({analysis.warnings.length})
          </p>
          <ul className="mt-1.5 list-disc pl-4 text-xs text-amber-800 dark:text-amber-200 space-y-0.5">
            {analysis.warnings.map((w, idx) => (
              <li key={idx}>{w}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="space-y-2.5">
        {SCORE_DIMENSIONS.map((dim) => {
          const val = Number(analysis[dim.key] ?? 0);
          const pct = Math.max(0, Math.min(100, (val / dim.max) * 100));
          return (
            <div key={dim.key} className="space-y-1">
              <div className="flex items-center justify-between text-xs">
                <span className="text-muted">{dim.label}</span>
                <span className="font-semibold text-ink tabular-nums">
                  {val.toFixed(1).replace(/\.0$/, "")} / {dim.max}
                </span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200/80 dark:bg-slate-800">
                <div
                  className={cn(
                    "h-full rounded-full transition-all",
                    pct >= 75
                      ? "bg-emerald-600"
                      : pct >= 50
                        ? "bg-blue-600"
                        : pct >= 25
                          ? "bg-amber-500"
                          : "bg-slate-400"
                  )}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}

const SOURCE_FIELD_LABELS: Record<string, string> = {
  title: "Título",
  description: "Descripción",
  items: "Ítems",
  metadata: "Metadatos oficiales",
};

export function EvidenceListPanel({
  evidences,
}: {
  evidences: OpportunityEvidence[] | undefined;
}) {
  if (!evidences || evidences.length === 0) {
    return (
      <Card className="p-5">
        <h3 className="text-sm font-semibold text-ink">Evidencia de análisis</h3>
        <p className="mt-1.5 text-xs text-muted">
          Sin señales específicas registradas para este proceso todavía.
        </p>
      </Card>
    );
  }

  return (
    <Card className="p-5 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
          <ShieldCheck className="h-4 w-4 text-blue-600" />
          Evidencia y trazabilidad ({evidences.length})
        </h3>
      </div>
      <ul className="space-y-2 text-xs">
        {evidences.map((ev) => {
          const variant =
            ev.impact === "positive"
              ? "green"
              : ev.impact === "blocker"
                ? "red"
                : ev.impact === "warning"
                  ? "amber"
                  : "neutral";
          const impactLabel =
            ev.impact === "positive"
              ? "Positivo"
              : ev.impact === "blocker"
                ? "Bloqueo"
                : ev.impact === "warning"
                  ? "Verificar"
                  : "Neutro";
          return (
            <li
              key={ev.id}
              className="rounded-lg border border-border bg-canvas/50 p-3 space-y-1.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-ink">
                  {SOURCE_FIELD_LABELS[ev.source_field] ?? ev.source_field}
                </span>
                <div className="flex items-center gap-1.5">
                  <span className="font-mono text-[11px] text-muted">{ev.rule_code}</span>
                  <Badge variant={variant}>{impactLabel}</Badge>
                </div>
              </div>
              <p className="text-muted leading-relaxed">“{ev.snippet}”</p>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

function parseScenarios(
  estimate: FinancialEstimate | null | undefined,
  analysis: OpportunityAnalysis | null | undefined
): Array<{ key: string; label: string; data: FinancialScenario }> {
  let raw: Record<string, FinancialScenario> = {};
  if (estimate?.scenarios && typeof estimate.scenarios === "object") {
    raw = estimate.scenarios;
  } else if (estimate?.scenarios_json) {
    try {
      raw = JSON.parse(estimate.scenarios_json) as Record<string, FinancialScenario>;
    } catch {
      raw = {};
    }
  }

  const findScenario = (candidates: string[]) => {
    for (const c of candidates) {
      if (raw[c]) return raw[c];
    }
    return null;
  };

  const conservador = findScenario(["conservador", "conservative", "min", "pesimista"]);
  const probable = findScenario(["probable", "likely", "base", "esperado"]);
  const optimista = findScenario(["optimista", "optimistic", "max"]);

  return [
    {
      key: "conservador",
      label: "Conservador",
      data: conservador ?? {
        estimated_profit_clp: analysis?.estimated_profit_min_clp ?? null,
      },
    },
    {
      key: "probable",
      label: "Probable",
      data: probable ?? {
        gross_income_clp: estimate?.gross_income_clp ?? null,
        net_cash_received_clp: estimate?.net_cash_received_clp ?? null,
        direct_costs_clp: estimate?.direct_costs_clp ?? null,
        estimated_profit_clp:
          estimate?.estimated_profit_clp ?? analysis?.estimated_profit_likely_clp ?? null,
        estimated_hours: estimate?.estimated_hours ? Number(estimate.estimated_hours) : null,
        working_capital_clp: estimate?.max_working_capital_clp ?? null,
      },
    },
    {
      key: "optimista",
      label: "Optimista",
      data: optimista ?? {
        estimated_profit_clp: analysis?.estimated_profit_max_clp ?? null,
      },
    },
  ];
}

function toNumInput(val: string | number | null | undefined): string {
  if (val === null || val === undefined || val === "") return "";
  const n = Number(val);
  return Number.isNaN(n) ? "" : String(n);
}

function parseOptionalNumber(val: string): number | null {
  const trimmed = val.trim();
  if (!trimmed) return null;
  const n = Number(trimmed);
  return Number.isNaN(n) ? null : n;
}

export function FinancialAnalysisEditor({
  opportunityId,
  estimate,
  analysis,
  compact = false,
}: {
  opportunityId: number | string;
  estimate: FinancialEstimate | null | undefined;
  analysis: OpportunityAnalysis | null | undefined;
  compact?: boolean;
}) {
  const queryClient = useQueryClient();
  const [proposedOffer, setProposedOffer] = useState("");
  const [materialsCost, setMaterialsCost] = useState("");
  const [merchandiseCost, setMerchandiseCost] = useState("");
  const [transportCost, setTransportCost] = useState("");
  const [toolsCost, setToolsCost] = useState("");
  const [guaranteeCost, setGuaranteeCost] = useState("");
  const [estimatedHours, setEstimatedHours] = useState("");
  const [taxDocType, setTaxDocType] = useState("boleta_honorarios");
  const [savedToast, setSavedToast] = useState(false);

  useEffect(() => {
    if (!estimate) return;
    setProposedOffer(toNumInput(estimate.proposed_offer_clp));
    setMaterialsCost(toNumInput(estimate.materials_cost_clp));
    setMerchandiseCost(toNumInput(estimate.merchandise_cost_clp));
    setTransportCost(toNumInput(estimate.transport_cost_clp));
    setToolsCost(toNumInput(estimate.tools_cost_clp));
    setGuaranteeCost(toNumInput(estimate.guarantee_cost_clp));
    setEstimatedHours(toNumInput(estimate.estimated_hours));
    setTaxDocType(estimate.tax_doc_type || "boleta_honorarios");
  }, [estimate]);

  const mutation = useMutation({
    mutationFn: () =>
      api.updateFinancialEstimate(opportunityId, {
        proposed_offer_clp: parseOptionalNumber(proposedOffer),
        materials_cost_clp: parseOptionalNumber(materialsCost),
        merchandise_cost_clp: parseOptionalNumber(merchandiseCost),
        transport_cost_clp: parseOptionalNumber(transportCost),
        tools_cost_clp: parseOptionalNumber(toolsCost),
        guarantee_cost_clp: parseOptionalNumber(guaranteeCost),
        estimated_hours: parseOptionalNumber(estimatedHours),
        tax_doc_type: taxDocType,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["opportunity", String(opportunityId)] });
      queryClient.invalidateQueries({ queryKey: ["opportunity", Number(opportunityId)] });
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      setSavedToast(true);
      setTimeout(() => setSavedToast(false), 2500);
    },
  });

  const scenarios = useMemo(
    () => parseScenarios(estimate, analysis),
    [estimate, analysis]
  );

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    mutation.mutate();
  };

  return (
    <Card className={cn("space-y-5", compact ? "p-4" : "p-5")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Calculator className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-semibold text-ink">
            Análisis financiero y Capital $0
          </h3>
        </div>
        <div className="flex items-center gap-2">
          {estimate?.is_manual_override ? (
            <Badge variant="blue">Ajuste manual activo</Badge>
          ) : null}
          <CapitalStatusBadge status={analysis?.capital_status} />
        </div>
      </div>

      {/* Flujo de caja neto vs retención SII */}
      {estimate ? (
        <div className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-canvas/70 p-3.5 text-xs sm:grid-cols-4">
          <div>
            <span className="block text-muted">Ingreso bruto est.</span>
            <span className="mt-0.5 block text-sm font-semibold text-ink tabular-nums">
              {formatCLP(estimate.gross_income_clp)}
            </span>
          </div>
          <div>
            <span className="block text-muted">
              Retención SII ({estimate.retention_rate_pct ?? "0"}%)
            </span>
            <span className="mt-0.5 block text-sm font-semibold text-amber-700 dark:text-amber-300 tabular-nums">
              -{formatCLP(estimate.retention_amount_clp)}
            </span>
          </div>
          <div>
            <span className="block text-muted">Líquido recibido</span>
            <span className="mt-0.5 block text-sm font-semibold text-ink tabular-nums">
              {formatCLP(estimate.net_cash_received_clp)}
            </span>
          </div>
          <div>
            <span className="block text-muted">Capital previo máximo</span>
            <span
              className={cn(
                "mt-0.5 block text-sm font-bold tabular-nums",
                Number(estimate.max_working_capital_clp ?? 0) === 0
                  ? "text-emerald-600 dark:text-emerald-400"
                  : "text-red-600 dark:text-red-400"
              )}
            >
              {formatCLP(estimate.max_working_capital_clp)}
            </span>
          </div>
        </div>
      ) : null}

      {/* 3 Escenarios */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {scenarios.map((sc) => (
          <div
            key={sc.key}
            className={cn(
              "rounded-lg border p-3 text-xs space-y-1",
              sc.key === "probable"
                ? "border-blue-300 bg-blue-50/40 dark:border-blue-800 dark:bg-blue-950/20"
                : "border-border bg-canvas/40"
            )}
          >
            <div className="flex items-center justify-between">
              <span className="font-semibold text-ink">{sc.label}</span>
              {sc.data.estimated_hours ? (
                <span className="text-[11px] text-muted tabular-nums">
                  {Math.round(Number(sc.data.estimated_hours))} h
                </span>
              ) : null}
            </div>
            <p className="text-base font-bold text-ink tabular-nums">
              {formatCLP(sc.data.estimated_profit_clp)}
            </p>
            <p className="text-[11px] text-muted tabular-nums">
              {sc.data.effective_hourly_income_clp
                ? `${formatCLP(sc.data.effective_hourly_income_clp)}/hora`
                : sc.data.direct_costs_clp !== undefined
                  ? `Costos: ${formatCLP(sc.data.direct_costs_clp)}`
                  : "Ganancia neta estimada"}
            </p>
          </div>
        ))}
      </div>

      {/* Editor de costos manuales */}
      <form onSubmit={handleSubmit} className="space-y-3 border-t border-border pt-4">
        <div className="flex items-center justify-between">
          <p className="text-xs font-semibold text-ink">
            Simular y recalcular costos reales
          </p>
          {savedToast ? (
            <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-600 dark:text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Recalculado
            </span>
          ) : null}
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">
              Oferta propuesta (CLP)
            </label>
            <Input
              type="number"
              min={0}
              className="tabular-nums"
              value={proposedOffer}
              onChange={(e) => setProposedOffer(e.target.value)}
              placeholder="Ej: 450000"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">
              Documento tributario
            </label>
            <Select
              value={taxDocType}
              onChange={(e) => setTaxDocType(e.target.value)}
            >
              <option value="boleta_honorarios">Boleta de honorarios</option>
              <option value="factura_afecta">Factura afecta IVA</option>
              <option value="por_confirmar">Por confirmar</option>
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">
              Horas estimadas
            </label>
            <Input
              type="number"
              min={0}
              step="0.5"
              className="tabular-nums"
              value={estimatedHours}
              onChange={(e) => setEstimatedHours(e.target.value)}
              placeholder="Ej: 20"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">
              Materiales (CLP)
            </label>
            <Input
              type="number"
              min={0}
              className="tabular-nums"
              value={materialsCost}
              onChange={(e) => setMaterialsCost(e.target.value)}
              placeholder="0"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">
              Mercadería (CLP)
            </label>
            <Input
              type="number"
              min={0}
              className="tabular-nums"
              value={merchandiseCost}
              onChange={(e) => setMerchandiseCost(e.target.value)}
              placeholder="0"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">
              Traslados (CLP)
            </label>
            <Input
              type="number"
              min={0}
              className="tabular-nums"
              value={transportCost}
              onChange={(e) => setTransportCost(e.target.value)}
              placeholder="0"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">
              Herramientas (CLP)
            </label>
            <Input
              type="number"
              min={0}
              className="tabular-nums"
              value={toolsCost}
              onChange={(e) => setToolsCost(e.target.value)}
              placeholder="0"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">
              Garantía (CLP)
            </label>
            <Input
              type="number"
              min={0}
              className="tabular-nums"
              value={guaranteeCost}
              onChange={(e) => setGuaranteeCost(e.target.value)}
              placeholder="0"
            />
          </div>
        </div>

        {mutation.isError ? (
          <p className="text-xs text-red-600">{mutation.error.message}</p>
        ) : null}

        <div className="flex justify-end">
          <Button type="submit" size="sm" disabled={mutation.isPending}>
            <Sparkles className="h-3.5 w-3.5" />
            {mutation.isPending ? "Recalculando..." : "Recalcular análisis financiero"}
          </Button>
        </div>
      </form>
    </Card>
  );
}

export function NotesPanel({
  opportunityId,
  notes,
}: {
  opportunityId: number | string;
  notes: PersonalNote[] | undefined;
}) {
  const queryClient = useQueryClient();
  const [content, setContent] = useState("");

  const addMutation = useMutation({
    mutationFn: (text: string) => api.createOpportunityNote(opportunityId, text),
    onSuccess: () => {
      setContent("");
      queryClient.invalidateQueries({ queryKey: ["opportunity", String(opportunityId)] });
      queryClient.invalidateQueries({ queryKey: ["opportunity", Number(opportunityId)] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (noteId: number) => api.deleteOpportunityNote(opportunityId, noteId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["opportunity", String(opportunityId)] });
      queryClient.invalidateQueries({ queryKey: ["opportunity", Number(opportunityId)] });
    },
  });

  const handleAdd = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = content.trim();
    if (!trimmed) return;
    addMutation.mutate(trimmed);
  };

  return (
    <Card className="p-5 space-y-3">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
        <MessageSquarePlus className="h-4 w-4 text-blue-600" />
        Notas personales ({notes?.length ?? 0})
      </h3>

      <form onSubmit={handleAdd} className="flex gap-2">
        <Input
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Anota observaciones, dudas para el foro o contacto..."
        />
        <Button type="submit" size="sm" disabled={addMutation.isPending || !content.trim()}>
          Guardar
        </Button>
      </form>

      {notes && notes.length > 0 ? (
        <ul className="space-y-2 text-xs">
          {notes.map((note) => (
            <li
              key={note.id}
              className="flex items-start justify-between gap-3 rounded-lg border border-border bg-canvas/50 p-3"
            >
              <div className="space-y-1">
                <p className="text-ink whitespace-pre-line">{note.content}</p>
                <p className="text-[11px] text-muted tabular-nums">
                  {formatDateCL(note.created_at)}
                </p>
              </div>
              <button
                type="button"
                onClick={() => deleteMutation.mutate(note.id)}
                disabled={deleteMutation.isPending}
                className="rounded p-1 text-muted hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                aria-label="Eliminar nota"
                title="Eliminar nota"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-muted">No has agregado notas para esta oportunidad.</p>
      )}
    </Card>
  );
}

const FEEDBACK_OPTIONS: Array<{
  type: FeedbackType;
  label: string;
  positive?: boolean;
}> = [
  { type: "acertada", label: "Acertada", positive: true },
  { type: "futuro", label: "Me interesa para el futuro", positive: true },
  { type: "poco_relevante", label: "Poco relevante" },
  { type: "demasiado_costosa", label: "Demasiado costosa" },
  { type: "incompatible", label: "Incompatible" },
  { type: "falso_positivo", label: "Falso positivo" },
];

export function FeedbackPanel({
  opportunityId,
  feedbacks,
}: {
  opportunityId: number | string;
  feedbacks: UserFeedback[] | undefined;
}) {
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");
  const [lastSent, setLastSent] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: (feedbackType: FeedbackType) =>
      api.submitOpportunityFeedback(opportunityId, {
        feedback_type: feedbackType,
        comment: comment.trim() || undefined,
      }),
    onSuccess: (_res, feedbackType) => {
      setComment("");
      setLastSent(feedbackType);
      queryClient.invalidateQueries({ queryKey: ["opportunity", String(opportunityId)] });
      queryClient.invalidateQueries({ queryKey: ["opportunity", Number(opportunityId)] });
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
  });

  const latestType = feedbacks?.[0]?.feedback_type ?? lastSent;

  return (
    <Card className="p-5 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-ink">
          Calibrar motor de relevancia
        </h3>
        {latestType ? (
          <Badge variant="blue">
            Registrado:{" "}
            {FEEDBACK_OPTIONS.find((o) => o.type === latestType)?.label ?? latestType}
          </Badge>
        ) : null}
      </div>

      <p className="text-xs text-muted">
        Tu retroalimentación ajusta localmente los pesos de categorías similares en futuros análisis.
      </p>

      <Input
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        placeholder="Comentario opcional (ej: pide experiencia que no tengo)..."
      />

      <div className="flex flex-wrap gap-2">
        {FEEDBACK_OPTIONS.map((opt) => {
          const isSelected = latestType === opt.type;
          return (
            <Button
              key={opt.type}
              type="button"
              size="sm"
              variant={isSelected ? "primary" : "outline"}
              disabled={mutation.isPending}
              onClick={() => mutation.mutate(opt.type)}
            >
              {opt.positive ? (
                <ThumbsUp className="h-3 w-3" />
              ) : (
                <ThumbsDown className="h-3 w-3" />
              )}
              {opt.label}
            </Button>
          );
        })}
      </div>

      {mutation.isError ? (
        <p className="text-xs text-red-600">{mutation.error.message}</p>
      ) : null}
    </Card>
  );
}
