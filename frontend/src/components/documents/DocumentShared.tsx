import {
  AlertCircle,
  AlertTriangle,
  Bot,
  CheckCircle2,
  FileWarning,
  Info,
  ShieldAlert,
} from "lucide-react";

import type { AiAnalysis, DocumentFinding, ProposalDraftType } from "@/types/api";
import { formatDateCL } from "@/utils/format";
import { Badge, Card, cn } from "@/components/ui/primitives";

export const MAX_DOCUMENT_BYTES = 20 * 1024 * 1024;
export const ALLOWED_DOCUMENT_EXTENSIONS = [".pdf", ".docx", ".xlsx", ".csv", ".txt"];

export const DOC_TYPE_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "bases_administrativas", label: "Bases administrativas" },
  { value: "bases_tecnicas", label: "Bases técnicas" },
  { value: "anexo", label: "Anexo" },
  { value: "especificaciones", label: "Especificaciones técnicas" },
  { value: "cotizacion", label: "Cotización / Referencia" },
  { value: "otro", label: "Otro documento" },
];

export const PROPOSAL_DRAFT_TYPES_META: Array<{
  value: ProposalDraftType;
  label: string;
  description: string;
}> = [
  {
    value: "propuesta_tecnica",
    label: "Propuesta técnica",
    description: "Alcance técnico, entregables y cumplimiento de bases.",
  },
  {
    value: "cotizacion",
    label: "Cotización",
    description: "Detalle de partidas, cantidades y valores unitarios en CLP.",
  },
  {
    value: "propuesta_economica",
    label: "Propuesta económica",
    description: "Oferta económica, tributación (boleta/factura) y condiciones de pago.",
  },
  {
    value: "carta_presentacion",
    label: "Carta de presentación",
    description: "Carta formal dirigida al organismo comprador.",
  },
  {
    value: "plan_trabajo",
    label: "Plan de trabajo",
    description: "Etapas, responsables, hitos y entregables operativos.",
  },
  {
    value: "cronograma",
    label: "Cronograma",
    description: "Carta Gantt textual por semanas o días corridos.",
  },
  {
    value: "metodologia",
    label: "Metodología",
    description: "Enfoque de ejecución, aseguramiento de calidad y control.",
  },
  {
    value: "checklist_antecedentes",
    label: "Checklist de antecedentes",
    description: "Lista de verificación de documentos obligatorios antes de ofertar.",
  },
  {
    value: "consultas_organismo",
    label: "Consultas al organismo",
    description: "Preguntas formales para el foro de consultas en Mercado Público.",
  },
];

export function getDraftTypeLabel(draftType: string): string {
  return (
    PROPOSAL_DRAFT_TYPES_META.find((item) => item.value === draftType)?.label ??
    draftType.replace(/_/g, " ")
  );
}

export function getDocTypeLabel(docType: string | null | undefined): string {
  if (!docType) return "Documento";
  return DOC_TYPE_OPTIONS.find((item) => item.value === docType)?.label ?? docType.replace(/_/g, " ");
}

export function validateDocumentFile(file: File | null | undefined): string | null {
  if (!file) {
    return "Selecciona un archivo antes de subir.";
  }
  const lower = file.name.toLowerCase();
  const validExt = ALLOWED_DOCUMENT_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!validExt) {
    return `Formato no permitido. Solo se aceptan archivos ${ALLOWED_DOCUMENT_EXTENSIONS.join(", ")}.`;
  }
  if (file.size <= 0) {
    return "El archivo está vacío.";
  }
  if (file.size > MAX_DOCUMENT_BYTES) {
    return "El archivo supera el límite máximo permitido de 20 MB.";
  }
  return null;
}

