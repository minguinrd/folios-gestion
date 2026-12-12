# Formularios estilo factura — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Nueva recepción, Nueva entrega y Nueva devolución pasan a encabezado + tabla dinámica de renglones (rango: Tipo · Año · Desde · Hasta · Cantidad) + pie con totales + acciones.

**Architecture:** Un componente común (macro Jinja + `factura_items.js`) pinta la tabla, agrega/quita renglones, calcula cantidades y totales y delega la validación de cada renglón en la página. Recepción envía N renglones al servidor (`FieldList`) y los registra en una sola transacción. Entrega y devolución convierten los renglones en la lista `folio_ids` de siempre (select múltiple oculto), así el servidor y `confirmar.js` no cambian.

**Tech Stack:** Flask 3, Flask-WTF (`FieldList`/`FormField`), Jinja2, Bootstrap 5, JS sin dependencias, pytest + Playwright (e2e).

**Spec:** `docs/superpowers/specs/2026-12-12-formularios-factura-design.md`

## Global Constraints

- CSP con nonce: sin `onclick=` ni handlers inline; `<script>` inline con `nonce="{{ csp_nonce() }}"` (`tests/test_csp.py`).
- Sin CDN; JS nuevo en `app/static/js/` y referenciado con `url_for('static', …)`.
- Textos de UI en español. Fechas dd/mm/aaaa con `FechaLatinaField`/flatpickr.
- Año por defecto de cada renglón = año en curso (`date.today().year`); opciones = `anios_con_folios()`.
- `MAX_FOLIOS_POR_RECEPCION` (10000) por renglón; máximo **50 renglones** por envío (decisión del plan).
- Entrega/devolución: un rango con huecos registra **solo** los folios válidos y lo avisa en el renglón («48 de 50 disponibles; no: 1031, 1040»).
- Todo-o-nada en recepción: cualquier error ⇒ rollback y la página vuelve con los renglones y el error en el renglón culpable.
- Textos de DB al DOM solo con `textContent`.
- Sin commits hasta que el usuario lo pida (regla del proyecto): los pasos «Commit» quedan como `git add` + verificación de `git status`.

## Review Focus

1. **El mismo folio en dos renglones** (entrega/devolución): se cuenta y se envía una sola vez y el segundo renglón lo avisa → test e2e en Task 5.
2. **Dos renglones de recepción que se cruzan entre sí** (mismo tipo y año): el servidor rechaza todo el envío y nada se guarda → test en Task 2.
3. **Cambiar el centro en devolución con renglones ya cargados**: todos los renglones se revalidan contra los pendientes del nuevo centro → test e2e en Task 6.
4. **Error de validación en recepción**: la página re-renderiza con todos los renglones enviados (no solo el primero) y el error en el correcto → test en Task 2.
5. **Folio tomado por otra persona entre la carga y el envío**: el servidor lo omite con el aviso «omitido» de siempre (`crear_movimiento`) — ya cubierto por tests existentes; no se toca.

---

### Task 1: APIs de folios con número y año

**Files:**
- Modify: `app/services/movimientos.py` (`folios_disponibles`, `folios_entregados_a`)
- Test: `tests/test_movimientos.py`

**Interfaces:**
- Produces: cada ítem JSON de `/entregas/api/folios-disponibles` y `/devoluciones/api/folios/<centro_id>` = `{'id': int, 'texto': str, 'folio': int, 'anio': int, 'tipo': int}` (campos nuevos aditivos; `texto` no cambia).

- [ ] **Step 1: Tests que fallan** — `test_api_disponibles_trae_numero_anio_y_tipo` (GET `/entregas/api/folios-disponibles?tipo=<id>` ⇒ el ítem del folio 1001/2026 tiene `folio == 1001`, `anio == 2026`, `tipo == tipo.id`) y `test_api_pendientes_del_centro_trae_numero_anio_y_tipo` (igual contra `/devoluciones/api/folios/<centro>` con un folio entregado).
- [ ] **Step 2:** `venv/bin/python -m pytest tests/test_movimientos.py -k "trae_numero" -v` ⇒ FAIL (KeyError `folio`).
- [ ] **Step 3:** agregar `'folio': f.folio, 'anio': f.anioCert, 'tipo': f.tipoCert_id` en los dos dicts.
- [ ] **Step 4:** mismo comando ⇒ PASS.
- [ ] **Step 5:** `git add` de los dos archivos.

