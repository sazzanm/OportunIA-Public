import { useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarDays,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  Plus,
  Square,
  Trash2,
} from "lucide-react";

import { api } from "@/services/api";
import type { CalendarEvent, CalendarEventType } from "@/types/api";
import { formatDateCL } from "@/utils/format";
import { Badge, Button, Card, EmptyState, Input, Select, Skeleton, cn } from "@/components/ui/primitives";

const EVENT_TYPE_META: Record<
  CalendarEventType,
  { label: string; chipClass: string; badgeVariant: "red" | "amber" | "blue" | "green" | "neutral" }
> = {
  closing: {
    label: "Cierre postulación",
    chipClass: "bg-red-50 text-red-700 border-red-200 dark:bg-red-950/50 dark:text-red-300 dark:border-red-800",
    badgeVariant: "red",
  },
  questions: {
    label: "Foro preguntas",
    chipClass: "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800",
    badgeVariant: "amber",
  },
  answers: {
    label: "Respuestas",
    chipClass: "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/50 dark:text-blue-300 dark:border-blue-800",
    badgeVariant: "blue",
  },
  delivery: {
    label: "Entrega",
    chipClass: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800",
    badgeVariant: "green",
  },
  payment: {
    label: "Pago esperado",
    chipClass: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800",
    badgeVariant: "green",
  },
  task: {
    label: "Tarea",
    chipClass: "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
    badgeVariant: "neutral",
  },
  accreditation: {
    label: "Acreditación MP",
    chipClass: "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800",
    badgeVariant: "amber",
  },
};

const WEEKDAYS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];

function getSantiagoDateKey(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Santiago",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(d);
  const y = parts.find((p) => p.type === "year")?.value ?? "";
  const m = parts.find((p) => p.type === "month")?.value ?? "";
  const day = parts.find((p) => p.type === "day")?.value ?? "";
  return `${y}-${m}-${day}`;
}

