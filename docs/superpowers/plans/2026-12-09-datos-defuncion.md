# Datos de defunción Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Capturar edad (años) y Pregunta 14 (Sí/No) de los folios de tipos habilitados (Defunciones), por pantalla rápida e importación Excel, con listado exportable a Excel/PDF, bloqueando folios nulos.

**Architecture:** Tabla 1:1 `defuncion_datos` hija de `folios`; bandera `capturaDefuncion` en `tipo_certificados`. Reglas (validación, bloqueo nulo, guardado auditado) en `app/services/defunciones.py`; blueprint `app/defunciones/` con listado (índice), captura, API JSON e importación. El emparejamiento folio/año/tipo de las importaciones de folios se extrae a un servicio compartido.

**Tech Stack:** Flask 3, SQLAlchemy, Flask-Migrate, Flask-WTF, openpyxl, WeasyPrint, Bootstrap 5, JS vanilla, pytest (+ Playwright e2e).

**Spec:** `docs/superpowers/specs/2026-12-09-datos-defuncion-design.md`

## Global Constraints

- Todo texto de UI en español; fechas dd/mm/aaaa; timestamps UTC naive renderizados con `|localtime`.
- Edad: entero **0–130**, solo años. Pregunta 14: booleano Sí/No. **Ambos obligatorios** al guardar (calls del constructor: columnas NULL solo significan "no capturado").
- Folio con `nulo=True` → nunca se escribe: pantalla avisa y deshabilita, servidor rechaza, import marca error `Folio nulo`, confirm lo omite y lo cuenta.
- Solo tipos con `captura_defuncion=True`; nunca detectar por nombre fuera de la migración.
- Fila que coincide con >1 folio → error `Ambiguo: indique año y tipo`, nunca se escribe.
- Permisos: `defunciones.capturar` (base `edit`), `defunciones.importar` (base `admin`); listado/exports solo `login_required`.
- CSP: sin manejadores inline; `<script>` inline con `nonce="{{ csp_nonce() }}"`; JS en `app/static/js/`; sin CDN.
- Exports: Excel `write_only` + `celda_segura`; PDF con `encabezado_pdf`, tope `REPORTE_PDF_MAX_FILAS`, valores escapados.
- Auditoría: cada escritura `log_audit(user_id, 'CREATE'|'UPDATE', 'defuncion_datos', id, old, new)`.
- Antes de la primera tarea de UI (Task 4) correr `ui-consistency:finding-patterns` y seguir su checklist en Tasks 4–7.

## Review Focus

1. Folio marcado nulo **entre** la vista previa y el confirm del import → se omite, el flash lo cuenta ("N omitidos por nulo"). Test en Task 5.
2. Payload del confirm editado a mano (edad 999, id de folio de tipo sin captura, p14 no booleano) → servidor revalida y descarta. Test en Task 5.
3. POST directo a `/defunciones/guardar` sobre folio nulo saltándose el JS → 400 JSON / flash, nada escrito. Test en Task 4.
4. Celda Excel con edad `"45 años"`, `45.0`, `" 45 "` o P14 `"SI"`, `"sí"` → `45.0` y `" 45 "` aceptados, `"45 años"` error `Edad inválida`; variantes de Sí aceptadas. Test en Task 3.
5. Tipo desactivado para captura después de capturar datos → datos siguen en listado/detalle pero captura e import los rechazan con `Tipo sin captura`. Test en Task 4.

---

### Task 1: Modelo, migración, respaldo y bandera por tipo

**Files:**
- Create: `app/models/defuncion_dato.py`, `migrations/versions/0014_datos_defuncion.py`, `tests/test_defunciones_modelo.py`
- Modify: `app/models/__init__.py`, `app/models/tipo_certificado.py`, `app/models/folio.py`, `app/services/backup.py` (`TABLAS_ORDEN`), `app/certificados/forms.py`, `app/certificados/__init__.py` (create/edit guardan el campo), `app/templates/certificados/*form*.html`, `init_db.py` (Defunciones con la bandera)