### Task 2: Recepción con varios renglones (servidor)

**Files:**
- Modify: `app/recepcion/forms.py`, `app/recepcion/__init__.py` (`create`, nueva ruta `api_solape`)
- Modify: `tests/conftest.py` (helper), y los posts a `/recepcion/create` en `tests/test_fecha_no_futura.py`, `test_permisos.py`, `test_deuda_tecnica.py`, `test_formato_fecha.py`, `test_ui_lote4.py`, `test_recepcion_integridad.py`, `test_csp.py`, `test_fase_ab.py`, `test_recepcion_gestionar.py`, `test_ui_ux.py` (y `test_importar_recepcion.py` si postea a create)
- Test: `tests/test_recepcion_lote.py` (nuevo)

**Interfaces:**
- Produces:
  - `class RecepcionItemForm(Form)` (wtforms `Form`, sin CSRF): `anioCert`, `tipoCert`, `folioInicial`, `folioFinal` con los mismos validadores que `RecepcionForm` (el `RecepcionForm` actual se queda: lo hereda `EditarRecepcionForm`).
  - `class RecepcionLoteForm(FlaskForm)`: `fecha` (igual que hoy), `items = FieldList(FormField(RecepcionItemForm), min_entries=1, max_entries=50)`, `submit = SubmitField('Registrar Recepción')`. `validate_on_submit()` además de lo de WTForms valida por renglón: final ≥ inicial, `MAX_FOLIOS_POR_RECEPCION`, `detectar_solape` contra la DB y **solape entre renglones** del mismo tipo+año (mensaje: «Se cruza con el renglón N.»). Los errores van al campo `folioInicial`/`folioFinal` del renglón.
  - Nombres POST: `fecha`, `items-<i>-anioCert`, `items-<i>-tipoCert`, `items-<i>-folioInicial`, `items-<i>-folioFinal`.
  - `GET /recepcion/api/solape?tipo=&anio=&desde=&hasta=` (mismo permiso que create) ⇒ `{"solape": null}` o `{"solape": {"inicial": int, "final": int}}`; parámetros inválidos ⇒ `{"solape": null}`.
  - Helper de tests `datos_recepcion(fecha, *rangos)` en `tests/conftest.py`, donde cada rango es `(tipo_id, anio, inicial, final)`; devuelve el dict del POST.
- [ ] **Step 1: Tests que fallan** en `tests/test_recepcion_lote.py`:
  - `test_dos_renglones_crean_dos_recepciones` — POST con `(tipo, 2026, 100, 109)` y `(otro_tipo, 2026, 1, 5)` ⇒ 302, `RecepcionFolio.query.count() == 2`, `Folio.query.count() == 15`, flash contiene «15 folios en 2 rangos».
  - `test_renglones_que_se_cruzan_no_guardan_nada` — `(tipo, 2026, 100, 120)` y `(tipo, 2026, 110, 130)` ⇒ 200, contiene «Se cruza con el renglón 1», `RecepcionFolio.query.count() == 0`.
  - `test_solape_con_la_db_marca_el_renglon_y_conserva_todos` — existente 100–199; POST `(tipo,2026,1,5)` + `(tipo,2026,150,160)` ⇒ 200, el HTML trae `value="150"` y `value="1"` (ambos renglones re-renderizados) y el mensaje de `msg_solape`; count sigue 1.
  - `test_mas_de_50_renglones_rechazado` ⇒ 200 y nada guardado.
  - `test_api_solape` — con 100–199 existente: `?tipo=&anio=2026&desde=150&hasta=160` ⇒ `{"solape": {"inicial": 100, "final": 199}}`; `desde=300&hasta=310` ⇒ `{"solape": null}`; operador sin permiso ⇒ 302/403 como `create`.
