import { describe, expect, it } from "vitest";
import {
  formatBytes,
  formatCLP,
  formatCallLabel,
  formatCategoryLabel,
  formatDateCL,
  formatEligibilityLabel,
  formatModalityLabel,
  formatRemainingTime,
} from "./format";

describe("format utils (es-CL)", () => {
  it("formatea CLP con separador de miles por punto y maneja nulos", () => {
    expect(formatCLP(1500000)).toBe("$1.500.000");
    expect(formatCLP(0)).toBe("$0");
    expect(formatCLP(null)).toBe("No informado");
    expect(formatCLP(undefined)).toBe("No informado");
  });

  it("formatea fechas en zona America/Santiago como DD-MM-AAAA HH:mm", () => {
    const formatted = formatDateCL("2026-12-17T15:30:00Z");
    // En diciembre Chile está en UTC-3 => 12:30
    expect(formatted).toBe("17-12-2026 12:30");
    expect(formatDateCL(null)).toBe("No informada");
  });

  it("muestra llamado desconocido sin inferir", () => {
    expect(formatCallLabel("compra_agil", 1)).toBe("1° Llamado (EMT)");
    expect(formatCallLabel("compra_agil", 2)).toBe("2° Llamado (Abierto)");
    expect(formatCallLabel("compra_agil", null)).toBe("Llamado pendiente de verificar");
    expect(formatCallLabel("licitacion", null)).toBe("No aplica");
  });

  it("calcula tiempo restante correctamente", () => {
    const base = new Date("2026-12-17T12:00:00Z").getTime();
    expect(formatRemainingTime("2026-12-18T15:00:00Z", base)).toBe("1d 3h");
    expect(formatRemainingTime("2026-12-17T11:00:00Z", base)).toBe("Cerrada");
  });

  it("formatea categorías, modalidad y estado de elegibilidad", () => {
    expect(formatCategoryLabel("desarrollo_software")).toBe("Desarrollo de software");
    expect(formatCategoryLabel("automatizacion_ia")).toBe("Automatización e IA");
    expect(formatModalityLabel("remoto")).toBe("Remoto");
    expect(formatEligibilityLabel("elegible")).toEqual({ label: "Elegible", tone: "green" });
    expect(formatEligibilityLabel("por_verificar")).toEqual({ label: "Por verificar", tone: "amber" });
    expect(formatEligibilityLabel("bloqueada")).toEqual({ label: "Bloqueada", tone: "red" });
  });

  it("formatea tamaños de archivo en bytes, KB y MB", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(2 * 1024 * 1024)).toBe("2.00 MB");
    expect(formatBytes(null)).toBe("—");
  });
});
