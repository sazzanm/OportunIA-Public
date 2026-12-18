const SANTIAGO_TZ = "America/Santiago";

export function formatCLP(value: string | number | null | undefined, currency = "CLP"): string {
  if (value === null || value === undefined || value === "") {
    return "No informado";
  }
  const num = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(num)) {
    return "No informado";
  }
  const formatted = new Intl.NumberFormat("es-CL", {
    maximumFractionDigits: currency === "CLP" ? 0 : 2,
  }).format(num);
  return currency === "CLP" ? `$${formatted}` : `${formatted} ${currency}`;
}

export function formatDateCL(iso: string | null | undefined, includeTime = true): string {
  if (!iso) {
    return "No informada";
  }
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "Fecha inválida";
  }
  const parts = new Intl.DateTimeFormat("es-CL", {
    timeZone: SANTIAGO_TZ,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    ...(includeTime
      ? {
          hour: "2-digit",
          minute: "2-digit",
          hour12: false,
        }
      : {}),
  }).formatToParts(date);

  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  const base = `${get("day")}-${get("month")}-${get("year")}`;
  if (!includeTime) {
    return base;
  }
  return `${base} ${get("hour")}:${get("minute")}`;
}

export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || Number.isNaN(bytes) || bytes < 0) {
    return "—";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const kb = bytes / 1024;
  if (kb < 1024) {
    return `${kb.toFixed(1)} KB`;
  }
  const mb = kb / 1024;
  return `${mb.toFixed(2)} MB`;
}

export function formatRemainingTime(iso: string | null | undefined, nowMs = Date.now()): string {
  if (!iso) {
    return "Sin fecha de cierre";
  }
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) {
    return "Fecha inválida";
  }
  const diffMs = target - nowMs;
  if (diffMs <= 0) {
    return "Cerrada";
  }
  const totalMinutes = Math.floor(diffMs / 60000);
  const days = Math.floor(totalMinutes / (60 * 24));
  const hours = Math.floor((totalMinutes % (60 * 24)) / 60);
  const minutes = totalMinutes % 60;

  if (days > 0) {
    return `${days}d ${hours}h`;
  }
  if (hours > 0) {
    return `${hours}h ${minutes}m`;
  }
  return `${minutes}m`;
}

export function formatCallLabel(mechanism: string, callNumber: number | null): string {
  if (mechanism !== "compra_agil") {
    return "No aplica";
  }
  if (callNumber === 1) {
    return "1° Llamado (EMT)";
  }
  if (callNumber === 2) {
    return "2° Llamado (Abierto)";
  }
  return "Llamado pendiente de verificar";
}

export const CATEGORY_LABELS: Record<string, string> = {
  desarrollo_software: "Desarrollo de software",
  desarrollo_web: "Desarrollo web",
  problemas_software: "Problemas resolubles con software",
  automatizacion_ia: "Automatización e IA",
  analisis_datos: "Datos, reportería y Excel",
  soporte_reparacion: "Soporte y reparación",
  redes: "Redes y conectividad",
  camaras: "Cámaras y seguridad electrónica",
  capacitacion: "Capacitación",
  tecnologia_educativa: "Tecnología educativa",
  robotica_innovacion: "Robótica e innovación",
  equipamiento_comercializacion: "Equipamiento y comercialización",
};

export function formatCategoryLabel(slug: string | null | undefined): string {
  if (!slug) return "Sin categoría";
  return CATEGORY_LABELS[slug] ?? slug.replace(/_/g, " ");
}

export function formatModalityLabel(modality: string | null | undefined): string {
  switch (modality) {
    case "remoto":
      return "Remoto";
    case "presencial":
      return "Presencial";
    case "mixto":
      return "Mixto";
    default:
      return "Por confirmar";
  }
}

export function formatEligibilityLabel(status: string | null | undefined): {
  label: string;
  tone: "green" | "amber" | "red" | "neutral";
} {
  if (!status) return { label: "Sin analizar", tone: "neutral" };
  const s = status.toLowerCase();
  if (s === "elegible" || s === "compatible" || s === "cumple") {
    return { label: "Elegible", tone: "green" };
  }
  if (
    s.includes("bloque") ||
    s.includes("no_elegible") ||
    s.includes("incompatible") ||
    s.includes("emt") ||
    s.includes("excluid")
  ) {
    return { label: "Bloqueada", tone: "red" };
  }
  if (
    s.includes("verificar") ||
    s.includes("insuficiente") ||
    s.includes("condicional") ||
    s.includes("revision")
  ) {
    return { label: "Por verificar", tone: "amber" };
  }
  return { label: status.replace(/_/g, " "), tone: "amber" };
}

export const CHILE_REGIONS: Array<{ code: number; name: string }> = [
  { code: 15, name: "Arica y Parinacota" },
  { code: 1, name: "Tarapacá" },
  { code: 2, name: "Antofagasta" },
  { code: 3, name: "Atacama" },
  { code: 4, name: "Coquimbo" },
  { code: 5, name: "Valparaíso" },
  { code: 13, name: "Metropolitana" },
  { code: 6, name: "O'Higgins" },
  { code: 7, name: "Maule" },
  { code: 16, name: "Ñuble" },
  { code: 8, name: "Biobío" },
  { code: 9, name: "La Araucanía" },
  { code: 14, name: "Los Ríos" },
  { code: 10, name: "Los Lagos" },
  { code: 11, name: "Aysén" },
  { code: 12, name: "Magallanes y Antártica" },
];