- [ ] **Step 2:** `venv/bin/python -m pytest tests/test_recepcion_lote.py -v` ⇒ FAIL.
- [ ] **Step 3:** implementar los forms y `create()`: un `try` que llama `registrar_rango(...)` por renglón (cada uno ya rechequea solape bajo `FOR UPDATE`) y un solo `db.session.commit()`; `SolapeError`/`IntegrityError` ⇒ `rollback` y re-render con el error (no redirect: se conservan los renglones). Flash: `f'Recepción registrada: {n} {plural(n,"folio")} en {k} {plural(k,"rango")}.'`. `create.html` sigue funcionando provisionalmente renderizando `form.items[0]` (el template nuevo es la Task 4).
- [ ] **Step 4:** pasar los posts viejos al helper `datos_recepcion` y correr `venv/bin/python -m pytest tests/test_recepcion_lote.py tests/test_recepcion_gestionar.py tests/test_formato_fecha.py tests/test_fecha_no_futura.py tests/test_permisos.py tests/test_csp.py tests/test_fase_ab.py tests/test_ui_ux.py tests/test_ui_lote4.py tests/test_deuda_tecnica.py tests/test_recepcion_integridad.py -q` ⇒ PASS.
- [ ] **Step 5:** `git add`.

### Task 3: Componente común de la tabla de ítems

**Files:**
- Create: `app/templates/components/factura_items.html`, `app/static/js/factura_items.js`
- Modify: `app/static/js/main.js` (el conversor `select[multiple]` → listbox salta los `select[data-sin-listbox]`), `app/static/css/main.css` (renglones como tarjetas en < md)
- Test: `tests/test_factura_items.py` (render del macro vía una página que lo use llega en Task 4; aquí: test de `main.js` y de que el JS no usa `innerHTML` con datos)

**Interfaces:**
- Produces:
  - Macro `factura_items(tipos, anios, anio_defecto, prefijo='items', filas=[])` en `components/factura_items.html`: tabla `#factura-items` con `<thead>` Tipo · Año · Desde · Hasta · Cantidad · (acción), `<template id="factura-fila">`, botón `#factura-agregar` («Agregar renglón»), `<tfoot id="factura-pie">` (una línea por tipo + «Total: N folios»). Cada fila: `select[data-campo=tipo]`, `select[data-campo=anio]`, `input[data-campo=desde]`, `input[data-campo=hasta]`, `[data-campo=cantidad]`, `small[data-campo=mensaje]` (aria-live), botón `[data-quitar-fila]` con `aria-label="Quitar renglón"`. Con `prefijo` los `name` quedan `items-<i>-tipoCert/anioCert/folioInicial/folioFinal` (recepción); con `prefijo=None` los inputs no llevan `name` (entrega/devolución). `filas` = valores a re-renderizar tras un POST con error (lista de dicts con `tipo, anio, desde, hasta, errores`).
  - `window.FacturaItems.iniciar({ tabla, validar, alCambiar, maxFilas: 50 })`:
    - `validar(fila) -> Promise<{ok: bool, mensaje: string, ids?: number[], cantidad?: number}>` — lo da la página; se llama al cambiar cualquier campo del renglón (debounce 250 ms) y en `revalidarTodo()`.
    - `alCambiar(resumen)` con `resumen = {filas: [...], porTipo: {nombre: n}, total: n, ids: number[] (únicos, en orden de folio), valido: bool}`.
    - Devuelve `{agregar(valores?), revalidarTodo(), resumen()}`.
    - Reindexa los `name` al quitar renglones; nunca deja 0 renglones; deshabilita «Agregar» al llegar a `maxFilas`.
  - Botón submit con `[data-factura-registrar]`: el componente lo deshabilita si `resumen.valido` es falso.
