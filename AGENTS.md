# AGENTS.md

## Project

Folios de gestión — certificate folio tracking system for Dirección Provincial de Salud Santiago 1. Spanish-language UI.

## Stack

- **Backend:** Flask 3 + SQLAlchemy + Flask-Login + Flask-WTF (CSRF) + Flask-Limiter
- **DB:** MariaDB 11.4 via PyMySQL
- **Frontend:** Jinja2 + Bootstrap 5 + jQuery + SweetAlert2
- **PDF:** WeasyPrint (requires pango/cairo libs, see Dockerfile)
- **Excel:** openpyxl
- **Deploy:** Docker + Gunicorn (4 workers, 120s timeout) on port 8089 + Redis (rate limits compartidos, sin puerto expuesto)

## Commands

```bash
# Local dev (no Docker for app itself)
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
docker compose up -d db          # start MariaDB only
python3 init_db.py               # seed admin + certificate types
python3 run.py                   # Flask dev server on :8089
venv/bin/python reset_password.py <user|email> [--password X] [--by admin]  # reset contraseña; solo si DB_HOST resuelve desde el host
venv/bin/python migrar_escaneos.py [--aplicar]                     # escaneos <año>/<n>.jpg → <año>/<tipo_id>/<n>.jpg (simula sin --aplicar)
venv/bin/python vaciar_tablas.py [--by USER]                        # vacía todas las tablas menos usuarios (doble confirmación: s + BORRAR)
scripts/db_root_password.sh verificar|mostrar|cambiar [--password X] [--app-lan]      # clave de root de MariaDB (autocontenido: corre en la carpeta del despliegue; la real no es legible, solo restablecible)

# Full Docker stack
docker compose up -d             # app on :8089 (phpMyAdmin: docker compose --profile tools up -d phpmyadmin)
docker compose exec app python reset_password.py <user|email> [--password X] [--by admin]  # reset contraseña (imprime la nueva si se omite)

# Tests (pytest, SQLite in-memory)
pip install -r requirements-dev.txt
python3 -m pytest
pip install -r requirements-e2e.txt && playwright install chromium
python3 -m pytest -m e2e         # recorrido en navegador (tests/e2e), excluido por defecto en pytest.ini

# Migraciones (Flask-Migrate; DATABASE_URL opcional, si no usa DB_* de .env)
FLASK_APP=run.py venv/bin/flask db upgrade              # DB nueva
FLASK_APP=run.py venv/bin/flask db check                # esquema == modelos
# DB existente pre-migraciones: FLASK_APP=run.py flask db stamp 0001_baseline (una vez) y luego upgrade
```

Test suite exists (`tests/`, pytest; `requirements-dev.txt` incluye `requirements.txt`). No linter, formatter, or typecheck commands exist in this repo. Python 3.11 (`.python-version`, igual que el Dockerfile): un venv de otra versión del sistema se rompe al actualizar Python (`No module named 'encodings'`) → recrearlo con `uv venv -p 3.11 venv`.

Release de la imagen: `scripts/publicar_imagen.sh` (exige árbol limpio, HEAD == origin, VERSION citado en README/compose deploy/descripción Hub y tag inexistente en Hub; build + push `:<VERSION>`/`:latest` + descripción vía `scripts/dockerhub_descripcion.py [--dry-run]`). Descripciones públicas: los textos cortos de Docker Hub (≤100 caracteres) y del «About» de GitHub salen de **un solo archivo**, `scripts/descripciones.py` (cambiar ahí cuando el sistema gane/pierda un módulo). `publicar_imagen.sh` exige la entrada «Novedades de <VERSION>» en `docker-hub-description.md`, sube la descripción larga de Hub (`scripts/dockerhub_descripcion.py`) y luego actualiza GitHub (`scripts/github_descripcion.py`, vía `gh`; ambos aceptan `--dry-run`). `tests/test_scripts.py::test_la_documentacion_publica_sigue_a_VERSION` falla si se sube `VERSION` sin tocar README, compose de deploy, descripción de Hub o `docs/despliegue.md`. `tests/test_readme.py` exige que el README (la portada de GitHub, que se actualiza con cada push) liste toda migración nueva (`migrations/versions`), apunte el `flask db stamp` de `init_db` a la última revisión y documente cada blueprint con prefijo en la tabla de Módulos: una migración o módulo nuevo sin README rompe los tests. No subir la descripción de Hub antes de publicar la imagen: citaría un tag que aún no existe.

Credenciales Hub: entorno (`DOCKERHUB_USERNAME`/`DOCKERHUB_TOKEN`) o, si faltan, `~/.config/folios-gestion/dockerhub.env` (fuera del repo, exige chmod 600; otra ruta con `DOCKERHUB_ENV_FILE`); nunca de `~/.docker/config.json`.

