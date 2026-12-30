# Gestión de Folios - Dirección Provincial de Salud Santiago 1

Sistema de gestión de certificados del Departamento de Bioestadística.

## Requisitos

- Docker y Docker Compose
- Python 3.11+

## Instalación con Docker

```bash
# Iniciar servicios
docker compose up -d

# Acceder a la app
http://localhost:8089

# phpMyAdmin (opcional, tras profile "tools")
docker compose --profile tools up -d phpmyadmin
http://localhost:8081
```

## Despliegue en otro servidor (imagen publicada)

Para instalar en un servidor **sin código fuente ni compilación**, use la imagen
pública de Docker Hub y el compose de despliegue (no el `docker-compose.yml`
del repo, que construye desde el código):

```bash
mkdir -p /opt/folios && cd /opt/folios
curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/docker-compose.deploy.yml
curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/.env.example

cp .env.example .env && chmod 600 .env   # editar SECRET_KEY y claves DB
mkdir -p scans secrets && sudo chown -R 1000:1000 scans secrets

docker compose -f docker-compose.deploy.yml pull
docker compose -f docker-compose.deploy.yml up -d

# el contenedor app aplica las migraciones al arrancar (docker-entrypoint.sh);
# init_db después (ver docs/despliegue.md §6)
# tablas faltantes + admin con contraseña aleatoria (impresa una vez)
docker compose -f docker-compose.deploy.yml exec app python init_db.py

curl -fs http://localhost:8089/health        # {"status": "ok"}
```

Imagen: `m809/folios-gestion:<tag>` (tags: `1.30.0`, `latest`).
La **única fuente** de la versión es el archivo [`VERSION`](VERSION) de la raíz:
viaja en la imagen (`COPY . .`), se lee al arrancar (`app/version.py`) y se
muestra en el footer del sidebar. El tag de la imagen debe coincidir con él.

**Publicar una versión** (mantenedores):

1. Subir `VERSION` y el tag en `README.md`, `docker-compose.deploy.yml` y
   `docker-hub-description.md` (con su sección "Novedades de X.Y.Z");
   `tests/test_version.py` falla si alguno queda atrás. Commit + push.
2. `DOCKERHUB_USERNAME=… DOCKERHUB_TOKEN=… scripts/publicar_imagen.sh`:
   verifica árbol limpio, HEAD subido y doc al día; construye y sube
   `:<VERSION>` y `:latest` y actualiza la descripción de Docker Hub
   (`scripts/dockerhub_descripcion.py`, también usable solo). El token es un
   Personal Access Token de Docker Hub con permiso *Read & Write*; solo se lee
   del entorno.
Guía completa —`.env` anotado, TLS/reverse proxy, copias, actualización y
troubleshooting— en [`docs/despliegue.md`](docs/despliegue.md).

## Usuario por defecto

- **Usuario:** admin
- **Contraseña:** aleatoria — `init_db.py` la imprime una sola vez en consola al crearla. Guárdela; para bases ya inicializadas no cambia.

## Configuración de seguridad (`.env`)