**Interfaces:**
- Produces:
  - `TipoCertificado.captura_defuncion: bool` → columna `capturaDefuncion` Boolean NOT NULL, `default=False`, `server_default=sa.false()`.
  - `class DefuncionDato(db.Model)`, `__tablename__ = 'defuncion_datos'`: `id`, `folio_id` (FK `folios.id`, NOT NULL, `unique=True`), `edad` SmallInteger NULL, `pregunta14` Boolean NULL, `user_id` (FK `usuarios.id`, NOT NULL, index; último que guardó), `createAt`, `updateAt` (`utcnow`, onupdate). CHECK `ck_defuncion_edad`: `edad IS NULL OR (edad >= 0 AND edad <= 130)`. Relación `usuario`.
  - `Folio.defuncion` → `db.relationship('DefuncionDato', backref='folio', uselist=False, lazy=True)`.
  - `TipoCertificadoForm.captura_defuncion = BooleanField('Captura datos de defunción')`.

- [ ] **Step 1: Tests** en `tests/test_defunciones_modelo.py`:
  - `test_tipo_captura_defuncion_default_false` — `TipoCertificado(name='X')` commit → `captura_defuncion is False`.
  - `test_defuncion_dato_unico_por_folio` — dos `DefuncionDato` mismo `folio_id` → `IntegrityError`.
  - `test_defuncion_edad_check` — `edad=131` → `IntegrityError`; `edad=0` y `130` ok.
  - `test_folio_defuncion_relacion` — `folio.defuncion.edad == 45`.
  - `test_tablas_orden_incluye_defuncion_datos` — índice de `'defuncion_datos'` > índices de `'folios'` y `'usuarios'`, < `'audit_logs'`.
  - `test_certificados_edit_guarda_captura` — admin POST edit con `captura_defuncion='y'` → `True`.
- [ ] **Step 2:** `venv/bin/python -m pytest tests/test_defunciones_modelo.py -v` → FAIL (import error).
- [ ] **Step 3:** Implementar modelo, relación, bandera, form/rutas/plantilla de certificados, `TABLAS_ORDEN` (tras `transferencia_folios`). Migración `0014_datos_defuncion` (down `0013_usuario_ultima_actividad`): add column con `server_default`, `create_table` con FKs/unique/check/index, y `UPDATE tipo_certificados SET capturaDefuncion = 1 WHERE name = 'Defunciones'`; downgrade inverso. `init_db.py`: crear "Defunciones" con `captura_defuncion=True`.
- [ ] **Step 4:** Tests del paso 1 PASS; `venv/bin/python -m pytest` completo PASS (incluye `test_backup`, `test_init_db`).
- [ ] **Step 5:** Verificar migración contra MariaDB: `docker compose up -d db && FLASK_APP=run.py venv/bin/flask db upgrade && FLASK_APP=run.py venv/bin/flask db check` → "No new upgrade operations detected". Luego `flask db downgrade 0013_usuario_ultima_actividad && flask db upgrade`.
- [ ] **Step 6:** Commit `feat(defunciones): modelo defuncion_datos y bandera captura por tipo`.

### Task 2: Extraer emparejamiento de folios de importación

**Files:**
- Create: `app/services/emparejar_folios.py`, `tests/test_emparejar_folios.py`
- Modify: `app/folios/__init__.py` (`_preview_flag` usa el servicio)

**Interfaces:**
- Produces: `resolver_filas(filas: list[dict]) -> list[dict]`. Cada resultado: `{'n': int, 'folio': numero|raw, 'anio': int|raw|None, 'tipo': str, 'fila': dict original, 'obj': Folio|None, 'error': str|None}`. Errores exactos (ya vigentes): `Número inválido`, `Año inválido`, `Tipo desconocido`, `Repetido en el archivo`, `No existe`, `Ambiguo: indique año y tipo`. Una consulta `Folio.folio.in_(...)` para todo el archivo (como hoy). `obj` solo si `error is None`.