- [ ] **Step 1: Test que falla** `test_listbox_respeta_data_sin_listbox` — lee `app/static/js/main.js` y afirma que el selector es `select[multiple]:not([data-sin-listbox])`. `test_factura_items_sin_innerhtml_con_datos` — `factura_items.js` no contiene `innerHTML =` salvo `= ''`.
- [ ] **Step 2:** `venv/bin/python -m pytest tests/test_factura_items.py -v` ⇒ FAIL.
- [ ] **Step 3:** implementar macro, JS y CSS.
- [ ] **Step 4:** mismo comando ⇒ PASS; `venv/bin/python -m pytest tests/test_csp.py -q` ⇒ PASS.
- [ ] **Step 5:** `git add`.

### Task 4: Nueva recepción con el componente

**Files:**
- Modify: `app/templates/recepcion/create.html`, `app/recepcion/__init__.py` (pasar `tipos`, `anios`, `anio_defecto`, `filas`)
- Modify: `tests/e2e/test_recorrido.py` (`test_recepcion_confirma_rango`)

**Interfaces:**
- Consumes: `RecepcionLoteForm` (Task 2), `/recepcion/api/solape` (Task 2), macro y `FacturaItems.iniciar` (Task 3).
- Encabezado: tarjeta con Fecha. `validar(fila)`: desde ≤ hasta, ≤ 10000, cruce con otros renglones (local) y `fetch` a `/recepcion/api/solape` ⇒ mensaje «Se cruza con el rango 100–199 ya recibido.». Confirmación: `data-confirm` + `data-text` armado por la página con «K rangos, N folios» y una línea por renglón (`Defunciones 2026: 9001–9050 (50)`) — se agrega a `confirmar.js` el atributo `data-confirm-factura` que lee `window.FacturaItems` del form (lista de líneas ya formateadas) en lugar de `data-confirm-rango`.
- [ ] **Step 1: e2e que falla** — reescribir `test_recepcion_confirma_rango`: elegir Defunciones/2026/9001/9050, «Agregar renglón», Nacimientos Nacionales/2026/1/10; el pie dice «Total: 60 folios»; Registrar ⇒ diálogo contiene «2 rangos» y «Defunciones 2026: 9001–9050 (50)»; Cancelar ⇒ sigue en `/recepcion/create`. Nuevo `test_recepcion_avisa_solape_en_vivo`: renglón Defunciones/2026/1000/1010 (sembrado en `servidor.py`) ⇒ el renglón muestra «Se cruza con el rango» y Registrar queda deshabilitado.
- [ ] **Step 2:** `timeout 300 venv/bin/python -m pytest -m e2e tests/e2e/test_recorrido.py -q` ⇒ FAIL en esos tests.
- [ ] **Step 3:** implementar template + `data-confirm-factura` en `confirmar.js` (devuelve `null` si no hay líneas ⇒ el form se envía y el servidor responde con su error, como hoy).
- [ ] **Step 4:** e2e ⇒ PASS; `venv/bin/python -m pytest tests/test_recepcion_lote.py tests/test_dialogos_confirmacion.py -q` ⇒ PASS.
- [ ] **Step 5:** `git add`.

### Task 5: Nueva entrega con el componente

**Files:**
- Modify: `app/templates/entregas/create.html`, `app/entregas/__init__.py` (pasar `anios`, `anio_defecto`; quitar `tipoFilter`/`anioFilter`)
- Modify: `tests/e2e/test_recorrido.py` (`test_entrega_sugerido_rango_y_guardado`), tests unitarios de `entregas/create` que lean `tipoFilter`