Producción (`debsrv`, `~/Docker/dpss1_folios`): **el mantenedor la actualiza a mano; el agente no la toca**. Ni conectarse, ni probar el acceso por SSH, ni ejecutar nada allí. Un release termina cuando la imagen y las descripciones están publicadas y verificadas; los pasos para el servidor (respaldo, `curl` del compose, `pull` + `up -d`) se le dan al mantenedor solo si los pide.

Dependencias: `venv/bin/pip-audit -r requirements.txt` (en `requirements-dev.txt`) antes de cada release — las versiones están fijadas y los CVE no llegan solos.

## Environment

Requires `.env` (copy from `.env.example`). Critical vars:
- `SECRET_KEY` — app refuses to start without it. Generate with: `python -c "import secrets; print(secrets.token_hex(32))"`
- `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`

## Architecture

```
app/
  __init__.py      # create_app(), registers all blueprints, error handlers, /health endpoint
  config.py        # Config loads .env via dotenv; DevelopmentConfig adds DEBUG=True
  extensions.py    # db, login_manager, migrate, csrf, limiter singletons
  models/          # SQLAlchemy models (Usuario, Centro, TipoCertificado, Folio, etc.)
  services/        # lógica transversal: audit.py (log_audit), queries.py (get_or_404), excel.py
  decorators.py    # edit_required (permisos de edición por ruta)
  utils.py         # utcnow() para defaults de columnas DateTime
  auth/            # /auth/login, /auth/logout
  dashboard/       # /dashboard (KPIs + chart APIs)
  recepcion/       # /recepcion — register folio ranges + PDF/Excel export
  folios/          # /folios — list/manage individual folios
  defunciones/     # /defunciones — edad + pregunta 14 de folios de tipos con captura (captura rápida, import, listado/exports)
  entregas/        # /entregas — assign folios to health centers
  devoluciones/    # /devoluciones — record returns
  reportes/        # /reportes — PDF/Excel export
  escaneos/        # /escaneos — subida de folios escaneados JPG
  usuarios/        # /usuarios — user CRUD
  centros/         # /centros — health center CRUD + list PDF/Excel export + xlsx import
  certificados/    # /certificados — certificate type CRUD
  auditoria/       # /auditoria — audit log
  permisos/        # /permisos — permisos granulares por usuario (admin)
  marca/           # /marca — marca de la app: nombre, subtítulo, logo, favicon (admin)
  temas/           # /temas — pestañas Colores (paleta) y Fuentes (familia + tamaño del texto), admin; catálogos en services/temas.py
  backup/          # /backup — copias de respaldo y restauración (admin)
  inspecciones/    # /inspecciones — panel de inconsistencias (services/inspecciones.py)
  sincronizacion/  # /sincronizacion — sync folios → Google Sheets (services/gsheets.py; pestaña de folios + pestaña «BIRMM» con lo capturado, mismo `_upsert`)
  pwa/             # /manifest.webmanifest + /sw.js (app instalable Android/iOS)
  main/            # `/` redirects to dashboard
migrar_al_arrancar.py  # entrypoint Docker: flask db upgrade antes de gunicorn
run_worker.py      # servicio compose `sync-worker` (APScheduler, tick 1 min, latido para healthcheck_worker.py)
  templates/       # Jinja2 templates (shared across blueprints)
  static/          # CSS/JS/images
```

## Conventions

- Each module is a Flask blueprint in its own directory under `app/`. Blueprint registration happens in `app/__init__.py`.
- Models live in `app/models/`, imported via `app/models/__init__.py`.
- Forms use Flask-WTF (WTForms). CSRF is enabled globally.
- Routes requiring auth use `@login_required`. Login rate-limited to 10/min.
- All user-facing text is in **Spanish**.
- DB column names use camelCase in the database (e.g. `folioInicial`, `tipoCert`), but SQLAlchemy models map to `snake_case` attributes with `_id` suffixes for foreign keys (e.g. `tipoCert_id`, `centro_id`).
- Error pages are rendered inline in `app/__init__.py` via `render_template_string`.

## Gotchas

