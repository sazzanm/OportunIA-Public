# Documentación Técnica de Integración — APIs de Mercado Público (ChileCompra)

Fecha de verificación e investigación: **17-12-2026**
Fuentes oficiales consultadas:
- Guía de Uso API Compra Ágil v2 (Versión 3.0, Mayo 2026): `https://www.chilecompra.cl/wp-content/uploads/2026/05/Documentacion_API_Compra_Agil.pdf`
- Diccionario de Datos — Licitaciones (Marzo 2026): `https://www.chilecompra.cl/wp-content/uploads/2026/03/Documentacion-API-Mercado-Publico-Licitaciones.pdf`
- Diccionario de Datos — Órdenes de Compra (Marzo 2026): `https://www.chilecompra.cl/wp-content/uploads/2026/03/Documentacion-API-Mercado-Publico-oc.pdf`
- Portal de Datos Abiertos / OCDS: `https://datos-abiertos.chilecompra.cl/`
- Pruebas de conectividad en vivo realizadas el 17-12-2026 desde la estación de trabajo.

---

## 1. API V1 — Licitaciones Públicas y Privadas

- **Base URL:** `https://api.mercadopublico.cl/servicios/v1/publico/`
- **Recurso:** `licitaciones.json` (también soporta `.xml` y `.jsonp`).
- **Autenticación:** Query parameter `ticket={TICKET}`.
- **Comportamiento verificado sin ticket o con ticket inválido:**
  - La API responde **HTTP 203** con cuerpo JSON: `{"Codigo":203,"Mensaje":"Ticket no válido."}` (no devuelve 401). El cliente debe tratar `status_code == 203` o `Codigo == 203` como `TicketInvalidError`.
- **Concurrencia:** Sensible a peticiones simultáneas (puede devolver código de error `10500` por peticiones concurrentes). OportunIA inicia con un `Semaphore(1)` (estrictamente 1 solicitud concurrente hacia V1).

### Consultas soportadas
- `GET /licitaciones.json?estado=activas&ticket={TICKET}` (listado resumido de activas).
- `GET /licitaciones.json?fecha=DDMMAAAA&ticket={TICKET}` (formato estricto `DDMMAAAA`).
- `GET /licitaciones.json?fecha=DDMMAAAA&estado={ESTADO}&ticket={TICKET}`
- `GET /licitaciones.json?codigo={CODIGO}&ticket={TICKET}` (detalle completo de hasta ~97 campos).
- `GET /licitaciones.json?fecha=DDMMAAAA&CodigoOrganismo={CODIGO}&ticket={TICKET}`
- `GET /licitaciones.json?fecha=DDMMAAAA&CodigoProveedor={CODIGO}&ticket={TICKET}`

### Estados documentados
| Código | Estado |
|---:|---|
| 5 | Publicada |
| 6 | Cerrada |
| 7 | Desierta |
| 8 | Adjudicada |
| 18 | Revocada |
| 19 | Suspendida |

### Campos relevantes (Diccionario Marzo 2026)
- **Identificación:** `CodigoExterno`, `Nombre`, `Descripcion`, `CodigoEstado`, `Estado`, `Tipo` (`L1`, `LE`, `LP`, `LQ`, `LR`, `E2`, `CO`, `B2`, `H2`, `I2`, `LS`), `TipoConvocatoria` (`1`=Abierto, `0`=Cerrada), `CodigoTipo` (`1`=Pública, `2`=Privada).
- **Comprador:** `Comprador.CodigoOrganismo`, `NombreOrganismo`, `RutUnidad`, `CodigoUnidad`, `NombreUnidad`, `DireccionUnidad`, `ComunaUnidad`, `RegionUnidad`.
- **Fechas:** `Fechas.FechaCreacion`, `FechaPublicacion`, `FechaCierre`, `FechaInicio`, `FechaFinal`, `FechaPubRespuestas`, `FechaActoAperturaTecnica`, `FechaActoAperturaEconomica`, `FechaAdjudicacion`, `FechaEstimadaAdjudicacion`, `FechaVisitaTerreno`, `FechaEntregaAntecedentes`.
- **Presupuesto y condiciones:** `Moneda` (`CLP`, `CLF`, `USD`, `UTM`, `EUR`), `VisibilidadMonto` (`1`=Sí, `0`=No), `MontoEstimado`, `Estimacion` (`1`=Presupuesto Disponible, `2`=Precio Referencial, `3`=No es posible estimar), `Modalidad` (1=30 días, 6=Contra entrega conforme, 10=60 días, etc.), `SubContratacion`, `DireccionVisita`, `DireccionEntrega`, `ExtensionPlazo`.
- **Ítems (`Items.Listado[]`):** `Correlativo`, `CodigoProducto` (UNSPSC v7), `CodigoCategoria`, `Categoria`, `NombreProducto`, `Descripcion`, `UnidadMedida`, `Cantidad`, y por línea en adjudicadas: `Adjudicacion.RutProveedor`, `NombreProveedor`, `CantidadAdjudicada`, `MontoUnitario`.
- **Adjudicación:** `Adjudicacion.Tipo`, `Fecha`, `Numero`, `NumeroOferentes`, `UrlActa`.
- **Nota sobre archivos adjuntos:** La API V1 de Licitaciones no expone enlaces directos de descarga masiva de bases/anexos; se accede desde la ficha pública oficial.