- [ ] **Step 1: Tests:** `test_resuelve_unico`, `test_ambiguo_sin_anio` (mismo número en 2025 y 2026 → error Ambiguo, obj None), `test_desambigua_con_anio_y_tipo`, `test_repetido_mismo_folio_por_claves_distintas` (fila `1000` y fila `1000,2026` que resuelven al mismo id → la segunda `Repetido en el archivo`), `test_no_existe`, `test_tipo_desconocido`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implementar moviendo la lógica de `_preview_flag`; `_preview_flag` queda como adaptador que arma su preview/payload actuales desde `resolver_filas`.
- [ ] **Step 4:** `venv/bin/python -m pytest tests/test_emparejar_folios.py tests/test_importar_folios.py tests/test_importar_nulos.py tests/test_importar_permisos.py -v` → PASS (sin cambiar tests existentes).
- [ ] **Step 5:** Commit `refactor(folios): extraer resolver_filas para importaciones`.

### Task 3: Servicio de reglas de defunción

**Files:**
- Create: `app/services/defunciones.py`, `tests/test_defunciones_servicio.py`

**Interfaces:**
- Consumes: `DefuncionDato`, `TipoCertificado.captura_defuncion`, `log_audit`.
- Produces:
  - `EDAD_MIN = 0`, `EDAD_MAX = 130`
  - `class CapturaError(ValueError)`
  - `parsear_edad(valor) -> int` — acepta int, float entero (`45.0`), str con espacios; rango 0–130; si no, `ValueError('Edad inválida')`.
  - `parsear_p14(valor) -> bool` — case/acentos-insensible: `sí, si, s, 1, true` → True; `no, n, 0, false` → False; bool tal cual; si no, `ValueError('Pregunta 14 inválida')`.
  - `validar_folio(folio) -> None` — `CapturaError('Folio nulo: no admite datos de defunción.')` si `folio.nulo`; `CapturaError('El tipo de certificado no admite datos de defunción.')` si `not folio.tipo_cert.captura_defuncion`. Orden: tipo primero, luego nulo.
  - `estado_cambio(folio, edad, p14) -> str` — `'Nuevo'` | `'Sobrescribe'` | `'Sin cambios'`.
  - `guardar(folio, edad: int, p14: bool, user_id: int) -> str` — llama `validar_folio`; crea/actualiza `DefuncionDato`; `log_audit` con `old={'edad','pregunta14'}` (None si nuevo) y `new`; devuelve `'CREATE'|'UPDATE'|'SIN_CAMBIOS'` (no audita si sin cambios). **No** hace commit.