| Variable | Default | Notas |
|----------|---------|-------|
| `SECRET_KEY` | — | Obligatoria. La app arranca solo si no es un valor de ejemplo (`change-me-in-production`, `cambie-…`). Genere una: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `DB_USER` / `DB_PASSWORD` | `folios_app` | Usuario con privilegios solo sobre `DB_NAME`. Arrancar como `root` emite un warning en el log. `DB_PASSWORD` (app) y `DB_ROOT_PASSWORD` (root) deben ser distintos. |
| `SESSION_COOKIE_SECURE` | `false` | Póngala en `true` **solo** detrás de TLS. Con HTTP plano `true` hace que el navegador descarte la cookie y el login no persista. |
| `TRUST_PROXY` | `false` | `true` solo detrás de un reverse proxy que fije `X-Forwarded-For`. Permite que los rate limits distingan IP reales. |
| `RATELIMIT_DEFAULT` | `300 per hour` | Tope global de peticiones. `/health` va exento. |
| `SUGERIDO_VENTANA_MESES` | `6` | Meses de devoluciones usados para calcular el consumo mensual de cada centro (cantidad sugerida). |
| `SUGERIDO_MESES_COBERTURA` | `3` | Meses de consumo que la cantidad sugerida busca cubrir. |
| `CSP_REPORT_ONLY` | `false` | `true` = la Content-Security-Policy solo informa en la consola del navegador, no bloquea (para diagnosticar si una página falla por la CSP). |
| `REPORTE_PDF_MAX_FILAS` | `5000` | Tope de filas del PDF de Reportes (WeasyPrint arma todo en memoria). Por encima se pide filtrar o usar el Excel. |
| `TZ` | UTC (contenedor) | Hora local para las fechas de auditoría y detalle de folio (se guardan en UTC). |
| `SCANS_FOLDER` | `<raíz del proyecto>/scans` | Carpeta de los JPG de folios escaneados: `<SCANS_FOLDER>/<año>/<id del tipo>/<número>.jpg`. En Docker montada como `./scans:/app/scans` — ver el gotcha de ownership en [Escaneos](#escaneos). |

### Rotar credenciales de MariaDB

`MYSQL_ROOT_PASSWORD` y `MYSQL_PASSWORD` de `docker-compose.yml` solo se aplican
en la **primera** inicialización del volumen `mariadb_data`. Editarlas en `.env`
**no** cambia la contraseña ya guardada en la base:

```bash
# 1) Cambiar la contraseña en MariaDB (usando la contraseña vigente)
docker compose exec -T db sh -c "MYSQL_PWD='<actual>' mariadb -uroot -e \
  \"ALTER USER 'root'@'localhost' IDENTIFIED BY '<nueva>';
    ALTER USER 'root'@'%' IDENTIFIED BY '<nueva>'; FLUSH PRIVILEGES;\""

# 2) Actualizar .env y recrear el contenedor de la app
docker compose up -d --force-recreate app
```

Si `.env` y la base quedan desincronizadas, el contenedor sigue saliendo
**healthy** (el healthcheck `/health` no consulta la base) y cualquier petición
real falla con 500.

#### Clave de root perdida o desincronizada

La clave real de root **no se puede leer**: MariaDB guarda solo un hash. Si ya no
entra (`Access denied for user 'root'@'localhost'`), `scripts/db_root_password.sh`
la verifica o la restablece. Es autocontenido: se baja y corre en la carpeta del
despliegue, junto al compose y el `.env`.

```bash
curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/scripts/db_root_password.sh
bash db_root_password.sh verificar   # compara .env, contenedor y el login real de root
bash db_root_password.sh mostrar     # imprime lo que CREEN .env y el contenedor
bash db_root_password.sh cambiar     # restablece la clave (genera una) y la deja en .env
```

`cambiar` respalda con el usuario de la app, pide confirmar escribiendo `CAMBIAR`,
detiene el stack, arranca MariaDB sin chequeo de claves y **sin red**
(`--skip-grant-tables --skip-networking`), cambia todas las filas `root`,
actualiza `.env` (dejando `.env.bak.<fecha>`, que trae la clave vieja: bórrelo
luego), levanta de nuevo y verifica el login. La app queda caída unos minutos.
Opciones: `--password CLAVE` (16+ caracteres de `A-Za-z0-9._-`), `--app-lan`
(pasa `<DB_USER>@localhost` a `<DB_USER>@%`), `--sin-respaldo`, `--yes`.

## Desarrollo local

```bash
# Crear virtual environment
python3 -m venv venv
source venv/bin/activate

# Instalar dependencias
pip install -r requirements.txt

# Iniciar MariaDB (requiere Docker o instalación local)
docker compose up -d db
# El compose de desarrollo publica MariaDB en el puerto 3306 (accesible desde la LAN).
# Para limitarlo a esta máquina: DB_PUBLISH_BIND=127.0.0.1 en .env

# Inicializar base de datos
python3 init_db.py

# Ejecutar app (DEBUG solo con FLASK_CONFIG=development)
FLASK_CONFIG=development python3 run.py

# Tests
pip install -r requirements-dev.txt
python3 -m pytest

# Recorrido en navegador (Chromium headless; opcional, no corre con la suite normal)
pip install -r requirements-e2e.txt && playwright install chromium
python3 -m pytest -m e2e
```

El recorrido (`tests/e2e/`) levanta la app sobre una SQLite sembrada en un
directorio temporal y un puerto libre (no toca la base de `.env`), y recorre
login, dashboard, folios, centros, entregas, devoluciones, marca, tema y móvil.
Cada prueba falla si el navegador registra errores de consola, violaciones de
CSP, peticiones fallidas o peticiones a otros orígenes. Ante un fallo deja una
captura en `.pytest_cache/e2e/`. Conviene correrlo antes de cada release que
toque plantillas, JS o librerías de `static/vendor/`.

## Restablecer contraseña olvidada

Si un usuario olvidó su contraseña (incluido el admin), desde el servidor con
el stack Docker levantado (`.env` usa `DB_HOST=db`, que solo resuelve dentro de
la red de compose):

```bash
# Genera contraseña aleatoria y la imprime una sola vez
docker compose exec app python reset_password.py juan

# Contraseña propia (acepta username o email)
docker compose exec app python reset_password.py juan@salud.gob.cu --password NuevaClave123

# Opcional: quién registra la acción en auditoría (default: el propio usuario)
docker compose exec app python reset_password.py juan --password NuevaClave123 --by admin
```

Fuera de compose (DB local con `DB_HOST` resolvable desde el host), el mismo
script corre con el venv: `venv/bin/python reset_password.py juan`.

No hay reset por correo. Cada uso deja registro en `audit_logs` con
`ip_address='cli'`. Salida 1 = usuario no encontrado o contraseña menor de 6
caracteres. Los admin también pueden cambiarla desde `/usuarios/edit` sin
salir de la app.

## Migraciones de base de datos

El esquema se gestiona con Flask-Migrate (Alembic) en `migrations/`. `DATABASE_URL` (si existe) tiene prioridad sobre `DB_*` de `.env`.

```bash
# DB nueva: aplicar todo
FLASK_APP=run.py flask db upgrade

# DB existente creada antes de las migraciones: marcar baseline una sola vez y subir
FLASK_APP=run.py flask db stamp 0001_baseline
FLASK_APP=run.py flask db upgrade        # aplica 0002_integrity y posteriores

# Verificar que el esquema coincide con los modelos
FLASK_APP=run.py flask db check
```

**Síntoma `Table '…' already exists` corriendo `0001_baseline`:** la DB existe
pero `alembic_version` está vacía — típico de una DB inicializada con
`init_db.py` (`create_all` no escribe alembic). El stamp es a la revisión que
el esquema **ya tiene**: stamp a `0001_baseline` haría que `0004` falle con el
mismo error si `sync_config` ya existe. Respalde y elija la revisión por las
tablas presentes (`sync_config` → ≥0004, `permiso_usuarios` → ≥0005,
`marca_config` → ≥0006, `folio_comentarios` → ≥0007,
`transferencia_folios` → ≥0008; el CHECK `ck_folios_estado` → ≥0009; `centro_objetivos` → ≥0010; columna `marca_config.institucion` → ≥0011; `entrega_folios.recibidoPor` → ≥0012; `usuarios.ultima_actividad` → ≥0013; tabla `defuncion_datos` → ≥0014):

```bash
# 1) Respaldo antes de tocar alembic_version
docker compose exec db mariadb-dump -u"$DB_USER" -p"$DB_PASSWORD" "$DB_NAME" > backup.sql

# 2) ¿Qué tablas hay y cuántas filas tiene alembic_version?
docker compose exec db mariadb -u"$DB_USER" -p"$DB_PASSWORD" "$DB_NAME" -e 'SHOW TABLES; SELECT * FROM alembic_version;'

# 3) Stamp a esa revisión (create_all con los modelos actuales → 0025) y subir
FLASK_APP=run.py flask db stamp 0025_usuario_foto
FLASK_APP=run.py flask db upgrade      # aplica solo lo que falta
FLASK_APP=run.py flask db check        # debe quedar limpio
```

Revisions: `0001_baseline` (esquema original) → `0002_integrity` (constraints únicos) → `0003_indexes` (índices compuestos de consulta: `(anioCert, estado, nulo)`, `(tipoCert_id, anioCert)` y `audit_logs.fecha`; elimina los índices de una sola columna que quedan subsumidos) → `0004_sync_config` (tabla `sync_config`: estado y frecuencia de la sincronización a Google Sheets) → `0005_permisos_usuario` (tabla `permiso_usuarios`: permisos granulares por usuario, FK a `usuarios` con CASCADE) → `0006_marca_config` (tabla `marca_config`: nombre/subtítulo de la app + logo y favicon como BLOB) → `0007_folio_comentarios` (tabla `folio_comentarios`: historial de comentarios con autor en el detalle de folio) → `0008_transferencias` (tabla `transferencia_folios`: transferencia de folios entregados entre centros de salud con motivo obligatorio y seguimiento) → `0009_estado_check_fechas` (CHECK `ck_folios_estado` sobre `folios.estado` + índices `entrega_folios.fechaEntrega` y `devolucion_folios.fechaDevolucion`; aborta con la lista de valores si hay estados fuera de catálogo — corríjalos con `UPDATE` y repita) → `0010_centro_objetivos` (tabla `centro_objetivos`: existencia objetivo manual por centro y tipo para la cantidad sugerida) → `0011_marca_institucion` (columnas `institucion` y `departamento` en `marca_config`; NULL = texto por defecto) → `0012_entrega_recibido_por` (columna `entrega_folios.recibidoPor`: nombre de quien recibe la entrega) → `0013_usuario_ultima_actividad` (columna `usuarios.ultima_actividad`: latido de presencia del contador de usuarios en línea) → `0014_datos_defuncion` (tabla `defuncion_datos` y bandera `tipo_certificados.capturaDefuncion`, activa solo en *Defunciones*) → `0015_defuncion_p14_opciones` (`defuncion_datos.pregunta14` pasa de Sí/No a código 1–6 con CHECK `ck_defuncion_p14`; los Sí/No previos se descartan) → `0016_marca_tema` (columna `marca_config.tema`: paleta elegida en `/temas`; NULL = tema por defecto) → `0017_marca_fuente` (columnas `marca_config.fuente` y `tamano_fuente`: fuente y tamaño del texto elegidos en `/temas` → Fuentes; NULL = Fira Sans, tamaño normal) → `0018_defuncion_p14_vacia` (CHECK `ck_defuncion_p14` admite el código 7, «Vacía») → `0019_defuncion_p22` (columna `defuncion_datos.pregunta22`, código 1–9 con CHECK `ck_defuncion_p22`; NULL en lo ya capturado hasta que un admin lo edite) → `0020_devuelto_vacio` (estado `devuelto_vacio` en el CHECK `ck_folios_estado` + tabla `devolucion_vacia_folios`: historial de entregas cuyos folios volvieron en blanco; el downgrade devuelve esos folios a `disponible`) → `0021_encabezados` (tablas `entregas` y `devoluciones`: un encabezado por envío —una fila del listado, con su detalle—; columnas `entrega_folios.entregaId` y `devolucion_folios.devolucionId`; lo ya registrado se agrupa por fecha + centro + responsable [+ recibió]) → `0022_memos` (tabla `memos`: memorándums de entrega `DPSS1-AAAA-NNNN`, un centro por memo; columnas `folios.memoId` y `devolucion_vacia_folios.memoId`; estado `reservado` en el CHECK `ck_folios_estado`; el downgrade devuelve los reservados a `disponible`) → `0023_memo_prefijo` (columna `marca_config.memo_prefijo`: abreviatura de la institución que encabeza el número de memorándum; NULL = `DPSS1`) → `0024_entrega_memo` (columna `entregas.memoId`: la entrega de un memorándum —desde 2027 la única forma de entregar un reservado—; sus folios son los del memo) → `0025_usuario_foto` (columnas `usuarios.foto` y `foto_mime`: foto de perfil; NULL = sin foto).

**Antes de `0002` en una BD con datos**, compruebe que no haya duplicados (el ALTER fallará si los hay):

```sql
SELECT rangoId, folio, COUNT(*) FROM folios GROUP BY rangoId, folio HAVING COUNT(*) > 1;
SELECT anioCert, tipoCert_id, folio, COUNT(*) FROM folios GROUP BY anioCert, tipoCert_id, folio HAVING COUNT(*) > 1;
SELECT folio_id, COUNT(*) FROM entrega_folios GROUP BY folio_id HAVING COUNT(*) > 1;
SELECT folio_id, COUNT(*) FROM devolucion_folios GROUP BY folio_id HAVING COUNT(*) > 1;
```

Si hay filas, resuélvalas manualmente antes del upgrade.

### DB con cadena de migraciones ajena

Si `alembic_version` contiene una revisión que no existe en `migrations/versions/`, tanto `db upgrade` como `db check` fallan con `Can't locate revision`. Reparación (respaldar antes):

```bash
docker compose exec db mariadb-dump -u"$DB_USER" -p"$DB_PASSWORD" "$DB_NAME" > backup.sql
docker compose exec db mariadb -u"$DB_USER" -p"$DB_PASSWORD" "$DB_NAME" -e \
  "UPDATE alembic_version SET version_num='0001_baseline'"
FLASK_APP=run.py flask db upgrade
```

Después de reparar, `flask db check` puede seguir reportando objetos extra heredados de esa cadena ajena (índices `idx_folio_folio`, `idx_audit_user_fecha`, `idx_entrega_fechaEntrega`, `idx_devolucion_fechaDevolucion` y los únicos `uq_entrega_folio`/`uq_devolucion_folio`, duplicados de los de `0002`). No afectan al funcionamiento; son inofensivos.

## Sincronización con Google Sheets

La tabla `folios` se replica a una hoja de Google Sheets con cuenta de servicio
(estrategia upsert por `id`: solo se actualizan las celdas que cambiaron, se
agregan los folios nuevos y se eliminan las filas huérfanas). En la misma hoja
de cálculo, la pestaña **BIRMM** (se crea sola) recibe con la misma estrategia
los folios con datos BIRMM capturados: id, folio, año, tipo, centro, edad,
pregunta 14, quién la capturó y cuándo. Se dispara de dos
formas: botón **Sincronizar ahora** (solo administradores) y el servicio
`sync-worker` (APScheduler), cuya frecuencia se configura desde el módulo
**Sincronización** sin reiniciar nada.

**Puesta en marcha:**

```bash
# 1) Cuenta de servicio en Google Cloud (proyecto > IAM > Cuentas de servicio):
#    crear cuenta, generar clave JSON (tipo), descargar.
mkdir -p secrets && mv ~/Downloads/*.json secrets/service_account.json

# 2) Crear una hoja en blanco y compartir la hoja con el client_email del JSON
#    como Lector/Editor. Copiar el ID de la URL entre /d/ y /edit.

# 3) .env (ver .env.example)
GOOGLE_SERVICE_ACCOUNT_JSON=/app/secrets/service_account.json
GOOGLE_SHEET_ID=1AbCdEf...
GOOGLE_SHEET_WORKSHEET=folios
# Opcional: token para disparar POST /sincronizacion/api/sincronizar desde curl/cron externo
SHEET_SYNC_TOKEN=

# 4) Migración (tabla sync_config) y levantar todo
FLASK_APP=run.py flask db upgrade
docker compose up -d --build
```

Luego entrar a **Sincronización** en la UI: activar la sincronización
automática, elegir la frecuencia (5–10080 minutos) y probar con
**Sincronizar ahora**. El estado (último intento, resultado/error, próximo
intento) se guarda en `sync_config` y se muestra en la misma pantalla; los
fallos se reintentan a los 15 minutos en vez de esperar el intervalo completo.
El navbar muestra una cuenta atrás con la próxima sincronización automática
(`GET /sincronizacion/api/proxima`, visible para cualquier usuario autenticado;
`--:--` si está desactivada). Endpoint para disparadores externos:

```bash
curl -fsX POST -H "X-Sync-Token: $SHEET_SYNC_TOKEN" \
  http://localhost:8089/sincronizacion/api/sincronizar
```

## Módulos

| Módulo | Ruta | Descripción |
|--------|------|-------------|
| Dashboard | `/dashboard` | KPIs, desglose por tipo y tendencia de entregas/devoluciones (una serie por tipo de certificado; botón Entregas/Devoluciones). Filtros por año (defecto: año en curso), centro de salud y tipo de certificado |
| Recepción | `/recepcion` | Registrar, editar y eliminar rangos de folios (grants `recepcion.crear`, `recepcion.ver`, `recepcion.gestionar`) |
| Estados (antes «Folios») | `/folios` | Listar y gestionar folios; detalle con comentarios; importar digitado o marcar nulos desde Excel (plantilla `folio, anio, tipo`; un número que coincide con varios folios sin año/tipo queda "Ambiguo" y no se marca) |
| BIRMM | `/defunciones` | Edad (años), pregunta 14 (7 opciones: embarazo, parto, puerperio, 43 días a 11 meses, no embarazada, ignorado, vacía) y pregunta 22 (9 opciones: accidente de trabajo, de tránsito, otro accidente, homicidio, suicidio, no violenta, indeterminado, se ignora, vacía; NULL en lo capturado antes de existir) de los folios de tipos con «Captura datos de defunción» (se activa en Certificados; la migración 0014 la enciende solo para *Defunciones*). **Módulo solo para admin y usuarios con permiso** (`defunciones.capturar` o `defunciones.importar`; sin ninguno el menú no aparece y toda ruta redirige al dashboard): un usuario no admin ve, exporta y modifica únicamente los folios que él capturó (no ve pendientes ni datos de otros); el admin ve todo. Captura rápida por teclado (`defunciones.capturar`, default admin), importación Excel `folio, edad, pregunta14, pregunta22 [, anio, tipo]` (pregunta14 = 1–7, pregunta22 = 1–9, o el texto de la opción) (`defunciones.importar`, default admin) y listado con Excel/PDF. **Editar y eliminar** un registro desde el listado: solo admin (auditado; eliminar deja el folio pendiente de captura). Los folios **nulos** se bloquean |
| Entregas | `/entregas` | Asignar folios a centros |
| Devoluciones | `/devoluciones` | Registrar devoluciones |
| Reportes | `/reportes` | Consultar y exportar PDF/Excel por año, tipo, centro y estado |
| Usuarios | `/usuarios` | Gestión de usuarios |
| Centros | `/centros` | Centros de salud; el listado (y su Excel/PDF) muestra la fecha de la última entrega y la última devolución de cada centro. El detalle muestra la **cantidad sugerida por tipo** (ver abajo), que también aparece como ayuda al registrar una entrega |
| Certificados | `/certificados` | Tipos de certificado |
| Auditoría | `/auditoria` | Bitácora de acciones |
| Inspecciones | `/inspecciones` | Panel de solo lectura con chequeos de coherencia: entregas anteriores a la recepción, devoluciones anteriores a la entrega o a otro centro, fechas futuras, rangos de recepción corruptos o solapados y estados de folio inconsistentes; cada hallazgo enlaza a la pantalla donde se corrige |
| Sincronización | `/sincronizacion` | Sync folios → Google Sheets (manual + automático) |
| Permisos | `/permisos` | Permisos granulares por usuario (admin) |
| Mi perfil | `/perfil` | Cada usuario cambia su nombre, su foto y su contraseña (pide la actual). Enlace en la barra superior |
| Marca | `/marca` | Nombre, subtítulo, logo y favicon (admin) |
| Temas | `/temas` | Pestaña Colores: 16 temas (empresariales y modernos) con vista previa y modo oscuro teñido. Pestaña Fuentes: 6 fuentes locales (Fira Sans, Inter, Roboto, Open Sans, Source Sans 3, Nunito Sans) y tamaño del texto pequeño/normal/grande (admin) |
| Copias | `/backup` | Descarga y restauración de respaldos JSON (admin) |
| Escaneos | `/escaneos/subir` | Subir JPG de folios escaneados y marcarlos (permiso `escaneos.subir`) |

### Año por defecto en los listados

Folios, Reportes, BIRMM, Entregas, Devoluciones, Recepción y el
Dashboard abren con el **año en curso**. El selector «Año» tiene la opción
«Todos» para ver el histórico completo. En la URL, `anioCert` ausente significa
año en curso y `anioCert=` (vacío) significa todos. Buscar un número de folio
(o dar un rango de fechas en Entregas y Devoluciones) no queda escondido tras
el año por defecto, y los exports (Excel/PDF) traen lo que se ve en pantalla.

## App instalable (Android / iOS)

La app es una PWA: se instala en el celular y abre a pantalla completa, con su
propio ícono, sin barra del navegador.

- **Android (Chrome/Edge):** aparece el botón **Instalar app** en la barra
  superior (y "Instalar en este dispositivo" en el login). También sirve el
  menú ⋮ → *Instalar aplicación*.
- **iPhone / iPad (Safari):** el mismo botón explica el paso manual:
  Compartir → *Agregar a pantalla de inicio*.

**Requisito: HTTPS.** Android solo ofrece instalar si la app se sirve con TLS
(ver [docs/despliegue.md §8](docs/despliegue.md#8-reverse-proxy-con-tls));
por `http://<ip>:8089` el botón no aparece. En iOS "Agregar a pantalla de
inicio" funciona también por HTTP, pero sin página "sin conexión".

Qué hace el service worker (`app/static/pwa/sw.js`, servido en `/sw.js`):
guarda solo archivos de `/static/` y una página "Sin conexión". Nunca guarda
páginas ni datos: sin red, la app muestra ese aviso en vez de datos viejos.
Nombre del ícono instalado = nombre de la **Marca** (`/manifest.webmanifest`).
Los íconos (`app/static/pwa/*.png`) son fijos, no el logo de la marca.

## Cantidad sugerida por centro

En el detalle de cada centro, la tarjeta **Sugerido por tipo de certificado**
indica cuántos folios de cada tipo conviene entregar. El mismo cálculo aparece
como ayuda en **Entregas → Nueva entrega** al elegir el centro (no limita la
entrega).

- **Consumo mensual** = folios devueltos por el centro en los últimos
  `SUGERIDO_VENTANA_MESES` meses ÷ meses (si el centro es más nuevo que la
  ventana, se divide entre los meses desde su primera entrega).
- **Existencia objetivo** = consumo mensual × `SUGERIDO_MESES_COBERTURA`
  (redondeado hacia arriba), o el valor **manual** que fije un administrador
  en **Ajustar objetivos** (permiso `centros.gestionar`; vacío = automático).
- **Sugerido a entregar** = existencia objetivo − folios que el centro todavía
  tiene pendientes (nunca negativo). Se marca en rojo si el almacén no tiene
  suficientes folios disponibles.

Sin devoluciones registradas el origen es "Sin historial" y el sugerido es 0:
mientras se acumula historial, fije objetivos manuales.

## Escaneos

Admin → **Escaneos** (`/escaneos/subir`), permiso `escaneos.subir` (default
`admin`). Un operador o usuario de lectura solo entra si el admin le concede
`escaneos.subir` desde Permisos; el mismo grant habilita el botón **Validar
Escaneados** de Folios.

- **Convención de nombre:** cada archivo debe llamarse `<número>.jpg` o
  `<número>.jpeg` (1–10 dígitos, mayúspulas/minúsculas indiferentes). El
  destino en disco se reconstruye desde el número parseado, así que el nombre
  que llega del navegador nunca toca el filesystem.
- **Contenido:** además del nombre, el archivo debe empezar con la firma JPEG
  (`FF D8 FF`); un PNG/PDF renombrado a `.jpg` se reporta como "No es un JPG"
  y no se escribe. Subir un número que ya tiene escaneo lo reemplaza, y el
  reporte lo indica ("Reemplazó el anterior").
- **Subcarpeta por año y tipo:** los selectores de año y tipo de certificado
  mandan; los archivos se guardan en `<SCANS_FOLDER>/<año>/<id del tipo>/`
  (la página de subida lista el id de cada tipo). Año y tipo se aplican a
  todo el lote. La carpeta usa el **id** del tipo, no su nombre: renombrar un
  tipo no deja escaneos huérfanos.
- **Sobrescritura:** subir de nuevo el mismo número sobrescribe el JPG
  existente (gana el último del lote) y el folio sigue marcado.
- **Lote tolerante a errores:** un nombre inválido (`.png`, espacios, ruta,
  más de 10 dígitos…) no aborta el request — se reporta por archivo como
  "Nombre inválido", no se escribe nada para él y el resto del lote se
  procesa normalmente. No hay validación `FileAllowed` en el form: el único
  gate es la regex de `app/services/escaneos.py`.
- **Marcado:** al guardar, el folio con ese `(año, tipo, número)` queda en
  `escaneado=True` (auditable); si no existe el folio el JPG se guarda igual
  y se reporta "Sin coincidencia".

### Escaneos con el formato anterior (`<año>/<número>.jpg`)

Hasta la versión 1.8 los escaneos se guardaban sin carpeta de tipo, y un
número repetido entre tipos marcaba todos. **Validar Escaneados** sigue
leyendo esos archivos: marca el folio solo si es el único con ese año y
número; si hay varios tipos (ambiguo) no marca ni desmarca ninguno y avisa.
Para pasarlos al formato nuevo:

```bash
docker compose exec app python migrar_escaneos.py            # simulación
docker compose exec app python migrar_escaneos.py --aplicar  # mueve
```

Solo se mueven los inequívocos; los ambiguos, los que no tienen folio y los
que chocan con un archivo existente quedan en su lugar y se listan — muévalos
a mano a `<año>/<id del tipo>/` y vuelva a **Validar Escaneados**.

### Volumen Docker: crear `scans/` antes del primer arranque

`docker-compose.yml` monta `./scans:/app/scans`. Si la carpeta **no existe**
en el host, Docker la crea como **root**, pero la app corre como `appuser`
(UID 1000) y toda subida fallaría con "Error al guardar" (permiso denegado).
Crée la carpeta con el ownership correcto **antes** de `docker compose up -d`:

```bash
mkdir -p scans
chown 1000:1000 scans   # UID/GID de appuser (Dockerfile)
```

Si la carpeta ya existe como root (la creó Docker por nosotros):

```bash
sudo chown -R 1000:1000 scans
```

`SCANS_FOLDER` (env var, default `<raíz>/scans`) cambia la ruta solo a nivel
de aplicación; en Docker el punto de montaje sigue siendo `./scans` — ajuste
también `docker-compose.yml` si la renombra.

## Copias de respaldo

Admin → **Copias** (`/backup`). Dos formatos, complementarios:

### 1. JSON desde la aplicación (migración cómoda, testeada)

- **Descargar copia**: JSON con todas las tablas (negocio, usuarios, permisos,
  marca, auditoría) más `meta.esquema` — las columnas de cada tabla al momento
  de copiar. Se guarda en el navegador; el servidor no almacena respaldos.
- **Restaurar** es en dos pasos:
  1. **Analizar archivo**: valida y muestra el diff (filas por tabla, columnas
     nuevas que se rellenan, columnas obsoletas que se ignoran, tablas que
     quedarían vacías) **sin tocar la base**. El archivo queda en un almacén
     temporal con un token de un solo uso (30 min) ligado a la sesión.
  2. **Restaurar**: confirma con el token y aplica el reemplazo total en una
     sola transacción (un error revierte todo).
- **Tolerancia al esquema**: no importa si `alembic_version` cambió. Las
  columnas nuevas se dejan fuera del INSERT (SQLAlchemy/DB aplican su default
  o NULL) y las que ya no existen se descartan. Se **bloquea** si hay una
  columna obligatoria sin default (mejor un error claro que un 500 a mitad de
  la operación).
- Se **vacían todas las tablas**, no solo las del archivo: así una tabla
  ausente no deja filas huérfanas apuntando a claves foráneas inexistentes.
- **Anti-lockout**: se rechaza un respaldo sin usuarios (o con la tabla
  usuarios vacía), porque dejaría la aplicación sin cuenta de acceso.
- Respaldos **anteriores a `meta.esquema`** (formato viejo) solo se restauran
  si `meta.alembic` coincide con la versión actual.
- Límite de subida: `MAX_CONTENT_LENGTH` (default 32 MB).

### 2. Dump SQL de la base (copia de desastre total)

Corre `mariadb-dump` **dentro del contenedor `db`** — la app no necesita el
cliente:

```bash
scripts/dump_db.sh                      # → backups/db_<fecha>.sql.gz
scripts/restore_db.sh backups/db_*.sql.gz   # ⚠ reemplaza todo
```

- El dump incluye esquema + datos + `alembic_version` (si existe) → tras
  restaurar, `FLASK_APP=run.py flask db upgrade` lleva el esquema al HEAD.
- Se usa `root` del contenedor (el usuario de la app no tiene
  `LOCK TABLES`/`SHOW VIEW`) y la contraseña viaja por `MYSQL_PWD`, no en argv.
- `backups/` está en `.gitignore`.

## Tech Stack

- **Backend:** Python 3 + Flask + SQLAlchemy
- **Frontend:** Jinja2 + Bootstrap 5 + jQuery + SweetAlert2
  (mensajes flash como toasts flotantes y confirmaciones con tema de la app)
- **DB:** MariaDB 11.4
- **DevOps:** Docker + Docker Compose (Redis para rate limits entre workers)