- `SECRET_KEY` must be set in `.env` or the app raises `RuntimeError` on startup (`app/config.py:10`).
- App config selected via `FLASK_CONFIG` (`development`/`production`), default **production**. Docker forces `FLASK_CONFIG: production` in `docker-compose.yml`; local debug needs `FLASK_CONFIG=development`.
- `init_db.py` creates admin with a **random password** printed once to console — no fixed default anymore.
- Migrations: DBs existentes pre-migraciones requieren `flask db stamp 0001_baseline` una vez antes de `flask db upgrade` (ver README para SQL de duplicados previo a `0002_integrity`). `0003_indexes` cambia índices de `folios`/`audit_logs` — crea los compuestos antes de dropear los simples porque el FK `folios.tipoCert_id` exige un índice. **El stamp es a la revisión que el esquema YA tiene**: DB creada con `init_db.py` (`create_all` con los modelos actuales, `alembic_version` vacía) falla en `0001_baseline` con `Table '…' already exists` → stamp a la última revisión reflejada por las tablas presentes (hoy `0020_devuelto_vacio`), no a `0001` (fallaría igual en `0004`). Ver README → "Síntoma Table '…' already exists".
- Auto-migrate: la imagen tiene `ENTRYPOINT docker-entrypoint.sh` → `migrar_al_arrancar.py` (`flask db upgrade` con `GET_LOCK` de MariaDB) antes del `CMD`. Solo `app` migra (`sync-worker` lleva `AUTO_MIGRATE: "false"`; `AUTO_MIGRATE=false` lo apaga del todo). Falla de migración → exit 1, el contenedor no arranca. Base con tablas y sin revisión de alembic (`init_db.py` sin stamp) → **no** migra, avisa y arranca (el upgrade fallaría en `0001`). `docker compose exec` no pasa por el entrypoint. Sin esto, una imagen con migración nueva daba 500 `Unknown column` con la app "healthy".
- Si `alembic_version` trae una revisión desconocida (cadena de migraciones ajena), `upgrade`/`check` fallan con `Can't locate revision`: fijarla a `0001_baseline` con `UPDATE alembic_version` y subir (ver README → "DB con cadena de migraciones ajena"). `db check` quedará con extras heredados inofensivos.
- `/auth/logout` is POST-only (navbar renders a form with CSRF token); GET returns 405.
- Rate limits: `RATELIMIT_STORAGE_URI` (default `memory://` para dev; compose inyecta `redis://redis:6379` para que los 4 workers compartan el contador). El cliente `redis` va en `requirements.txt`: Flask-Limiter construye el storage *eager* en `init_app` → sin el paquete la app no arranca (gunicorn exit 3). `RATELIMIT_SWALLOW_ERRORS=true` (fail-open si Redis cae). El límite solo cuenta peticiones que llegan al view: las rechazadas por CSRF global (400) no consumen cuota.
- Sesiones: login marca la sesión como permanente con timeout de 8 h (`PERMANENT_SESSION_LIFETIME`).
- Rate limit global: `RATELIMIT_DEFAULT=300 per hour` cubre toda ruta sin límite propio (exports, listados, API). Las rutas con límite propio (login 10/min) no lo heredan. Ajustable por env.
- Exports: `neutralizar_formulas()` en `app/services/excel.py` evita que nombres que empiezan con `=` se escriban como fórmula en los .xlsx.
- WeasyPrint needs system pango/cairo libraries — only available in the Docker image, not a bare venv.
- `init_db.py` is idempotent (checks for existing admin/types before inserting).
- Credenciales de MariaDB: `MYSQL_ROOT_PASSWORD`/`MYSQL_PASSWORD` solo valen en la **primera** inicialización del volumen. Si `.env` cambia sin `ALTER USER`, la app queda "healthy" (el healthcheck no toca DB) pero cualquier query da 500. Ver README → "Rotar credenciales de MariaDB". El usuario de la app es `folios_app` (privilegios solo sobre `DB_NAME`); `DB_USER=root` emite warning en cada arranque.
- The `/` route redirects to `/dashboard`; there is no landing page.
- Health check endpoint: `GET /health` returns `{"status": "ok"}` y está **exento** de rate limits (el healthcheck de compose lo pingea cada 30 s).
- `SECRET_KEY` de ejemplo (`change-me-in-production`, `cambie-…`) también aborta el arranque, no solo la ausencia.
- `SESSION_COOKIE_SECURE` **default `false`**: con `true` sobre HTTP plano el navegador descarta la cookie y el login no persiste. Activar solo detrás de TLS (`SESSION_COOKIE_SECURE=true` + `TRUST_PROXY=true`).
- `load_user` (`app/__init__.py`) devuelve `None` si `Usuario.activo` es falso: desactivar un usuario corta su sesión viva.
- Permisos: `admin_required` y `edit_required` viven en `app/decorators.py` y ya incluyen `login_required`. No redefinirlos por blueprint.
- Permisos granulares: catálogo en `app/services/permisos.py` (`PERMISOS`, jinja global `puede()`, decorator `permiso_requerido` en `app/decorators.py`). Los grants por usuario (`permiso_usuarios`) **solo suman** al rol base (`edit`/`admin`) — nunca lo restan; para quitar capacidad use el rol o desactivar. `grants_de` cachea en `g` solo dentro de request context (los tests sin request ven estado real). Excepción importante: `usuarios.gestionar` concedido a no-admin **no** permite crear/editar/desactivar usuarios administradores, asignar rol `admin` ni autoeditarse (guards en `app/usuarios/__init__.py`).
- Tests ciegos a dos bug classes: la suite corre SQLite sin `PRAGMA foreign_keys` (los DELETE que violan una FK no revientan — los protege `_folios_usados` en recepción y `TABLAS_ORDEN` en backup, con tests de regresión de comportamiento) y sin transacciones concurrentes ni isolación REPEATABLE READ (los fixes de carrera —`ultimo_admin_excluido` con `FOR UPDATE`, rechequeo de solape con `bloquear=True`— están comentados en su código, sin test posible en SQLite).
- Marca: tabla singleton `marca_config` (logo/favicon = BLOB en DB, no volumen Docker). Inyectada como `marca` en todos los templates (`marca_template_dict` en `app/models/marca.py`, cache por request, fallback a defaults si la DB falla — las páginas de error deben renderizar sin DB). `/marca/logo` y `/marca/favicon` son **públicas** (login sin sesión) y `@limiter.exempt` (el favicon se pide en cada carga). PDFs: `app/services/pdf.py::encabezado_pdf/logo_pdf` (data-URI, WeasyPrint). **Sin SVG** (`MIME_POR_EXTENSION`): se serviría inline → XSS same-origin; bytes con mime fuera de la lista segura se sirven como `attachment` (cubre logos heredados y `logo_mime` de respaldos).
- Copias: `app/services/backup.py` (`TABLAS_ORDEN` fijo: borrado en orden inverso, inserción en orden de FK, todo en UNA transacción). La restauración **reemplaza total** las tablas; `alembic_version` no viaja en el respaldo. Auditoría `BACKUP`/`RESTORE` se escribe después del commit (sobrevive aunque la copia reemplace `audit_logs`). `MAX_CONTENT_LENGTH` default 32 MB por el upload del respaldo.
- Tolerancia al esquema (`app/services/backup.py`): el respaldo guarda `meta.esquema`; al restaurar se compara con el schema actual — columnas nuevas quedan fuera del INSERT (SQLAlchemy/DB aplican default o NULL), obsoletas se ignoran, y una NOT NULL sin default **bloquea** con `ErrorRespaldo`. Se vacían TODAS las tablas de `TABLAS_ORDEN` (no solo las del archivo) para evitar FK huérfanas, y se rechaza un respaldo sin usuarios (lockout). Respaldos viejos sin `meta.esquema` exigen `meta.alembic` == actual. Flujo en 2 pasos: `POST /backup/previsualizar` (analiza, guarda el JSON en `app/backup/staging.py` con token de sesión, 30 min) → `POST /backup/restaurar` (token de un solo uso).
- Dumps SQL (copia de desastre): `scripts/dump_db.sh` / `scripts/restore_db.sh` corren `mariadb-dump` **dentro del contenedor `db`** (la app no lleva el cliente; el usuario `folios_app` no tiene `LOCK TABLES`/`SHOW VIEW`, se usa root con `MYSQL_PWD`). Salida a `backups/` (ignorado por git). Si la base tiene `alembic_version`, viaja en el dump → tras restaurar, `flask db upgrade`.
- KPIs: `app/services/kpis.py::conteos_folios` es la única fuente de dashboard y reportes; `entregado`/`devuelto` excluyen nulos.
- Timestamps: columnas `created_at`/`createAt`/`fecha` se guardan en UTC naive; se renderizan con el filtro `|localtime` (honra `TZ`, compose pone `America/Santo_Domingo` por defecto). Los campos `fechaEntrega`/`fechaDevolucion` son `Date` de negocio y van en hora local.
- Fechas en UI: siempre dd/mm/aaaa, independiente del locale del navegador. Los inputs de fecha son texto + **flatpickr** (CDN, `dateFormat: 'd/m/Y'`, init en `main.js`, clase `.flatpickr`); en forms WTForms usa `FechaLatinaField` (`app/form_fields.py`, acepta dd/mm/aaaa e ISO como fallback) y en filtros `parsear_fecha()` (`app/utils.py`). No reintroducir `<input type="date">`: su formato lo decide el locale del navegador.
- DataTables **no** se sirve globalmente: `base.html` solo declara los bloques `datatables_css`/`datatables_js`; las páginas que usan `.data-table` o `dtConfig` los llenan con `{% include 'components/datatables_css.html' %}` / `datatables_js.html` (van juntos: assets + init con guard de colspan). Si una página nueva usa DataTables y olvida el include, la tabla queda sin inicializar (sin error en consola hasta el click).
- `RecepcionForm` limita el rango a `MAX_FOLIOS_POR_RECEPCION` (10000) folios; el chequeo de solape se repite dentro del `try` de `recepcion/create`, bajo el `FOR UPDATE` de `_next_rango_id`, porque la validación del form corre antes del lock.
- Escaneos: JPG en `SCANS_FOLDER` (env, default `<raíz>/scans`), montado en Docker como `./scans:/app/scans`. **Ownership**: si `scans/` no existe en el host, Docker la crea como root y `appuser` (UID 1000) no puede escribir → toda subida falla con "Error al guardar"; crear antes del primer arranque (`mkdir -p scans && chown 1000:1000 scans`). El único gate de nombre es `NOMBRE_RE` en `app/services/escaneos.py` (`^(\d{1,10})\.(jpg|jpeg)$`): `EscaneoForm.archivos` **no** lleva `FileAllowed` a propósito — un no-JPG no debe abortar el lote; los inválidos se reportan por archivo y no se escriben.
- Tests PDF (`test_pdf_escape`, `test_exports_contenido::…pdf`) requieren pango/cairo: corren en Docker, no en un venv bare.
- Tests: **un solo usuario autenticado por test**. El fixture `app` mantiene un app context activo y Flask lo reusa en cada request ⇒ `g._login_user` (caché de Flask-Login) se comparte entre test clients del mismo test: un segundo client ve al usuario del primero. En producción no aplica (context por request).
- Subida de escaneos por tandas: `/escaneos/subir` admite hasta 2000 JPG por subida (`MAX_ARCHIVOS_POR_SUBIDA`). `static/js/escaneos_subida.js` los envía por XHR secuencial en peticiones de ≤50 archivos / ≤24 MB (caben en `MAX_CONTENT_LENGTH` 32 MB, nginx `client_max_body_size 32m` y `max_form_parts` 1000 de Werkzeug) y pinta la barra con `xhr.upload.onprogress`. El mismo endpoint responde JSON con `Accept: application/json` (reporte, o `{error}` 400); el servidor limita a `MAX_ARCHIVOS_POR_PETICION` (100) y sigue siendo el único gate de nombre/JPEG. El form **no** lleva `data-loading` (el JS deshabilita todo mientras sube; sin JS cae al POST normal ≤100 archivos). Límite propio `ESCANEOS_RATELIMIT` (default `1000 per hour`): una subida de 2000 son ~40 peticiones y el global (300/h) la cortaría. Si un lote falla (tras un reintento, o error no transitorio) la subida se detiene y los restantes salen como «No enviado». E2E en `tests/e2e/test_subida_escaneos.py` (corre después de `test_recorrido`: marca folios como escaneados).
- Importar digitado/nulos (`/folios/importar*`): plantilla `folio, anio, tipo` (`anio`/`tipo` opcionales por celda; se acepta también el formato viejo de solo `folio`, vía `leer_filas(..., opcionales=)`). Una fila que coincide con **más de un** folio es "Ambiguo" y no se marca — nunca se marcan todas las coincidencias de un número. El payload del confirm son **ids de folio**, no números.
- Escaneos: además de `NOMBRE_RE`, el contenido debe empezar con la firma JPEG (`FF D8 FF`, `es_jpeg`); si no, `contenido_invalido` y no se escribe. Reemplazar un JPG existente se permite pero se reporta (`reemplazado`). Layout `<SCANS_FOLDER>/<año>/<tipo_id>/<número>.jpg` (id, no nombre); el form de subida exige tipo. El layout anterior `<año>/<número>.jpg` solo se lee en `validar_carpeta` (inequívoco → marca; varios tipos → `ambiguos`, no se toca en ningún sentido) y se migra con `migrar_escaneos.py [--aplicar]` (`migrar_legados`).
- Reportes: el Excel se genera `write_only` + lotes keyset (`_folios_por_lotes`, orden `(folio, id)`). **No usar `yield_per` con `selectinload` en MariaDB**: PyMySQL abre un cursor sin buffer, las consultas de selectinload van por la misma conexión y cortan el stream (salía solo el primer lote; SQLite no lo reproduce) (neutralización de fórmulas celda a celda con `celda_segura`, no `neutralizar_formulas`); el PDF se niega por encima de `REPORTE_PDF_MAX_FILAS` (default 5000) y redirige con aviso.
- `folios.estado` tiene CHECK `ck_folios_estado` (`ESTADOS_FOLIO` en `app/models/folio.py`: disponible/entregado/devuelto/perdido). `nulo`/`digitado`/`escaneado` son banderas, no estados. La migración 0009 aborta con mensaje si encuentra estados fuera de catálogo.
- Login: con usuario inexistente se verifica igual contra `_hash_senuelo()` para no filtrar por timing qué usernames existen.
- Cantidad sugerida (`app/services/sugeridos.py::sugerencias_centro`): consumo = **devoluciones** del centro en `SUGERIDO_VENTANA_MESES` ÷ min(ventana, meses desde su primera entrega); objetivo = manual (`centro_objetivos`, un registro por centro×tipo, vacío = automático) o `ceil(consumo × SUGERIDO_MESES_COBERTURA)`; sugerido = max(0, objetivo − pendientes `entregado` no nulos del centro). El manual es **existencia objetivo**, no "a entregar". Se edita en `/centros/<id>/objetivos` (`centros.gestionar`, auditado) o en lote con `/centros/objetivos/importar` (xlsx `centro, tipo, cantidad`; la plantilla `/centros/objetivos/plantilla` sale **prellenada** con todos los centros×tipos activos; cantidad vacía = automático, lo que no viene en el archivo no se toca); ambos escriben por `_aplicar_objetivo` en `app/centros/__init__.py`; `/centros/<id>/api/sugeridos` alimenta el panel de `entregas/create` (armado con `textContent`). `centro_objetivos` está en `TABLAS_ORDEN` tras `transferencia_folios`.
- Assets de terceros: **sin CDN**. Viven en `app/static/vendor/<lib>/<versión>/` (ver su `README.md`: origen, licencia, cómo actualizar) y se referencian con `url_for('static', …)` conservando el `integrity` SRI. `tests/test_vendor.py` falla si aparece una URL externa o si un archivo no coincide con su hash. **Nunca versión flotante + `integrity`** (pasó con `sweetalert2@11`: el CDN sirvió 11.26.26 y el navegador bloqueó el script). `create_app` registra `font/woff2`/`font/ttf` (la imagen slim no trae `/etc/mime.types`).
- UI compartida: colores de estado en `components/estados.html` (`estado_badge`, `marca_si_no`, `nulo_badge`; Entregado = `bg-info text-dark`, Nulo = `bg-danger`) — `reports.js` replica el mapa a mano. Migas: `{% block migas %}{{ migas([(texto, url), …, (actual, none)]) }}{% endblock %}` (`components/migas.html`). Listados: `render_conteo(pagination)` y `boton_limpiar(url)` de `components/pagination.html`. Nueva recepción/entrega/devolución son **estilo factura**: encabezado + tabla de renglones (un renglón = un rango Tipo · Año · Desde · Hasta) + pie con totales + acciones, con `components/factura_items.html` (macro `factura_items`) y `static/js/factura_items.js` (`FacturaItems.iniciar({contenedor, validar(fila, ctx), alCambiar})`; cada cambio revalida **todos** los renglones en orden para detectar repetidos). Recepción envía `items-<i>-tipoCert/anioCert/folioInicial/folioFinal` (`RecepcionLoteForm`, hasta 50 renglones, todo o nada; `/recepcion/api/solape` para el aviso en vivo; en tests usar `datos_recepcion()` de `tests/conftest.py`). Entrega/devolución convierten los renglones en el `select#folio-select[name=folio_ids][data-sin-listbox]` oculto (`FacturaItems.llenarSelect`), así el servidor y `confirmar.js` no cambian; un rango con huecos registra solo los folios válidos y lo dice en el renglón. `data-sin-listbox` excluye un `select[multiple]` del conversor a casillas de `main.js`. Recepción confirma con `data-confirm-factura` (lee `form.facturaResumen()`). Filtros de año: `anios_con_folios()` (`app/services/queries.py`, años con datos + el actual). Menú lateral: lista de secciones al inicio de `components/sidebar.html` (activo por blueprint, `endpoint.split('.')[0]`).
- CSP (`apply_security_headers` en `app/__init__.py`): `script-src 'self' 'nonce-…'` con nonce nuevo en cada petición (`before_request`). Todo `<script>` inline debe llevar `nonce="{{ csp_nonce() }}"` (también en `render_error`) y **no se permiten manejadores inline** (`onclick=`…): usar `data-*` + `addEventListener` (ver `[data-kpi]`, `[data-marcar-folio]`, `[data-cerrar-details]` en `main.js`). `tests/test_csp.py` lo vigila. `style-src` admite `'unsafe-inline'`. Válvula: `CSP_REPORT_ONLY=true` (env) cambia a solo-reporte sin tocar código.
- Recorrido E2E (`tests/e2e/`, marcador `e2e`, excluido por `addopts` de `pytest.ini`): `servidor.py` siembra una SQLite propia (datos fijos: Hospital Central con 12 Defunciones pendientes, etc.) y las pruebas de `test_recorrido.py` **van en orden y comparten estado** (objetivo manual → sugerido → entrega → devolución): correr el módulo entero. El fixture autouse `sin_problemas_de_navegador` falla ante cualquier error de consola/CSP/red; una prueba que provoca uno a propósito (404, script inyectado) debe quitarlo de `vigia.problemas`. Cambiar textos, ids o selectores de la UI puede romperlo: actualizar el recorrido en el mismo commit.
- PWA (`app/pwa/__init__.py`): `/manifest.webmanifest` (nombre = marca) y `/sw.js` (lee `app/static/pwa/sw.js`) van en la **raíz** — el alcance de un SW es la carpeta desde donde se sirve; desde `/static/` no controlaría la app. Ambas públicas, `@limiter.exempt`, `Cache-Control: no-cache`. El SW **solo** cachea `/static/*` (cache-first, purga otras `?v=` del mismo path) + `offline.html`; nunca HTML/API (datos y tokens CSRF). Cambiar `PRECACHE`/política → subir `VERSION` en `sw.js`. Botón `[data-pwa-instalar]` (navbar + login) arranca `d-none`; `pwa.js` lo muestra con `beforeinstallprompt` (Android, exige HTTPS) o en iOS (instrucciones manuales). Íconos generados con el glifo `fa-file-waveform` sobre `#1E40AF`.
- Caché de assets: `url_for('static', …)` agrega `?v=<sha256[:12]>` del contenido a todo lo que no es `vendor/` (`_registrar_huella_static` en `app/__init__.py`). Sin eso, tras desplegar en otro servidor el navegador mezclaba HTML nuevo con `main.css` viejo en caché (títulos de sección del sidebar invisibles en modo claro). `.sidebar` define su propio `color` para que ningún texto del menú herede el del body.
- BIRMM (antes «Datos de defunción»; solo cambió el nombre visible, rutas `/defunciones`, permisos `defunciones.*` y tablas siguen igual) (`app/defunciones/`, `app/services/defunciones.py`): tabla 1:1 `defuncion_datos` (edad 0–130 con CHECK `ck_defuncion_edad`, `pregunta14` = código 1–7 de `P14_OPCIONES` en `app/models/defuncion_dato.py` con CHECK `ck_defuncion_p14` — la única fuente de los textos; `parsear_p14` acepta código o texto de la opción; la migración 0015 descartó los Sí/No previos —, `pregunta22` = código 1–9 de `P22_OPCIONES` con CHECK `ck_defuncion_p22`, **nullable** (lo capturado antes de 0019 queda NULL; captura/importación/edición la exigen), `user_id` = último que guardó) en `TABLAS_ORDEN` tras `transferencia_folios`. Solo tipos con `tipo_certificados.capturaDefuncion` (atributo `captura_defuncion`, editable en Certificados; la migración 0014 la activa **solo** para el nombre exacto "Defunciones", nunca por nombre en código). `services/defunciones.py::guardar` es la única puerta de escritura: rechaza folios **nulos** y tipos sin captura (el JS solo avisa), exige edad, P14 y P22, audita `INSERT`/`UPDATE` con `folio_numero` y no hace commit. Si un folio con datos se marca nulo después, los datos quedan pero ya no se editan. **Editar/eliminar** (`/defunciones/<folio_id>/editar|eliminar`, `admin_required`, columna Acciones del listado solo para admin): editar pasa por `guardar`; `services/defunciones.py::eliminar` borra la fila y audita `DELETE` (el folio vuelve a pendiente). El emparejamiento folio/año/tipo de todas las importaciones de folios vive en `services/emparejar_folios.py::resolver_filas` (Ambiguo/Repetido/No existe). `reportes.respuesta_excel/respuesta_pdf` aceptan `columnas`, `fila`, `nombre`, `titulo`/`hoja` y `opciones` (loaders extra). **Acceso**: `before_request` del blueprint (`tiene_acceso()`: admin o grant `defunciones.capturar`/`importar`, ambos default `admin`) cubre listado, exports, captura e importación; el sidebar y la tarjeta del detalle del folio usan la misma regla. **Alcance**: un no-admin solo ve lo que **él** capturó (`DefuncionDato.user_id` = último que guardó), y `guardar(..., solo_propios=True)` rechaza sobrescribir datos de otro (`ERROR_AJENO`; si otro usuario edita un folio, pasa a ser de él). `/defunciones/api/folio` no devuelve edad/P14 ajenos. El listado y sus exports muestran **solo folios capturados** (con edad; los pendientes no salen para nadie) y sin columnas Estado/Nulo. Los tests viejos usan `admin_client`; los de grants, un operador con `PermisoUsuario`. El e2e da el grant al `operador` en `servidor.py`.
- Año por defecto en listados: `app/services/queries.py::anio_solicitado()` — `anioCert` **ausente** = año en curso, **vacío** (`anioCert=`) = «Todos», número = ese año. Lo usan Folios, Reportes (página, API y exports), Defunciones, Entregas, Devoluciones (año de `fechaEntrega`/`fechaDevolucion`) y Recepción (`anioCert`, exports incluidos). El año en curso rige **siempre** que no se elija otro, también al buscar un número o dar `desde`/`hasta` (pedido explícito; antes un `omitir_defecto` lo soltaba). El select es el macro `components/filtro_anio.html`; todo código que reconstruya el query string debe **conservar** `anioCert=` vacío (`reports.js`, los «volver» de los PDF) — soltarlo convierte «Todos» en el año en curso. `boton_limpiar` cuenta el año solo si difiere del año en curso (`anio_en_curso()`). `tests/test_filtro_anio.py`.
- Dashboard (`app/dashboard/__init__.py`): filtros `anioCert` (misma regla que los listados), `centroId` (folios **entregados** a ese centro, como Reportes: con centro, «Disponibles» es 0) y `tipoCert`. `_filtros()` los lee y `index`, `/api/folios_por_tipo` y `/api/tendencia` los comparten; el template arma los query strings de sus `fetch` (`qs_tendencia` usa `anio`, `qs_desglose` usa `anioCert`) — un filtro nuevo debe sumarse en ambos. `/api/tendencia`: `anio` ausente = año en curso (12 meses), `anio=` vacío = un punto por año (`agrupacion: 'anio'`, barras); devuelve totales (`entregas`, `devoluciones`) **y** `por_tipo` (id, nombre, color, series); los totales son la suma de `por_tipo` (misma consulta, `_series`) y solo salen los tipos con movimientos. El botón Entregas/Devoluciones del gráfico solo cambia la métrica en el cliente. `/api/disponibles_por_tipo` no se usa en ningún lado y sigue fijo al año en curso. `tests/test_dashboard_filtros.py`.
- Centros (`app/centros/`): `before_request` del blueprint exige admin o grant `centros.gestionar`/`centros.importar` (`tiene_acceso()`), **salvo** `/centros/<id>/api/sugeridos`, que lo usa Nueva entrega (operadores). Sin acceso, el sidebar no muestra Centros y el detalle del folio muestra el nombre del centro sin enlace (`enlace_centro` en `folios/details.html`). El orden de «Operación» depende del rol (`sidebar.html`): admin en orden de flujo; el resto Dashboard, Devoluciones, Entregas, Folios, Reportes y luego lo que dé un grant.
- Devolución en blanco (`/devoluciones/create`, casilla `en_blanco` → `services/movimientos.py::liberar_en_blanco`): copia la entrega a `devolucion_vacia_folios` (con fecha y usuario de la devolución), la borra de `entrega_folios` (así `uq_entrega_folios_folio_id` admite la re-entrega) y deja el folio `devuelto_vacio`. `ESTADOS_ENTREGABLES` (`app/models/folio.py`) = `disponible` + `devuelto_vacio`: lo usan Nueva entrega/importar, KPIs (`conteos_folios`), dashboard, sugeridos y el filtro «Disponible» de Folios/Reportes — un `devuelto_vacio` cuenta como disponible. El detalle del folio lo muestra en «Entregas anteriores devueltas vacías». `devolucion_vacia_folios` va en `TABLAS_ORDEN` tras `transferencia_folios`.
- Módulo «Recepción Nivel Central» = blueprint `recepcion` (solo nombre visible: menú, migas, título del listado, encabezado del PDF e Inspecciones; ruta `/recepcion` y permisos `recepcion.*` siguen igual).
- Módulo «Estados» = blueprint `folios` (solo cambió el nombre visible: menú, título y migas; ruta `/folios`, permisos `folios.*` y endpoints siguen igual).
- Menú lateral en escritorio: `.sidebar .nav-link` usa `padding: 0.3rem 1rem` dentro del media query de escritorio para que los 18 ítems del admin quepan en 900 px (`test_menu_lateral_cabe_en_la_ventana`). Un ítem nuevo vuelve a romperlo: compactar o agrupar.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- When graphify-out/graph.json exists, use the graph before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. For a precise structural lookup, run a terse `file:line` command — `graphify def NAME`, `graphify callers NAME` / `graphify callees NAME` (add `--depth 3` for callers of callers), `graphify chain FROM TO`, `graphify importers FILE`, `graphify tests NAME`, or `graphify outline FILE`; `callers` already cross-checks with rg, so do not grep again to confirm. Use `graphify query "<question>"` for a broad question about how a feature spans files. Read raw files only for the lines these commands point to. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
