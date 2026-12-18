import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bot,
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Database,
  Download,
  Loader2,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldCheck,
  Trash2,
} from "lucide-react";

import { api } from "@/services/api";
import type { BackupRestoreResponse } from "@/types/api";
import { formatBytes, formatDateCL } from "@/utils/format";
import { Badge, Button, Card, Input, Skeleton, cn } from "@/components/ui/primitives";

function formatVramMb(mb: number | null | undefined): string {
  if (mb === null || mb === undefined) return "—";
  if (mb >= 1024) {
    return `${(mb / 1024).toFixed(1)} GB (${mb} MB)`;
  }
  return `${mb} MB`;
}

export function AiAndBackupsTab() {
  const queryClient = useQueryClient();

  const aiStatusQuery = useQuery({
    queryKey: ["ai-status"],
    queryFn: api.getAiStatus,
  });

  const backupsQuery = useQuery({
    queryKey: ["backups"],
    queryFn: api.listBackups,
  });

  const [aiEnabled, setAiEnabled] = useState(false);
  const [ollamaBaseUrl, setOllamaBaseUrl] = useState("http://127.0.0.1:11434");
  const [ollamaModel, setOllamaModel] = useState("qwen2.5:7b-instruct-q4_K_M");
  const [copiedCommand, setCopiedCommand] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [confirmRestoreFilename, setConfirmRestoreFilename] = useState<string | null>(null);
  const [confirmDeleteFilename, setConfirmDeleteFilename] = useState<string | null>(null);
  const [restoreResult, setRestoreResult] = useState<BackupRestoreResponse | null>(null);

  useEffect(() => {
    const data = aiStatusQuery.data;
    if (!data) return;
    setAiEnabled(data.ai_enabled);
    setOllamaBaseUrl(data.ollama_base_url || "http://127.0.0.1:11434");
    setOllamaModel(data.ollama_model || "");
  }, [aiStatusQuery.data]);

  const showNotice = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 4000);
  };

  const updateAiMutation = useMutation({
    mutationFn: () =>
      api.updateAiConfig({
        ai_enabled: aiEnabled,
        ollama_base_url: ollamaBaseUrl.trim() || "http://127.0.0.1:11434",
        ollama_model: ollamaModel.trim(),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["ai-status"], updated);
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      showNotice("Configuración de IA local guardada correctamente.");
    },
  });

  const createBackupMutation = useMutation({
    mutationFn: api.createBackup,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["backups"] });
      showNotice(`Respaldo creado: ${created.filename}`);
    },
  });

  const restoreBackupMutation = useMutation({
    mutationFn: (filename: string) => api.restoreBackup(filename),
    onSuccess: (res) => {
      setConfirmRestoreFilename(null);
      setRestoreResult(res);
      queryClient.invalidateQueries({ queryKey: ["backups"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.invalidateQueries({ queryKey: ["proposals"] });
    },
  });

  const deleteBackupMutation = useMutation({
    mutationFn: (filename: string) => api.deleteBackup(filename),
    onSuccess: (_res, filename) => {
      setConfirmDeleteFilename(null);
      queryClient.invalidateQueries({ queryKey: ["backups"] });
      showNotice(`Respaldo eliminado: ${filename}`);
    },
  });

  const handleAiSubmit = (e: FormEvent) => {
    e.preventDefault();
    updateAiMutation.mutate();
  };

  const copyCommand = async (cmd: string) => {
    try {
      await navigator.clipboard.writeText(cmd);
      setCopiedCommand(cmd);
      setTimeout(() => setCopiedCommand(null), 1800);
    } catch {
      // ignore clipboard errors in headless environments
    }
  };

  const ai = aiStatusQuery.data;

  return (
    <div className="space-y-6">
      {notice ? (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {notice}
        </div>
      ) : null}

      {/* Tarjeta 1: IA Local (Ollama + GPU) */}
      <Card className="p-5 space-y-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-2.5">
            <Bot className="mt-0.5 h-5 w-5 text-blue-600" />
            <div>
              <h2 className="text-sm font-semibold text-ink">
                IA Local opcional (Ollama + aceleración GPU)
              </h2>
              <p className="text-xs text-muted mt-0.5">
                Todo el procesamiento es 100% local. Si Ollama está apagado o desactivado, OportunIA
                continúa operando con su motor determinístico y plantillas seguras.
              </p>
            </div>
          </div>

          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => aiStatusQuery.refetch()}
            disabled={aiStatusQuery.isFetching}
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", aiStatusQuery.isFetching && "animate-spin")}
            />
            Verificar estado
          </Button>
        </div>

        {aiStatusQuery.isLoading ? (
          <Skeleton className="h-40 w-full" />
        ) : aiStatusQuery.isError || !ai ? (
          <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
            No se pudo consultar el estado de IA local:{" "}
            {aiStatusQuery.error instanceof Error ? aiStatusQuery.error.message : "Error desconocido"}
          </div>
        ) : (
          <>
            {/* Hardware y estado de servicios */}
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3 text-xs">
              <div className="rounded-lg border border-border bg-canvas/60 p-3.5 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 font-semibold text-ink">
                    <Cpu className="h-3.5 w-3.5 text-blue-600" />
                    GPU / VRAM detectada
                  </span>
                  <Badge variant={ai.gpu?.available ? "green" : "neutral"}>
                    {ai.gpu?.available ? "Detectada" : "No detectada"}
                  </Badge>
                </div>
                <p className="font-medium text-ink">{ai.gpu?.name || "Solo CPU / sin GPU NVIDIA"}</p>
                <p className="text-[11px] text-muted tabular-nums">
                  Total: {formatVramMb(ai.gpu?.memory_total_mb)} · Libre: {formatVramMb(ai.gpu?.memory_free_mb)}
                </p>
              </div>

              <div className="rounded-lg border border-border bg-canvas/60 p-3.5 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink">Servicio Ollama</span>
                  <Badge variant={ai.ollama_reachable ? "green" : "amber"}>
                    {ai.ollama_reachable ? "Conectado" : "Sin conexión"}
                  </Badge>
                </div>
                <p className="font-mono text-[11px] text-muted truncate">{ai.ollama_base_url}</p>
                <p className="text-[11px] text-muted tabular-nums">
                  Modelos instalados: {ai.installed_models.length}
                </p>
              </div>

              <div className="rounded-lg border border-border bg-canvas/60 p-3.5 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink">OCR Tesseract</span>
                  <Badge variant={ai.tesseract_available ? "green" : "amber"}>
                    {ai.tesseract_available ? "Instalado" : "No detectado"}
                  </Badge>
                </div>
                <p className="text-[11px] text-muted">
                  Respaldo OCR para PDFs escaneados sin capa de texto digital.
                </p>
              </div>
            </div>

            {ai.ollama_error ? (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-200">
                Detalle Ollama: {ai.ollama_error}
              </div>
            ) : null}

            {/* Formulario configuración AI_ENABLED, URL y modelo */}
            <form
              onSubmit={handleAiSubmit}
              className="space-y-4 rounded-xl border border-border bg-canvas/40 p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <label className="flex items-center gap-2.5 text-xs font-semibold text-ink cursor-pointer">
                  <input
                    type="checkbox"
                    checked={aiEnabled}
                    onChange={(e) => setAiEnabled(e.target.checked)}
                  />
                  Habilitar IA Local (AI_ENABLED)
                </label>
                <Badge variant={aiEnabled ? "green" : "neutral"}>
                  {aiEnabled ? "AI_ENABLED = true" : "AI_ENABLED = false"}
                </Badge>
              </div>

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-muted">
                    URL de Ollama (solo localhost)
                  </label>
                  <Input
                    value={ollamaBaseUrl}
                    onChange={(e) => setOllamaBaseUrl(e.target.value)}
                    placeholder="http://127.0.0.1:11434"
                    className="font-mono text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-muted">
                    Modelo seleccionado
                  </label>
                  <Input
                    value={ollamaModel}
                    onChange={(e) => setOllamaModel(e.target.value)}
                    placeholder="qwen2.5:7b-instruct-q4_K_M"
                    className="font-mono text-xs"
                  />
                </div>
              </div>

              {ai.installed_models.length > 0 ? (
                <div className="space-y-1.5">
                  <span className="block text-[11px] font-medium text-muted">
                    Modelos instalados en Ollama (clic para seleccionar):
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {ai.installed_models.map((modelName) => (
                      <button
                        key={modelName}
                        type="button"
                        onClick={() => setOllamaModel(modelName)}
                        className={cn(
                          "rounded-md border px-2 py-1 font-mono text-[11px] transition-colors",
                          ollamaModel === modelName
                            ? "border-blue-600 bg-blue-600 text-white"
                            : "border-border bg-surface text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
                        )}
                      >
                        {modelName}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}

              {updateAiMutation.isError ? (
                <p className="text-xs text-red-600">{updateAiMutation.error.message}</p>
              ) : null}

              <div className="flex justify-end">
                <Button type="submit" size="sm" disabled={updateAiMutation.isPending}>
                  <Save className="h-3.5 w-3.5" />
                  {updateAiMutation.isPending ? "Guardando..." : "Guardar configuración IA"}
                </Button>
              </div>
            </form>

            {/* Modelos sugeridos con comando manual ollama pull */}
            <div className="space-y-3 border-t border-border pt-4">
              <div>
                <h3 className="text-xs font-semibold text-ink">
                  Modelos sugeridos para 8 GB VRAM (descarga manual)
                </h3>
                <p className="text-[11px] text-muted mt-0.5">
                  OportunIA nunca descarga modelos automáticamente. Copia el comando manual y
                  ejecútalo en tu terminal cuando desees instalar uno.
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {ai.recommended_models.map((model) => {
                  const isInstalled = ai.installed_models.some(
                    (inst) => inst === model.name || inst.startsWith(`${model.name}:`)
                  );
                  const isCopied = copiedCommand === model.pull_command;
                  return (
                    <div
                      key={model.name}
                      className="rounded-lg border border-border bg-canvas/50 p-3.5 space-y-2 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-ink">{model.name}</span>
                        <div className="flex items-center gap-1.5 tabular-nums">
                          <Badge variant="blue">{model.vram_gb} GB VRAM</Badge>
                          {isInstalled || model.installed ? <Badge variant="green">Instalado</Badge> : null}
                        </div>
                      </div>
                      <p className="text-muted leading-relaxed">{model.description}</p>
                      <div className="flex items-center justify-between gap-2 rounded-md border border-border bg-surface px-2.5 py-1.5">
                        <code className="font-mono text-[11px] text-ink truncate">
                          {model.pull_command}
                        </code>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            type="button"
                            onClick={() => setOllamaModel(model.name)}
                            className="rounded px-2 py-0.5 text-[11px] font-medium text-blue-600 hover:bg-blue-50 dark:text-blue-400 dark:hover:bg-blue-950/50"
                          >
                            Usar
                          </button>
                          <button
                            type="button"
                            onClick={() => copyCommand(model.pull_command)}
                            className="inline-flex items-center gap-1 rounded border border-border px-2 py-0.5 text-[11px] font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
                          >
                            {isCopied ? (
                              <>
                                <Check className="h-3 w-3 text-emerald-600" />
                                Copiado
                              </>
                            ) : (
                              <>
                                <Copy className="h-3 w-3" />
                                Copiar
                              </>
                            )}
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </>
        )}
      </Card>

      {/* Tarjeta 2: Respaldos SQLite */}
      <Card className="p-5 space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2.5">
            <Database className="mt-0.5 h-5 w-5 text-blue-600" />
            <div>
              <h2 className="text-sm font-semibold text-ink">
                Respaldos locales de base de datos SQLite
              </h2>
              <p className="text-xs text-muted mt-0.5">
                Genera copias locales verificadas con SHA-256. Al restaurar se crea automáticamente
                un respaldo preventivo de seguridad antes de reemplazar los datos activos.
              </p>
            </div>
          </div>

          <Button
            type="button"
            size="sm"
            onClick={() => createBackupMutation.mutate()}
            disabled={createBackupMutation.isPending}
          >
            {createBackupMutation.isPending ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Creando respaldo...
              </>
            ) : (
              <>
                <Database className="h-3.5 w-3.5" />
                Crear respaldo ahora
              </>
            )}
          </Button>
        </div>

        {createBackupMutation.isError ? (
          <p className="text-xs text-red-600">{createBackupMutation.error.message}</p>
        ) : null}

        {restoreBackupMutation.isError ? (
          <p className="text-xs text-red-600">{restoreBackupMutation.error.message}</p>
        ) : null}

        {restoreResult ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
              <div>
                <span className="font-semibold">Base restaurada desde {restoreResult.restored_filename}.</span>{" "}
                {restoreResult.pre_restore_backup ? (
                  <span>Respaldo preventivo: {restoreResult.pre_restore_backup}.</span>
                ) : null}
              </div>
            </div>
            <Badge variant={restoreResult.integrity_check === "ok" ? "green" : "red"}>
              {restoreResult.integrity_check === "ok" ? "Integridad OK" : `Integridad: ${restoreResult.integrity_check}`}
            </Badge>
          </div>
        ) : null}

        {confirmRestoreFilename ? (
          <div
            role="alertdialog"
            aria-label="Confirmar restauración de respaldo"
            className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100 space-y-3"
          >
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
              <div className="space-y-1">
                <p className="font-semibold">
                  ¿Confirmas restaurar la base de datos desde{" "}
                  <code className="font-mono">{confirmRestoreFilename}</code>?
                </p>
                <p className="text-amber-900/90 dark:text-amber-200/90">
                  Esta acción reemplazará la base de datos activa. El sistema creará primero un
                  respaldo preventivo del estado actual.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap justify-end gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setConfirmRestoreFilename(null)}
                disabled={restoreBackupMutation.isPending}
              >
                Cancelar
              </Button>
              <Button
                type="button"
                size="sm"
                variant="danger"
                onClick={() => restoreBackupMutation.mutate(confirmRestoreFilename)}
                disabled={restoreBackupMutation.isPending}
              >
                <RotateCcw className="h-3.5 w-3.5" />
                {restoreBackupMutation.isPending ? "Restaurando..." : "Sí, restaurar respaldo"}
              </Button>
            </div>
          </div>
        ) : null}

        {backupsQuery.isLoading ? (
          <Skeleton className="h-32 w-full" />
        ) : backupsQuery.isError ? (
          <p className="text-xs text-red-600">
            No se pudo cargar la lista de respaldos: {backupsQuery.error.message}
          </p>
        ) : (backupsQuery.data?.length ?? 0) === 0 ? (
          <p className="rounded-lg border border-dashed border-border p-6 text-center text-xs text-muted">
            Aún no hay respaldos generados. Haz clic en «Crear respaldo ahora» para generar el
            primero.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-canvas/70 text-[11px] font-semibold text-muted">
                <tr>
                  <th className="px-3.5 py-2.5">Archivo</th>
                  <th className="px-3.5 py-2.5">Tamaño</th>
                  <th className="px-3.5 py-2.5">SHA-256</th>
                  <th className="px-3.5 py-2.5">Fecha creación</th>
                  <th className="px-3.5 py-2.5 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {backupsQuery.data!.map((backup) => (
                  <tr key={backup.filename} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="px-3.5 py-2.5 font-mono font-medium text-ink">
                      {backup.filename}
                    </td>
                    <td className="px-3.5 py-2.5 text-muted tabular-nums">
                      {formatBytes(backup.size_bytes)}
                    </td>
                    <td className="px-3.5 py-2.5 font-mono text-muted tabular-nums">
                      {backup.sha256_short}
                    </td>
                    <td className="px-3.5 py-2.5 text-muted tabular-nums">
                      {formatDateCL(backup.created_at)}
                    </td>
                    <td className="px-3.5 py-2.5">
                      <div className="flex items-center justify-end gap-1.5">
                        <a
                          href={api.getBackupDownloadUrl(backup.filename)}
                          download
                          className="inline-flex h-7 items-center gap-1 rounded-md border border-border bg-surface px-2.5 text-[11px] font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800"
                        >
                          <Download className="h-3 w-3" />
                          Descargar
                        </a>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="h-7 px-2.5 text-[11px]"
                          onClick={() => setConfirmRestoreFilename(backup.filename)}
                        >
                          <RotateCcw className="h-3 w-3" />
                          Restaurar
                        </Button>
                        {confirmDeleteFilename === backup.filename ? (
                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => deleteBackupMutation.mutate(backup.filename)}
                              disabled={deleteBackupMutation.isPending}
                              className="h-7 rounded-md bg-red-600 px-2 text-[11px] font-medium text-white hover:bg-red-700"
                            >
                              Confirmar
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteFilename(null)}
                              className="h-7 rounded-md border border-border px-2 text-[11px] text-muted"
                            >
                              Cancelar
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteFilename(backup.filename)}
                            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-muted hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                            aria-label={`Eliminar respaldo ${backup.filename}`}
                            title="Eliminar respaldo"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
