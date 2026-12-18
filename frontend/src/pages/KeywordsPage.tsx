import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Ban,
  Download,
  Plus,
  Tags,
  Trash2,
  Upload,
} from "lucide-react";

import { api } from "@/services/api";
import type { KeywordCategory, KeywordItem } from "@/types/api";
import {
  Badge,
  Button,
  Card,
  Input,
  Select,
  Skeleton,
  cn,
} from "@/components/ui/primitives";

export function KeywordsPage() {
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // New keyword form
  const [newTerm, setNewTerm] = useState("");
  const [newConceptGroup, setNewConceptGroup] = useState("general");
  const [newMatchMode, setNewMatchMode] = useState("word");
  const [newWeight, setNewWeight] = useState("1.2");

  // New exclusion form
  const [exclTerm, setExclTerm] = useState("");
  const [exclReason, setExclReason] = useState("");
  const [exclContextual, setExclContextual] = useState(true);

  const categoriesQuery = useQuery({
    queryKey: ["keyword-categories"],
    queryFn: api.listKeywordCategories,
  });

  const exclusionsQuery = useQuery({
    queryKey: ["keyword-exclusions"],
    queryFn: api.listKeywordExclusions,
  });

  const categories = categoriesQuery.data ?? [];
  const activeCategory: KeywordCategory | undefined =
    categories.find((c) => c.id === selectedCategoryId) ?? categories[0];

  const createKeywordMutation = useMutation({
    mutationFn: () =>
      api.createKeyword({
        category_id: activeCategory!.id,
        term: newTerm.trim(),
        concept_group: newConceptGroup.trim() || "general",
        match_mode: newMatchMode,
        weight: Number(newWeight) || 1.0,
      }),
    onSuccess: () => {
      setNewTerm("");
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["keyword-categories"] });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const toggleKeywordMutation = useMutation({
    mutationFn: (kw: KeywordItem) =>
      api.updateKeyword(kw.id, { is_active: !kw.is_active }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["keyword-categories"] });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const deleteKeywordMutation = useMutation({
    mutationFn: (id: number) => api.deleteKeyword(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["keyword-categories"] });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const createExclusionMutation = useMutation({
    mutationFn: () =>
      api.createKeywordExclusion({
        term: exclTerm.trim(),
        reason: exclReason.trim() || undefined,
        is_contextual: exclContextual,
      }),
    onSuccess: () => {
      setExclTerm("");
      setExclReason("");
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["keyword-exclusions"] });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const deleteExclusionMutation = useMutation({
    mutationFn: (id: number) => api.deleteKeywordExclusion(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["keyword-exclusions"] });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const importMutation = useMutation({
    mutationFn: (payload: unknown) => api.importKeywords(payload),
    onSuccess: (res) => {
      setNotice(
        `Importación completada${
          res?.imported_keywords !== undefined
            ? `: ${res.imported_keywords} palabras clave`
            : ""
        }.`
      );
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["keyword-categories"] });
      queryClient.invalidateQueries({ queryKey: ["keyword-exclusions"] });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const handleExport = async () => {
    try {
      const data = await api.exportKeywords();
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "oportunia-palabras-clave.json";
      a.click();
      URL.revokeObjectURL(url);
      setNotice("Diccionario exportado en formato JSON.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Error al exportar JSON.");
    }
  };

  const handleImportFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as unknown;
      importMutation.mutate(parsed);
    } catch {
      setErrorMsg("El archivo seleccionado no es un JSON válido.");
    } finally {
      e.target.value = "";
    }
  };

  const handleAddKeyword = (e: FormEvent) => {
    e.preventDefault();
    if (!activeCategory || !newTerm.trim()) return;
    createKeywordMutation.mutate();
  };

  const handleAddExclusion = (e: FormEvent) => {
    e.preventDefault();
    if (!exclTerm.trim()) return;
    createExclusionMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink">
            Motor de palabras clave y exclusiones
          </h1>
          <p className="text-sm text-muted">
            Administra las 12 categorías de servicio, grupos conceptuales, pesos y exclusiones contextuales.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={handleExport}>
            <Download className="h-3.5 w-3.5" />
            Exportar JSON
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => fileInputRef.current?.click()}
            disabled={importMutation.isPending}
          >
            <Upload className="h-3.5 w-3.5" />
            {importMutation.isPending ? "Importando..." : "Importar JSON"}
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept="application/json,.json"
            onChange={handleImportFile}
            className="hidden"
          />
        </div>
      </div>

      {notice ? (
        <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-200">
          <span>{notice}</span>
          <button type="button" className="underline" onClick={() => setNotice(null)}>
            Cerrar
          </button>
        </div>
      ) : null}

      {errorMsg ? (
        <div className="flex items-center justify-between rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
          <span>{errorMsg}</span>
          <button type="button" className="underline" onClick={() => setErrorMsg(null)}>
            Cerrar
          </button>
        </div>
      ) : null}

      {categoriesQuery.isLoading ? (
        <Skeleton className="h-80 w-full rounded-xl" />
      ) : categoriesQuery.isError ? (
        <Card className="p-6 text-sm text-red-600">{categoriesQuery.error.message}</Card>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Lista de categorías */}
          <Card className="lg:col-span-4 p-3 space-y-1">
            <p className="px-2.5 py-1.5 text-xs font-semibold text-muted">
              Categorías ({categories.length})
            </p>
            <ul className="space-y-1">
              {categories.map((cat) => {
                const selected = activeCategory?.id === cat.id;
                const activeCount = cat.keywords.filter((k) => k.is_active).length;
                return (
                  <li key={cat.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedCategoryId(cat.id)}
                      className={cn(
                        "w-full rounded-lg px-3 py-2 text-left text-xs transition-colors flex items-center justify-between gap-2",
                        selected
                          ? "bg-blue-50 text-blue-800 dark:bg-blue-950/60 dark:text-blue-200"
                          : "hover:bg-slate-100 dark:hover:bg-slate-800/60 text-ink"
                      )}
                    >
                      <span className="font-medium truncate">{cat.name}</span>
                      <span className="shrink-0 font-mono text-[11px] text-muted tabular-nums">
                        {activeCount}/{cat.keywords.length}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </Card>

          {/* Detalle y palabras clave de la categoría seleccionada */}
          <div className="lg:col-span-8 space-y-6">
            {activeCategory ? (
              <Card className="p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <Tags className="h-4 w-4 text-blue-600" />
                      <h2 className="text-base font-semibold text-ink">
                        {activeCategory.name}
                      </h2>
                    </div>
                    {activeCategory.description ? (
                      <p className="mt-1 text-xs text-muted">{activeCategory.description}</p>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant={activeCategory.is_service_category ? "green" : "amber"}>
                      {activeCategory.is_service_category ? "Servicio puro" : "Incluye bienes"}
                    </Badge>
                    {activeCategory.requires_merchandise ? (
                      <Badge variant="red">Requiere mercadería</Badge>
                    ) : null}
                    <Badge variant="neutral" className="tabular-nums">
                      Peso base: {activeCategory.default_weight}
                    </Badge>
                  </div>
                </div>

                <form
                  onSubmit={handleAddKeyword}
                  className="grid grid-cols-1 gap-2 sm:grid-cols-12"
                >
                  <div className="sm:col-span-4">
                    <Input
                      value={newTerm}
                      onChange={(e) => setNewTerm(e.target.value)}
                      placeholder="Nuevo término o frase..."
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <Input
                      value={newConceptGroup}
                      onChange={(e) => setNewConceptGroup(e.target.value)}
                      placeholder="Grupo conceptual"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <Select
                      value={newMatchMode}
                      onChange={(e) => setNewMatchMode(e.target.value)}
                    >
                      <option value="word">Palabra</option>
                      <option value="exact">Exacta</option>
                      <option value="partial">Parcial</option>
                    </Select>
                  </div>
                  <div className="sm:col-span-1">
                    <Input
                      type="number"
                      step="0.1"
                      min="0.1"
                      max="5"
                      className="tabular-nums"
                      value={newWeight}
                      onChange={(e) => setNewWeight(e.target.value)}
                      title="Peso"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <Button
                      type="submit"
                      size="md"
                      className="w-full"
                      disabled={createKeywordMutation.isPending || !newTerm.trim()}
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Agregar
                    </Button>
                  </div>
                </form>

                <div className="overflow-x-auto rounded-lg border border-border">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-canvas/70 text-[11px] font-semibold text-muted">
                      <tr>
                        <th className="px-3 py-2">Término</th>
                        <th className="px-3 py-2">Grupo conceptual</th>
                        <th className="px-3 py-2">Modo</th>
                        <th className="px-3 py-2">Peso</th>
                        <th className="px-3 py-2">Estado</th>
                        <th className="px-3 py-2 text-right">Acciones</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {activeCategory.keywords.map((kw) => (
                        <tr key={kw.id} className={cn(!kw.is_active && "opacity-55")}>
                          <td className="px-3 py-2 font-medium text-ink">{kw.term}</td>
                          <td className="px-3 py-2 font-mono text-[11px] text-muted">
                            {kw.concept_group}
                          </td>
                          <td className="px-3 py-2 text-muted">{kw.match_mode}</td>
                          <td className="px-3 py-2 font-mono tabular-nums">{kw.weight}</td>
                          <td className="px-3 py-2">
                            <button
                              type="button"
                              onClick={() => toggleKeywordMutation.mutate(kw)}
                              disabled={toggleKeywordMutation.isPending}
                              className="focus-visible:outline-none"
                            >
                              <Badge variant={kw.is_active ? "green" : "neutral"}>
                                {kw.is_active ? "Activa" : "Pausada"}
                              </Badge>
                            </button>
                          </td>
                          <td className="px-3 py-2 text-right">
                            <button
                              type="button"
                              onClick={() => deleteKeywordMutation.mutate(kw.id)}
                              disabled={deleteKeywordMutation.isPending}
                              className="rounded p-1 text-muted hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                              title="Eliminar palabra clave"
                              aria-label={`Eliminar ${kw.term}`}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            ) : null}

            {/* Exclusiones contextuales */}
            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Ban className="h-4 w-4 text-red-600" />
                  <h2 className="text-sm font-semibold text-ink">
                    Exclusiones contextuales ({exclusionsQuery.data?.length ?? 0})
                  </h2>
                </div>
              </div>
              <p className="text-xs text-muted">
                Penalizan o bloquean ruido de rubros ajenos (obra civil, ascensores, alimentación)
                sin bloquear proyectos de software sobre esos ámbitos si son contextuales.
              </p>

              <form
                onSubmit={handleAddExclusion}
                className="grid grid-cols-1 gap-2 sm:grid-cols-12 items-center"
              >
                <div className="sm:col-span-4">
                  <Input
                    value={exclTerm}
                    onChange={(e) => setExclTerm(e.target.value)}
                    placeholder="Término a excluir..."
                  />
                </div>
                <div className="sm:col-span-4">
                  <Input
                    value={exclReason}
                    onChange={(e) => setExclReason(e.target.value)}
                    placeholder="Motivo (opcional)"
                  />
                </div>
                <label className="sm:col-span-2 flex items-center gap-1.5 text-xs text-ink">
                  <input
                    type="checkbox"
                    checked={exclContextual}
                    onChange={(e) => setExclContextual(e.target.checked)}
                  />
                  Contextual
                </label>
                <div className="sm:col-span-2">
                  <Button
                    type="submit"
                    size="md"
                    className="w-full"
                    disabled={createExclusionMutation.isPending || !exclTerm.trim()}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Agregar
                  </Button>
                </div>
              </form>

              {exclusionsQuery.data && exclusionsQuery.data.length > 0 ? (
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {exclusionsQuery.data.map((ex) => (
                    <div
                      key={ex.id}
                      className="flex items-start justify-between gap-2 rounded-lg border border-border bg-canvas/50 px-3 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className="font-semibold text-ink truncate">{ex.term}</span>
                          <Badge variant={ex.is_contextual ? "amber" : "red"}>
                            {ex.is_contextual ? "Contextual" : "Estricta"}
                          </Badge>
                        </div>
                        {ex.reason ? (
                          <p className="mt-0.5 text-[11px] text-muted truncate">{ex.reason}</p>
                        ) : null}
                      </div>
                      <button
                        type="button"
                        onClick={() => deleteExclusionMutation.mutate(ex.id)}
                        disabled={deleteExclusionMutation.isPending}
                        className="rounded p-1 text-muted hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                        title="Eliminar exclusión"
                        aria-label={`Eliminar exclusión ${ex.term}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              ) : null}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