**Interfaces:**
- Consumes: API Task 1 (`folio`, `anio`, `tipo`), componente Task 3.
- Encabezado: Fecha · Centro · Recibido por + panel de sugeridos (como hoy). `select#folio-select[multiple][name=folio_ids][data-sin-listbox][hidden]` lo llena `alCambiar` con `resumen.ids` (option `text` = `texto` de la API) ⇒ `confirmar.js` (`data-confirm-lista="folio-select"`) y el servidor sin cambios.
- `validar(fila)`: cache por `(tipo, anio)` de `/entregas/api/folios-disponibles?tipo=&anio=&limit=10000`; al elegir tipo+año con Desde vacío ⇒ Desde = menor `folio` disponible no usado por otros renglones. Mensaje: «50 de 50 disponibles» / «48 de 50 disponibles; no: 1031, 1040» (máx. 10 números + «…») / «Ninguno disponible». Folios ya tomados por un renglón anterior cuentan como no disponibles en los siguientes («ya en el renglón 1»).
- «Usar sugerido»: por cada tipo con sugerido > 0 agrega un renglón (año en curso) con Desde = siguiente disponible y Hasta = el folio disponible n-ésimo (cantidad = sugerido).
- [ ] **Step 1: e2e que falla** — reescribir `test_entrega_sugerido_rango_y_guardado`: centro Hospital Central ⇒ «Usar sugerido» crea un renglón Defunciones con Desde `1030` y Cantidad 28; reemplazar por Desde 1100 Hasta 1109 ⇒ «10 de 10 disponibles»; agregar renglón Defunciones 1105–1112 ⇒ mensaje «ya en el renglón 1» y el pie «Total: 13 folios» (Review Focus 1); quitar el segundo renglón; Registrar ⇒ diálogo «10 folios afectados», primer `li` «Folio 1100 - Defunciones»; confirmar ⇒ «10 entregas registradas» y «Ana Pérez».
- [ ] **Step 2:** e2e ⇒ FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** e2e ⇒ PASS; `venv/bin/python -m pytest tests/test_entrega_recibido_por.py tests/test_entregas_busqueda.py tests/test_movimientos.py -q` ⇒ PASS.
- [ ] **Step 5:** `git add`.

### Task 6: Nueva devolución con el componente

**Files:**
- Modify: `app/templates/devoluciones/create.html`, `app/devoluciones/__init__.py` (pasar `anios`, `anio_defecto`; quitar `tipoFilter`)
- Modify: `tests/e2e/test_recorrido.py` (`test_devolucion_seleccion_sobre_pendientes`), tests de `devoluciones/create` que lean `tipoFilter`

**Interfaces:**
- Consumes: API Task 1, componente Task 3.
- Encabezado: Centro · Fecha · casilla «en blanco». Sin centro: tabla deshabilitada con «Elija primero el centro de salud». Cambiar el centro ⇒ limpia la cache y `revalidarTodo()` (Review Focus 3). `validar(fila)` contra `/devoluciones/api/folios/<centro>?tipo=` filtrando por `anio`; mensajes como en entrega pero «pendientes» en vez de «disponibles».
- [ ] **Step 1: e2e que falla** — reescribir `test_devolucion_seleccion_sobre_pendientes`: centro Hospital Central, renglón Defunciones/2026 con los primeros 5 pendientes ⇒ «5 de 5 pendientes»; Registrar ⇒ «5 folios afectados»; Cancelar deja el botón habilitado. Agregar: cambiar a otro centro sin pendientes ⇒ el renglón pasa a «Ninguno pendiente» y Registrar se deshabilita.
- [ ] **Step 2:** e2e ⇒ FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** e2e ⇒ PASS; `venv/bin/python -m pytest tests/test_devoluciones_create.py tests/test_devolucion_en_blanco.py -q` ⇒ PASS.
- [ ] **Step 5:** `git add`.

### Task 7: Limpieza y documentación

**Files:**
- Delete: `app/templates/components/seleccion_rango.html`, `app/static/js/seleccion_rango.js` (si `grep -rn seleccion_rango app` queda vacío)
- Modify: `AGENTS.md` (la línea de «Selección por rango» pasa a describir `components/factura_items.html` + `factura_items.js` y `data-sin-listbox`), `README.md` si menciona la selección por rango

- [ ] **Step 1:** `grep -rn "seleccion_rango\|SeleccionFolios" app tests` ⇒ sin resultados tras borrar.
- [ ] **Step 2:** suite completa: `venv/bin/python -m pytest -q` ⇒ todo PASS; `timeout 400 venv/bin/python -m pytest -m e2e -q` ⇒ todo PASS.
- [ ] **Step 3:** capturas de las tres pantallas (escritorio y 390 px de ancho) para revisión visual.
- [ ] **Step 4:** `git add`; `git status` limpio salvo lo de esta tarea.
