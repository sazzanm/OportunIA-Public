import { describe, expect, it } from "vitest";
import {
  isValidHttpUrl,
  MAX_DOCUMENT_BYTES,
  PROPOSAL_DRAFT_TYPES_META,
  validateDocumentFile,
} from "./DocumentShared";

describe("DocumentShared helpers", () => {
  it("expone exactamente los 9 tipos de borradores requeridos", () => {
    expect(PROPOSAL_DRAFT_TYPES_META.map((d) => d.value)).toEqual([
      "propuesta_tecnica",
      "cotizacion",
      "propuesta_economica",
      "carta_presentacion",
      "plan_trabajo",
      "cronograma",
      "metodologia",
      "checklist_antecedentes",
      "consultas_organismo",
    ]);
  });

  it("valida extensiones y tamaño máximo de 20 MB al subir documentos", () => {
    const validPdf = new File(["%PDF-1.4"], "bases.pdf", { type: "application/pdf" });
    expect(validateDocumentFile(validPdf)).toBeNull();

    const badExt = new File(["exe"], "malware.exe", { type: "application/octet-stream" });
    expect(validateDocumentFile(badExt)).toContain("Formato no permitido");

    const emptyFile = new File([], "vacio.pdf", { type: "application/pdf" });
    expect(validateDocumentFile(emptyFile)).toContain("vacío");

    const oversized = new File(["x"], "grande.pdf", { type: "application/pdf" });
    Object.defineProperty(oversized, "size", { value: MAX_DOCUMENT_BYTES + 1 });
    expect(validateDocumentFile(oversized)).toContain("20 MB");
  });

  it("valida URLs oficiales http/https", () => {
    expect(isValidHttpUrl("https://www.mercadopublico.cl/doc.pdf")).toBe(true);
    expect(isValidHttpUrl("http://localhost:8000/doc.pdf")).toBe(true);
    expect(isValidHttpUrl("javascript:alert(1)")).toBe(false);
    expect(isValidHttpUrl(null)).toBe(false);
  });
});