export function isValidHttpUrl(url: string | null | undefined): boolean {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function ExtractionStatusBadge({ status }: { status: string | null | undefined }) {
  const normalized = (status || "").toLowerCase();
  if (normalized === "extracted" || normalized === "completed" || normalized === "ok" || normalized === "done") {
    return (
      <Badge variant="green">
        <CheckCircle2 className="h-3 w-3" />
        Extraído
      </Badge>
    );
  }
  if (normalized === "needs_ocr") {
    return (
      <Badge variant="amber">
        <AlertTriangle className="h-3 w-3" />
        Requiere OCR
      </Badge>
    );
  }
  if (normalized === "failed" || normalized === "error") {
    return (
      <Badge variant="red">
        <AlertCircle className="h-3 w-3" />
        Error extracción
      </Badge>
    );
  }
  if (normalized === "processing" || normalized === "pending" || normalized === "queued") {
    return <Badge variant="amber">Pendiente</Badge>;
  }
  return <Badge variant="neutral">{status || "Desconocido"}</Badge>;
}

export function FindingSeverityBadge({ severity }: { severity: string }) {
  const norm = severity.toLowerCase();
  if (norm === "blocker") {
    return (
      <Badge variant="red">
        <AlertCircle className="h-3 w-3" />
        Bloqueante
      </Badge>
    );
  }
  if (norm === "warning") {
    return (
      <Badge variant="amber">
        <AlertTriangle className="h-3 w-3" />
        Advertencia
      </Badge>
    );
  }
  return (
    <Badge variant="blue">
      <Info className="h-3 w-3" />
      Informativo
    </Badge>
  );
}

export function PromptInjectionAlert({
  flags,
  compact = false,
}: {
  flags?: Array<{ page_number?: number; matched_rule?: string; snippet?: string } | string>;
  compact?: boolean;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "rounded-xl border-2 border-red-400 bg-red-50 text-red-950 dark:border-red-700 dark:bg-red-950/60 dark:text-red-100",
        compact ? "p-3 text-xs" : "p-4 text-xs sm:text-sm"
      )}
    >
      <div className="flex items-start gap-2.5">
        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-red-600 dark:text-red-400" />
        <div className="space-y-1.5 min-w-0">
          <p className="font-bold text-red-900 dark:text-red-200">
            Alerta de seguridad: posible inyección de instrucciones (Prompt Injection) detectada
          </p>
          <p className="text-xs leading-relaxed text-red-800 dark:text-red-200/90">
            Este documento contiene texto con patrones que intentan alterar el comportamiento del
            análisis automático. El contenido se trata estrictamente como datos no confiables: verifica
            manualmente las páginas originales antes de tomar decisiones o emitir ofertas.
          </p>
          {flags && flags.length > 0 ? (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {flags.map((flag, idx) => {
                const label =
                  typeof flag === "string"
                    ? flag
                    : `Pág. ${flag.page_number ?? "?"} · ${flag.matched_rule ?? "regla"}`;
                return (
                  <span
                    key={`${label}-${idx}`}
                    className="inline-flex items-center rounded border border-red-300 bg-white/80 px-2 py-0.5 font-mono text-[11px] text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200"
                  >
                    {label}
                  </span>
                );
              })}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}

export function FindingItemCard({
  finding,
  onJumpToPage,
}: {
  finding: DocumentFinding;
  onJumpToPage?: (pageNumber: number) => void;
}) {
  const isBlocker = finding.severity.toLowerCase() === "blocker";
  const isWarning = finding.severity.toLowerCase() === "warning";

  return (
    <li
      className={cn(
        "rounded-lg border p-3 space-y-2 text-xs",
        isBlocker
          ? "border-red-200 bg-red-50/40 dark:border-red-900/70 dark:bg-red-950/20"
          : isWarning
            ? "border-amber-200 bg-amber-50/30 dark:border-amber-900/70 dark:bg-amber-950/20"
            : "border-border bg-canvas/50"
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <FindingSeverityBadge severity={finding.severity} />
          <span className="font-semibold text-ink">
            {finding.finding_type.replace(/_/g, " ")}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="font-mono text-[11px] text-muted">{finding.matched_rule}</span>
          {onJumpToPage ? (
            <button
              type="button"
              onClick={() => onJumpToPage(finding.page_number)}
              className="inline-flex items-center rounded-md border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700 hover:bg-blue-100 tabular-nums dark:border-blue-800 dark:bg-blue-950/60 dark:text-blue-300 dark:hover:bg-blue-900/60"
              title={`Ir a página ${finding.page_number}`}
            >
              Pág. {finding.page_number}
            </button>
          ) : (
            <Badge variant="neutral" className="tabular-nums">
              Pág. {finding.page_number}
            </Badge>
          )}
        </div>
      </div>
      <blockquote className="rounded border-l-2 border-slate-300 bg-surface/80 px-2.5 py-1.5 text-ink/90 leading-relaxed dark:border-slate-700">
        “{finding.snippet}”
      </blockquote>
    </li>
  );
}

function renderStructuredValue(val: string | string[] | null | undefined) {
  if (val === null || val === undefined) {
    return <p className="text-xs text-muted">No especificado en el análisis.</p>;
  }
  if (Array.isArray(val)) {
    if (val.length === 0) {
      return <p className="text-xs text-muted">Sin elementos detectados.</p>;
    }
    return (
      <ul className="list-disc space-y-1 pl-4 text-xs text-ink/90 leading-relaxed">
        {val.map((item, idx) => (
          <li key={idx}>{item}</li>
        ))}
      </ul>
    );
  }
  const trimmed = String(val).trim();
  if (!trimmed) {
    return <p className="text-xs text-muted">No especificado en el análisis.</p>;
  }
  return <p className="whitespace-pre-line text-xs text-ink/90 leading-relaxed">{trimmed}</p>;
}

const STRUCTURED_SECTIONS: Array<{
  key: keyof AiAnalysis["structured_result"];
  label: string;
  tone?: "default" | "danger" | "warning" | "positive";
}> = [
  { key: "que_solicitan", label: "1. Qué solicitan" },
  { key: "que_entregar", label: "2. Qué hay que entregar" },
  { key: "requisitos_obligatorios", label: "3. Requisitos obligatorios" },
  { key: "cuanto_invertir", label: "4. Cuánto invertir / Capital" },
  { key: "cuanto_ganar", label: "5. Cuánto se puede ganar" },
  { key: "tiempo_estimado", label: "6. Tiempo y plazos estimados" },
  { key: "informacion_faltante", label: "7. Información faltante", tone: "warning" },
  { key: "por_que_interesa", label: "8. Por qué interesa", tone: "positive" },
  { key: "que_impide_participar", label: "9. Qué impide participar", tone: "danger" },
  { key: "riesgos_detectados", label: "Riesgos detectados", tone: "warning" },
];

export function AiAnalysisResultCard({ analysis }: { analysis: AiAnalysis }) {
  const sr = analysis.structured_result;

  return (
    <Card className="p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
        <div className="flex items-center gap-2">
          <Bot className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-semibold text-ink">
            Resumen estructurado e IA ({analysis.analysis_mode === "ollama" ? "IA Local Ollama" : "Motor determinístico"})
          </h3>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          {analysis.model_name ? (
            <Badge variant="blue" className="font-mono">
              {analysis.model_name}
            </Badge>
          ) : null}
          <Badge variant="neutral" className="tabular-nums">
            Confianza: {Math.round((analysis.confidence ?? 0) * 100)}%
          </Badge>
          <span className="text-muted tabular-nums">{formatDateCL(analysis.created_at)}</span>
        </div>
      </div>

      {analysis.injection_detected ? (
        <PromptInjectionAlert flags={analysis.injection_flags} compact />
      ) : null}

      {sr.resumen_ejecutivo ? (
        <div className="rounded-lg border border-blue-200 bg-blue-50/50 p-3.5 text-xs dark:border-blue-900 dark:bg-blue-950/25">
          <p className="font-semibold text-blue-950 dark:text-blue-200 mb-1">Resumen ejecutivo</p>
          <p className="whitespace-pre-line text-ink/90 leading-relaxed">{sr.resumen_ejecutivo}</p>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {STRUCTURED_SECTIONS.map((sec) => {
          const borderClass =
            sec.tone === "danger"
              ? "border-red-200 bg-red-50/30 dark:border-red-900/60 dark:bg-red-950/15"
              : sec.tone === "warning"
                ? "border-amber-200 bg-amber-50/30 dark:border-amber-900/60 dark:bg-amber-950/15"
                : sec.tone === "positive"
                  ? "border-emerald-200 bg-emerald-50/30 dark:border-emerald-900/60 dark:bg-emerald-950/15"
                  : "border-border bg-canvas/50";
          return (
            <div key={sec.key} className={cn("rounded-lg border p-3 space-y-1.5", borderClass)}>
              <h4 className="text-xs font-semibold text-ink">{sec.label}</h4>
              {renderStructuredValue(sr[sec.key])}
            </div>
          );
        })}
      </div>

      {analysis.evidences && analysis.evidences.length > 0 ? (
        <div className="space-y-2 border-t border-border pt-3">
          <h4 className="flex items-center gap-1.5 text-xs font-semibold text-ink">
            <FileWarning className="h-3.5 w-3.5 text-blue-600" />
            Evidencias citadas ({analysis.evidences.length})
          </h4>
          <ul className="space-y-2 text-xs">
            {analysis.evidences.map((ev, idx) => (
              <li
                key={idx}
                className="rounded-lg border border-border bg-canvas/50 px-3 py-2 space-y-1"
              >
                <div className="flex items-center justify-between gap-2 text-[11px] text-muted">
                  <span className="font-medium text-ink">
                    {ev.source || (ev.finding_type ? ev.finding_type.replace(/_/g, " ") : "Evidencia")}
                  </span>
                  {ev.page_number !== null && ev.page_number !== undefined ? (
                    <Badge variant="neutral" className="tabular-nums">
                      Pág. {ev.page_number}
                    </Badge>
                  ) : null}
                </div>
                <p className="text-ink/90 leading-relaxed">“{ev.snippet}”</p>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </Card>
  );
}
