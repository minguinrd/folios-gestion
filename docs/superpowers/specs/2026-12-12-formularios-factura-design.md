# Formularios estilo factura: Nueva recepción, Nueva entrega, Nueva devolución

Fecha: 2026-12-12 · Estado: borrador para aprobación

## Intención

Que las tres pantallas de registro se lean como una factura: **encabezado**
(datos generales), **tabla dinámica de ítems** (renglones que se agregan y
quitan), **pie** (totales) y **acciones**. El fin (lectura nuestra, no
corregida por el usuario): registrar de una vez lo que llega o sale junto
—p. ej. Defunciones y Nacimientos al mismo centro— y que la pantalla se
parezca al comprobante en papel.

## Metas

- Un renglón = **un rango**: Tipo · Año · Desde · Hasta · Cantidad · 🗑.
- «+ Agregar renglón» y quitar renglón; mínimo un renglón.
- Validación en vivo por renglón (antes de enviar).
- Pie con total por tipo y total general.
- Acciones: Cancelar y Registrar, con el diálogo de confirmación actual
  (`static/js/confirmar.js`: centro + lista de folios afectados).
- **Recepción:** varios rangos en un solo envío.

## No metas

- Número de comprobante / documento que agrupe la operación, ni impresión.
  (Hoy cada folio es su propio registro; sería otra tabla y otro trabajo.)
- Cambiar Editar, Importar ni los listados.
- Selección folio a folio con casillas: se elimina; un folio suelto es un
  rango de uno (desde = hasta).

## Anti-metas (fallaría aunque "funcione")

- Que se registre algo distinto de lo que muestra la tabla (renglones con
  huecos silenciosos, duplicados entre renglones).
- Registros parciales: o se guardan todos los renglones o ninguno.
- Perder lo que hoy ayuda: panel de sugeridos del centro, siguiente folio
  disponible, aviso de solape, diálogo de confirmación.

## Enfoques considerados

1. **Renglón = rango** (elegido por el usuario). Compacto; calza con
   talonarios y con el resto de la app (recepción ya es por rangos).
2. Renglón = un folio. Fiel a "ítems" pero 200 folios = 200 renglones.
3. Mantener la lista de casillas y solo reacomodar en encabezado/pie. Menos
   trabajo, pero no da la tabla dinámica pedida.

## Diseño

### Componente común

Un macro/partial `components/factura_items.html` + `static/js/factura_items.js`
compartidos por las tres pantallas (misma tabla, mismo pie, mismo botón).
La página configura: columnas editables, cómo validar un renglón y qué
mandar al servidor. Sin handlers inline (CSP): `data-*` + `addEventListener`.
Inputs numéricos con `inputmode="numeric"`; Año = select con
`anios_con_folios()` (por defecto el año en curso, regla del proyecto).

### Nueva recepción

- Encabezado: Fecha de recepción.
- Renglón: Tipo · Año · Desde · Hasta · Cantidad (calculada).
- Validación en vivo: desde ≤ hasta, tope `MAX_FOLIOS_POR_RECEPCION` por
  renglón, solape con rangos ya recibidos (endpoint JSON nuevo que reusa
  `detectar_solape`) y solape **entre renglones** del mismo envío.
- Servidor: el POST trae N renglones (`items-<i>-tipo`, `-anio`, `-desde`,
  `-hasta`; WTForms `FieldList(FormField)`). En una transacción: por renglón
  `registrar_rango(...)` (ya no hace commit; repite el chequeo de solape bajo
  el lock), luego un commit. Cualquier error → rollback total y la página
  vuelve con los renglones y el error en el renglón culpable.
- Flash: «Recepción registrada: N folios en K rangos».

### Nueva entrega

- Encabezado: Fecha · Centro · Recibido por; panel de sugeridos debajo
  (igual que hoy; «Usar sugerido» llena renglones).
- Renglón: Tipo · Año · Desde · Hasta · Cantidad.
- Al elegir tipo+año, el renglón trae los disponibles
  (`/entregas/api/folios-disponibles`, ya existe) y propone **Desde = el
  siguiente disponible** (el más bajo, como el dashboard).
- Validación en vivo: cuántos del rango están disponibles («48 de 50
  disponibles; 1031 y 1040 no»), y folios repetidos entre renglones.
  Política: se registran **solo los disponibles** del rango y la
  confirmación lista exactamente esos folios (nunca huecos silenciosos).
- Servidor: sin cambio de contrato — el JS convierte los renglones a
  `folio_ids` (inputs ocultos) y `crear_movimiento` valida como hoy.

### Nueva devolución

- Encabezado: Centro · Fecha · casilla «Folios en blanco».
- Renglón: Tipo · Año · Desde · Hasta · Cantidad; valida contra los
  pendientes del centro (`/devoluciones/api/folios/<centro>`, ya existe).
- Sin centro elegido la tabla queda deshabilitada con un aviso.
- Servidor: igual que entrega, sin cambio de contrato (`folio_ids`).

### Pie y acciones (las tres)

- Pie: una línea por tipo (`Defunciones: 120`) y **Total: N folios**.
- Registrar deshabilitado si no hay renglones válidos; Cancelar vuelve al
  listado. Confirmación: `confirmar.js` recibe la lista final de folios.
- Sin JS: recepción funciona (POST normal de los renglones visibles);
  entrega/devolución requieren JS como hoy (la lista ya se llena por fetch).

## Restricciones

- CSP con nonce, sin `onclick=` (`tests/test_csp.py`); assets sin CDN.
- Fechas dd/mm/aaaa con flatpickr (`FechaLatinaField`).
- Año por defecto = año en curso.
- E2E `tests/e2e/test_recorrido.py` depende de ids actuales (`#folio-select`,
  `#resumen-inicial`, `#rango-desde`…): se actualiza en el mismo cambio.
- `components/seleccion_rango.html` / `seleccion_rango.js` quedan sin uso en
  estas pantallas: se borran si nadie más los usa.

## Decisiones dejadas al constructor

- Nombres exactos de ids/clases y la estructura interna del JS.
- Mensajes de error concretos (en español, por renglón).
- Responsive: en móvil la tabla pasa a tarjetas apiladas por renglón.
