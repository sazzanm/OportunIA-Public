# Reglas Comerciales, Tributarias y de Participación — ChileCompra & SII

Fecha de referencia: **17-12-2026**
> Nota: Estas reglas se almacenan como configuración editable en la base de datos de OportunIA para no hardcodear la situación del usuario y permitir simular cambios futuros (1ª categoría, SpA, EMT, capital).

---

## 1. Escenarios de prueba

Los datos de demostración son ficticios. Configura el tipo de contribuyente, los documentos que puede emitir, sus actividades, la clasificación EMT y la vigencia de la acreditación. Comprueba los requisitos de cada compra en las fuentes oficiales.

## 2. Retención de Boletas de Honorarios (Ley N° 21.133)

Tasas legales graduales configurables por año calendario en `settings`:
- **2026:** `15,25%`
- **2027:** `16,00%`
- **2028 en adelante:** `17,00%`

### Regla financiera clave
- La retención de honorarios es un **pago provisional / cotización previsional retenida en la fuente**, **NO** debe descontarse dos veces como un costo operativo directo adicional.
- El sistema debe distinguir explícitamente entre:
  - Presupuesto del organismo (y si incluye impuestos/retención),
  - Monto bruto ofertado/boleteado,
  - Retención aplicable,
  - Líquido recibido en cuenta corriente,
  - Costos directos desembolsados,
  - Resultado neto y capital previo necesario antes del pago.

---

## 3. Reglas vigentes de Compra Ágil (Ley N° 19.886 modernizada)

- **Monto límite:** Contrataciones simplificadas de hasta **100 UTM**.
- **Primer llamado (`estado_convocatoria = 1`):** Exclusivo para **Empresas de Menor Tamaño (EMT)**. Una persona natural de segunda categoría **sin sello EMT** está **bloqueada/no elegible** en el primer llamado.
- **Segundo llamado (`estado_convocatoria = 2`):** Cuando en el primer llamado no se reciben cotizaciones válidas de EMT, el organismo puede abrir un **segundo llamado abierto a todos los proveedores hábiles**, independientemente de su tamaño o régimen tributario. En esta instancia **sí pueden participar personas naturales que emiten boleta de honorarios**, salvo que las especificaciones del comprador exijan explícitamente factura electrónica o persona jurídica.
- **Regla de rigor de OportunIA:**
  - Si `call_number == 1`: marcar `requiere_emt` (bloqueada para el perfil actual sin EMT).
  - Si `call_number == 2`: elegible por llamado, verificando si el comprador exige factura/certificaciones.
  - Si `call_number is None`: marcar como **llamado desconocido / pendiente de verificación** y mostrar enlace oficial; **nunca** inferir que es segundo llamado por fecha, duración, presupuesto o número de ofertas.

---

## 4. Licitaciones Públicas y Privadas (V1)

- Las personas naturales hábiles pueden participar en licitaciones públicas si las bases no restringen el proceso a personas jurídicas o factura electrónica.
- Deben revisarse siempre: exigencia de boleta de garantía/seriedad de la oferta (bloqueo financiero si exige monto no financiable con capital $0), exigencia de experiencia acreditable, certificaciones, patente municipal, equipo de trabajo, o visita a terreno obligatoria.
- Por defecto, si la API solo entrega metadatos generales sin bases administrativas analizadas, OportunIA debe marcar requisitos tributarios/documentales no confirmados como **"Requiere revisión"** y nunca declarar elegibilidad legal automática solo por coincidencia de palabras clave.

---

## 5. Regla de Capital $0

- Capital disponible inicial: **$0 CLP**.
- Cualquier compra anticipada de mercadería, licencias, garantías en dinero o insumos sin financiamiento previo confirmado coloca la oportunidad fuera de la categoría ejecutable con capital $0.
- Un costo desconocido **nunca** equivale a `$0`; excluye la oportunidad del filtro estricto *"Solo oportunidades que puedo ejecutar con $0"*.
