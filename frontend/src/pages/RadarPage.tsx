import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookmarkPlus,
  Clock,
  Coins,
  ExternalLink,
  Eye,
  Filter,
  LayoutGrid,
  List,
  Search,
  Trash2,
} from "lucide-react";

import { api } from "@/services/api";
import type { SavedSearch } from "@/types/api";
import {
  CATEGORY_LABELS,
  CHILE_REGIONS,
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
  FavoriteButton,
  Input,
  ScorePill,
  Select,
  Skeleton,
  cn,
} from "@/components/ui/primitives";
import { OpportunityDrawer } from "@/components/opportunities/OpportunityDrawer";

function extractSavedFilters(item: SavedSearch): Record<string, string> {
  if (item.filters && typeof item.filters === "object") {
    return item.filters;
  }
  if (item.filters_json) {
    try {
      return JSON.parse(item.filters_json) as Record<string, string>;
    } catch {
      return {};
    }
  }
  return {};
}

export function RadarPage({
  forcedMechanism,
  initialCapitalZeroOnly = false,
  pageTitle = "Radar de oportunidades",
  pageDescription = "Búsqueda combinada con motor de compatibilidad, liquidez Capital $0 y filtros guardados.",
}: {
  forcedMechanism?: "compra_agil" | "licitacion";
  initialCapitalZeroOnly?: boolean;
  pageTitle?: string;
  pageDescription?: string;
}) {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const [viewMode, setViewMode] = useState<"table" | "cards">("table");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [newSearchName, setNewSearchName] = useState("");
  const [showSaveForm, setShowSaveForm] = useState(false);

  const [q, setQ] = useState(searchParams.get("q") || "");
  const [mechanism, setMechanism] = useState(
    forcedMechanism || searchParams.get("mechanism") || ""
  );
  const [status, setStatus] = useState(searchParams.get("status") || "");
  const [regionCode, setRegionCode] = useState(searchParams.get("region_code") || "");
  const [callNumber, setCallNumber] = useState(searchParams.get("call_number") || "");
  const [closingHours, setClosingHours] = useState(
    searchParams.get("closing_within_hours") || ""
  );
  const [capitalZeroOnly, setCapitalZeroOnly] = useState<boolean>(
    initialCapitalZeroOnly || searchParams.get("capital_zero_only") === "true"
  );
  const [capitalStatus, setCapitalStatus] = useState(
    searchParams.get("capital_status") || ""
  );
  const [category, setCategory] = useState(searchParams.get("category") || "");
  const [eligibilityStatus, setEligibilityStatus] = useState(
    searchParams.get("eligibility_status") || ""
  );
  const [modality, setModality] = useState(searchParams.get("modality") || "");
  const [minScore, setMinScore] = useState(searchParams.get("min_score") || "");
  const [hideIrrelevant, setHideIrrelevant] = useState<boolean>(
    searchParams.get("hide_irrelevant") !== "false"
  );
  const [sortBy, setSortBy] = useState(searchParams.get("sort_by") || "score_desc");
  const [page, setPage] = useState(Number(searchParams.get("page") || 1));

  useEffect(() => {
    const paramQ = searchParams.get("q");
    if (paramQ !== null) setQ(paramQ);
    const paramClosing = searchParams.get("closing_within_hours");
    if (paramClosing !== null) setClosingHours(paramClosing);
    const paramSort = searchParams.get("sort_by");
    if (paramSort !== null) setSortBy(paramSort);
    if (forcedMechanism) {
      setMechanism(forcedMechanism);
    }
  }, [forcedMechanism, searchParams]);

  useEffect(() => {
    if (initialCapitalZeroOnly) {
      setCapitalZeroOnly(true);
    }
  }, [initialCapitalZeroOnly]);

  const query = useQuery({
    queryKey: [
      "opportunities",
      {
        q,
        mechanism,
        status,
        regionCode,
        callNumber,
        closingHours,
        capitalZeroOnly,
        capitalStatus,
        category,
        eligibilityStatus,
        modality,
        minScore,
        hideIrrelevant,
        sortBy,
        page,
      },
    ],
    queryFn: () =>
      api.listOpportunities({
        q,
        mechanism,
        status,
        region_code: regionCode,
        call_number: callNumber,
        closing_within_hours: closingHours,
        capital_zero_only: capitalZeroOnly ? "true" : undefined,
        capital_status: capitalStatus,
        category,
        eligibility_status: eligibilityStatus,
        modality,
        min_score: minScore,
        hide_irrelevant: hideIrrelevant ? "true" : undefined,
        sort_by: sortBy,
        page,
        page_size: 20,
      }),
  });

  const savedSearchesQuery = useQuery({
    queryKey: ["saved-searches"],
    queryFn: api.listSavedSearches,
  });

  const saveSearchMutation = useMutation({
    mutationFn: (name: string) => {
      const filters: Record<string, string> = {};
      if (q) filters.q = q;
      if (mechanism) filters.mechanism = mechanism;
      if (status) filters.status = status;
      if (regionCode) filters.region_code = regionCode;
      if (callNumber) filters.call_number = callNumber;
      if (closingHours) filters.closing_within_hours = closingHours;
      if (capitalZeroOnly) filters.capital_zero_only = "true";
      if (capitalStatus) filters.capital_status = capitalStatus;
      if (category) filters.category = category;
      if (eligibilityStatus) filters.eligibility_status = eligibilityStatus;
      if (modality) filters.modality = modality;
      if (minScore) filters.min_score = minScore;
      if (hideIrrelevant) filters.hide_irrelevant = "true";
      if (sortBy) filters.sort_by = sortBy;
      return api.createSavedSearch({ name, filters });
    },
    onSuccess: () => {
      setNewSearchName("");
      setShowSaveForm(false);
      queryClient.invalidateQueries({ queryKey: ["saved-searches"] });
    },
  });

  const deleteSavedSearchMutation = useMutation({
    mutationFn: (id: number) => api.deleteSavedSearch(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["saved-searches"] });
    },
  });

  const favoriteMutation = useMutation({
    mutationFn: (id: number) => api.toggleFavorite(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["favorites"] });
    },
  });

  const applySavedSearch = (saved: SavedSearch) => {
    const f = extractSavedFilters(saved);
    setQ(f.q || "");
    if (!forcedMechanism) setMechanism(f.mechanism || "");
    setStatus(f.status || "");
    setRegionCode(f.region_code || "");
    setCallNumber(f.call_number || "");
    setClosingHours(f.closing_within_hours || "");
    setCapitalZeroOnly(f.capital_zero_only === "true");
    setCapitalStatus(f.capital_status || "");
    setCategory(f.category || "");
    setEligibilityStatus(f.eligibility_status || "");
    setModality(f.modality || "");
    setMinScore(f.min_score || "");
    setHideIrrelevant(f.hide_irrelevant === "true");
    setSortBy(f.sort_by || "score_desc");
    setPage(1);
  };

  const resetFilters = () => {
    setQ("");
    if (!forcedMechanism) setMechanism("");
    setStatus("");
    setRegionCode("");
    setCallNumber("");
    setClosingHours("");
    setCapitalZeroOnly(initialCapitalZeroOnly);
    setCapitalStatus("");
    setCategory("");
    setEligibilityStatus("");
    setModality("");
    setMinScore("");
    setHideIrrelevant(true);
    setSortBy("score_desc");
    setPage(1);
    setSearchParams({});
  };

  const handleSaveSearchSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = newSearchName.trim();
    if (!trimmed) return;
    saveSearchMutation.mutate(trimmed);
  };

  const isForMeActive = minScore === "50" && hideIrrelevant;

  const rows = query.data?.items ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink">{pageTitle}</h1>
          <p className="text-sm text-muted">{pageDescription}</p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant={viewMode === "table" ? "secondary" : "outline"}
            size="sm"
            onClick={() => setViewMode("table")}
          >
            <List className="h-3.5 w-3.5" />
            Tabla
          </Button>
          <Button
            variant={viewMode === "cards" ? "secondary" : "outline"}
            size="sm"
            onClick={() => setViewMode("cards")}
          >
            <LayoutGrid className="h-3.5 w-3.5" />
            Tarjetas
          </Button>
        </div>
      </div>

      {/* Prominent Capital $0 strict toggle */}
      <div className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-3.5 sm:flex-row sm:items-center sm:justify-between">
        <button
          type="button"
          onClick={() => {
            setCapitalZeroOnly((v) => !v);
            setPage(1);
          }}
          aria-pressed={capitalZeroOnly}
          className={cn(
            "inline-flex items-center gap-2.5 rounded-lg border px-4 py-2 text-sm font-semibold transition-colors",
            capitalZeroOnly
              ? "border-emerald-600 bg-emerald-600 text-white shadow-sm hover:bg-emerald-700"
              : "border-emerald-300 bg-emerald-50/70 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300"
          )}
        >
          <Coins className="h-4 w-4" />
          <span>Solo oportunidades que puedo ejecutar con $0</span>
          <span
            className={cn(
              "ml-1 rounded px-1.5 py-0.5 text-[11px]",
              capitalZeroOnly
                ? "bg-emerald-800/40 text-white"
                : "bg-emerald-200/70 text-emerald-900 dark:bg-emerald-900 dark:text-emerald-200"
            )}
          >
            {capitalZeroOnly ? "Activo" : "Inactivo"}
          </span>
        </button>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowSaveForm((v) => !v)}
          >
            <BookmarkPlus className="h-3.5 w-3.5" />
            Guardar búsqueda
          </Button>
          <Button size="sm" variant="ghost" onClick={resetFilters}>
            Limpiar filtros
          </Button>
        </div>
      </div>

      {/* Save search inline form + Saved searches bar */}
      {showSaveForm ? (
        <Card className="p-3.5">
          <form onSubmit={handleSaveSearchSubmit} className="flex flex-wrap items-center gap-2">
            <Input
              value={newSearchName}
              onChange={(e) => setNewSearchName(e.target.value)}
              placeholder="Nombre de la búsqueda (ej: Software remoto Capital $0)"
              className="max-w-sm"
            />
            <Button type="submit" size="sm" disabled={saveSearchMutation.isPending || !newSearchName.trim()}>
              {saveSearchMutation.isPending ? "Guardando..." : "Guardar vista actual"}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setShowSaveForm(false)}
            >
              Cancelar
            </Button>
          </form>
        </Card>
      ) : null}

      {savedSearchesQuery.data && savedSearchesQuery.data.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-medium text-muted">Búsquedas guardadas:</span>
          {savedSearchesQuery.data.map((saved) => (
            <div
              key={saved.id}
              className="inline-flex items-center overflow-hidden rounded-lg border border-border bg-surface"
            >
              <button
                type="button"
                onClick={() => applySavedSearch(saved)}
                className="px-2.5 py-1.5 font-medium text-ink hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                {saved.name}
              </button>
              <button
                type="button"
                onClick={() => deleteSavedSearchMutation.mutate(saved.id)}
                className="border-l border-border px-1.5 py-1.5 text-muted hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                title="Eliminar búsqueda guardada"
                aria-label={`Eliminar ${saved.name}`}
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      ) : null}

      {/* Quick filter chips */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-muted flex items-center gap-1">
          <Filter className="h-3.5 w-3.5" /> Filtros rápidos:
        </span>
        <Button
          size="sm"
          variant={isForMeActive ? "primary" : "outline"}
          onClick={() => {
            setPage(1);
            if (isForMeActive) {
              setMinScore("");
            } else {
              setMinScore("50");
              setHideIrrelevant(true);
            }
          }}
        >
          Para mí
        </Button>
        <Button
          size="sm"
          variant={capitalZeroOnly ? "primary" : "outline"}
          onClick={() => {
            setPage(1);
            setCapitalZeroOnly((v) => !v);
          }}
        >
          Capital $0
        </Button>
        <Button
          size="sm"
          variant={category === "desarrollo_software" ? "primary" : "outline"}
          onClick={() => {
            setPage(1);
            setCategory((c) => (c === "desarrollo_software" ? "" : "desarrollo_software"));
          }}
        >
          Desarrollo y software
        </Button>
        <Button
          size="sm"
          variant={modality === "remoto" ? "primary" : "outline"}
          onClick={() => {
            setPage(1);
            setModality((m) => (m === "remoto" ? "" : "remoto"));
          }}
        >
          Trabajo remoto
        </Button>
        <Button
          size="sm"
          variant={regionCode === "6" ? "primary" : "outline"}
          onClick={() => {
            setPage(1);
            setRegionCode((r) => (r === "6" ? "" : "6"));
          }}
        >
          Cerca de Rancagua
        </Button>
        <Button
          size="sm"
          variant={callNumber === "2" ? "primary" : "outline"}
          onClick={() => {
            setPage(1);
            if (!forcedMechanism) setMechanism("compra_agil");
            setCallNumber((c) => (c === "2" ? "" : "2"));
          }}
        >
          2° Llamado
        </Button>
        <Button
          size="sm"
          variant={closingHours === "72" ? "primary" : "outline"}
          onClick={() => {
            setPage(1);
            setClosingHours((h) => (h === "72" ? "" : "72"));
          }}
        >
          Vencen pronto
        </Button>
        <Button
          size="sm"
          variant={eligibilityStatus === "por_verificar" ? "primary" : "outline"}
          onClick={() => {
            setPage(1);
            setEligibilityStatus((s) => (s === "por_verificar" ? "" : "por_verificar"));
          }}
        >
          Requisitos por verificar
        </Button>
        <Button
          size="sm"
          variant={hideIrrelevant ? "secondary" : "outline"}
          onClick={() => {
            setPage(1);
            setHideIrrelevant((v) => !v);
          }}
        >
          Ocultar irrelevantes
        </Button>
      </div>

      {/* Panel de filtros combinables */}
      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-6">
          <div className="lg:col-span-2">
            <label className="mb-1 block text-[11px] font-medium text-muted">
              Palabra clave / código
            </label>
            <Input
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
              placeholder="Ej: software, n8n, automatización, soporte..."
            />
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">Categoría</label>
            <Select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Todas las categorías</option>
              {Object.entries(CATEGORY_LABELS).map(([slug, label]) => (
                <option key={slug} value={slug}>
                  {label}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">Capital $0</label>
            <Select
              value={capitalStatus}
              onChange={(e) => {
                setCapitalStatus(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Todos los semáforos</option>
              <option value="verde">Verde (Capital $0)</option>
              <option value="amarillo">Amarillo (Por verificar)</option>
              <option value="rojo">Rojo (Requiere capital)</option>
            </Select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">Modalidad</label>
            <Select
              value={modality}
              onChange={(e) => {
                setModality(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Todas</option>
              <option value="remoto">Remoto</option>
              <option value="presencial">Presencial</option>
              <option value="mixto">Mixto</option>
              <option value="desconocido">Por confirmar</option>
            </Select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">Ordenar por</label>
            <Select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
              <option value="score_desc">Mayor compatibilidad (Score)</option>
              <option value="closing_asc">Cierre más próximo</option>
              <option value="recent">Publicación reciente</option>
              <option value="budget_desc">Mayor presupuesto</option>
            </Select>
          </div>

          {!forcedMechanism ? (
            <div>
              <label className="mb-1 block text-[11px] font-medium text-muted">Mecanismo</label>
              <Select
                value={mechanism}
                onChange={(e) => {
                  setMechanism(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">Todos</option>
                <option value="compra_agil">Compra Ágil</option>
                <option value="licitacion">Licitaciones</option>
              </Select>
            </div>
          ) : null}

          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">Estado</label>
            <Select
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Todos</option>
              <option value="activas">Solo activas / publicadas</option>
              <option value="cerrada">Cerrada</option>
              <option value="proveedor_seleccionado">Proveedor seleccionado</option>
            </Select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">Región</label>
            <Select
              value={regionCode}
              onChange={(e) => {
                setRegionCode(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Todas las regiones</option>
              {CHILE_REGIONS.map((reg) => (
                <option key={reg.code} value={String(reg.code)}>
                  {reg.name}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">Elegibilidad</label>
            <Select
              value={eligibilityStatus}
              onChange={(e) => {
                setEligibilityStatus(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Todas</option>
              <option value="elegible">Elegible</option>
              <option value="por_verificar">Por verificar</option>
              <option value="bloqueada">Bloqueada</option>
            </Select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted">Score mínimo</label>
            <Input
              type="number"
              min={0}
              max={100}
              className="tabular-nums"
              value={minScore}
              onChange={(e) => {
                setMinScore(e.target.value);
                setPage(1);
              }}
              placeholder="Ej: 40"
            />
          </div>
        </div>
      </Card>

      {/* Resultados */}
      {query.isLoading ? (
        <Skeleton className="h-72 w-full rounded-xl" />
      ) : query.isError ? (
        <Card className="p-6 text-sm text-red-600">{query.error.message}</Card>
      ) : rows.length === 0 ? (
        <EmptyState
          icon={<Search className="h-5 w-5" />}
          title="No se encontraron oportunidades con estos criterios"
          description="Prueba ajustando los filtros de Capital $0, categoría o ejecutando una sincronización."
          action={
            <Button variant="outline" size="sm" onClick={resetFilters}>
              Restablecer filtros
            </Button>
          }
        />
      ) : viewMode === "table" ? (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-canvas/70 text-[11px] font-semibold text-muted">
                <tr>
                  <th className="px-4 py-2.5">Score</th>
                  <th className="px-4 py-2.5">Proceso / Categoría</th>
                  <th className="px-4 py-2.5">Capital $0</th>
                  <th className="px-4 py-2.5">Elegibilidad</th>
                  <th className="px-4 py-2.5">Mecanismo / Región</th>
                  <th className="px-4 py-2.5">Presupuesto</th>
                  <th className="px-4 py-2.5">Cierre</th>
                  <th className="px-4 py-2.5 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((opp) => (
                  <tr
                    key={opp.id}
                    className="hover:bg-slate-50/80 dark:hover:bg-slate-800/40"
                  >
                    <td className="px-4 py-3 whitespace-nowrap">
                      <ScorePill score={opp.analysis?.total_score} />
                    </td>
                    <td className="px-4 py-3 max-w-sm">
                      <Link
                        to={`/oportunidades/${opp.id}`}
                        className="font-semibold text-ink hover:text-blue-600 line-clamp-2"
                      >
                        {opp.title}
                      </Link>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                        <span className="font-mono tabular-nums">{opp.external_code}</span>
                        <span>· {opp.buyer_name || "Organismo sin nombre"}</span>
                        {opp.analysis?.primary_category ? (
                          <Badge variant="neutral" className="text-[10px]">
                            {formatCategoryLabel(opp.analysis.primary_category)}
                          </Badge>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <CapitalStatusBadge status={opp.analysis?.capital_status} />
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <EligibilityBadge status={opp.analysis?.eligibility_status} />
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div className="flex flex-col gap-1 items-start">
                        <Badge variant={opp.mechanism === "compra_agil" ? "blue" : "neutral"}>
                          {opp.mechanism === "compra_agil"
                            ? "Compra Ágil"
                            : `Licitación ${opp.process_type ?? ""}`}
                        </Badge>
                        <span className="text-[11px] text-muted">
                          {opp.region_name || "Sin región"} ·{" "}
                          {formatModalityLabel(opp.analysis?.modality)}
                        </span>
                        {opp.mechanism === "compra_agil" ? (
                          <span className="text-[11px] text-muted">
                            {formatCallLabel(opp.mechanism, opp.call_number)}
                          </span>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap font-medium text-ink tabular-nums">
                      {formatCLP(opp.budget_amount_clp ?? opp.budget_amount, opp.currency || "CLP")}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap tabular-nums">
                      <span className="inline-flex items-center gap-1 font-medium text-ink">
                        <Clock className="h-3 w-3 text-muted" />
                        {formatRemainingTime(opp.closing_at)}
                      </span>
                      <span className="block text-[11px] text-muted">
                        {formatDateCL(opp.closing_at)}
                      </span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <FavoriteButton
                          isFavorite={opp.is_favorite}
                          onToggle={() => favoriteMutation.mutate(opp.id)}
                          disabled={favoriteMutation.isPending}
                        />
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setSelectedId(opp.id)}
                          title="Vista rápida"
                          aria-label="Vista rápida"
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </Button>
                        <a
                          href={opp.official_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex h-8 items-center rounded-lg border border-border px-2.5 text-muted hover:text-blue-600"
                          title="Abrir publicación oficial"
                          aria-label="Abrir publicación oficial"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((opp) => (
            <Card key={opp.id} className="p-4 flex flex-col justify-between gap-4">
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <ScorePill score={opp.analysis?.total_score} />
                    <CapitalStatusBadge status={opp.analysis?.capital_status} />
                    <EligibilityBadge status={opp.analysis?.eligibility_status} />
                  </div>
                  <FavoriteButton
                    isFavorite={opp.is_favorite}
                    onToggle={() => favoriteMutation.mutate(opp.id)}
                    disabled={favoriteMutation.isPending}
                  />
                </div>
                <Link
                  to={`/oportunidades/${opp.id}`}
                  className="block text-sm font-semibold text-ink hover:text-blue-600 line-clamp-2"
                >
                  {opp.title}
                </Link>
                <p className="text-xs text-muted">
                  {opp.buyer_name || "Organismo sin nombre"} · {opp.region_name || "Sin región"} ·{" "}
                  {formatModalityLabel(opp.analysis?.modality)}
                </p>
                {opp.analysis?.explanation_summary ? (
                  <p className="text-xs text-ink/80 line-clamp-2">
                    {opp.analysis.explanation_summary}
                  </p>
                ) : null}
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
                    <span className="font-semibold text-ink">
                      {formatRemainingTime(opp.closing_at)}
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    className="flex-1"
                    onClick={() => setSelectedId(opp.id)}
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Vista rápida
                  </Button>
                  <Link
                    to={`/oportunidades/${opp.id}`}
                    className="inline-flex h-8 flex-1 items-center justify-center rounded-lg bg-blue-600 px-3 text-xs font-medium text-white hover:bg-blue-700"
                  >
                    Ver ficha
                  </Link>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Paginación */}
      {query.data && query.data.total_pages > 1 ? (
        <div className="flex items-center justify-between text-xs text-muted tabular-nums">
          <span>
            Mostrando página {query.data.page} de {query.data.total_pages} ({query.data.total}{" "}
            resultados)
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Anterior
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={page >= query.data.total_pages}
              onClick={() => setPage((p) => p + 1)}
            >
              Siguiente
            </Button>
          </div>
        </div>
      ) : null}

      <OpportunityDrawer
        opportunityId={selectedId}
        onClose={() => setSelectedId(null)}
      />
    </div>
  );
}