---

## 2. API V1 — Órdenes de Compra (OC)

- **Base URL:** `https://api.mercadopublico.cl/servicios/v1/publico/`
- **Contradicción detectada entre PDF y API real (verificada el 17-12-2026):**
  - El PDF `Documentacion-API-Mercado-Publico-oc.pdf` (pág. 2) cita `OrdenCompra.json`. Al probar `GET /OrdenCompra.json?fecha=17122026`, el servidor respondió **HTTP 404**.
  - La ruta operativa real es **`ordenesdecompra.json`** (al probar `GET /ordenesdecompra.json?fecha=17122026` sin ticket respondió **HTTP 203** `{"Codigo":203,"Mensaje":"Ticket no válido."}`).
  - **Decisión:** OportunIA utiliza exclusivamente `ordenesdecompra.json`.

### Estados documentados
| Código | Estado |
|---:|---|
| 4 | Enviada a proveedor |
| 5 | En proceso |
| 6 | Aceptada |
| 9 | Cancelada |
| 12 | Recepción conforme |
| 13 | Pendiente de recepcionar |
| 14 | Recepcionada parcialmente |
| 15 | Recepción conforme incompleta |

### Campos principales
- `Codigo`, `Nombre`, `CodigoEstado`, `CodigoLicitacion`, `Descripcion`, `Tipo` (`SE`, `CM`), `TipoMoneda`, `EstadoProveedor`.
- `Fechas`: `FechaCreacion`, `FechaEnvio`, `FechaAceptacion`, `FechaCancelacion`, `FechaUltimaModificacion`.
- Montos: `Descuentos`, `Cargos`, `TotalNeto`, `PorcentajeIva`, `Impuestos`, `Total`.
- `TipoDespacho`, `FormaPago` (1=15 días, 2=30 días, 39=Otra, 46=50 días, 47=60 días).
- `Comprador`, `Proveedor`, `Items.Listado[]` (`CodigoCategoria`, `CodigoProducto`, `EspecificacionComprador`, `EspecificacionProveedor`, `Cantidad`, `Moneda`, `PrecioNeto`, `TotalCargos`, `TotalDescuentos`, `TotalImpuestos`, `Total`).

---

## 3. Recursos secundarios V1 observados

- `Empresas/BuscarProveedor?rutempresaproveedor={RUT}&ticket={TICKET}` → verificado existente (HTTP 203 sin ticket).
- `Empresas/BuscarComprador` → respondió HTTP 500 sin parámetros/ticket el 17-12-2026; requiere validación con ticket activo antes de depender de él.

---

## 4. API V2 — Compra Ágil

- **Base URL:** `https://api2.mercadopublico.cl`
- **Endpoints:**
  - `GET /v2/compra-agil` (listado paginado)
  - `GET /v2/compra-agil/{codigo}` (detalle completo, ej. `1057539-228-COT26`)
- **Autenticación:** Header HTTP obligatorio `ticket: {TICKET}` (no query param).
- **Envoltorio estándar:** `{"success": "OK" | "NOK", "trace": null, "payload": {...}, "errors": [...]}`.
- **Errores HTTP documentados:**
  - `400` Bad Request (parámetros inválidos o combinaciones excluyentes).
  - `401` Unauthorized (falta header `ticket` — verificado en vivo el 17-12-2026).
  - `403` Forbidden (ticket inexistente, inactivo o bloqueado).
  - `404` Not Found (código inexistente o no público).
  - `429` Too Many Requests (cuota diaria agotada por **día calendario**; revisar `Retry-After` y esperar cambio de fecha calendario). Cuota `-1` = ilimitada.
  - `500` / `503` errores de servidor / mantenimiento.

