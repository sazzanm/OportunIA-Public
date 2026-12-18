# PROYECTO: OportunIA
# Plataforma personal de inteligencia comercial para Mercado Público Chile

> Fuente de verdad de requisitos del proyecto (especificación entregada por el usuario el 17-12-2026).

## Visión general

Aplicación web local, privada y de uso exclusivamente personal en Windows, utilizando tecnologías gratuitas y de código abierto, orientada a generar ingresos mediante la detección, clasificación, análisis y seguimiento de oportunidades comerciales publicadas en Mercado Público de Chile.

## 1. Perfil de demostración

La aplicación incluye un perfil ficticio configurable para ensayar escenarios de servicios informáticos. Los datos de ejemplo no acreditan la situación tributaria ni la habilitación de ningún proveedor. Revisa la ubicación, habilidades, recursos, capital, actividades y acreditación en Configuración antes de evaluar ofertas.

## 2. Preguntas diarias clave del radar

1. ¿Qué oportunidades nuevas existen para mí?
2. ¿Cuáles puedo ejecutar con mis capacidades actuales?
3. ¿Cuáles puedo ejecutar sin invertir dinero?
4. ¿En cuáles puedo participar con mi situación tributaria?
5. ¿Cuáles aceptan boletas de honorarios?
6. ¿Cuáles tienen requisitos que todavía debo verificar?
7. ¿Cuánto podría cobrar?
8. ¿Cuánto dinero tendría que desembolsar antes de recibir el pago?
9. ¿Cuánto podría ganar realmente?
10. ¿Cuánto tiempo me tomaría ejecutar el trabajo?
11. ¿Qué antecedentes debo presentar?
12. ¿Cuándo vence el plazo de postulación?
13. ¿Qué instituciones compran habitualmente estos servicios?
14. ¿Quiénes han ganado anteriormente trabajos similares?
15. ¿A qué precios se han adjudicado?
16. ¿Qué oportunidades debería priorizar hoy?
17. ¿Qué oportunidades podría abordar en el futuro si consigo capital?
18. ¿Qué oportunidades requieren una capacidad que podría adquirir?

## 3. Reglas críticas de arquitectura, datos y negocio

- **Integraciones:** API V1 Licitaciones, API V1 Órdenes de Compra, API V2 Compra Ágil, Datos Abiertos / OCDS (cuando corresponda). Sin scraping de áreas privadas, sin ClaveÚnica, sin automatizar SII.
- **Ticket privado:** Solo en `.env` del backend; jamás en frontend, repo, logs, errores, capturas ni exportaciones.
- **Cuota y sincronización:** Control centralizado de cuota diaria (límite conservador inicial `8000`, reserva manual, conteo de reintentos), concurrencia inicial `1` en V1, manejo de `400/401/403/404/429/5xx`, checkpoint incremental seguro (sin avanzar si falla una página), recuperación escalonada tras reinicios.
- **Elegibilidad separada de relevancia:** Nunca declarar apta una oportunidad solo por palabras clave; separar primer llamado (EMT) de segundo llamado (abierto) y jamás inferir segundo llamado sin evidencia oficial.
- **Motor financiero Capital $0:** Cálculos con `Decimal`, distinguir presupuesto bruto vs neto vs líquido vs utilidad, nunca convertir costo desconocido en cero, retenciones de honorarios parametrizadas por año, filtro estricto "Solo oportunidades que puedo ejecutar con $0" excluyendo costos previos desconocidos.
- **UX/UI:** Español de Chile, CLP con punto de miles, fechas `DD-MM-AAAA`, 24h `America/Santiago`, modo claro/oscuro, apertura directa en Dashboard, 15 secciones en barra lateral colapsable, atribución a Dirección ChileCompra.
- **IA local opcional:** Funciona 100% sin IA; Ollama opcional respetando memoria de GPU; documentos de compradores tratados como contenido no confiable (anti-prompt-injection).

## 4. Roadmap de implementación acordado por hitos

- **Hito 1 (Fases 0 y 1):** Investigación oficial documentada, estructura base, backend FastAPI + SQLite WAL + FTS5 + Alembic, configuración segura `.env`, clientes API V1/V2 con cuota y pruebas de conexión, sincronización manual, dashboard real, radar/buscador, detalle de oportunidades, perfil y configuración editable.
- **Hito 2 (Fase 2):** Motor de palabras clave editables (12 categorías + exclusiones contextuales), clasificación determinista, elegibilidad comercial/tributaria, motor financiero Capital $0 (semáforo Verde/Amarillo/Rojo y escenarios), puntaje explicable 0–100, filtros avanzados, favoritos, notas y tests casos A–I.
- **Hito 3 (Fases 3 y 4):** Sincronización automática (APScheduler), notificaciones locales, calendario + ICS, Kanban de postulaciones, historial de cambios, calculadora de traslados y reventa, órdenes de compra, inteligencia de mercado histórico (compradores, proveedores, estadísticas) y tests casos J–L.
- **Hito 4 (Fases 5 y 6):** Procesamiento seguro de documentos (PDF/DOCX/XLSX/OCR), protección anti-prompt-injection (caso M), integración opcional con Ollama, generación de borradores exportables (PDF/DOCX/XLSX/MD), respaldos/restauración, pruebas E2E Playwright y scripts Windows (`instalar.bat`, `iniciar.bat`, `detener.bat`).
