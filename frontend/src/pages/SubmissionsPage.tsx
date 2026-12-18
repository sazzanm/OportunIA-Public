import { useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Briefcase,
  CheckSquare,
  Clock,
  ExternalLink,
  History,
  Plus,
  Search,
  Square,
  Trash2,
  X,
} from "lucide-react";

import { api } from "@/services/api";
import type {
  Submission,
  SubmissionChecklistItem,
  SubmissionStage,
} from "@/types/api";
import { formatCLP, formatDateCL, formatRemainingTime } from "@/utils/format";
import { Badge, Button, Card, EmptyState, Input, Select, Skeleton, cn } from "@/components/ui/primitives";

const STAGES: Array<{
  key: SubmissionStage;
  label: string;
  group: "prep" | "submitted" | "awarded" | "closed";
  tone: "neutral" | "blue" | "green" | "amber" | "red";
}> = [
  { key: "detectada", label: "Detectada", group: "prep", tone: "neutral" },
  { key: "en_evaluacion", label: "En evaluación", group: "prep", tone: "blue" },
  { key: "revisando_requisitos", label: "Revisando requisitos", group: "prep", tone: "blue" },
  { key: "pendiente_antecedentes", label: "Pendiente antecedentes", group: "prep", tone: "amber" },
  { key: "preparando_propuesta", label: "Preparando propuesta", group: "prep", tone: "blue" },
  { key: "lista_para_postular", label: "Lista para postular", group: "prep", tone: "green" },
  { key: "postulada", label: "Postulada", group: "submitted", tone: "blue" },
  { key: "esperando_resultado", label: "Esperando resultado", group: "submitted", tone: "amber" },
  { key: "adjudicada", label: "Adjudicada", group: "awarded", tone: "green" },
  { key: "no_adjudicada", label: "No adjudicada", group: "closed", tone: "red" },
  { key: "en_ejecucion", label: "En ejecución", group: "awarded", tone: "blue" },
  { key: "entregada", label: "Entregada", group: "awarded", tone: "green" },
  { key: "pendiente_de_pago", label: "Pendiente de pago", group: "awarded", tone: "amber" },
  { key: "pagada", label: "Pagada", group: "closed", tone: "green" },
  { key: "descartada", label: "Descartada", group: "closed", tone: "neutral" },
];

const STAGE_MAP = Object.fromEntries(STAGES.map((s) => [s.key, s])) as Record<
  SubmissionStage,
  (typeof STAGES)[number]
>;

type GroupFilter = "all" | "prep" | "submitted" | "awarded" | "closed";