- [ ] **Step 1: Tests:** parametrizados para `parsear_edad` (`45`, `45.0`, `' 45 '`, `0`, `130` ok; `-1`, `131`, `'45 años'`, `45.5`, `None`, `''` → ValueError) y `parsear_p14` (`'Sí'`, `'SI'`, `'si'`, `1`, `True`, `'No'`, `0` ok; `'quizás'`, `None` → ValueError). `test_guardar_crea_y_audita` (devuelve CREATE, 1 `AuditLog` tabla `defuncion_datos`), `test_guardar_actualiza`, `test_guardar_sin_cambios_no_audita`, `test_guardar_folio_nulo_rechaza` (CapturaError, 0 filas), `test_guardar_tipo_sin_captura_rechaza`, `test_estado_cambio`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(defunciones): servicio de validación y guardado`.

### Task 4: Blueprint, permisos, pantalla de captura rápida

Antes de empezar: `ui-consistency:finding-patterns` (y `planning`) sobre páginas de formulario existentes (`entregas/create`, `folios/importar`).

**Files:**
- Create: `app/defunciones/__init__.py`, `app/defunciones/forms.py`, `app/templates/defunciones/capturar.html`, `app/static/js/defunciones_captura.js`, `tests/test_defunciones_captura.py`
- Modify: `app/__init__.py` (registrar `defunciones_bp`, prefix `/defunciones`), `app/services/permisos.py`, `app/templates/components/sidebar.html`

**Interfaces:**
- Consumes: Task 3 (`guardar`, `validar_folio`, `CapturaError`, parsers), `anios_con_folios()`.
- Produces:
  - `PERMISOS['defunciones.capturar'] = ('Capturar datos de defunción', 'edit')`, `PERMISOS['defunciones.importar'] = ('Importar datos de defunción', 'admin')`.
  - Endpoints: `defunciones.index` (listado, Task 6; en esta tarea un stub que renderiza título + botones), `defunciones.capturar` GET `/defunciones/capturar`, `defunciones.api_folio` GET `/defunciones/api/folio?numero=&anio=&tipo=`, `defunciones.guardar` POST `/defunciones/guardar` (campos `folio_id`, `edad`, `pregunta14`).
  - `api_folio` JSON ok: `{'id', 'folio', 'anio', 'tipo', 'centro'|None, 'estado', 'nulo', 'edad'|None, 'pregunta14'|None}`; si `nulo` → 200 con `'bloqueado': 'Folio nulo: no admite datos de defunción.'`. Errores 404 `{'error': 'No existe'}`, 409 `{'error': 'Ambiguo: indique año y tipo'}`, 422 `{'error': <mensaje CapturaError de tipo>}`. Solo busca entre tipos con captura cuando `tipo` vacío.
  - `guardar`: con `Accept: application/json` → 200 `{'ok': True, 'accion': ..., 'folio': n}` o 400 `{'error': msg}`; sin JSON → flash + redirect a `defunciones.capturar` (conserva `anio`/`tipo`). Tras guardar agrega a `session['defunciones_recientes']` (lista de ids, máx 10, más reciente primero).
  - Sidebar: `('defunciones', url_for('defunciones.index'), 'fa-notes-medical', 'Datos de defunción', true)` en Operación tras Folios.
- UI: selects año/tipo arriba; input folio (autofocus, Enter → fetch); tarjeta de folio (tipo, centro, estado); alerta `alert-danger` "Folio nulo…" y fieldset `disabled` si bloqueado; edad `type=number min=0 max=130`; P14 radios Sí/No; botón "Guardar y siguiente"; tras guardar limpia y enfoca folio; lista "Últimos guardados" con enlaces a `folios.details`. Sin `onclick`.

- [ ] **Step 1: Tests:** `test_capturar_requiere_permiso` (usuario lectura → redirect a `defunciones.index` con flash), `test_api_folio_ok`, `test_api_folio_nulo_bloqueado`, `test_api_folio_ambiguo_409`, `test_api_folio_no_existe_404`, `test_guardar_json_ok_crea`, `test_guardar_folio_nulo_400_no_escribe` (Review Focus 3), `test_guardar_tipo_desactivado_400` (Review Focus 5: capturar, desactivar bandera, reintentar → 400, dato previo intacto), `test_guardar_edad_invalida_400`, `test_guardar_sin_json_redirect_flash`, `test_recientes_max_10`, `test_sidebar_muestra_datos_defuncion`. Añadir `/defunciones/capturar` a la cobertura de `tests/test_csp.py` si esa suite enumera páginas.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implementar rutas, plantilla, JS (fetch con `X-CSRFToken` del meta existente, `Accept: application/json`), permisos y sidebar.
- [ ] **Step 4:** `venv/bin/python -m pytest tests/test_defunciones_captura.py tests/test_csp.py tests/test_permisos.py -v` → PASS.
- [ ] **Step 5:** Comprobar en navegador (`run` skill o e2e en Task 7): flujo Enter→guardar→foco, folio nulo deshabilitado, sin errores de consola/CSP. `ui-consistency:verifying` sobre la página.
- [ ] **Step 6:** Commit `feat(defunciones): pantalla de captura rápida`.

### Task 5: Importación Excel

**Files:**
- Create: `app/templates/defunciones/importar.html`, `tests/test_defunciones_importar.py`
- Modify: `app/defunciones/__init__.py`, `app/defunciones/forms.py` (`ImportarDefuncionForm`, mismo validador de archivo que `ImportarFolioForm`)

**Interfaces:**
- Consumes: `resolver_filas` (Task 2), Task 3, `import_excel.leer_filas`, `respuesta_plantilla`, `MAX_FOLIOS_POR_ARCHIVO`.
- Produces: `HEADERS_DEFUNCION = ['folio', 'edad', 'pregunta14']`, opcionales `['anio', 'tipo']`. Endpoints `defunciones.plantilla` (`plantilla_defunciones.xlsx`, ejemplo `[1000, 45, 'Sí', año actual, nombre primer tipo con captura]`), `defunciones.importar` GET/POST, `defunciones.importar_confirmar` POST — todos `permiso_requerido('defunciones.importar', hacia='blueprint')`.
  - Preview por fila: `{'n','folio','anio','tipo','edad','pregunta14','resultado'|None,'error'|None}`; `resultado` ∈ `Nuevo|Sobrescribe|Sin cambios`. Errores adicionales a los de `resolver_filas`: `Edad inválida`, `Pregunta 14 inválida`, `Tipo sin captura`, `Folio nulo`.
  - Payload hidden: JSON `[{"id": int, "edad": int, "p14": bool}, ...]` (solo filas `Nuevo`/`Sobrescribe`).
  - Confirm: valida forma del payload (lista no vacía ≤ `MAX_FOLIOS_POR_ARCHIVO`, ids int>0 únicos, edad vía `parsear_edad`, p14 bool estricto) o flash `Datos de importación inválidos. Repita la operación.`; por folio llama `guardar` y captura `CapturaError` contando omitidos; un commit. Flash: `{n} registro(s) guardado(s)` + `; {m} omitido(s) (folio nulo o tipo sin captura)` si m>0. Redirect a `defunciones.index`.

- [ ] **Step 1: Tests** (reusar `make_xlsx` de `tests/test_importar_folios.py`): `test_plantilla_headers`, `test_preview_nuevo_y_sobrescribe`, `test_preview_folio_nulo_error`, `test_preview_tipo_sin_captura`, `test_preview_ambiguo`, `test_preview_edad_y_p14_invalidos`, `test_confirm_guarda_y_audita`, `test_confirm_folio_vuelto_nulo_se_omite` (Review Focus 1: preview, marcar nulo, confirm → 0 escritos, flash con "omitido"), `test_confirm_payload_manipulado` (Review Focus 2: edad 999 / p14 "x" → flash inválido, nada escrito; id de tipo sin captura → omitido), `test_importar_requiere_permiso` (operador sin grant → redirect).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implementar (plantilla HTML sigue `folios/importar.html`: tabla previa limitada a `MAX_PREVIA_MOSTRAR`, badge por resultado/error).
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(defunciones): importación de edad y pregunta 14 desde Excel`.

