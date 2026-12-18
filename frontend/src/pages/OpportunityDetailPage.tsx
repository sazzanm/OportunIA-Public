import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Bot,
  Briefcase,
  Check,
  CheckCircle2,
  CloudDownload,
  Copy,
  ExternalLink,
  FileText,
  Loader2,
  PenLine,
  RefreshCw,
  ShieldAlert,
  Upload,
} from "lucide-react";

import { api } from "@/services/api";
import type { AiAnalysis, ProposalDraft } from "@/types/api";
import {
  formatBytes,
  formatCLP,
  formatCallLabel,
  formatDateCL,
  formatRemainingTime,
} from "@/utils/format";
import {
  Badge,
  Button,
  CapitalStatusBadge,
  Card,
  EligibilityBadge,
  FavoriteButton,
  ScorePill,
  Select,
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
import {
  AiAnalysisResultCard,
  DOC_TYPE_OPTIONS,
  ExtractionStatusBadge,
  FindingItemCard,
  getDocTypeLabel,
  isValidHttpUrl,
  PromptInjectionAlert,
  validateDocumentFile,
} from "@/components/documents/DocumentShared";

export function OpportunityDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [copied, setCopied] = useState(false);

  // Estado Documentos, IA Local y Borrador técnico
  const docFileRef = useRef<HTMLInputElement | null>(null);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadDocType, setUploadDocType] = useState("bases_tecnicas");
  const [uploadValidationErr, setUploadValidationErr] = useState<string | null>(null);
  const [selectedDocForFindingsId, setSelectedDocForFindingsId] = useState<number | null>(null);
  const [selectedAnalysisId, setSelectedAnalysisId] = useState<number | null>(null);
  const [generatedDraft, setGeneratedDraft] = useState<ProposalDraft | null>(null);

  const detailQuery = useQuery({
    queryKey: ["opportunity", id],
    queryFn: () => api.getOpportunity(id!),
    enabled: Boolean(id),
  });

  const oppDocumentsQuery = useQuery({
    queryKey: ["documents", "opportunity", id],
    queryFn: () => api.listDocuments({ opportunity_id: id! }),
    enabled: Boolean(id),
  });

  useEffect(() => {
    const docs = oppDocumentsQuery.data;
    if (!docs || docs.length === 0) {
      setSelectedDocForFindingsId(null);
      return;
    }
    if (
      selectedDocForFindingsId === null ||
      !docs.some((d) => d.id === selectedDocForFindingsId)
    ) {
      const withFindings = docs.find((d) => d.findings_count > 0) ?? docs[0];
      setSelectedDocForFindingsId(withFindings.id);
    }
  }, [oppDocumentsQuery.data, selectedDocForFindingsId]);

  const selectedDocDetailQuery = useQuery({
    queryKey: ["document-detail", selectedDocForFindingsId],
    queryFn: () => api.getDocument(selectedDocForFindingsId!),
    enabled: selectedDocForFindingsId !== null,
  });

  const aiAnalysesQuery = useQuery({
    queryKey: ["opportunity-ai-analyses", id],
    queryFn: () => api.listOpportunityAiAnalyses(id!),
    enabled: Boolean(id),
  });

  useEffect(() => {
    const analyses = aiAnalysesQuery.data;
    if (!analyses || analyses.length === 0) return;
    if (selectedAnalysisId === null || !analyses.some((a) => a.id === selectedAnalysisId)) {
      setSelectedAnalysisId(analyses[0].id);
    }
  }, [aiAnalysesQuery.data, selectedAnalysisId]);

  const uploadDocMutation = useMutation({
    mutationFn: async () => {
      const err = validateDocumentFile(uploadFile);
      if (err) throw new Error(err);
      const fd = new FormData();
      fd.append("file", uploadFile!);
      fd.append("opportunity_id", String(id!));
      fd.append("doc_type", uploadDocType);
      return api.uploadDocument(fd);
    },
    onSuccess: (created) => {
      setUploadFile(null);
      setUploadValidationErr(null);
      if (docFileRef.current) docFileRef.current.value = "";
      setSelectedDocForFindingsId(created.id);
      queryClient.setQueryData(["document-detail", created.id], created);
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.invalidateQueries({ queryKey: ["opportunity", id] });
    },
  });

  const downloadOfficialDocMutation = useMutation({
    mutationFn: (docId: number) => api.downloadOfficialDocument(docId),
    onSuccess: (updated) => {
      setSelectedDocForFindingsId(updated.id);
      queryClient.setQueryData(["document-detail", updated.id], updated);
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.invalidateQueries({ queryKey: ["opportunity", id] });
    },
  });

  const analyzeAiMutation = useMutation({
    mutationFn: () =>
      api.analyzeOpportunityWithAi(id!, {
        document_id: selectedDocForFindingsId,
        use_ollama: true,
      }),
    onSuccess: (created: AiAnalysis) => {
      setSelectedAnalysisId(created.id);
      queryClient.invalidateQueries({ queryKey: ["opportunity-ai-analyses", id] });
    },
  });

  const generateTechDraftMutation = useMutation({
    mutationFn: () =>
      api.generateProposal({
        opportunity_id: Number(id!),
        draft_type: "propuesta_tecnica",
        use_ai: true,
      }),
    onSuccess: (created) => {
      setGeneratedDraft(created);
      queryClient.invalidateQueries({ queryKey: ["proposals"] });
    },
  });

  const handleUploadSubmit = (e: FormEvent) => {
    e.preventDefault();
    const err = validateDocumentFile(uploadFile);
    if (err) {
      setUploadValidationErr(err);
      return;
    }
    setUploadValidationErr(null);
    uploadDocMutation.mutate();
  };

  const enrichMutation = useMutation({
    mutationFn: () => api.enrichOpportunity(id!),
    onSuccess: (updated) => {
      queryClient.setQueryData(["opportunity", id], updated);
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
  });

  const favoriteMutation = useMutation({
    mutationFn: () => api.toggleFavorite(id!),
    onSuccess: (res) => {
      queryClient.setQueryData(["opportunity", id], (prev: typeof detailQuery.data) =>
        prev ? { ...prev, is_favorite: res.is_favorite } : prev
      );
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["favorites"] });
    },
  });

  const createSubmissionMutation = useMutation({
    mutationFn: () => {
      const current = detailQuery.data!;
      const budgetRaw = current.budget_amount_clp ?? current.budget_amount;
      const offerRaw = current.financial_estimate?.proposed_offer_clp;
      return api.createSubmission({
        opportunity_id: current.id,
        title: current.title,
        stage: "detectada",
        deadline_at: current.closing_at,
        published_budget_clp: budgetRaw != null ? Number(budgetRaw) : null,
        offered_amount_clp: offerRaw != null ? Number(offerRaw) : null,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["submissions"] });
      queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
      navigate("/postulaciones");
    },
  });

  const copyCode = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors in headless environments
    }
  };

  if (detailQuery.isLoading) {
    return <Skeleton className="h-96 w-full rounded-xl" />;
  }

  if (detailQuery.isError || !detailQuery.data) {
    return (
      <Card className="p-6 space-y-3">
        <p className="text-sm text-red-600">No se encontró la oportunidad solicitada.</p>
        <Link to="/radar" className="text-xs font-medium text-blue-600 hover:underline">
          Volver al radar
        </Link>
      </Card>
    );
  }

  const opp = detailQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/radar"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted hover:text-ink"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Volver al radar
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <FavoriteButton
            isFavorite={opp.is_favorite}
            onToggle={() => favoriteMutation.mutate()}
            disabled={favoriteMutation.isPending}
            showLabel
          />
          <Button
            variant="outline"
            size="sm"
            onClick={() => copyCode(opp.external_code)}
          >
            {copied ? (
              <Check className="h-3.5 w-3.5 text-emerald-600" />
            ) : (
              <Copy className="h-3.5 w-3.5" />
            )}
            {copied ? "Código copiado" : `Copiar ${opp.external_code}`}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => enrichMutation.mutate()}
            disabled={enrichMutation.isPending}
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${enrichMutation.isPending ? "animate-spin" : ""}`}
            />
            {opp.detail_fetched ? "Actualizar detalle API" : "Cargar detalle desde API"}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => analyzeAiMutation.mutate()}
            disabled={analyzeAiMutation.isPending}
          >
            {analyzeAiMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Bot className="h-3.5 w-3.5" />
            )}
            {analyzeAiMutation.isPending ? "Analizando..." : "Analizar (Resumen e IA)"}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => generateTechDraftMutation.mutate()}
            disabled={generateTechDraftMutation.isPending}
          >
            {generateTechDraftMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <PenLine className="h-3.5 w-3.5" />
            )}
            {generateTechDraftMutation.isPending ? "Generando..." : "Generar borrador técnico"}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => createSubmissionMutation.mutate()}
            disabled={createSubmissionMutation.isPending}
          >
            <Briefcase className="h-3.5 w-3.5" />
            {createSubmissionMutation.isPending ? "Creando..." : "Crear postulación"}
          </Button>
          <a
            href={opp.official_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-blue-600 px-3 text-xs font-medium text-white hover:bg-blue-700"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Abrir publicación oficial
          </a>
        </div>
      </div>

      {createSubmissionMutation.isError ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-200">
          <span>{createSubmissionMutation.error.message}</span>
          <Link to="/postulaciones" className="font-semibold underline">
            Ir a Mis postulaciones
          </Link>
        </div>
      ) : null}

      {enrichMutation.isError ? (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
          {enrichMutation.error.message}
        </div>
      ) : null}

      {analyzeAiMutation.isError ? (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
          Error al analizar con IA: {analyzeAiMutation.error.message}
        </div>
      ) : null}

      {generateTechDraftMutation.isError ? (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
          Error al generar borrador técnico: {generateTechDraftMutation.error.message}
        </div>
      ) : null}

      {generatedDraft ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
            <div>
              <span className="font-semibold">Borrador técnico generado:</span>{" "}
              {generatedDraft.title}{" "}
              <span className="text-emerald-700 dark:text-emerald-300 tabular-nums">
                ({generatedDraft.incomplete_fields.length} campos pendientes)
              </span>
            </div>
          </div>
          <Link
            to={`/documentos?tab=proposals&opportunity_id=${opp.id}&draft_id=${generatedDraft.id}`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-800"
          >
            <PenLine className="h-3.5 w-3.5" />
            Abrir en editor de borradores
          </Link>
        </div>
      ) : null}

      {/* Encabezado y resumen ejecutivo */}
      <Card className="p-6 space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <ScorePill score={opp.analysis?.total_score} />
          <CapitalStatusBadge status={opp.analysis?.capital_status} />
          <EligibilityBadge status={opp.analysis?.eligibility_status} />
          <Badge variant={opp.mechanism === "compra_agil" ? "blue" : "neutral"}>
            {opp.mechanism === "compra_agil"
              ? "Compra Ágil (V2)"
              : `Licitación ${opp.process_type ?? ""} (V1)`}
          </Badge>
          <Badge variant="neutral">{opp.status_label || opp.status_code}</Badge>
          {opp.mechanism === "compra_agil" ? (
            <Badge
              variant={
                opp.call_number === 2 ? "green" : opp.call_number === 1 ? "red" : "amber"
              }
            >
              {formatCallLabel(opp.mechanism, opp.call_number)}
            </Badge>
          ) : null}
          <Badge variant={opp.detail_fetched ? "green" : "amber"}>
            {opp.detail_fetched ? "Detalle completo cargado" : "Solo resumen"}
          </Badge>
        </div>

        <div>
          <h1 className="text-xl font-bold text-ink">{opp.title}</h1>
          <p className="mt-1 text-sm text-muted">
            {opp.buyer_name || "Organismo comprador no informado"} ·{" "}
            {opp.region_name || "Región no informada"}
            {opp.commune ? ` (${opp.commune})` : ""}
          </p>
        </div>

        <div className="grid grid-cols-2 gap-4 border-t border-border pt-4 sm:grid-cols-4 text-xs">
          <div>
            <span className="block text-muted">Presupuesto oficial</span>
            <span className="mt-0.5 block text-base font-bold text-ink tabular-nums">
              {formatCLP(opp.budget_amount_clp ?? opp.budget_amount, opp.currency || "CLP")}
            </span>
            <span className="text-[11px] text-muted">{opp.budget_type || "Sin tipo"}</span>
          </div>
          <div>
            <span className="block text-muted">Ganancia probable est.</span>
            <span className="mt-0.5 block text-base font-bold text-emerald-700 dark:text-emerald-400 tabular-nums">
              {formatCLP(opp.analysis?.estimated_profit_likely_clp)}
            </span>
            <span className="text-[11px] text-muted tabular-nums">
              Capital req.: {formatCLP(opp.analysis?.estimated_capital_required_clp ?? 0)}
            </span>
          </div>
          <div>
            <span className="block text-muted">Cierre</span>
            <span className="mt-0.5 block text-base font-bold text-ink tabular-nums">
              {formatRemainingTime(opp.closing_at)}
            </span>
            <span className="text-[11px] text-muted tabular-nums">
              {formatDateCL(opp.closing_at)}
            </span>
          </div>
          <div>
            <span className="block text-muted">Publicación / Sync</span>
            <span className="mt-0.5 block text-sm font-semibold text-ink tabular-nums">
              {formatDateCL(opp.published_at)}
            </span>
            <span className="text-[11px] text-muted tabular-nums">
              Sync: {formatDateCL(opp.last_synced_at)}
            </span>
          </div>
        </div>
      </Card>

      {opp.missing_fields.length > 0 ? (
        <Card className="border-amber-200 bg-amber-50/70 p-4 dark:border-amber-900 dark:bg-amber-950/20">
          <h2 className="text-xs font-semibold text-amber-900 dark:text-amber-300">
            Información faltante o pendiente de verificar
          </h2>
          <ul className="mt-2 list-disc pl-5 text-xs text-amber-800 dark:text-amber-200 space-y-1">
            {opp.missing_fields.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </Card>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-6">
          <ScoreBreakdownPanel analysis={opp.analysis} />

          <FinancialAnalysisEditor
            opportunityId={opp.id}
            estimate={opp.financial_estimate}
            analysis={opp.analysis}
          />

          <EvidenceListPanel evidences={opp.evidences} />

          {/* Sección IA Local (Resumen estructurado 9 respuestas) */}
          {(() => {
            const analyses = aiAnalysesQuery.data ?? [];
            const activeAnalysis =
              analyses.find((a) => a.id === selectedAnalysisId) ?? analyses[0] ?? null;

            if (aiAnalysesQuery.isLoading) {
              return <Skeleton className="h-48 w-full rounded-xl" />;
            }

            if (!activeAnalysis) {
              return (
                <Card className="p-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="space-y-1">
                    <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
                      <Bot className="h-4 w-4 text-blue-600" />
                      Resumen estructurado e IA Local
                    </h2>
                    <p className="text-xs text-muted">
                      Ejecuta «Analizar (Resumen e IA)» para responder las 9 preguntas clave,
                      detectar riesgos y verificar posibles intentos de inyección en bases adjuntas.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2 shrink-0">
                    <Button
                      size="sm"
                      onClick={() => analyzeAiMutation.mutate()}
                      disabled={analyzeAiMutation.isPending}
                    >
                      {analyzeAiMutation.isPending ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Bot className="h-3.5 w-3.5" />
                      )}
                      Analizar (Resumen e IA)
                    </Button>
                  </div>
                </Card>
              );
            }

            return (
              <div className="space-y-3">
                {analyses.length > 1 ? (
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="text-muted">Historial de análisis:</span>
                    {analyses.map((an) => (
                      <button
                        key={an.id}
                        type="button"
                        onClick={() => setSelectedAnalysisId(an.id)}
                        className={cn(
                          "rounded-md px-2.5 py-1 font-medium tabular-nums transition-colors",
                          an.id === activeAnalysis.id
                            ? "bg-blue-600 text-white"
                            : "border border-border bg-surface text-muted hover:text-ink"
                        )}
                      >
                        {an.analysis_mode === "ollama" ? "Ollama" : "Determinístico"} ·{" "}
                        {formatDateCL(an.created_at)}
                      </button>
                    ))}
                  </div>
                ) : null}
                <AiAnalysisResultCard analysis={activeAnalysis} />
              </div>
            );
          })()}

          {/* Sección Documentos, Subida, Descarga Oficial y Hallazgos con página */}
          <Card className="p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-blue-600" />
                <h2 className="text-sm font-semibold text-ink">
                  Documentos, bases y hallazgos ({oppDocumentsQuery.data?.length ?? opp.documents.length})
                </h2>
              </div>
              <Link
                to={`/documentos?tab=documents&opportunity_id=${opp.id}`}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Abrir visor completo en Documentos
              </Link>
            </div>

            {/* Subir archivo vinculado a esta oportunidad */}
            <form
              onSubmit={handleUploadSubmit}
              className="rounded-lg border border-border bg-canvas/60 p-3.5 space-y-3"
            >
              <p className="text-xs font-semibold text-ink">
                Subir base o anexo vinculado a {opp.external_code} (máx. 20 MB)
              </p>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-12 sm:items-end">
                <div className="sm:col-span-6">
                  <input
                    ref={docFileRef}
                    type="file"
                    accept=".pdf,.docx,.xlsx,.csv,.txt"
                    onChange={(e) => {
                      const file = e.target.files?.[0] ?? null;
                      setUploadFile(file);
                      setUploadValidationErr(file ? validateDocumentFile(file) : null);
                    }}
                    className="block w-full cursor-pointer rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-ink file:mr-2.5 file:rounded file:border-0 file:bg-blue-50 file:px-2 file:py-1 file:text-xs file:font-semibold file:text-blue-700 dark:file:bg-blue-950/60 dark:file:text-blue-300"
                  />
                </div>
                <div className="sm:col-span-3">
                  <Select value={uploadDocType} onChange={(e) => setUploadDocType(e.target.value)}>
                    {DOC_TYPE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="sm:col-span-3">
                  <Button
                    type="submit"
                    size="sm"
                    className="w-full"
                    disabled={uploadDocMutation.isPending || !uploadFile}
                  >
                    {uploadDocMutation.isPending ? (
                      <>
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        Subiendo...
                      </>
                    ) : (
                      <>
                        <Upload className="h-3.5 w-3.5" />
                        Subir documento
                      </>
                    )}
                  </Button>
                </div>
              </div>
              {uploadValidationErr ? (
                <p className="text-xs text-red-600">{uploadValidationErr}</p>
              ) : null}
              {uploadDocMutation.isError ? (
                <p className="text-xs text-red-600">{uploadDocMutation.error.message}</p>
              ) : null}
            </form>

            {/* Lista de documentos de esta oportunidad */}
            {oppDocumentsQuery.isLoading ? (
              <Skeleton className="h-24 w-full" />
            ) : (oppDocumentsQuery.data?.length ?? 0) === 0 ? (
              <p className="text-xs text-muted">
                No hay documentos subidos o descargados para esta oportunidad todavía.
              </p>
            ) : (
              <ul className="space-y-2 text-xs">
                {oppDocumentsQuery.data!.map((doc) => {
                  const isSelected = doc.id === selectedDocForFindingsId;
                  const canDownloadOfficial = isValidHttpUrl(doc.source_url);
                  return (
                    <li
                      key={doc.id}
                      className={cn(
                        "rounded-lg border p-3 space-y-2 transition-colors",
                        isSelected
                          ? "border-blue-400 bg-blue-50/30 dark:border-blue-700 dark:bg-blue-950/20"
                          : "border-border bg-canvas/40"
                      )}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => setSelectedDocForFindingsId(doc.id)}
                          className="flex items-center gap-2 text-left min-w-0 font-semibold text-ink hover:text-blue-600"
                        >
                          <FileText className="h-4 w-4 shrink-0 text-blue-600" />
                          <span className="truncate">{doc.filename}</span>
                        </button>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <ExtractionStatusBadge status={doc.extraction_status} />
                          {doc.has_prompt_injection_flag ? (
                            <Badge variant="red">
                              <ShieldAlert className="h-3 w-3" />
                              Inyección
                            </Badge>
                          ) : null}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted tabular-nums">
                        <div className="flex flex-wrap items-center gap-2">
                          <span>{getDocTypeLabel(doc.doc_type)}</span>
                          <span>· {doc.page_count ?? 0} págs.</span>
                          <span>· {formatBytes(doc.file_size_bytes)}</span>
                          <span>· {doc.findings_count} hallazgos</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          {canDownloadOfficial ? (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={() => downloadOfficialDocMutation.mutate(doc.id)}
                              disabled={downloadOfficialDocMutation.isPending}
                            >
                              <CloudDownload className="h-3 w-3" />
                              Descargar oficial
                            </Button>
                          ) : null}
                          <Link
                            to={`/documentos?tab=documents&opportunity_id=${opp.id}&doc_id=${doc.id}`}
                            className="inline-flex h-8 items-center gap-1 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
                          >
                            <ExternalLink className="h-3 w-3" />
                            Abrir en visor
                          </Link>
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}

            {downloadOfficialDocMutation.isError ? (
              <p className="text-xs text-red-600">{downloadOfficialDocMutation.error.message}</p>
            ) : null}

            {/* Lista de hallazgos con página del documento seleccionado */}
            {selectedDocDetailQuery.data ? (
              <div className="space-y-3 border-t border-border pt-4">
                {selectedDocDetailQuery.data.has_prompt_injection_flag ? (
                  <PromptInjectionAlert compact />
                ) : null}
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold text-ink">
                    Hallazgos en {selectedDocDetailQuery.data.filename} (
                    {selectedDocDetailQuery.data.findings.length})
                  </h3>
                  <Link
                    to={`/documentos?tab=documents&opportunity_id=${opp.id}&doc_id=${selectedDocDetailQuery.data.id}`}
                    className="text-[11px] font-medium text-blue-600 hover:underline dark:text-blue-400"
                  >
                    Ver texto completo lado a lado
                  </Link>
                </div>
                {selectedDocDetailQuery.data.findings.length === 0 ? (
                  <p className="text-xs text-muted">
                    No se detectaron requisitos excluyentes o advertencias en este documento.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {selectedDocDetailQuery.data.findings.map((finding) => (
                      <FindingItemCard key={finding.id} finding={finding} />
                    ))}
                  </ul>
                )}
              </div>
            ) : null}
          </Card>

          <Card className="p-5 space-y-5">
            <div>
              <h2 className="text-sm font-semibold text-ink mb-2">Descripción del proceso</h2>
              <p className="whitespace-pre-line text-sm text-ink/90 leading-relaxed">
                {opp.description || "La API no informó descripción detallada para este proceso."}
              </p>
            </div>

            <div>
              <h2 className="text-sm font-semibold text-ink mb-2">
                Productos y servicios solicitados ({opp.items.length})
              </h2>
              {opp.items.length === 0 ? (
                <p className="text-xs text-muted">
                  No hay ítems cargados todavía. Usa "Cargar detalle desde API" si están disponibles.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-border">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-canvas/70 text-[11px] font-semibold text-muted">
                      <tr>
                        <th className="px-3 py-2">#</th>
                        <th className="px-3 py-2">Producto / Servicio</th>
                        <th className="px-3 py-2">Unidad</th>
                        <th className="px-3 py-2 text-right">Cantidad</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {opp.items.map((item, idx) => (
                        <tr key={item.id}>
                          <td className="px-3 py-2 font-mono text-muted tabular-nums">
                            {item.correlative ?? idx + 1}
                          </td>
                          <td className="px-3 py-2">
                            <p className="font-medium text-ink">{item.name}</p>
                            {item.description ? (
                              <p className="text-muted">{item.description}</p>
                            ) : null}
                          </td>
                          <td className="px-3 py-2 text-muted">{item.unit_of_measure || "-"}</td>
                          <td className="px-3 py-2 text-right font-mono tabular-nums">
                            {item.quantity ?? "-"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </Card>
        </div>

        <div className="space-y-6">
          <NotesPanel opportunityId={opp.id} notes={opp.notes} />

          <FeedbackPanel opportunityId={opp.id} feedbacks={opp.feedbacks} />

          <Card className="p-5 space-y-3 text-xs">
            <h2 className="text-sm font-semibold text-ink">Datos oficiales del comprador y entrega</h2>
            <dl className="space-y-2">
              <div className="flex justify-between gap-2">
                <dt className="text-muted">RUT comprador:</dt>
                <dd className="font-mono text-ink tabular-nums">{opp.buyer_rut || "No informado"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Dirección entrega:</dt>
                <dd className="text-right text-ink">{opp.delivery_address || "No informada"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Plazo entrega:</dt>
                <dd className="text-ink tabular-nums">
                  {opp.delivery_days !== null ? `${opp.delivery_days} días` : "No informado"}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Pago informado:</dt>
                <dd className="text-ink">{opp.payment_terms_raw || "No informado"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Ofertas recibidas:</dt>
                <dd className="text-ink tabular-nums">{opp.offers_count ?? "No informado"}</dd>
              </div>
              {opp.related_oc_id ? (
                <div className="flex justify-between gap-2">
                  <dt className="text-muted">ID Orden de Compra:</dt>
                  <dd className="font-mono text-ink tabular-nums">{opp.related_oc_id}</dd>
                </div>
              ) : null}
            </dl>
          </Card>

          <Card className="p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-ink">
                Adjuntos oficiales ({opp.documents.length})
              </h2>
              <Link
                to={`/documentos?tab=documents&opportunity_id=${opp.id}`}
                className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
              >
                Ir al visor
              </Link>
            </div>
            {opp.documents.length === 0 ? (
              <p className="text-xs text-muted">
                No se registraron adjuntos en la respuesta de la API. Puedes subir las bases
                manualmente en la sección de documentos.
              </p>
            ) : (
              <ul className="space-y-2 text-xs">
                {opp.documents.map((doc) => (
                  <li
                    key={doc.id}
                    className="flex items-center justify-between gap-2 rounded-md border border-border px-3 py-2"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <FileText className="h-3.5 w-3.5 shrink-0 text-blue-600" />
                      <span className="truncate font-medium text-ink">{doc.filename}</span>
                    </div>
                    <Link
                      to={`/documentos?tab=documents&opportunity_id=${opp.id}&doc_id=${doc.id}`}
                      className="shrink-0 text-[11px] font-medium text-blue-600 hover:underline dark:text-blue-400"
                    >
                      Visor
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink">
              Historial de cambios ({opp.versions.length})
            </h2>
            {opp.versions.length === 0 ? (
              <p className="text-xs text-muted">Sin cambios registrados desde su primera captura.</p>
            ) : (
              <ul className="space-y-2 text-xs">
                {opp.versions.map((ver) => (
                  <li key={ver.id} className="rounded-md border border-border p-2.5">
                    <p className="font-medium text-ink">{ver.change_summary}</p>
                    <p className="mt-0.5 text-[11px] text-muted tabular-nums">
                      Detectado: {formatDateCL(ver.detected_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
