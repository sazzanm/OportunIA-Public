import { expect, test } from "@playwright/test";

test.describe("OportunIA — Pruebas E2E completas (solo lectura)", () => {
  test("recorre vistas principales, mercado, documentos y configuración IA/OCR/Respaldos sin errores de consola", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];

    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });
    page.on("pageerror", (err) => {
      pageErrors.push(err.message);
    });

    // 1. Dashboard principal
    await page.goto("/");
    await expect(page.getByText("Tu prioridad de hoy")).toBeVisible();
    await expect(page.getByText("Recomendadas para ti")).toBeVisible();

    // 2. Radar y Sin capital
    await page.goto("/radar");
    await expect(page.getByRole("heading", { name: /Radar de oportunidades/i })).toBeVisible();

    await page.goto("/sin-capital");
    await expect(page.getByText(/Capital \$0/i).first()).toBeVisible();

    // 3. Postulaciones y Calendario
    await page.goto("/postulaciones");
    await expect(page.getByRole("heading", { name: /Mis postulaciones/i })).toBeVisible();

    await page.goto("/calendario");
    await expect(page.getByRole("heading", { name: /Calendario de plazos y tareas/i })).toBeVisible();
    await expect(page.getByText("Exportar .ics")).toBeVisible();

    // 4. Inteligencia de mercado, Compradores, Proveedores y Calculadora
    await page.goto("/inteligencia-mercado");
    await expect(page.getByText("Muestra comparable")).toBeVisible();

    await page.goto("/compradores");
    await expect(page.getByRole("heading", { name: /Organismos compradores/i })).toBeVisible();

    await page.goto("/proveedores");
    await expect(page.getByRole("heading", { name: /Proveedores y competidores/i })).toBeVisible();

    await page.goto("/calculadora");
    await expect(page.getByRole("heading", { name: /Calculadora financiera/i })).toBeVisible();
    await page.getByRole("button", { name: /Traslados desde Rancagua/i }).click();
    await expect(page.getByText(/Zonas rápidas desde Rancagua/i)).toBeVisible();
    await page.getByRole("button", { name: /Reventa de Equipamiento/i }).click();
    await expect(page.getByText(/Evaluación de riesgo y margen/i)).toBeVisible();

    // 5. Documentos y Borradores
    await page.goto("/documentos");
    await expect(page.getByRole("heading", { name: /Documentos, Bases y Borradores/i })).toBeVisible();
    await page.getByRole("button", { name: /Borradores de Propuestas/i }).click();
    await expect(page.getByText(/Generar nuevo borrador editable/i)).toBeVisible();

    // 6. Configuración — IA Local (GPU + Ollama + Tesseract) y Respaldos
    await page.goto("/configuracion?tab=ai_backups");
    await expect(page.getByText("IA Local opcional (Ollama + aceleración GPU)")).toBeVisible();
    await expect(page.getByText("Servicio Ollama")).toBeVisible();
    await expect(page.getByText("OCR Tesseract")).toBeVisible();
    await expect(page.getByText("Respaldos locales de base de datos SQLite")).toBeVisible();

    expect(consoleErrors, `Console errors: ${consoleErrors.join(" | ")}`).toEqual([]);
    expect(pageErrors, `Page errors: ${pageErrors.join(" | ")}`).toEqual([]);
  });
});