### Task 6: Listado y exports Excel/PDF

**Files:**
- Create: `app/templates/defunciones/index.html`, `tests/test_defunciones_listado.py`
- Modify: `app/defunciones/__init__.py`, `app/reportes/__init__.py` (parametrizar exports)

**Interfaces:**
- Produces:
  - `respuesta_excel(query, anio, columnas=COLUMNAS_REPORTE, fila=fila_reporte, nombre='folios', hoja='Folios')` y `respuesta_pdf(query, anio, volver, columnas=COLUMNAS_REPORTE, fila=fila_reporte, titulo='Reporte de Folios')` — defaults conservan el comportamiento actual; el PDF escapa cada celda con `markupsafe.escape`.
  - `COLUMNAS_DEFUNCION = ['Folio', 'Año', 'Tipo', 'Centro', 'Estado', 'Nulo', 'Edad', 'Pregunta 14', 'Capturado por', 'Actualizado']`; `fila_defuncion(f: Folio) -> list` (Sí/No para Nulo y P14, vacío si no capturado, fecha dd/mm/aaaa en hora local).
  - `_filtrar_defunciones(query) -> (query, filtros)` sobre folios de tipos con captura, outer join `DefuncionDato`; filtros GET `anioCert`, `tipoCert`, `centroId`, `pregunta14` (`si`/`no`), `captura` (`capturado`/`pendiente`), `busqueda` (número).
  - Endpoints `defunciones.index` (paginado con `render_conteo`, `boton_limpiar`, migas), `defunciones.export_excel` `/defunciones/export/excel`, `defunciones.export_pdf` `/defunciones/export/pdf` — `login_required`. Botones Capturar/Importar visibles según `puede(...)`.