### Parámetros de `GET /v2/compra-agil`
1. **Ventana de cambios (mutuamente excluyentes A vs B):**
   - `ttl_cambio_ms` (int, ms)
   - `cambio_desde` y `cambio_hasta` (datetime ISO-8601, ej. `2026-04-01T00:00:00Z`)
2. **Publicación:** `publicado_desde`, `publicado_hasta` (datetime ISO-8601)
3. **Estado (`estado`, múltiple separado por coma):** `publicada`, `cerrada`, `desierta`, `cancelada`, `proveedor_seleccionado` (`oc_emitida` figura en el modelo pero **no aparece en la práctica**).
4. **Región (`region`, 1–16):** `6` = O'Higgins, `13` = Metropolitana, `7` = Maule, etc.
5. **Búsqueda (`id` o `q`, mutuamente excluyentes):** `id` (código exacto), `q` (texto en nombre/descripción).
6. **Paginación:** `tamano_pagina` (default 15, rango real validado en vivo: mínimo **10**, máximo **50** — valores menores a 10 devuelven HTTP 400 `"tamano_pagina debe estar entre 10 y 50"`), `numero_pagina` (base 1). Respuesta en `payload.paginacion`: `total_paginas`, `numero_pagina`, `tamano_pagina`, `total_resultados`.
7. **Orden:** `ordenar_por` = `FechaUltimaModificacion` (default) o `FechaPublicacion`.

### Limitaciones y diferencias reales documentadas (Guía v3.0)
- **Sin filtro por organismo:** No existe `codigo_organismo`; filtrar por `region` y luego en el cliente por `institucion.rut` o `institucion.organismo_comprador`.
- **Detección real de OC emitida:** No usar `estado=oc_emitida`. Consultar `estado=proveedor_seleccionado` y luego `/v2/compra-agil/{codigo}`; verificar `orden_compra.id_orden_compra is not None` (y guardar `orden_compra.id_oc` aparte, sin asumir equivalencia con `codigo_orden_compra`, que frecuentemente retorna `null` junto con `estado_orden_compra`).
- **Llamados (`convocatoria`):** `convocatoria.estado_convocatoria`: `1` = Primer llamado, `2` = Segundo llamado; en detalle también `fecha_cierre_primer_llamado` y `fecha_cierre_segundo_llamado`.
- **Documentos adjuntos:** `documentos[]` entrega `{id (UUID), nombre}`; la API v2 no entrega URL directa de descarga binaria en los campos documentados (permitir adjuntar manualmente cuando no exista enlace oficial autorizado).
- **Proveedores cotizando (`proveedores_cotizando[]`):** En la respuesta real, `fecha_creacion`, `fecha_vigencia`, `valor_neto`, `total_impuesto`, `monto_despacho`, `monto_total`, `nombre_impuesto`, `porcentaje_impuesto` están **en la raíz de cada objeto**, no anidados; existen campos no documentados originalmente (`id_cotizacion`, `codigo_empresa`, `codigo_sucursal_empresa`, `estado_por_comprador`, `activo`, `descripcion`), mientras que `estado_cotizacion.*` y `seleccion.*` pueden no venir en la respuesta real. Solo retorna cotizaciones del llamado actual y el detalle completo se muestra desde `cerrada` en segundo llamado en adelante.

---

## 5. URLs Públicas Oficiales Verificadas (HTTP 200)

Comprobadas directamente el 17-12-2026:
- **Compra Ágil:** `https://buscador.mercadopublico.cl/ficha?code={codigo}`
- **Licitación:** `https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx?idlicitacion={codigo}`

---

## 6. Datos Abiertos / OCDS y Atribución

- Portal oficial: `https://datos-abiertos.chilecompra.cl/` (y descargas `/descargas`, `/descargas/procesos-ocds`).
- Datos públicos reutilizables bajo estándar OCDS sin restricción propietaria, sujetos a condiciones de uso de ChileCompra y Ley N° 19.886 / Ley N° 19.628.
- **Atribución obligatoria en OportunIA:** Toda pantalla con datos de procesos debe atribuir la fuente a la **Dirección de Compras y Contratación Pública (ChileCompra)** / Mercado Público, diferenciando claramente los datos oficiales de los análisis y estimaciones de OportunIA.
