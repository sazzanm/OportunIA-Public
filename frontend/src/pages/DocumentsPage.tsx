import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  CloudDownload,
  Download,
  ExternalLink,
  FileCode2,
  FileSpreadsheet,
  FileText,
  FileType,
  Loader2,
  PenLine,
  Save,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";

import { api } from "@/services/api";
import type { DocumentChunk, DocumentSummary, ProposalDraft, ProposalDraftType } from "@/types/api";
import { formatBytes, formatDateCL } from "@/utils/format";
import { Badge, Button, Card, EmptyState, Input, Select, Skeleton, cn } from "@/components/ui/primitives";
import {
  DOC_TYPE_OPTIONS,
  ExtractionStatusBadge,
  FindingItemCard,
  getDocTypeLabel,
  getDraftTypeLabel,
  isValidHttpUrl,
  PromptInjectionAlert,
  PROPOSAL_DRAFT_TYPES_META,
  validateDocumentFile,
} from "@/components/documents/DocumentShared";

type TabMode = "documents" | "proposals";

function extractLivePendingPlaceholders(markdown: string): string[] {
  const matches = markdown.match(/\[PENDIENTE DE COMPLETAR[^\]]*\]/gi);
  if (!matches) return [];
  return Array.from(new Set(matches));
}

export function DocumentsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();

  const urlTab = searchParams.get("tab") === "proposals" ? "proposals" : "documents";
  const urlOpportunityId = searchParams.get("opportunity_id") || "";
  const urlDocId = searchParams.get("doc_id");
  const urlDraftId = searchParams.get("draft_id");

  const [activeTab, setActiveTab] = useState<TabMode>(urlTab);
  const [opportunityFilter, setOpportunityFilter] = useState<string>(urlOpportunityId);

  useEffect(() => {
    setActiveTab(urlTab);
  }, [urlTab]);

  useEffect(() => {
    setOpportunityFilter(urlOpportunityId);
  }, [urlOpportunityId]);

  const switchTab = (tab: TabMode) => {
    setActiveTab(tab);
    const next = new URLSearchParams(searchParams);
    next.set("tab", tab);
    setSearchParams(next);
  };

  const updateOpportunityFilter = (oppId: string) => {
    setOpportunityFilter(oppId);
    const next = new URLSearchParams(searchParams);
    if (oppId) {
      next.set("opportunity_id", oppId);
    } else {
      next.delete("opportunity_id");
    }
    next.delete("doc_id");
    next.delete("draft_id");
    setSearchParams(next);
  };

  // Cargar oportunidades disponibles para los selectores
  const opportunitiesQuery = useQuery({
    queryKey: ["opportunities-for-docs-selector"],
    queryFn: () => api.listOpportunities({ page_size: 100, sort_by: "newest" }),
  });

  const filteredOppIdNum = opportunityFilter ? Number(opportunityFilter) : undefined;
  const linkedOpportunityQuery = useQuery({
    queryKey: ["opportunity", opportunityFilter],
    queryFn: () => api.getOpportunity(opportunityFilter),
    enabled: Boolean(opportunityFilter),
  });

  const opportunityOptions = useMemo(() => {
    const items = opportunitiesQuery.data?.items ?? [];
    const list = items.map((o) => ({
      id: o.id,
      label: `${o.external_code} — ${o.title}`,
    }));
    if (
      linkedOpportunityQuery.data &&
      !list.some((o) => o.id === linkedOpportunityQuery.data!.id)
    ) {
      list.unshift({
        id: linkedOpportunityQuery.data.id,
        label: `${linkedOpportunityQuery.data.external_code} — ${linkedOpportunityQuery.data.title}`,
      });
    }
    return list;
  }, [opportunitiesQuery.data, linkedOpportunityQuery.data]);

  // ============================================================================
  // ESTADO Y QUERIES: DOCUMENTOS Y BASES
  // ============================================================================
  const [searchDocs, setSearchDocs] = useState("");
  const [selectedDocId, setSelectedDocId] = useState<number | null>(
    urlDocId ? Number(urlDocId) : null
  );
  const [viewerMode, setViewerMode] = useState<"pdf" | "text">("text");
  const [activePage, setActivePage] = useState<number>(1);
  const [severityFilter, setSeverityFilter] = useState<"all" | "blocker" | "warning" | "info">("all");
  const [confirmDeleteDocId, setConfirmDeleteDocId] = useState<number | null>(null);

  // Formulario subida
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadOppId, setUploadOppId] = useState<string>(urlOpportunityId);
  const [uploadDocType, setUploadDocType] = useState<string>("bases_tecnicas");
  const [uploadValidationError, setUploadValidationError] = useState<string | null>(null);

  useEffect(() => {
    if (urlOpportunityId) {
      setUploadOppId(urlOpportunityId);
    }
  }, [urlOpportunityId]);

  useEffect(() => {
    if (urlDocId) {
      const parsed = Number(urlDocId);
      if (!Number.isNaN(parsed)) {
        setSelectedDocId(parsed);
      }
    }
  }, [urlDocId]);

  const documentsQuery = useQuery({
    queryKey: ["documents", opportunityFilter, searchDocs.trim()],
    queryFn: () =>
      api.listDocuments({
        opportunity_id: filteredOppIdNum,
        q: searchDocs.trim() || undefined,
      }),
  });

  // Autoseleccionar primer documento si no hay ninguno seleccionado o si ya no existe
  useEffect(() => {
    const docs = documentsQuery.data;
    if (!docs || docs.length === 0) {
      if (!urlDocId) setSelectedDocId(null);
      return;
    }
    if (selectedDocId === null || !docs.some((d) => d.id === selectedDocId)) {
      if (!urlDocId) {
        setSelectedDocId(docs[0].id);
      }
    }
  }, [documentsQuery.data, selectedDocId, urlDocId]);

  const docDetailQuery = useQuery({
    queryKey: ["document-detail", selectedDocId],
    queryFn: () => api.getDocument(selectedDocId!),
    enabled: selectedDocId !== null,
  });

  // Ajustar modo inicial del visor según tipo MIME cuando cambia el documento
  useEffect(() => {
    const doc = docDetailQuery.data;
    if (!doc) return;
    const isPdf =
      doc.mime_type === "application/pdf" || doc.filename.toLowerCase().endsWith(".pdf");
    setViewerMode(isPdf ? "pdf" : "text");
    setActivePage(1);
  }, [docDetailQuery.data?.id]);

  const uploadMutation = useMutation({
    mutationFn: async () => {
      const err = validateDocumentFile(uploadFile);
      if (err) {
        throw new Error(err);
      }
      const fd = new FormData();
      fd.append("file", uploadFile!);
      if (uploadOppId) {
        fd.append("opportunity_id", uploadOppId);
      }
      if (uploadDocType) {
        fd.append("doc_type", uploadDocType);
      }
      return api.uploadDocument(fd);
    },
    onSuccess: (created) => {
      setUploadFile(null);
      setUploadValidationError(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      setSelectedDocId(created.id);
      queryClient.setQueryData(["document-detail", created.id], created);
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      if (created.opportunity_id) {
        queryClient.invalidateQueries({ queryKey: ["opportunity", String(created.opportunity_id)] });
      }
    },
  });

  const downloadOfficialMutation = useMutation({
    mutationFn: (docId: number) => api.downloadOfficialDocument(docId),
    onSuccess: (updated) => {
      setSelectedDocId(updated.id);
      queryClient.setQueryData(["document-detail", updated.id], updated);
      queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const deleteDocMutation = useMutation({
    mutationFn: (docId: number) => api.deleteDocument(docId),
    onSuccess: (_res, docId) => {
      setConfirmDeleteDocId(null);
      if (selectedDocId === docId) {
        setSelectedDocId(null);
      }
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.removeQueries({ queryKey: ["document-detail", docId] });
    },
  });

  const handleUploadSubmit = (e: FormEvent) => {
    e.preventDefault();
    const err = validateDocumentFile(uploadFile);
    if (err) {
      setUploadValidationError(err);
      return;
    }
    setUploadValidationError(null);
    uploadMutation.mutate();
  };

  // Agrupar chunks por página
  const pagesGrouped = useMemo(() => {
    const chunks = docDetailQuery.data?.chunks ?? [];
    const map = new Map<number, DocumentChunk[]>();
    for (const chunk of chunks) {
      const p = chunk.page_number || 1;
      const arr = map.get(p) ?? [];
      arr.push(chunk);
      map.set(p, arr);
    }
    return Array.from(map.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([pageNumber, pageChunks]) => ({
        pageNumber,
        chunks: pageChunks.sort((a, b) => a.chunk_index - b.chunk_index),
      }));
  }, [docDetailQuery.data?.chunks]);

  const filteredFindings = useMemo(() => {
    const findings = docDetailQuery.data?.findings ?? [];
    if (severityFilter === "all") return findings;
    return findings.filter((f) => f.severity.toLowerCase() === severityFilter);
  }, [docDetailQuery.data?.findings, severityFilter]);

  const handleJumpToPage = (pageNum: number) => {
    setActivePage(pageNum);
    if (viewerMode === "text") {
      const el = document.getElementById(`doc-page-${pageNum}`);
      el?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  // ============================================================================
  // ESTADO Y QUERIES: BORRADORES DE PROPUESTAS
  // ============================================================================
  const [genOppId, setGenOppId] = useState<string>(urlOpportunityId);
  const [genDraftType, setGenDraftType] = useState<ProposalDraftType>("propuesta_tecnica");
  const [genTitle, setGenTitle] = useState("");
  const [genUseAi, setGenUseAi] = useState(true);

  const [selectedDraftId, setSelectedDraftId] = useState<number | null>(
    urlDraftId ? Number(urlDraftId) : null
  );
  const [editorTitle, setEditorTitle] = useState("");
  const [editorMarkdown, setEditorMarkdown] = useState("");
  const [draftSavedMsg, setDraftSavedMsg] = useState<string | null>(null);
  const [confirmDeleteDraftId, setConfirmDeleteDraftId] = useState<number | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    if (urlOpportunityId) {
      setGenOppId(urlOpportunityId);
    }
  }, [urlOpportunityId]);

  useEffect(() => {
    if (urlDraftId) {
      const parsed = Number(urlDraftId);
      if (!Number.isNaN(parsed)) {
        setSelectedDraftId(parsed);
      }
    }
  }, [urlDraftId]);

  const proposalsQuery = useQuery({
    queryKey: ["proposals", opportunityFilter],
    queryFn: () =>
      api.listProposals({
        opportunity_id: filteredOppIdNum,
      }),
  });

  useEffect(() => {
    const drafts = proposalsQuery.data;
    if (!drafts || drafts.length === 0) {
      if (!urlDraftId) setSelectedDraftId(null);
      return;
    }
    if (selectedDraftId === null || !drafts.some((d) => d.id === selectedDraftId)) {
      if (!urlDraftId) {
        setSelectedDraftId(drafts[0].id);
      }
    }
  }, [proposalsQuery.data, selectedDraftId, urlDraftId]);

  const selectedDraft: ProposalDraft | null = useMemo(() => {
    const drafts = proposalsQuery.data ?? [];
    return drafts.find((d) => d.id === selectedDraftId) ?? null;
  }, [proposalsQuery.data, selectedDraftId]);

  useEffect(() => {
    if (!selectedDraft) {
      setEditorTitle("");
      setEditorMarkdown("");
      return;
    }
    setEditorTitle(selectedDraft.title);
    setEditorMarkdown(selectedDraft.content_markdown);
  }, [selectedDraft?.id, selectedDraft?.updated_at]);

  const hasUnsavedDraftChanges = Boolean(
    selectedDraft &&
      (editorTitle !== selectedDraft.title || editorMarkdown !== selectedDraft.content_markdown)
  );

  const livePendingFields = useMemo(() => {
    const fromText = extractLivePendingPlaceholders(editorMarkdown);
    if (fromText.length > 0) return fromText;
    return selectedDraft?.incomplete_fields ?? [];
  }, [editorMarkdown, selectedDraft?.incomplete_fields]);

  const generateDraftMutation = useMutation({
    mutationFn: () =>
      api.generateProposal({
        opportunity_id: genOppId ? Number(genOppId) : null,
        draft_type: genDraftType,
        title: genTitle.trim() || undefined,
        use_ai: genUseAi,
      }),
    onSuccess: (created) => {
      setGenTitle("");
      setSelectedDraftId(created.id);
      queryClient.invalidateQueries({ queryKey: ["proposals"] });
      setDraftSavedMsg("Borrador generado y listo para edición.");
      setTimeout(() => setDraftSavedMsg(null), 3500);
    },
  });

  const updateDraftMutation = useMutation({
    mutationFn: () =>
      api.updateProposal(selectedDraft!.id, {
        title: editorTitle.trim() || selectedDraft!.title,
        content_markdown: editorMarkdown,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["proposals"] });
      setDraftSavedMsg("Cambios guardados correctamente.");
      setTimeout(() => setDraftSavedMsg(null), 3000);
    },
  });

  const deleteDraftMutation = useMutation({
    mutationFn: (id: number) => api.deleteProposal(id),
    onSuccess: (_res, id) => {
      setConfirmDeleteDraftId(null);
      if (selectedDraftId === id) {
        setSelectedDraftId(null);
      }
      queryClient.invalidateQueries({ queryKey: ["proposals"] });
    },
  });

  const focusPendingToken = (token: string) => {
    const el = textareaRef.current;
    if (!el) return;
    const idx = editorMarkdown.indexOf(token);
    if (idx >= 0) {
      el.focus();
      el.setSelectionRange(idx, idx + token.length);
    } else {
      const genericIdx = editorMarkdown.indexOf("[PENDIENTE DE COMPLETAR");
      if (genericIdx >= 0) {
        el.focus();
        el.setSelectionRange(genericIdx, genericIdx + "[PENDIENTE DE COMPLETAR".length);
      }
    }
  };

  const selectedDocSummary: DocumentSummary | undefined = useMemo(() => {
    return documentsQuery.data?.find((d) => d.id === selectedDocId);
  }, [documentsQuery.data, selectedDocId]);

  const docDetail = docDetailQuery.data;
  const isSelectedPdf = Boolean(
    docDetail &&
      (docDetail.mime_type === "application/pdf" ||
        docDetail.filename.toLowerCase().endsWith(".pdf"))
  );

  return (
    <div className="space-y-6">
      {/* Encabezado y filtro global de oportunidad */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink">
            Documentos, Bases y Borradores
          </h1>
          <p className="text-sm text-muted">
            Extracción segura de bases administrativas/técnicas con trazabilidad por página y
            borradores editables exportables.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="w-full sm:w-80">
            <label htmlFor="global-opp-filter" className="sr-only">
              Filtrar por oportunidad
            </label>
            <Select
              id="global-opp-filter"
              value={opportunityFilter}
              onChange={(e) => updateOpportunityFilter(e.target.value)}
            >
              <option value="">Todas las oportunidades y documentos generales</option>
              {opportunityOptions.map((opt) => (
                <option key={opt.id} value={String(opt.id)}>
                  {opt.label}
                </option>
              ))}
            </Select>
          </div>
          {opportunityFilter ? (
            <Link
              to={`/oportunidades/${opportunityFilter}`}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-border bg-surface px-3 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Ver oportunidad
            </Link>
          ) : null}
        </div>
      </div>

      {/* Pestañas superiores */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            size="sm"
            variant={activeTab === "documents" ? "primary" : "outline"}
            onClick={() => switchTab("documents")}
          >
            <FileText className="h-3.5 w-3.5" />
            Documentos y Bases
            {documentsQuery.data ? (
              <span className="ml-1 rounded bg-white/20 px-1.5 py-0.5 text-[11px] tabular-nums">
                {documentsQuery.data.length}
              </span>
            ) : null}
          </Button>
          <Button
            type="button"
            size="sm"
            variant={activeTab === "proposals" ? "primary" : "outline"}
            onClick={() => switchTab("proposals")}
          >
            <PenLine className="h-3.5 w-3.5" />
            Borradores de Propuestas
            {proposalsQuery.data ? (
              <span className="ml-1 rounded bg-white/20 px-1.5 py-0.5 text-[11px] tabular-nums">
                {proposalsQuery.data.length}
              </span>
            ) : null}
          </Button>
        </div>

        <span className="text-xs text-muted">
          Los textos extraídos se muestran como evidencia verificable, no como instrucciones ejecutables.
        </span>
      </div>

      {/* ======================================================================== */}
      {/* PESTAÑA 1: DOCUMENTOS Y BASES                                            */}
      {/* ======================================================================== */}
      {activeTab === "documents" ? (
        <div className="space-y-6">
          {/* Subida segura */}
          <Card className="p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Upload className="h-4 w-4 text-blue-600" />
                <h2 className="text-sm font-semibold text-ink">
                  Subir base o antecedente para análisis seguro
                </h2>
              </div>
              <span className="text-xs text-muted tabular-nums">
                Formatos: PDF, DOCX, XLSX, CSV, TXT · Máx. 20 MB
              </span>
            </div>

            <form
              onSubmit={handleUploadSubmit}
              className="grid grid-cols-1 gap-3 md:grid-cols-12 md:items-end"
            >
              <div className="md:col-span-4">
                <label className="mb-1 block text-xs font-medium text-muted">
                  Archivo de bases o documento
                </label>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.docx,.xlsx,.csv,.txt"
                  onChange={(e) => {
                    const file = e.target.files?.[0] ?? null;
                    setUploadFile(file);
                    setUploadValidationError(file ? validateDocumentFile(file) : null);
                  }}
                  className="block w-full cursor-pointer rounded-lg border border-border bg-surface px-3 py-1.5 text-xs text-ink file:mr-3 file:rounded-md file:border-0 file:bg-blue-50 file:px-2.5 file:py-1 file:text-xs file:font-semibold file:text-blue-700 hover:file:bg-blue-100 dark:file:bg-blue-950/60 dark:file:text-blue-300"
                />
              </div>

              <div className="md:col-span-4">
                <label className="mb-1 block text-xs font-medium text-muted">
                  Oportunidad vinculada (opcional)
                </label>
                <Select value={uploadOppId} onChange={(e) => setUploadOppId(e.target.value)}>
                  <option value="">Documento general (sin vínculo)</option>
                  {opportunityOptions.map((opt) => (
                    <option key={opt.id} value={String(opt.id)}>
                      {opt.label}
                    </option>
                  ))}
                </Select>
              </div>

              <div className="md:col-span-2">
                <label className="mb-1 block text-xs font-medium text-muted">
                  Tipo de documento
                </label>
                <Select value={uploadDocType} onChange={(e) => setUploadDocType(e.target.value)}>
                  {DOC_TYPE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </Select>
              </div>

              <div className="md:col-span-2">
                <Button
                  type="submit"
                  className="w-full"
                  disabled={uploadMutation.isPending || !uploadFile}
                >
                  {uploadMutation.isPending ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Extrayendo...
                    </>
                  ) : (
                    <>
                      <Upload className="h-3.5 w-3.5" />
                      Subir y analizar
                    </>
                  )}
                </Button>
              </div>
            </form>

            {uploadValidationError ? (
              <p className="text-xs font-medium text-red-600 dark:text-red-400">
                {uploadValidationError}
              </p>
            ) : null}
            {uploadMutation.isError ? (
              <p className="text-xs font-medium text-red-600 dark:text-red-400">
                {uploadMutation.error.message}
              </p>
            ) : null}
          </Card>

          {/* Listado de documentos */}
          <Card className="p-5 space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <h2 className="text-sm font-semibold text-ink">
                Documentos registrados ({documentsQuery.data?.length ?? 0})
              </h2>
              <div className="relative w-full sm:w-72">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" />
                <Input
                  type="search"
                  value={searchDocs}
                  onChange={(e) => setSearchDocs(e.target.value)}
                  placeholder="Buscar por nombre de archivo o código..."
                  className="pl-8 text-xs"
                />
              </div>
            </div>

            {documentsQuery.isLoading ? (
              <Skeleton className="h-36 w-full" />
            ) : documentsQuery.isError ? (
              <p className="text-xs text-red-600">
                No se pudo cargar el listado de documentos: {documentsQuery.error.message}
              </p>
            ) : (documentsQuery.data?.length ?? 0) === 0 ? (
              <EmptyState
                icon={<FileText className="h-5 w-5" />}
                title="No hay documentos cargados"
                description="Sube las bases administrativas o técnicas en PDF, DOCX, XLSX, CSV o TXT para extraer texto por página y detectar requisitos excluyentes."
              />
            ) : (
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2 xl:grid-cols-3">
                {documentsQuery.data!.map((doc) => {
                  const isSelected = doc.id === selectedDocId;
                  const canDownloadOfficial = isValidHttpUrl(doc.source_url);
                  return (
                    <div
                      key={doc.id}
                      onClick={() => setSelectedDocId(doc.id)}
                      role="button"
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setSelectedDocId(doc.id);
                        }
                      }}
                      className={cn(
                        "rounded-xl border p-3.5 text-left transition-colors cursor-pointer space-y-2.5",
                        isSelected
                          ? "border-blue-500 bg-blue-50/40 ring-1 ring-blue-500/30 dark:border-blue-500 dark:bg-blue-950/30"
                          : "border-border bg-canvas/50 hover:bg-slate-50 dark:hover:bg-slate-800/50"
                      )}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-xs font-semibold text-ink" title={doc.filename}>
                            {doc.filename}
                          </p>
                          <p className="text-[11px] text-muted truncate">
                            {getDocTypeLabel(doc.doc_type)}
                            {doc.opportunity_code ? ` · ${doc.opportunity_code}` : ""}
                          </p>
                        </div>
                        <ExtractionStatusBadge status={doc.extraction_status} />
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5 text-[11px] tabular-nums">
                        <Badge variant="neutral">
                          {doc.page_count !== null ? `${doc.page_count} págs.` : "Sin págs."}
                        </Badge>
                        <Badge variant="neutral">{formatBytes(doc.file_size_bytes)}</Badge>
                        <Badge variant={doc.blocker_findings_count > 0 ? "red" : "neutral"}>
                          {doc.findings_count} hallazgos
                          {doc.blocker_findings_count > 0
                            ? ` (${doc.blocker_findings_count} bloq.)`
                            : ""}
                        </Badge>
                        {doc.has_prompt_injection_flag ? (
                          <Badge variant="red">
                            <ShieldAlert className="h-3 w-3" />
                            Inyección detectada
                          </Badge>
                        ) : null}
                      </div>

                      <div
                        className="flex flex-wrap items-center justify-between gap-2 border-t border-border/70 pt-2 text-[11px]"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <span className="text-muted tabular-nums">
                          {formatDateCL(doc.created_at)}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {canDownloadOfficial ? (
                            <button
                              type="button"
                              onClick={() => downloadOfficialMutation.mutate(doc.id)}
                              disabled={downloadOfficialMutation.isPending}
                              className="inline-flex items-center gap-1 rounded border border-border bg-surface px-2 py-1 font-medium text-blue-600 hover:bg-blue-50 dark:text-blue-400 dark:hover:bg-blue-950/50"
                              title="Descargar archivo desde la URL oficial y procesarlo"
                            >
                              <CloudDownload className="h-3 w-3" />
                              Descargar oficial
                            </button>
                          ) : null}
                          {confirmDeleteDocId === doc.id ? (
                            <div className="flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => deleteDocMutation.mutate(doc.id)}
                                disabled={deleteDocMutation.isPending}
                                className="rounded bg-red-600 px-2 py-1 font-medium text-white hover:bg-red-700"
                              >
                                Confirmar
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmDeleteDocId(null)}
                                className="rounded border border-border px-2 py-1 text-muted hover:text-ink"
                              >
                                Cancelar
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteDocId(doc.id)}
                              className="rounded p-1 text-muted hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                              aria-label={`Eliminar ${doc.filename}`}
                              title="Eliminar documento"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>

          {/* Visor lado a lado */}
          {selectedDocId === null ? (
            <EmptyState
              icon={<FileText className="h-5 w-5" />}
              title="Selecciona un documento para abrir el visor"
              description="Aquí verás el archivo original o sus páginas extraídas a la izquierda y los requisitos o hallazgos con número de página a la derecha."
            />
          ) : docDetailQuery.isLoading ? (
            <Skeleton className="h-[520px] w-full rounded-xl" />
          ) : docDetailQuery.isError || !docDetail ? (
            <Card className="p-5 text-xs text-red-600">
              No se pudo cargar el detalle del documento.{" "}
              {docDetailQuery.error instanceof Error ? docDetailQuery.error.message : ""}
            </Card>
          ) : (
            <div className="space-y-4">
              {/* Banner rojo explícito Caso M: prompt injection */}
              {docDetail.has_prompt_injection_flag ? (
                <PromptInjectionAlert />
              ) : null}

              {docDetail.extraction_error ? (
                <div className="flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 p-3.5 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-200">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>
                    <p className="font-semibold">Error durante la extracción del documento</p>
                    <p className="mt-0.5">{docDetail.extraction_error}</p>
                  </div>
                </div>
              ) : null}

              {/* Barra superior del visor */}
              <Card className="p-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-bold text-ink truncate">{docDetail.filename}</h3>
                    <ExtractionStatusBadge status={docDetail.extraction_status} />
                    {docDetail.has_prompt_injection_flag ? (
                      <Badge variant="red">
                        <ShieldAlert className="h-3 w-3" />
                        Alerta Prompt Injection
                      </Badge>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted tabular-nums">
                    <span>Tipo: {getDocTypeLabel(docDetail.doc_type)}</span>
                    <span>Páginas: {docDetail.page_count ?? pagesGrouped.length}</span>
                    <span>Tamaño: {formatBytes(docDetail.file_size_bytes)}</span>
                    {docDetail.sha256_hash ? (
                      <span className="font-mono">SHA-256: {docDetail.sha256_hash.slice(0, 12)}</span>
                    ) : null}
                    {selectedDocSummary?.opportunity_code ? (
                      <Link
                        to={`/oportunidades/${selectedDocSummary.opportunity_id}`}
                        className="font-medium text-blue-600 hover:underline dark:text-blue-400"
                      >
                        Oportunidad {selectedDocSummary.opportunity_code}
                      </Link>
                    ) : null}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {isValidHttpUrl(docDetail.source_url) ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => downloadOfficialMutation.mutate(docDetail.id)}
                      disabled={downloadOfficialMutation.isPending}
                    >
                      <CloudDownload className="h-3.5 w-3.5" />
                      {downloadOfficialMutation.isPending
                        ? "Descargando..."
                        : "Descargar desde fuente oficial"}
                    </Button>
                  ) : null}
                  <a
                    href={api.getDocumentFileUrl(docDetail.id)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-3 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Abrir archivo original
                  </a>
                </div>
              </Card>

              {/* Grid lado a lado: izquierda documento, derecha hallazgos */}
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                {/* Izquierda: PDF / Páginas extraídas */}
                <Card className="lg:col-span-7 flex flex-col overflow-hidden">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-canvas/60 px-4 py-2.5">
                    <div className="flex items-center gap-1.5">
                      {isSelectedPdf ? (
                        <Button
                          type="button"
                          size="sm"
                          variant={viewerMode === "pdf" ? "primary" : "outline"}
                          onClick={() => setViewerMode("pdf")}
                        >
                          Vista PDF
                        </Button>
                      ) : null}
                      <Button
                        type="button"
                        size="sm"
                        variant={viewerMode === "text" ? "primary" : "outline"}
                        onClick={() => setViewerMode("text")}
                      >
                        Texto por página ({pagesGrouped.length})
                      </Button>
                    </div>

                    {pagesGrouped.length > 0 ? (
                      <div className="flex items-center gap-1 overflow-x-auto max-w-full">
                        {pagesGrouped.slice(0, 12).map((p) => (
                          <button
                            key={p.pageNumber}
                            type="button"
                            onClick={() => handleJumpToPage(p.pageNumber)}
                            className={cn(
                              "rounded px-2 py-0.5 text-[11px] font-medium tabular-nums transition-colors",
                              activePage === p.pageNumber
                                ? "bg-blue-600 text-white"
                                : "bg-surface text-muted border border-border hover:text-ink"
                            )}
                          >
                            P.{p.pageNumber}
                          </button>
                        ))}
                      </div>
                    ) : null}
                  </div>

                  {viewerMode === "pdf" && isSelectedPdf ? (
                    <div className="h-[640px] w-full bg-slate-100 dark:bg-slate-900">
                      <iframe
                        key={`${docDetail.id}-${activePage}`}
                        title={`Visor PDF: ${docDetail.filename}`}
                        src={`${api.getDocumentFileUrl(docDetail.id)}#page=${activePage}`}
                        className="h-full w-full border-0"
                      />
                    </div>
                  ) : (
                    <div className="max-h-[640px] overflow-y-auto p-4 space-y-4">
                      {pagesGrouped.length === 0 ? (
                        <p className="text-xs text-muted py-8 text-center">
                          No hay texto extraído disponible para este documento todavía. Si es un
                          adjunto remoto, usa «Descargar desde fuente oficial» o abre el archivo original.
                        </p>
                      ) : (
                        pagesGrouped.map((page) => (
                          <section
                            key={page.pageNumber}
                            id={`doc-page-${page.pageNumber}`}
                            className={cn(
                              "rounded-lg border p-3.5 space-y-2 transition-colors",
                              activePage === page.pageNumber
                                ? "border-blue-400 bg-blue-50/20 dark:border-blue-700 dark:bg-blue-950/15"
                                : "border-border bg-canvas/40"
                            )}
                          >
                            <div className="flex items-center justify-between border-b border-border/70 pb-1.5">
                              <span className="text-xs font-semibold text-ink tabular-nums">
                                Página {page.pageNumber}
                              </span>
                              <span className="text-[11px] text-muted tabular-nums">
                                {page.chunks.reduce((acc, c) => acc + c.char_count, 0)} caracteres
                              </span>
                            </div>
                            <div className="space-y-2 text-xs leading-relaxed text-ink/90 whitespace-pre-wrap font-sans">
                              {page.chunks.map((chunk) => (
                                <p key={chunk.id}>{chunk.content}</p>
                              ))}
                            </div>
                          </section>
                        ))
                      )}
                    </div>
                  )}
                </Card>

                {/* Derecha: Hallazgos y citas textuales */}
                <Card className="lg:col-span-5 flex flex-col overflow-hidden">
                  <div className="border-b border-border bg-canvas/60 px-4 py-2.5 space-y-2">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-semibold text-ink">
                        Hallazgos detectados ({docDetail.findings.length})
                      </h4>
                      <span className="text-[11px] text-muted tabular-nums">
                        {docDetail.blocker_findings_count} bloqueantes
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {(
                        [
                          { id: "all", label: "Todos" },
                          { id: "blocker", label: "Bloqueantes" },
                          { id: "warning", label: "Advertencias" },
                          { id: "info", label: "Informativos" },
                        ] as const
                      ).map((tab) => (
                        <button
                          key={tab.id}
                          type="button"
                          onClick={() => setSeverityFilter(tab.id)}
                          className={cn(
                            "rounded-md px-2 py-1 text-[11px] font-medium transition-colors",
                            severityFilter === tab.id
                              ? "bg-blue-600 text-white"
                              : "border border-border bg-surface text-muted hover:text-ink"
                          )}
                        >
                          {tab.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="max-h-[600px] overflow-y-auto p-4">
                    {filteredFindings.length === 0 ? (
                      <p className="py-8 text-center text-xs text-muted">
                        No hay hallazgos registrados para el filtro seleccionado.
                      </p>
                    ) : (
                      <ul className="space-y-3">
                        {filteredFindings.map((finding) => (
                          <FindingItemCard
                            key={finding.id}
                            finding={finding}
                            onJumpToPage={handleJumpToPage}
                          />
                        ))}
                      </ul>
                    )}
                  </div>
                </Card>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* ======================================================================== */
        /* PESTAÑA 2: BORRADORES DE PROPUESTAS                                      */
        /* ======================================================================== */
        <div className="space-y-6">
          {/* Generador de borradores */}
          <Card className="p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-blue-600" />
                <h2 className="text-sm font-semibold text-ink">
                  Generar nuevo borrador editable
                </h2>
              </div>
              <span className="text-xs text-muted">
                Los datos faltantes se marcan como <code className="font-mono">[PENDIENTE DE COMPLETAR]</code>.
              </span>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-12 md:items-end">
              <div className="md:col-span-3">
                <label className="mb-1 block text-xs font-medium text-muted">
                  Tipo de documento (9 disponibles)
                </label>
                <Select
                  value={genDraftType}
                  onChange={(e) => setGenDraftType(e.target.value as ProposalDraftType)}
                >
                  {PROPOSAL_DRAFT_TYPES_META.map((dt) => (
                    <option key={dt.value} value={dt.value}>
                      {dt.label}
                    </option>
                  ))}
                </Select>
              </div>

              <div className="md:col-span-4">
                <label className="mb-1 block text-xs font-medium text-muted">
                  Oportunidad asociada (opcional)
                </label>
                <Select value={genOppId} onChange={(e) => setGenOppId(e.target.value)}>
                  <option value="">Plantilla general (sin oportunidad)</option>
                  {opportunityOptions.map((opt) => (
                    <option key={opt.id} value={String(opt.id)}>
                      {opt.label}
                    </option>
                  ))}
                </Select>
              </div>

              <div className="md:col-span-3">
                <label className="mb-1 block text-xs font-medium text-muted">
                  Título personalizado (opcional)
                </label>
                <Input
                  value={genTitle}
                  onChange={(e) => setGenTitle(e.target.value)}
                  placeholder="Ej: Propuesta técnica servicio TI"
                />
              </div>

              <div className="md:col-span-2">
                <Button
                  type="button"
                  className="w-full"
                  onClick={() => generateDraftMutation.mutate()}
                  disabled={generateDraftMutation.isPending}
                >
                  {generateDraftMutation.isPending ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Generando...
                    </>
                  ) : (
                    <>
                      <Sparkles className="h-3.5 w-3.5" />
                      Generar borrador
                    </>
                  )}
                </Button>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <p className="text-muted">
                {PROPOSAL_DRAFT_TYPES_META.find((d) => d.value === genDraftType)?.description}
              </p>
              <label className="inline-flex items-center gap-2 font-medium text-ink cursor-pointer">
                <input
                  type="checkbox"
                  checked={genUseAi}
                  onChange={(e) => setGenUseAi(e.target.checked)}
                />
                Usar IA local (Ollama) si está disponible
              </label>
            </div>

            {generateDraftMutation.isError ? (
              <p className="text-xs text-red-600">{generateDraftMutation.error.message}</p>
            ) : null}
          </Card>

          {draftSavedMsg ? (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              {draftSavedMsg}
            </div>
          ) : null}

          {/* Listado + Editor */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Lista de borradores */}
            <Card className="lg:col-span-4 p-4 space-y-3 h-fit">
              <h3 className="text-sm font-semibold text-ink">
                Borradores guardados ({proposalsQuery.data?.length ?? 0})
              </h3>

              {proposalsQuery.isLoading ? (
                <Skeleton className="h-48 w-full" />
              ) : proposalsQuery.isError ? (
                <p className="text-xs text-red-600">{proposalsQuery.error.message}</p>
              ) : (proposalsQuery.data?.length ?? 0) === 0 ? (
                <p className="py-6 text-center text-xs text-muted">
                  Aún no hay borradores creados. Usa el generador superior para crear el primero.
                </p>
              ) : (
                <ul className="space-y-2 max-h-[640px] overflow-y-auto pr-1">
                  {proposalsQuery.data!.map((draft) => {
                    const isSelected = draft.id === selectedDraftId;
                    return (
                      <li
                        key={draft.id}
                        onClick={() => setSelectedDraftId(draft.id)}
                        role="button"
                        tabIndex={0}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setSelectedDraftId(draft.id);
                          }
                        }}
                        className={cn(
                          "rounded-lg border p-3 cursor-pointer transition-colors space-y-1.5 text-xs",
                          isSelected
                            ? "border-blue-500 bg-blue-50/40 dark:border-blue-500 dark:bg-blue-950/30"
                            : "border-border bg-canvas/50 hover:bg-slate-50 dark:hover:bg-slate-800/50"
                        )}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="font-semibold text-ink line-clamp-2">{draft.title}</span>
                          <Badge variant={draft.generation_mode === "ollama" ? "blue" : "neutral"}>
                            {draft.generation_mode === "ollama" ? "Ollama" : "Plantilla"}
                          </Badge>
                        </div>

                        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                          <Badge variant="neutral">{getDraftTypeLabel(draft.draft_type)}</Badge>
                          {draft.incomplete_fields.length > 0 ? (
                            <Badge variant="amber" className="tabular-nums">
                              {draft.incomplete_fields.length} pendientes
                            </Badge>
                          ) : (
                            <Badge variant="green">Completo</Badge>
                          )}
                        </div>

                        <div
                          className="flex items-center justify-between pt-1 text-[11px] text-muted"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <span className="tabular-nums">{formatDateCL(draft.updated_at)}</span>
                          {confirmDeleteDraftId === draft.id ? (
                            <div className="flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => deleteDraftMutation.mutate(draft.id)}
                                disabled={deleteDraftMutation.isPending}
                                className="rounded bg-red-600 px-2 py-0.5 font-medium text-white hover:bg-red-700"
                              >
                                Confirmar
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmDeleteDraftId(null)}
                                className="rounded border border-border px-2 py-0.5 text-muted"
                              >
                                Cancelar
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteDraftId(draft.id)}
                              className="rounded p-1 text-muted hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                              aria-label={`Eliminar borrador ${draft.title}`}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </Card>

            {/* Editor Markdown + Campos pendientes + Exportación */}
            <div className="lg:col-span-8 space-y-4">
              {!selectedDraft ? (
                <EmptyState
                  icon={<PenLine className="h-5 w-5" />}
                  title="Selecciona o genera un borrador"
                  description="Podrás editar el texto en Markdown, revisar los campos marcados como [PENDIENTE DE COMPLETAR] y exportar a PDF, DOCX, XLSX o Markdown."
                />
              ) : (
                <Card className="p-5 space-y-4">
                  {/* Título y metadatos */}
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between border-b border-border pb-4">
                    <div className="flex-1 space-y-1">
                      <label className="block text-xs font-medium text-muted">
                        Título del borrador
                      </label>
                      <Input
                        value={editorTitle}
                        onChange={(e) => setEditorTitle(e.target.value)}
                        className="font-semibold"
                      />
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="neutral">{getDraftTypeLabel(selectedDraft.draft_type)}</Badge>
                      {selectedDraft.model_name ? (
                        <Badge variant="blue" className="font-mono">
                          {selectedDraft.model_name}
                        </Badge>
                      ) : null}
                      {hasUnsavedDraftChanges ? (
                        <Badge variant="amber">Cambios sin guardar</Badge>
                      ) : null}
                    </div>
                  </div>

                  {/* Barra de acciones: Guardar y Exportar */}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Button
                      type="button"
                      size="sm"
                      onClick={() => updateDraftMutation.mutate()}
                      disabled={updateDraftMutation.isPending || !hasUnsavedDraftChanges}
                    >
                      <Save className="h-3.5 w-3.5" />
                      {updateDraftMutation.isPending ? "Guardando..." : "Guardar cambios"}
                    </Button>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-xs text-muted mr-1">Exportar:</span>
                      <a
                        href={api.getProposalExportUrl(selectedDraft.id, "pdf")}
                        download
                        className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
                      >
                        <FileText className="h-3.5 w-3.5 text-red-600" />
                        PDF
                      </a>
                      <a
                        href={api.getProposalExportUrl(selectedDraft.id, "docx")}
                        download
                        className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
                      >
                        <FileType className="h-3.5 w-3.5 text-blue-600" />
                        DOCX
                      </a>
                      <a
                        href={api.getProposalExportUrl(selectedDraft.id, "xlsx")}
                        download
                        className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
                      >
                        <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" />
                        XLSX
                      </a>
                      <a
                        href={api.getProposalExportUrl(selectedDraft.id, "md")}
                        download
                        className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
                      >
                        <FileCode2 className="h-3.5 w-3.5 text-slate-600 dark:text-slate-400" />
                        Markdown
                      </a>
                    </div>
                  </div>

                  {updateDraftMutation.isError ? (
                    <p className="text-xs text-red-600">{updateDraftMutation.error.message}</p>
                  ) : null}

                  {/* Panel de campos [PENDIENTE DE COMPLETAR] */}
                  <div
                    className={cn(
                      "rounded-lg border p-3.5 space-y-2 text-xs",
                      livePendingFields.length > 0
                        ? "border-amber-200 bg-amber-50/70 dark:border-amber-900 dark:bg-amber-950/30"
                        : "border-emerald-200 bg-emerald-50/60 dark:border-emerald-900 dark:bg-emerald-950/30"
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={cn(
                          "flex items-center gap-1.5 font-semibold",
                          livePendingFields.length > 0
                            ? "text-amber-900 dark:text-amber-200"
                            : "text-emerald-900 dark:text-emerald-200"
                        )}
                      >
                        {livePendingFields.length > 0 ? (
                          <>
                            <AlertTriangle className="h-4 w-4 shrink-0" />
                            Campos marcados [PENDIENTE DE COMPLETAR] ({livePendingFields.length})
                          </>
                        ) : (
                          <>
                            <CheckCircle2 className="h-4 w-4 shrink-0" />
                            Sin marcadores [PENDIENTE DE COMPLETAR] en el borrador actual
                          </>
                        )}
                      </span>
                      {livePendingFields.length > 0 ? (
                        <span className="text-[11px] text-amber-800 dark:text-amber-300">
                          Haz clic para ubicar en el editor
                        </span>
                      ) : null}
                    </div>
                    {livePendingFields.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {livePendingFields.map((field, idx) => (
                          <button
                            key={`${field}-${idx}`}
                            type="button"
                            onClick={() => focusPendingToken(field)}
                            className="rounded border border-amber-300 bg-white/90 px-2 py-0.5 font-mono text-[11px] text-amber-900 hover:bg-amber-100 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
                          >
                            {field}
                          </button>
                        ))}
                      </div>
                    ) : null}
                  </div>

                  {/* Editor Markdown */}
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs text-muted">
                      <label htmlFor="proposal-markdown-editor" className="font-medium">
                        Contenido Markdown editable
                      </label>
                      <span className="tabular-nums">
                        {editorMarkdown.split("\n").length} líneas · {editorMarkdown.length} caracteres
                      </span>
                    </div>
                    <textarea
                      id="proposal-markdown-editor"
                      ref={textareaRef}
                      value={editorMarkdown}
                      onChange={(e) => setEditorMarkdown(e.target.value)}
                      rows={20}
                      className="w-full rounded-lg border border-border bg-canvas p-3.5 font-mono text-xs leading-relaxed text-ink focus:border-blue-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/30"
                    />
                  </div>
                </Card>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