- [ ] **Step 1: Tests:** `test_listado_solo_tipos_con_captura`, `test_filtro_pendiente_y_capturado`, `test_filtro_pregunta14`, `test_export_excel_columnas_y_valores` (abrir con openpyxl: headers == `COLUMNAS_DEFUNCION`, fila con `45`, `Sí`), `test_export_excel_respeta_filtros`, `test_export_pdf_sobre_tope_redirige` (config `REPORTE_PDF_MAX_FILAS=1`), `test_reportes_export_sin_cambios` (export de reportes sigue con `COLUMNAS_REPORTE`). PDF real: añadir caso a `tests/test_pdf_escape.py` (corre en Docker).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `venv/bin/python -m pytest tests/test_defunciones_listado.py tests/test_exports_contenido.py tests/test_folios_exports.py -v` → PASS; en Docker: `docker compose run --rm app python -m pytest tests/test_pdf_escape.py tests/test_exports_contenido.py`.
- [ ] **Step 5:** `ui-consistency:verifying` sobre el listado. Commit `feat(defunciones): listado con exports Excel y PDF`.

### Task 7: Detalle del folio, e2e y documentación

**Files:**
- Modify: `app/templates/folios/details.html`, `app/folios/__init__.py` (`_contexto_detalle` sin cambios si la relación basta), `tests/e2e/servidor.py` (Defunciones con `captura_defuncion=True`; un folio nulo de Defunciones), `AGENTS.md`, `README.md` (módulo y permisos)
- Create: `tests/e2e/test_defunciones.py`, `tests/test_defunciones_detalle.py`

**Interfaces:**
- Consumes: `Folio.defuncion`, `TipoCertificado.captura_defuncion`, endpoint `defunciones.capturar`.

- [ ] **Step 1: Tests:** `test_detalle_muestra_datos_defuncion` (Edad 45, Pregunta 14 Sí), `test_detalle_sin_tarjeta_si_tipo_sin_captura`, `test_detalle_pendiente_muestra_enlace_capturar` (solo si `puede('defunciones.capturar')` y no nulo). E2E: capturar folio por teclado (Enter, edad, Sí, guardar) → aparece en "Últimos guardados"; cargar folio nulo → alerta y campos deshabilitados; sin problemas de navegador.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implementar tarjeta "Datos de defunción" (solo lectura) y seeds e2e; documentar en AGENTS.md (Architecture: `defunciones/`; Gotcha: bandera por tipo, bloqueo nulo, tabla en `TABLAS_ORDEN`, migración 0014) y README.
- [ ] **Step 4:** `venv/bin/python -m pytest` y `venv/bin/python -m pytest -m e2e` → PASS (correr `test_recorrido` entero; si el seed cambió conteos, actualizarlo en este commit).
- [ ] **Step 5:** Commit `feat(defunciones): datos en detalle del folio, e2e y docs`.

---

## UI checklists (ui-consistency:finding-patterns, read 2026-12-09)

Theme: Bootstrap 5.3 utilities + `var(--bs-*)` (light/dark via `data-bs-theme`); no literal colours/sizes in new markup. Scripts: external file in `static/js/`, loaded in `{% block extra_js %}` (as `escaneos/subir.html`); `main.js` already adds `X-CSRFToken` to every `fetch` (shared piece); messages from JS via `AppToast.mostrar(msg, tipo)` (shared piece, 4 callers).