function toLocalInputValue(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function toNumOrNull(val: string): number | null {
  if (val.trim() === "") return null;
  const num = Number(val);
  return Number.isNaN(num) ? null : num;
}

export function SubmissionsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [groupFilter, setGroupFilter] = useState<GroupFilter>("all");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);

  const submissionsQuery = useQuery({
    queryKey: ["submissions"],
    queryFn: api.listSubmissions,
  });

  const stageMutation = useMutation({
    mutationFn: (payload: { id: number; stage: SubmissionStage; comment?: string }) =>
      api.changeSubmissionStage(payload.id, {
        stage: payload.stage,
        comment: payload.comment,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["submissions"] });
      queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
    },
  });

  const submissions = submissionsQuery.data ?? [];

  const filteredSubmissions = useMemo(() => {
    const q = search.trim().toLowerCase();
    return submissions.filter((sub) => {
      if (q && !sub.title.toLowerCase().includes(q)) return false;
      if (groupFilter !== "all") {
        const meta = STAGE_MAP[sub.stage];
        if (!meta || meta.group !== groupFilter) return false;
      }
      return true;
    });
  }, [submissions, search, groupFilter]);

  const visibleStages = useMemo(() => {
    if (groupFilter === "all") return STAGES;
    return STAGES.filter((s) => s.group === groupFilter);
  }, [groupFilter]);

  const metrics = useMemo(() => {
    const active = submissions.filter(
      (s) => !["no_adjudicada", "pagada", "descartada"].includes(s.stage)
    ).length;
    const awarded = submissions.filter((s) =>
      ["adjudicada", "en_ejecucion", "entregada", "pendiente_de_pago", "pagada"].includes(s.stage)
    ).length;
    const pendingPaymentClp = submissions
      .filter((s) => s.stage === "pendiente_de_pago" || s.stage === "entregada")
      .reduce((acc, s) => acc + (Number(s.offered_amount_clp ?? s.published_budget_clp ?? 0) || 0), 0);
    const totalIncomeClp = submissions.reduce(
      (acc, s) => acc + (Number(s.income_received_clp ?? 0) || 0),
      0
    );
    return { active, awarded, pendingPaymentClp, totalIncomeClp };
  }, [submissions]);

  const selectedSubmission = useMemo(
    () => submissions.find((s) => s.id === selectedId) ?? null,
    [submissions, selectedId]
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink">Mis postulaciones</h1>
          <p className="text-sm text-muted">
            Pipeline completo de 15 etapas desde detección hasta cobro, con checklist y control financiero.
          </p>
        </div>
        <Button size="sm" onClick={() => setShowCreateModal(true)}>
          <Plus className="h-4 w-4" />
          Nueva postulación
        </Button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Card className="p-4">
          <p className="text-xs text-muted">Postulaciones activas</p>
          <p className="mt-1 text-2xl font-bold text-ink tabular-nums">{metrics.active}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-muted">Adjudicadas / en curso</p>
          <p className="mt-1 text-2xl font-bold text-emerald-700 dark:text-emerald-400 tabular-nums">
            {metrics.awarded}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-muted">Por cobrar estimado</p>
          <p className="mt-1 text-2xl font-bold text-amber-700 dark:text-amber-400 tabular-nums">
            {formatCLP(metrics.pendingPaymentClp)}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-muted">Ingresos recibidos</p>
          <p className="mt-1 text-2xl font-bold text-ink tabular-nums">
            {formatCLP(metrics.totalIncomeClp)}
          </p>
        </Card>
      </div>

      {/* Filters */}
      <Card className="p-3.5 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ["all", "Todas (15 etapas)"],
              ["prep", "Preparación"],
              ["submitted", "Postuladas"],
              ["awarded", "Adjudicadas / Ejecución"],
              ["closed", "Cerradas / Pagadas"],
            ] as Array<[GroupFilter, string]>
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setGroupFilter(key)}
              className={cn(
                "rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors",
                groupFilter === key
                  ? "bg-blue-600 text-white"
                  : "bg-canvas text-muted hover:text-ink border border-border"
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="relative w-full lg:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filtrar por título..."
            className="pl-8 h-8 text-xs"
          />
        </div>
      </Card>

      {submissionsQuery.isLoading ? (
        <Skeleton className="h-96 w-full rounded-xl" />
      ) : submissionsQuery.isError ? (
        <Card className="p-5 text-sm text-red-600">
          Error al cargar postulaciones: {submissionsQuery.error.message}
        </Card>
      ) : submissions.length === 0 ? (
        <EmptyState
          icon={<Briefcase className="h-5 w-5" />}
          title="Aún no tienes postulaciones registradas"
          description="Crea una postulación manual o abre cualquier oportunidad en el Radar para enviarla al tablero Kanban."
          action={
            <Button size="sm" onClick={() => setShowCreateModal(true)}>
              <Plus className="h-4 w-4" />
              Nueva postulación
            </Button>
          }
        />
      ) : (
        <div className="overflow-x-auto pb-3">
          <div className="flex gap-3 min-w-max items-start">
            {visibleStages.map((stage) => {
              const items = filteredSubmissions.filter((s) => s.stage === stage.key);
              return (
                <div
                  key={stage.key}
                  className="w-72 shrink-0 rounded-xl border border-border bg-surface/80 flex flex-col max-h-[72vh]"
                >
                  <div className="flex items-center justify-between border-b border-border px-3 py-2.5">
                    <span className="text-xs font-semibold text-ink truncate">
                      {stage.label}
                    </span>
                    <Badge variant={stage.tone} className="tabular-nums">
                      {items.length}
                    </Badge>
                  </div>

                  <div className="flex-1 overflow-y-auto p-2.5 space-y-2.5">
                    {items.length === 0 ? (
                      <p className="py-6 text-center text-[11px] text-muted">
                        Sin postulaciones
                      </p>
                    ) : (
                      items.map((sub) => {
                        const doneCount = sub.checklist.filter((c) => c.done).length;
                        return (
                          <div
                            key={sub.id}
                            className="rounded-lg border border-border bg-canvas/60 p-3 space-y-2 hover:border-blue-400 transition-colors"
                          >
                            <button
                              type="button"
                              onClick={() => setSelectedId(sub.id)}
                              className="w-full text-left"
                            >
                              <p className="text-xs font-semibold text-ink line-clamp-2 hover:text-blue-600 dark:hover:text-blue-400">
                                {sub.title}
                              </p>
                            </button>

                            <div className="flex flex-wrap items-center justify-between gap-1 text-[11px] tabular-nums">
                              <span className="font-semibold text-ink">
                                {formatCLP(sub.offered_amount_clp ?? sub.published_budget_clp)}
                              </span>
                              {sub.deadline_at ? (
                                <span className="inline-flex items-center gap-1 text-muted">
                                  <Clock className="h-3 w-3" />
                                  {formatRemainingTime(sub.deadline_at)}
                                </span>
                              ) : null}
                            </div>

                            <div className="flex items-center justify-between gap-2 text-[11px] text-muted">
                              {sub.checklist.length > 0 ? (
                                <span className="inline-flex items-center gap-1 tabular-nums">
                                  <CheckSquare className="h-3 w-3" />
                                  {doneCount}/{sub.checklist.length}
                                </span>
                              ) : (
                                <span>Sin checklist</span>
                              )}
                              {sub.opportunity_id ? (
                                <Link
                                  to={`/oportunidades/${sub.opportunity_id}`}
                                  className="inline-flex items-center gap-0.5 text-blue-600 hover:underline dark:text-blue-400"
                                >
                                  Ficha
                                  <ExternalLink className="h-2.5 w-2.5" />
                                </Link>
                              ) : null}
                            </div>

                            <div className="pt-1 border-t border-border/70">
                              <label className="sr-only" htmlFor={`stage-${sub.id}`}>
                                Mover etapa
                              </label>
                              <select
                                id={`stage-${sub.id}`}
                                value={sub.stage}
                                disabled={stageMutation.isPending}
                                onChange={(e) =>
                                  stageMutation.mutate({
                                    id: sub.id,
                                    stage: e.target.value as SubmissionStage,
                                  })
                                }
                                className="h-7 w-full rounded border border-border bg-surface px-2 text-[11px] text-ink focus:border-blue-500 focus-visible:outline-none"
                              >
                                {STAGES.map((st) => (
                                  <option key={st.key} value={st.key}>
                                    {st.label}
                                  </option>
                                ))}
                              </select>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {showCreateModal ? (
        <CreateSubmissionModal onClose={() => setShowCreateModal(false)} />
      ) : null}

      {selectedSubmission ? (
        <SubmissionDetailDrawer
          submission={selectedSubmission}
          onClose={() => setSelectedId(null)}
        />
      ) : null}
    </div>
  );
}

function CreateSubmissionModal({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [stage, setStage] = useState<SubmissionStage>("detectada");
  const [deadlineAt, setDeadlineAt] = useState("");
  const [budgetClp, setBudgetClp] = useState("");
  const [offeredClp, setOfferedClp] = useState("");
  const [notes, setNotes] = useState("");

  const createMutation = useMutation({
    mutationFn: api.createSubmission,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["submissions"] });
      queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
      onClose();
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    createMutation.mutate({
      title: title.trim(),
      stage,
      deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
      published_budget_clp: toNumOrNull(budgetClp),
      offered_amount_clp: toNumOrNull(offeredClp),
      notes: notes.trim() || null,
    });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Nueva postulación"
    >
      <Card className="w-full max-w-lg p-5 space-y-4 shadow-2xl">
        <div className="flex items-center justify-between border-b border-border pb-3">
          <h2 className="text-sm font-semibold text-ink">Nueva postulación</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-muted hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="Cerrar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-muted">Título del proceso</label>
            <Input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Ej: Soporte técnico municipalidad..."
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">Etapa inicial</label>
              <Select
                value={stage}
                onChange={(e) => setStage(e.target.value as SubmissionStage)}
              >
                {STAGES.map((st) => (
                  <option key={st.key} value={st.key}>
                    {st.label}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">Fecha límite / cierre</label>
              <Input
                type="datetime-local"
                className="tabular-nums"
                value={deadlineAt}
                onChange={(e) => setDeadlineAt(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">Presupuesto publicado (CLP)</label>
              <Input
                type="number"
                className="tabular-nums"
                value={budgetClp}
                onChange={(e) => setBudgetClp(e.target.value)}
                placeholder="0"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">Monto ofertado (CLP)</label>
              <Input
                type="number"
                className="tabular-nums"
                value={offeredClp}
                onChange={(e) => setOfferedClp(e.target.value)}
                placeholder="0"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-muted">Notas iniciales</label>
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-lg border border-border bg-surface p-2.5 text-sm text-ink placeholder:text-muted focus:border-blue-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/30"
              placeholder="Requisitos clave, contactos, observaciones..."
            />
          </div>

          {createMutation.isError ? (
            <p className="text-xs text-red-600">{createMutation.error.message}</p>
          ) : null}

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" size="sm" onClick={onClose}>
              Cancelar
            </Button>
            <Button type="submit" size="sm" disabled={createMutation.isPending}>
              {createMutation.isPending ? "Creando..." : "Crear postulación"}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}

function SubmissionDetailDrawer({
  submission,
  onClose,
}: {
  submission: Submission;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState(submission.title);
  const [deadlineAt, setDeadlineAt] = useState(toLocalInputValue(submission.deadline_at));
  const [publishedBudget, setPublishedBudget] = useState(
    submission.published_budget_clp != null ? String(submission.published_budget_clp) : ""
  );
  const [offeredAmount, setOfferedAmount] = useState(
    submission.offered_amount_clp != null ? String(submission.offered_amount_clp) : ""
  );
  const [estimatedCost, setEstimatedCost] = useState(
    submission.estimated_cost_clp != null ? String(submission.estimated_cost_clp) : ""
  );
  const [actualCost, setActualCost] = useState(
    submission.actual_cost_clp != null ? String(submission.actual_cost_clp) : ""
  );
  const [estimatedHours, setEstimatedHours] = useState(
    submission.estimated_hours != null ? String(submission.estimated_hours) : ""
  );
  const [actualHours, setActualHours] = useState(
    submission.actual_hours != null ? String(submission.actual_hours) : ""
  );
  const [incomeReceived, setIncomeReceived] = useState(
    submission.income_received_clp != null ? String(submission.income_received_clp) : ""
  );
  const [paymentStatus, setPaymentStatus] = useState(submission.payment_status || "pendiente");
  const [expectedPaymentAt, setExpectedPaymentAt] = useState(
    toLocalInputValue(submission.expected_payment_at)
  );
  const [lossReason, setLossReason] = useState(submission.loss_reason || "");
  const [notes, setNotes] = useState(submission.notes || "");
  const [checklist, setChecklist] = useState<SubmissionChecklistItem[]>(submission.checklist ?? []);
  const [newCheckLabel, setNewCheckLabel] = useState("");
  const [stageComment, setStageComment] = useState("");
  const [nextStage, setNextStage] = useState<SubmissionStage>(submission.stage);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const updateMutation = useMutation({
    mutationFn: () =>
      api.updateSubmission(submission.id, {
        title: title.trim() || submission.title,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
        published_budget_clp: toNumOrNull(publishedBudget),
        offered_amount_clp: toNumOrNull(offeredAmount),
        estimated_cost_clp: toNumOrNull(estimatedCost),
        actual_cost_clp: toNumOrNull(actualCost),
        estimated_hours: toNumOrNull(estimatedHours),
        actual_hours: toNumOrNull(actualHours),
        income_received_clp: toNumOrNull(incomeReceived),
        payment_status: paymentStatus,
        expected_payment_at: expectedPaymentAt ? new Date(expectedPaymentAt).toISOString() : null,
        loss_reason: lossReason.trim() || null,
        notes: notes.trim() || null,
        checklist,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["submissions"] });
      queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
    },
  });

  const stageMutation = useMutation({
    mutationFn: () =>
      api.changeSubmissionStage(submission.id, {
        stage: nextStage,
        comment: stageComment.trim() || undefined,
      }),
    onSuccess: () => {
      setStageComment("");
      queryClient.invalidateQueries({ queryKey: ["submissions"] });
      queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteSubmission(submission.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["submissions"] });
      queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
      onClose();
    },
  });

  const addChecklistItem = () => {
    const label = newCheckLabel.trim();
    if (!label) return;
    setChecklist((prev) => [
      ...prev,
      { id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, label, done: false },
    ]);
    setNewCheckLabel("");
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Detalle de postulación"
    >
      <div className="flex h-full w-full max-w-2xl flex-col border-l border-border bg-surface shadow-2xl">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <Badge variant={STAGE_MAP[submission.stage]?.tone ?? "neutral"}>
                {STAGE_MAP[submission.stage]?.label ?? submission.stage}
              </Badge>
              {submission.opportunity_id ? (
                <Link
                  to={`/oportunidades/${submission.opportunity_id}`}
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
                >
                  Ver oportunidad #{submission.opportunity_id}
                  <ExternalLink className="h-3 w-3" />
                </Link>
              ) : null}
            </div>
            <h2 className="mt-1 truncate text-sm font-semibold text-ink">{submission.title}</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-muted hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="Cerrar detalle"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-6">
          {/* Cambio de etapa con comentario */}
          <Card className="p-4 space-y-3 bg-canvas/50">
            <h3 className="text-xs font-semibold text-ink">Cambio de etapa</h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <Select
                value={nextStage}
                onChange={(e) => setNextStage(e.target.value as SubmissionStage)}
              >
                {STAGES.map((st) => (
                  <option key={st.key} value={st.key}>
                    {st.label}
                  </option>
                ))}
              </Select>
              <Input
                value={stageComment}
                onChange={(e) => setStageComment(e.target.value)}
                placeholder="Comentario opcional de transición..."
                className="sm:col-span-2"
              />
            </div>
            <div className="flex justify-end">
              <Button
                size="sm"
                variant="outline"
                disabled={stageMutation.isPending || nextStage === submission.stage}
                onClick={() => stageMutation.mutate()}
              >
                {stageMutation.isPending ? "Moviendo..." : "Registrar cambio de etapa"}
              </Button>
            </div>
          </Card>

          {/* Datos y finanzas */}
          <div className="space-y-3">
            <h3 className="text-xs font-semibold text-ink">Datos generales y financieros</h3>
            <div>
              <label className="mb-1 block text-xs text-muted">Título</label>
              <Input value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-muted">Cierre / Fecha límite</label>
                <Input
                  type="datetime-local"
                  className="tabular-nums"
                  value={deadlineAt}
                  onChange={(e) => setDeadlineAt(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Presupuesto pub. (CLP)</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={publishedBudget}
                  onChange={(e) => setPublishedBudget(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Monto ofertado (CLP)</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={offeredAmount}
                  onChange={(e) => setOfferedAmount(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Costo estimado (CLP)</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={estimatedCost}
                  onChange={(e) => setEstimatedCost(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Costo real (CLP)</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={actualCost}
                  onChange={(e) => setActualCost(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Ingreso recibido (CLP)</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={incomeReceived}
                  onChange={(e) => setIncomeReceived(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Horas estimadas</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={estimatedHours}
                  onChange={(e) => setEstimatedHours(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Horas reales</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={actualHours}
                  onChange={(e) => setActualHours(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Estado de pago</label>
                <Select value={paymentStatus} onChange={(e) => setPaymentStatus(e.target.value)}>
                  <option value="pendiente">Pendiente</option>
                  <option value="parcial">Parcial</option>
                  <option value="pagada">Pagada</option>
                  <option value="no_aplica">No aplica</option>
                </Select>
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs text-muted">Fecha estimada de pago</label>
                <Input
                  type="datetime-local"
                  className="tabular-nums"
                  value={expectedPaymentAt}
                  onChange={(e) => setExpectedPaymentAt(e.target.value)}
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs text-muted">
                Motivo de no adjudicación / descarte
              </label>
              <Input
                value={lossReason}
                onChange={(e) => setLossReason(e.target.value)}
                placeholder="Ej: Precio fuera de presupuesto, requisito EMT, falta de documento..."
              />
            </div>

            <div>
              <label className="mb-1 block text-xs text-muted">Notas de seguimiento</label>
              <textarea
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="w-full rounded-lg border border-border bg-surface p-2.5 text-sm text-ink placeholder:text-muted focus:border-blue-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/30"
              />
            </div>
          </div>

          {/* Checklist */}
          <div className="space-y-3">
            <h3 className="text-xs font-semibold text-ink">
              Checklist de antecedentes ({checklist.filter((c) => c.done).length}/{checklist.length})
            </h3>
            <div className="flex gap-2">
              <Input
                value={newCheckLabel}
                onChange={(e) => setNewCheckLabel(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addChecklistItem();
                  }
                }}
                placeholder="Agregar ítem (ej: Declaración jurada, Ficha técnica)..."
              />
              <Button type="button" size="sm" variant="outline" onClick={addChecklistItem}>
                Agregar
              </Button>
            </div>
            {checklist.length > 0 ? (
              <ul className="space-y-1.5">
                {checklist.map((item) => (
                  <li
                    key={item.id}
                    className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-xs"
                  >
                    <button
                      type="button"
                      onClick={() =>
                        setChecklist((prev) =>
                          prev.map((c) => (c.id === item.id ? { ...c, done: !c.done } : c))
                        )
                      }
                      className="flex items-center gap-2 text-left flex-1"
                    >
                      {item.done ? (
                        <CheckSquare className="h-4 w-4 text-emerald-600 shrink-0" />
                      ) : (
                        <Square className="h-4 w-4 text-muted shrink-0" />
                      )}
                      <span className={cn(item.done && "line-through text-muted")}>
                        {item.label}
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setChecklist((prev) => prev.filter((c) => c.id !== item.id))
                      }
                      className="text-muted hover:text-red-600"
                      aria-label="Eliminar ítem"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-muted">Sin ítems en el checklist.</p>
            )}
          </div>

          {/* Historial */}
          <div className="space-y-2">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-ink">
              <History className="h-3.5 w-3.5" />
              Historial de etapas ({submission.history.length})
            </h3>
            {submission.history.length === 0 ? (
              <p className="text-xs text-muted">Sin transiciones registradas.</p>
            ) : (
              <ul className="space-y-2">
                {submission.history.map((h) => (
                  <li key={h.id} className="rounded-lg border border-border p-2.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-ink">
                        {h.from_stage
                          ? `${STAGE_MAP[h.from_stage as SubmissionStage]?.label ?? h.from_stage} → `
                          : ""}
                        {STAGE_MAP[h.to_stage as SubmissionStage]?.label ?? h.to_stage}
                      </span>
                      <span className="text-[11px] text-muted tabular-nums">
                        {formatDateCL(h.changed_at)}
                      </span>
                    </div>
                    {h.comment ? <p className="mt-1 text-muted">{h.comment}</p> : null}
                  </li>
                ))}
              </ul>
            )}
          </div>

          {updateMutation.isSuccess ? (
            <p className="text-xs text-emerald-700 dark:text-emerald-400">
              Cambios guardados correctamente.
            </p>
          ) : null}
          {updateMutation.isError ? (
            <p className="text-xs text-red-600">{updateMutation.error.message}</p>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-5 py-3">
          {confirmDelete ? (
            <div className="flex items-center gap-2">
              <span className="text-xs text-red-600">¿Eliminar postulación?</span>
              <Button
                size="sm"
                variant="danger"
                onClick={() => deleteMutation.mutate()}
                disabled={deleteMutation.isPending}
              >
                Confirmar
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setConfirmDelete(false)}
              >
                Cancelar
              </Button>
            </div>
          ) : (
            <Button
              size="sm"
              variant="ghost"
              className="text-red-600 hover:bg-red-50 hover:text-red-700 dark:hover:bg-red-950/30"
              onClick={() => setConfirmDelete(true)}
            >
              <Trash2 className="h-3.5 w-3.5" />
              Eliminar
            </Button>
          )}

          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={onClose}>
              Cerrar
            </Button>
            <Button
              size="sm"
              onClick={() => updateMutation.mutate()}
              disabled={updateMutation.isPending}
            >
              {updateMutation.isPending ? "Guardando..." : "Guardar cambios"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