export function CalendarPage() {
  const queryClient = useQueryClient();
  const now = new Date();
  const [viewYear, setViewYear] = useState(now.getFullYear());
  const [viewMonth, setViewMonth] = useState(now.getMonth()); // 0-indexed
  const [selectedDayKey, setSelectedDayKey] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState<CalendarEventType | "all">("all");
  const [showTaskForm, setShowTaskForm] = useState(false);

  const [taskTitle, setTaskTitle] = useState("");
  const [taskDue, setTaskDue] = useState("");
  const [taskPriority, setTaskPriority] = useState<"baja" | "media" | "alta">("media");
  const [taskNotes, setTaskNotes] = useState("");

  const eventsQuery = useQuery({
    queryKey: ["calendar-events"],
    queryFn: api.listCalendarEvents,
  });

  const tasksQuery = useQuery({
    queryKey: ["tasks"],
    queryFn: api.listTasks,
  });

  const createTaskMutation = useMutation({
    mutationFn: api.createTask,
    onSuccess: () => {
      setTaskTitle("");
      setTaskDue("");
      setTaskPriority("media");
      setTaskNotes("");
      setShowTaskForm(false);
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
    },
  });

  const toggleTaskMutation = useMutation({
    mutationFn: (payload: { id: number; is_completed: boolean }) =>
      api.updateTask(payload.id, { is_completed: payload.is_completed }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
    },
  });

  const deleteTaskMutation = useMutation({
    mutationFn: api.deleteTask,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
    },
  });

  const events = eventsQuery.data ?? [];
  const tasks = tasksQuery.data ?? [];

  const filteredEvents = useMemo(() => {
    return events
      .filter((ev) => (typeFilter === "all" ? true : ev.event_type === typeFilter))
      .sort((a, b) => new Date(a.start_at).getTime() - new Date(b.start_at).getTime());
  }, [events, typeFilter]);

  const eventsByDay = useMemo(() => {
    const map = new Map<string, CalendarEvent[]>();
    for (const ev of filteredEvents) {
      const key = getSantiagoDateKey(ev.start_at);
      if (!key) continue;
      const list = map.get(key) ?? [];
      list.push(ev);
      map.set(key, list);
    }
    return map;
  }, [filteredEvents]);

  const calendarCells = useMemo(() => {
    const firstOfMonth = new Date(viewYear, viewMonth, 1);
    const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
    const startOffset = (firstOfMonth.getDay() + 6) % 7; // Monday = 0
    const cells: Array<{ day: number | null; key: string | null }> = [];
    for (let i = 0; i < startOffset; i += 1) {
      cells.push({ day: null, key: null });
    }
    for (let d = 1; d <= daysInMonth; d += 1) {
      const m = String(viewMonth + 1).padStart(2, "0");
      const dayStr = String(d).padStart(2, "0");
      cells.push({ day: d, key: `${viewYear}-${m}-${dayStr}` });
    }
    return cells;
  }, [viewYear, viewMonth]);

  const agendaEvents = useMemo(() => {
    if (selectedDayKey) {
      return filteredEvents.filter((ev) => getSantiagoDateKey(ev.start_at) === selectedDayKey);
    }
    return filteredEvents;
  }, [filteredEvents, selectedDayKey]);

  const monthLabel = new Intl.DateTimeFormat("es-CL", {
    month: "long",
    year: "numeric",
  }).format(new Date(viewYear, viewMonth, 1));

  const todayKey = getSantiagoDateKey(new Date().toISOString());

  const handlePrevMonth = () => {
    if (viewMonth === 0) {
      setViewYear((y) => y - 1);
      setViewMonth(11);
    } else {
      setViewMonth((m) => m - 1);
    }
  };

  const handleNextMonth = () => {
    if (viewMonth === 11) {
      setViewYear((y) => y + 1);
      setViewMonth(0);
    } else {
      setViewMonth((m) => m + 1);
    }
  };

  const handleCreateTask = (e: FormEvent) => {
    e.preventDefault();
    if (!taskTitle.trim()) return;
    createTaskMutation.mutate({
      title: taskTitle.trim(),
      due_at: taskDue ? new Date(taskDue).toISOString() : null,
      priority: taskPriority,
      notes: taskNotes.trim() || null,
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink">
            Calendario de plazos y tareas
          </h1>
          <p className="text-sm text-muted">
            Cierres, foros de preguntas, entregas, pagos esperados, acreditación MP y tareas personales (hora Santiago).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => setShowTaskForm((v) => !v)}
          >
            <Plus className="h-4 w-4" />
            Nueva tarea
          </Button>
          <a
            href="/api/calendar/export.ics"
            download="oportunia-calendario.ics"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-3 text-xs font-medium text-ink hover:bg-slate-50 dark:hover:bg-slate-800/60"
          >
            <Download className="h-3.5 w-3.5" />
            Exportar .ics
          </a>
        </div>
      </div>

      {showTaskForm ? (
        <Card className="p-4">
          <form onSubmit={handleCreateTask} className="space-y-3">
            <h2 className="text-sm font-semibold text-ink">Nueva tarea operativa</h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs text-muted">Título</label>
                <Input
                  required
                  value={taskTitle}
                  onChange={(e) => setTaskTitle(e.target.value)}
                  placeholder="Ej: Subir cotización firmada, revisar foro..."
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Fecha y hora</label>
                <Input
                  type="datetime-local"
                  className="tabular-nums"
                  value={taskDue}
                  onChange={(e) => setTaskDue(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Prioridad</label>
                <Select
                  value={taskPriority}
                  onChange={(e) => setTaskPriority(e.target.value as "baja" | "media" | "alta")}
                >
                  <option value="baja">Baja</option>
                  <option value="media">Media</option>
                  <option value="alta">Alta</option>
                </Select>
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted">Notas</label>
              <Input
                value={taskNotes}
                onChange={(e) => setTaskNotes(e.target.value)}
                placeholder="Detalle opcional..."
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setShowTaskForm(false)}>
                Cancelar
              </Button>
              <Button type="submit" size="sm" disabled={createTaskMutation.isPending}>
                {createTaskMutation.isPending ? "Guardando..." : "Guardar tarea"}
              </Button>
            </div>
          </form>
        </Card>
      ) : null}

      {/* Event Type Filters */}
      <div className="flex flex-wrap gap-1.5">
        <button
          type="button"
          onClick={() => setTypeFilter("all")}
          className={cn(
            "rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors",
            typeFilter === "all"
              ? "bg-blue-600 text-white"
              : "border border-border bg-surface text-muted hover:text-ink"
          )}
        >
          Todos ({events.length})
        </button>
        {(Object.keys(EVENT_TYPE_META) as CalendarEventType[]).map((type) => {
          const count = events.filter((e) => e.event_type === type).length;
          return (
            <button
              key={type}
              type="button"
              onClick={() => setTypeFilter(type)}
              className={cn(
                "rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors tabular-nums",
                typeFilter === type
                  ? "bg-blue-600 text-white"
                  : "border border-border bg-surface text-muted hover:text-ink"
              )}
            >
              {EVENT_TYPE_META[type].label} ({count})
            </button>
          );
        })}
      </div>

      {eventsQuery.isLoading ? (
        <Skeleton className="h-96 w-full rounded-xl" />
      ) : (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
          {/* Month Grid */}
          <Card className="p-4 xl:col-span-2 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold capitalize text-ink">{monthLabel}</h2>
              <div className="flex items-center gap-1.5">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setViewYear(now.getFullYear());
                    setViewMonth(now.getMonth());
                    setSelectedDayKey(null);
                  }}
                >
                  Hoy
                </Button>
                <Button size="sm" variant="outline" onClick={handlePrevMonth} aria-label="Mes anterior">
                  <ChevronLeft className="h-4 w-4" />
                </Button>
                <Button size="sm" variant="outline" onClick={handleNextMonth} aria-label="Mes siguiente">
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-semibold text-muted">
              {WEEKDAYS.map((wd) => (
                <div key={wd} className="py-1">
                  {wd}
                </div>
              ))}
            </div>

            <div className="grid grid-cols-7 gap-1">
              {calendarCells.map((cell, idx) => {
                if (!cell.day || !cell.key) {
                  return <div key={`empty-${idx}`} className="min-h-24 rounded-lg bg-canvas/30" />;
                }
                const dayEvents = eventsByDay.get(cell.key) ?? [];
                const isToday = cell.key === todayKey;
                const isSelected = cell.key === selectedDayKey;
                return (
                  <button
                    key={cell.key}
                    type="button"
                    onClick={() =>
                      setSelectedDayKey((prev) => (prev === cell.key ? null : cell.key))
                    }
                    className={cn(
                      "min-h-24 rounded-lg border p-1.5 text-left align-top flex flex-col gap-1 transition-colors",
                      isSelected
                        ? "border-blue-600 bg-blue-50/40 dark:bg-blue-950/30"
                        : isToday
                          ? "border-blue-400 bg-surface"
                          : "border-border bg-surface hover:bg-canvas/70"
                    )}
                  >
                    <span
                      className={cn(
                        "inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-semibold tabular-nums",
                        isToday ? "bg-blue-600 text-white" : "text-ink"
                      )}
                    >
                      {cell.day}
                    </span>
                    <div className="space-y-0.5 w-full overflow-hidden">
                      {dayEvents.slice(0, 3).map((ev) => (
                        <div
                          key={ev.id}
                          className={cn(
                            "truncate rounded border px-1 py-0.5 text-[10px] font-medium",
                            EVENT_TYPE_META[ev.event_type]?.chipClass ?? ""
                          )}
                          title={ev.title}
                        >
                          {ev.title}
                        </div>
                      ))}
                      {dayEvents.length > 3 ? (
                        <div className="text-[10px] text-muted tabular-nums px-1">
                          +{dayEvents.length - 3} más
                        </div>
                      ) : null}
                    </div>
                  </button>
                );
              })}
            </div>
          </Card>

          {/* Agenda & Tasks */}
          <div className="space-y-6">
            <Card className="p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">
                  {selectedDayKey ? `Eventos del ${selectedDayKey}` : "Próxima agenda cronológica"}
                </h2>
                {selectedDayKey ? (
                  <button
                    type="button"
                    onClick={() => setSelectedDayKey(null)}
                    className="text-xs font-medium text-blue-600 hover:underline"
                  >
                    Ver todos
                  </button>
                ) : null}
              </div>

              {agendaEvents.length === 0 ? (
                <EmptyState
                  icon={<CalendarDays className="h-5 w-5" />}
                  title="Sin eventos en esta selección"
                  description="Sincroniza oportunidades, crea postulaciones con fechas límite o agrega tareas."
                />
              ) : (
                <ul className="max-h-96 overflow-y-auto space-y-2 pr-1">
                  {agendaEvents.map((ev) => {
                    const meta = EVENT_TYPE_META[ev.event_type];
                    return (
                      <li
                        key={ev.id}
                        className="rounded-lg border border-border p-3 text-xs space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <Badge variant={meta?.badgeVariant ?? "neutral"}>
                            {meta?.label ?? ev.event_type}
                          </Badge>
                          <span className="text-[11px] text-muted tabular-nums">
                            {formatDateCL(ev.start_at)}
                          </span>
                        </div>
                        <p className="font-semibold text-ink">{ev.title}</p>
                        {ev.description ? (
                          <p className="text-muted line-clamp-2">{ev.description}</p>
                        ) : null}
                        {ev.action_path ? (
                          <Link
                            to={ev.action_path}
                            className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:underline dark:text-blue-400"
                          >
                            Abrir detalle
                            <ExternalLink className="h-3 w-3" />
                          </Link>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>
              )}
            </Card>

            <Card className="p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">
                  Tareas ({tasks.filter((t) => !t.is_completed).length} pendientes)
                </h2>
              </div>
              {tasks.length === 0 ? (
                <p className="text-xs text-muted">
                  Sin tareas registradas. Usa «Nueva tarea» para agendar recordatorios.
                </p>
              ) : (
                <ul className="max-h-72 overflow-y-auto space-y-2 pr-1">
                  {tasks.map((task) => (
                    <li
                      key={task.id}
                      className="flex items-start justify-between gap-2 rounded-lg border border-border p-2.5 text-xs"
                    >
                      <button
                        type="button"
                        onClick={() =>
                          toggleTaskMutation.mutate({
                            id: task.id,
                            is_completed: !task.is_completed,
                          })
                        }
                        className="flex items-start gap-2 text-left flex-1"
                      >
                        {task.is_completed ? (
                          <CheckSquare className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                        ) : (
                          <Square className="h-4 w-4 text-muted shrink-0 mt-0.5" />
                        )}
                        <div className="min-w-0">
                          <p
                            className={cn(
                              "font-medium text-ink",
                              task.is_completed && "line-through text-muted"
                            )}
                          >
                            {task.title}
                          </p>
                          <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-muted tabular-nums">
                            <span className="capitalize">Prioridad {task.priority}</span>
                            {task.due_at ? <span>· {formatDateCL(task.due_at)}</span> : null}
                          </div>
                        </div>
                      </button>
                      <button
                        type="button"
                        onClick={() => deleteTaskMutation.mutate(task.id)}
                        className="text-muted hover:text-red-600 p-1"
                        aria-label="Eliminar tarea"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