**Capturar** against form page (sub-page of a section with a single card form) — from `entregas/create.html`, chosen (level 7: newest form page with a JS-assisted panel); family = sub-pages with `block migas`, 24 of 42 templates.
- [ ] migas — `migas([('Datos de defunción', url_for('defunciones.index')), ('Capturar', none)])` — 24 of 24 sub-pages; section index pages carry none (18 of 18)
- [ ] page header — `d-flex justify-content-between … mb-4`, `h4.fw-bold.mb-0` with `fas … me-2 text-primary` icon, "Volver" `btn-outline-secondary` on the right — 39 files
- [ ] content — `row justify-content-center > col-lg-10 > card border-0 shadow-sm > card-body p-4` — 37 files
- [ ] fields — `form-label fw-semibold` label + `form-control`/`form-select`, errors `text-danger small mt-1 role=alert` under the field — entregas/certificados/importar (all form pages)
- [ ] folio panel — `alert alert-light border small role=status aria-live=polite` like the sugeridos panel; nulo block = `alert alert-danger` + `<fieldset disabled>` — reference's panel (mechanism)
- [ ] estado shown with `estado_badge` / `nulo_badge` from `components/estados.html` — shared piece, 3 files
- [ ] submit — `btn btn-primary` inside the form, right-aligned `d-flex justify-content-end gap-2` — certificados/entregas
- [ ] request failure / success from JS — `AppToast.mostrar` — shared piece, not a new alert box
- [ ] not copied from entregas/create: Tom-select/range selection, sugeridos fetch, its title text

**Importar** against import page — from `folios/importar.html` (named in spec), 5 members of 5 (`*/importar.html`).
- [ ] header actions — "Descargar plantilla" `btn-outline-success` + "Volver" — 5 of 5
- [ ] help paragraph `text-muted mb-3` with `<code>` column names, upload form `enctype=multipart/form-data data-loading`, submit `btn btn-primary w-100` in `col-md-4` — 5 of 5
- [ ] preview — summary `alert alert-info|alert-danger role=status`, `table table-sm align-middle` + `thead.table-light`, `max_mostrar` cap, error as `badge bg-danger` — 5 of 5
- [ ] row result badges — `bg-success` Nuevo, `bg-warning text-dark` Sobrescribe, `bg-secondary` Sin cambios (the family uses success/secondary for act/no-op; warning for overwrite is new — report as new)
- [ ] confirm — hidden `csrf_token` + `payload`, "Cancelar" outline-secondary + "Confirmar importación" `btn-success` — 5 of 5

**Listado** (`defunciones.index`) against section list page — from `folios/index.html`, chosen (level 7: closest kind, same data); members: index pages with `render_conteo` 3 of 18.
- [ ] no migas (section index) — 18 of 18
- [ ] header actions — `btn-group` Excel `btn-success` / PDF `btn-danger` carrying `request.args` — 5 files; Capturar `btn-primary`, Importar `btn-outline-primary`, shown via `puede()`
- [ ] filters — card with `form method=GET row g-3 align-items-end`, `form-label small fw-semibold`, `form-select form-select-sm`, Filtrar `btn-primary btn-sm` + `boton_limpiar` — 4 files
- [ ] `render_conteo(pagination)` above table, `render_pagination` below — 3 of 3
- [ ] table — `table table-hover align-middle mb-0` in `card-body p-0`; folio cell links to `folios.details` `fw-bold text-decoration-none`; tipo badge with tipo colour; `estado_badge`, `nulo_badge`, Sí/No via `marca_si_no`
- [ ] empty — `td colspan text-center text-muted py-4` with `fa-2x mb-2 d-block` icon — folios/index
- [ ] not copied: its Validar dropdown, transferencias button, edit-state modal
