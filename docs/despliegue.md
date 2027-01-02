# Despliegue en otro servidor

Guía para levantar **folios de gestión** en un servidor ajeno usando la imagen
publicada en Docker Hub (`m809/folios-gestion`), sin necesidad de
código fuente ni de compilar.

Contenido:

1. [Requisitos](#1-requisitos)
2. [Archivos necesarios](#2-archivos-necesarios)
3. [Crear el `.env`](#3-crear-el-env)
4. [Preparar carpetas](#4-preparar-carpetas)
5. [Arrancar el stack](#5-arrancar-el-stack)
6. [Inicializar la base](#6-inicializar-la-base)
7. [Copias de seguridad](#7-copias-de-seguridad)
8. [Reverse proxy con TLS](#8-reverse-proxy-con-tls)
9. [Actualizar a otra versión](#9-actualizar-a-otra-versión)
10. [Troubleshooting](#10-troubleshooting)

---

## 1. Requisitos

| Requisito | Mínimo |
|-----------|--------|
| Docker Engine | 24+ (con plugin `docker compose` v2) |
| RAM | 2 GB libres (gunicorn 4 workers + MariaDB + Redis) |
| Disco | 2 GB (imagen ~620 MB + MariaDB) |
| Puertos libres | `8089` (app), `8081` (phpMyAdmin, opcional) |
| Internet | solo para el `docker pull` inicial |

La imagen es **pública**: no hace falta `docker login` para descargarla
(loguearse solo si Docker Hub limita la descarga anónima o el repo pasa a
privado).

## 2. Archivos necesarios

Tres archivos, todos en la raíz del proyecto (se copian con `scp`, se pegan a
mano o se descargan desde donde almacene el release):

| Archivo | Qué es |
|---------|--------|
| `docker-compose.deploy.yml` | stack completo usando la **imagen publicada** (no compila) |
| `.env.example` | plantilla de variables → se copia a `.env` |
| `docs/despliegue.md` | esta guía |

```bash
mkdir -p /opt/folios && cd /opt/folios
# desde GitHub (repo público: https://github.com/minguinrd/folios-gestion)
curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/docker-compose.deploy.yml
curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/.env.example
curl -fsSL -o despliegue.md https://raw.githubusercontent.com/minguinrd/folios-gestion/main/docs/despliegue.md

# alternativa: copiar los archivos desde otra máquina
scp usuario@origen:/ruta/proyecto/{docker-compose.deploy.yml,.env.example} .
```

> `docker-compose.yml` (el del repo) usa `build: .` y sirve para **desarrollo**
> sobre el código. En el servidor se usa siempre `docker-compose.deploy.yml`.
> Ambos conviven bien: si prefieres un solo nombre, renómbralo a
> `docker-compose.yml` y omite el `-f` de todos los comandos.

## 3. Crear el `.env`

```bash
cd /opt/folios
cp .env.example .env
chmod 600 .env
```

Ejemplo completo y anotado (es el contenido de `.env.example`; las tres
líneas marcadas como `cambie-` son **obligatorias de reemplazar**):

```dotenv
FLASK_APP=run.py
# development = DEBUG local; el contenedor Docker fuerza production (docker-compose.yml)
FLASK_CONFIG=development
# Genere una real: python -c "import secrets; print(secrets.token_hex(32))"
SECRET_KEY=cambie-estouniqueporunasecretkeyrealde32bytesominimo
DB_HOST=db
DB_PORT=3306
DB_NAME=folios_bioest
# Usuario de aplicación con privilegios SOLO sobre DB_NAME (no use root).
DB_USER=folios_app
DB_PASSWORD=cambie-esta-clave-de-base-de-datos
DB_ROOT_PASSWORD=cambie-esta-clave-de-root-solo-para-la-primera-vez

# --- Opcionales ---
# Detrás de reverse proxy con TLS: SESSION_COOKIE_SECURE=true y TRUST_PROXY=true
#SESSION_COOKIE_SECURE=true
#TRUST_PROXY=true
# Rate limit global por defecto (el endpoint /health va exento)
#RATELIMIT_DEFAULT=300 per hour
# Rate limits compartidos entre workers (compose lo inyecta solo en Docker)
#RATELIMIT_STORAGE_URI=redis://redis:6379

# --- Sincronización con Google Sheets ---
# Ruta al JSON de la cuenta de servicio (comparta la hoja con el client_email como editor)
#GOOGLE_SERVICE_ACCOUNT_JSON=/app/secrets/service_account.json
# ID de la hoja (trecho entre /d/ y /edit de la URL)
#GOOGLE_SHEET_ID=
# Pestaña de destino (se crea si no existe)
#GOOGLE_SHEET_WORKSHEET=folios
# Token para POST /sincronizacion/api/sincronizar (trigger externo); sin él la ruta queda 403
#SHEET_SYNC_TOKEN=

# --- Imagen a desplegar (opcional, para probar otra versión sin editar el compose) ---
#FOLIOS_IMAGE=m809/folios-gestion:1.3.0

# --- Zona horaria de las fechas mostradas en la UI ---
#TZ=America/Havana
```

Generar las claves en el servidor:

```bash
echo "SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
echo "DB_PASSWORD=$(python3 -c 'import secrets; token_urlsafe=secrets.token_urlsafe; print(token_urlsafe(24))')"
echo "DB_ROOT_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
```

Variables críticas:

| Variable | Notas |
|----------|-------|
| `SECRET_KEY` | sin ella (o con el valor de ejemplo) la app **no arranca** |
| `DB_HOST` | debe ser `db` (el nombre del servicio en compose) |
| `DB_ROOT_PASSWORD` | solo se usa en el **primer** arranque del volumen MariaDB |
| `TZ` | `America/Havana` por defecto vía compose; los timestamps se guardan en UTC y se muestran con `|localtime` |
| `SESSION_COOKIE_SECURE` / `TRUST_PROXY` | `true` solo detrás de TLS (ver §8) |

## 4. Preparar carpetas

```bash
cd /opt/folios
mkdir -p scans secrets backups
# Ownership 1000:1000: el contenedor corre como appuser (UID 1000).
# Si Docker crea scans/ como root, TODA subida de escaneos falla con "Error al guardar".
sudo chown -R 1000:1000 scans secrets
```

`secrets/` solo es necesario si usa la sincronización con Google Sheets
(allí va `service_account.json`).

## 5. Arrancar el stack

```bash
cd /opt/folios
docker compose -f docker-compose.deploy.yml pull
docker compose -f docker-compose.deploy.yml up -d
docker compose -f docker-compose.deploy.yml ps
```

Esperar a que `app` y `db` estén `healthy` y verificar:

```bash
curl -fs http://localhost:8089/health     # {"status": "ok"}
```

> El healthcheck **no toca la base**: `ok` significa que el proceso corre, no
> que la DB responda. La DB responde si `db` está `healthy` y los logs de
> `app` no muestran 500 en las primeras consultas.

Útiles:

```bash
docker compose -f docker-compose.deploy.yml logs -f app     # gunicorn
docker compose -f docker-compose.deploy.yml logs -f db      # MariaDB
docker compose -f docker-compose.deploy.yml --profile tools up -d phpmyadmin   # :8081
```

## 6. Inicializar la base

**Migraciones automáticas:** el contenedor `app` corre `flask db upgrade`
antes de gunicorn (`docker-entrypoint.sh` → `migrar_al_arrancar.py`; se ve
como `[auto-migrate]` en `docker compose logs app`). El `sync-worker` no
migra (`AUTO_MIGRATE: "false"`). Para desactivarlo: `AUTO_MIGRATE=false` en
`.env` y migrar a mano. Si la migración falla, el contenedor no arranca
(revise `docker compose logs app`). Si la base tiene tablas pero ninguna
revisión de alembic (creada con `init_db.py`), **no** migra: lo avisa en el
log y arranca; haga el `stamp` descrito más abajo una vez.

**Servidor nuevo (sin datos):** migrar **primero**, inicializar **después**.
Con `up -d` el esquema ya queda en el HEAD; solo falta:

```bash
cd /opt/folios
# tablas faltantes + usuario admin con contraseña aleatoria (se imprime UNA vez)
docker compose -f docker-compose.deploy.yml exec app python init_db.py
```

> **Orden importa:** `init_db.py` hace `db.create_all()`, que crea las tablas
> *sin* `alembic_version`. Si se corre antes que `flask db upgrade`, la
> migración `0001_baseline` falla con `Table '…' already exists` y
> `flask db check` reporta el esquema desactualizado. Al revés es seguro:
> `create_all` no toca tablas que ya existen.

Guardar la contraseña de `admin` impresa por `init_db.py`. Si se pierde:

```bash
docker compose -f docker-compose.deploy.yml exec app python reset_password.py admin
```

**Base heredada de una instalación anterior (ya tiene datos):**

- Con `alembic_version` a una revisión conocida → solo `flask db upgrade`.
- Base **pre-migraciones** (sin tabla `alembic_version`) → una sola vez:
  `flask db stamp 0001_baseline` y después `flask db upgrade`
  (ver README → Migraciones; `0002_integrity` exige resolver duplicados con
  el SQL documentado antes de subir).
- DB inicializada con `init_db.py` (`create_all` con los modelos actuales y
  `alembic_version` vacía) → falla con `Table '…' already exists` en
  `0001_baseline`. Respalde y stamp a la **última** revisión que el esquema ya
  tiene (por las tablas presentes: `marca_config` → `0006_marca_config`,
  `folio_comentarios` → `0007_folio_comentarios`,
  `transferencia_folios` → `0008_transferencias`; ver
  README → Migraciones), y después `flask db upgrade`.

Comprobar el esquema:

```bash
docker compose -f docker-compose.deploy.yml exec -e FLASK_APP=run.py app flask db check
```

**Migrar datos desde otra instalación:** opción A — copia de la UI
(*Copias → Descargar*) y *Restaurar* en la nueva; opción B — dump SQL (§7).

## 7. Copias de seguridad

**Dump SQL completo** (esquema + datos + `alembic_version`), sin instalar nada
en el host:

```bash
cd /opt/folios
mkdir -p backups
docker compose -f docker-compose.deploy.yml exec -T db sh -c \
  'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"
   exec mariadb-dump --single-transaction --quick --add-drop-table \
     --routines --triggers --hex-blob --default-character-set=utf8mb4 \
     -uroot "$MYSQL_DATABASE"' | gzip > "backups/db_$(date +%Y%m%d_%H%M%S).sql.gz"
```

**Restaurar:**

```bash
gunzip -c backups/db_XXXX.sql.gz | \
  docker compose -f docker-compose.deploy.yml exec -T db sh -c \
  'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mariadb -uroot "$MYSQL_DATABASE"'
docker compose -f docker-compose.deploy.yml exec -e FLASK_APP=run.py app flask db upgrade
```

El repo incluye `scripts/dump_db.sh` y `scripts/restore_db.sh` (mismas
operaciones con manejo de errores); si copia `scripts/` al servidor, dígales
qué compose usar:

```bash
COMPOSE_FILE=docker-compose.deploy.yml scripts/dump_db.sh backups
```

También está el respaldo JSON desde la UI (**Copias**), que además permite
restaurar *renombrando* tablas para previsualizar.

### Acceso a la base desde la LAN (opcional)

Por defecto MariaDB **no** es accesible desde fuera del servidor: el compose
publica el puerto 3306 solo en `127.0.0.1`. Para conectarse desde otra máquina
(DBeaver, etc.), en el `.env`:

```bash
DB_PUBLISH_BIND=192.168.1.20     # IP de LAN del servidor (no 0.0.0.0)
# DB_PUBLISH_PORT=3306           # opcional
```

y `docker compose up -d` (recrea solo `db`, unos segundos). Conéctese con el
usuario de la app (`DB_USER`, privilegios solo sobre `DB_NAME`), **no con
root**: `root@%` existe en la base y exponerlo no hace falta. Limite el puerto
en el firewall a las IP que lo necesiten. Para volver a cerrarlo, quite
`DB_PUBLISH_BIND` y repita `up -d`.

Si necesita comprobar o restablecer la clave de root, vea
`scripts/db_root_password.sh` (README → «Clave de root perdida o desincronizada»).

## 8. Reverse proxy con TLS

La app escucha en `:8089` HTTP. Detrás de nginx/Caddy con certificado,
activar en `.env`:

```dotenv
SESSION_COOKIE_SECURE=true
TRUST_PROXY=true
```

Sin `TRUST_PROXY=true` los rate limits y la IP real del cliente se leen mal;
con `SESSION_COOKIE_SECURE=true` sobre HTTP plano el navegador **descarta la
cookie** y el login no persiste — solo se activa con TLS real.

TLS también es requisito para **instalar la app en Android** (PWA, ver
README → "App instalable"): por HTTP plano Chrome no ofrece instalarla.

Ejemplo nginx mínimo:

```nginx
server {
    listen 443 ssl http2;
    server_name folios.ejemplo.cu;
    ssl_certificate     /etc/letsencrypt/live/folios.ejemplo.cu/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/folios.ejemplo.cu/privkey.pem;

    client_max_body_size 32m;   # subida de escaneos y respaldos

    location / {
        proxy_pass http://127.0.0.1:8089;
        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 130s;            # gunicorn timeout 120s
    }
}
```

Puerto en compose: cambiar `ports: "8089:8089"` por `"127.0.0.1:8089:8089"`
para que la app no sea visible desde Internet sin el proxy.

## 9. Actualizar a otra versión

```bash
cd /opt/folios
# opcional: fijar versión en .env → FOLIOS_IMAGE=m809/folios-gestion:1.3.0
docker compose -f docker-compose.deploy.yml pull
docker compose -f docker-compose.deploy.yml up -d    # migra al arrancar (§6)
docker compose -f docker-compose.deploy.yml logs app | grep auto-migrate
```

Imágenes anteriores a la que trae `docker-entrypoint.sh` no migran solas:
tras `up -d`, `docker compose -f docker-compose.deploy.yml exec -e
FLASK_APP=run.py app flask db upgrade`.

Antes de actualizar en producción: dump SQL (§7). Las migraciones son
adhierentes: una base nueva y una actualizada quedan en el mismo esquema.

**De 1.30.0 a 1.31.0:** sin migración (`pull` + `up -d`). Diseño nuevo de los PDF y de los Excel
exportados. En los Excel, los encabezados de la tabla pasan de la fila 1 a la 6 (encima va el
membrete): ajustar cualquier macro o fórmula externa que los lea. Las plantillas de importación
siguen con los encabezados en la fila 1.

**De 1.29.1 a 1.30.0:** sin migración (`pull` + `up -d`). Página «Acerca de» (`/acerca`),
enlazada al pie del menú lateral.

**De 1.29.0 a 1.29.1:** sin migración (`pull` + `up -d`). Cerrar sesión quita al usuario de
«Usuarios en línea» al momento.

**De 1.28.0 a 1.29.0:** sin migración (`pull` + `up -d`). `/api/en-linea` devuelve también el
nombre y la foto de los conectados (antes solo el número) a cualquier usuario con sesión.

**De 1.27.1 a 1.28.0:** **con migración** `0025_usuario_foto` (columnas `usuarios.foto` y
`foto_mime`; se aplica sola al arrancar; dump SQL antes, §7). Página Mi perfil para cada usuario.

**De 1.27.0 a 1.27.1:** sin migración (`pull` + `up -d`). Centros y tipos creados a mano nacen
activos. Los que se crearon antes siguen inactivos: revisarlos y marcar «Activo» en su edición.

**De 1.26.5 a 1.27.0:** sin migración (`pull` + `up -d`). El detalle de Centros y sus exports
filtran por el año del folio (sin `anioCert` = año en curso; antes salían todos) y existe el permiso
`centros.ver`, sin concederse a nadie. El resto es interfaz; los datos no se tocan.

**De 1.26.4 a 1.26.5:** sin migración (`pull` + `up -d`). El filtro de año de Devoluciones
usa el año de los folios, como Entregas.

**De 1.26.3 a 1.26.4:** sin migración (`pull` + `up -d`). Renglones divididos en tramos
continuos (`factura_items.js`), año propuesto de memos ≥ 2027 y filtro de año de Entregas por el
año de los folios. Solo cambia la interfaz y el listado; los datos no se tocan.

**De 1.26.2 a 1.26.3:** sin migración (`pull` + `up -d`). Fecha del memo: de su año o de
diciembre del anterior (`fecha_admitida`); crear numera con el año de los folios; la importación
de reservados es todo o nada por memo y exige una sola fecha por memo.

**De 1.26.1 a 1.26.2:** sin migración (`pull` + `up -d`). La importación de reservados
(`/entregas/memos/importar`) pasa a una fila por rango (`folioInicial`/`folioFinal`, todo o nada
por fila); los archivos con la columna `folio` se rechazan por encabezados.

**De 1.26.0 a 1.26.1:** sin migración (`pull` + `up -d`). Memorándums numerados
desde 2027 (`anio_numeracion()`); los folios `devuelto_vacio` salen de la secuencia de
renglones y solo se entregan en un renglón de puros vacíos.

**De 1.25.0 a 1.26.0:** **con migraciones** `0021_encabezados`, `0022_memos`,
`0023_memo_prefijo` y `0024_entrega_memo` (se aplican solas al arrancar; dump SQL
antes, §7). `0021` crea los encabezados `entregas`/`devoluciones` y agrupa los
registros existentes por centro+fecha+responsable; `0022`–`0024` agregan `memos`,
el estado `reservado`, `marca_config.memo_prefijo` (default `DPSS1`) y
`entregas.memoId`. Desde 2027 la entrega es solo por memorándum y se quitó la
importación de entregas (permiso `entregas.importar`). Anular entrega/devolución
completa (`entregas.anular`/`devoluciones.anular`, default admin) y conduce en PDF.

**De 1.24.0 a 1.25.0:** sin migración (`pull` + `up -d`). Centros gana
«Importar objetivos» (`/centros/objetivos/importar`, permiso `centros.gestionar`):
xlsx `centro, tipo, cantidad` con plantilla prellenada. Recepción pasa a llamarse
«Recepción Nivel Central» (solo el nombre visible; rutas y permisos iguales).

**De 1.23.0 a 1.24.0:** **con migración** `0020_devuelto_vacio` (se aplica sola
al arrancar; dump SQL antes, §7). Amplía el CHECK `ck_folios_estado` con
`devuelto_vacio` y crea `devolucion_vacia_folios` (historial de entregas cuyos
folios volvieron en blanco). Los folios liberados en blanco con versiones
anteriores siguen en `disponible` y sin historial (aquellas versiones lo borraban).
Un respaldo JSON anterior se restaura sin problema (la tabla nueva queda vacía).
Revertir (`downgrade`) pasa los `devuelto_vacio` a `disponible` y borra el
historial. `flask db stamp` de una base creada con `init_db.py` apunta ahora a
`0020_devuelto_vacio`.

**De 1.22.0 a 1.23.0:** **con migración** `0019_defuncion_p22` (se aplica sola
al arrancar; dump SQL antes, §7). Agrega `defuncion_datos.pregunta22` (código 1–9,
CHECK `ck_defuncion_p22`) **nullable**: lo ya capturado queda en NULL hasta que un
admin lo edite (`/defunciones/<id>/editar`). La importación BIRMM exige ahora la
columna `pregunta22` (plantilla nueva). La pestaña BIRMM de Google Sheets pasa a
10 columnas y se ensancha sola. Un respaldo JSON anterior se restaura sin problema
(la columna nueva queda en NULL). Revertir (`downgrade`) borra lo capturado en P22.
`flask db stamp` de una base creada con `init_db.py` apunta ahora a
`0019_defuncion_p22`.

**De 1.21.2 a 1.22.0:** **con migración** `0018_defuncion_p14_vacia` (se aplica
sola al arrancar; dump SQL antes, §7). Solo amplía el CHECK `ck_defuncion_p14` a
1–7 (opción «Vacía» de la pregunta 14 de BIRMM); no toca datos. Nueva entrega
calcula «Hasta» desde la Cantidad, el detalle del folio muestra la miniatura del
escaneo (`/folios/<id>/escaneo`, lee `SCANS_FOLDER`) y el menú lateral ya no deja
la página fuera de pantalla. Un respaldo JSON anterior se restaura sin problema.
`flask db stamp` de una base creada con `init_db.py` apunta ahora a
`0018_defuncion_p14_vacia`.

**De 1.21.1 a 1.21.2:** sin migración (`pull` + `up -d`). Correcciones y
rendimiento: «Desde» de Nueva entrega sigue al tipo/año; Digitado/Nulo solo cambian
su propia bandera; devoluciones sin fecha anterior a la entrega ni cambio de centro
al editar (las ya existentes así se corrigen desde Inspecciones); recepción no borra
folios nulos o digitados; lotes de entrega/devolución en un solo flush.

**De 1.21.0 a 1.21.1:** sin migración (`pull` + `up -d`). Solo cambia el contraste
de colores: fondo claro #F1F5F9, tarjetas con borde, bordes de campos a 3:1 y
superficies oscuras más claras en todos los temas.

**De 1.20.0 a 1.21.0:** **con migración** `0017_marca_fuente` (se aplica sola al
arrancar; dump SQL antes, §7). Agrega `marca_config.fuente` y `tamano_fuente` (NULL =
Fira Sans, tamaño normal: la app se ve igual hasta que un admin elija otra en
**Temas → Fuentes**). **Antes de actualizar**, conceda `folios.transferir` y/o el
nuevo `folios.perder` (Permisos) a los operadores que transfieran folios o los marquen
como perdidos: desde esta versión son solo de admin. Recepción/entrega/devolución
estilo factura, folios disponibles por tipo en el Dashboard, botones Digitado/Nulo y
«Marcar Digitados» en Estados. Un respaldo JSON anterior se restaura sin problema.
`flask db stamp` de una base creada con `init_db.py` apunta ahora a `0017_marca_fuente`.

**De 1.19.0 a 1.20.0:** sin migración (`pull` + `up -d`). El módulo Folios se
llama ahora **Estados** (ruta `/folios` y permisos `folios.*` iguales) y filtra por
centro de salud; «Editar estado» ya no cambia Escaneado (solo la subida de
escaneos y «Validar Escaneados»); Nueva entrega/devolución eligen folios con
casillas.

**De 1.18.1 a 1.19.0:** **con migración** `0016_marca_tema` (se aplica sola al
arrancar; dump SQL antes, §7). Agrega la columna `marca_config.tema` (NULL = tema por
defecto: la app se ve igual hasta que un admin elija otro en **Temas**). **Antes de
actualizar**, conceda `centros.gestionar` o `centros.importar` (Permisos) a los
operadores que usen **Centros**: desde esta versión solo lo ven admins o quienes
tengan ese permiso (Nueva entrega sigue mostrando el sugerido del centro a todos).
Registrar recepción/entrega/devolución piden confirmación; Nueva entrega filtra por
año (el actual por defecto); Reportes sin Disponibles. Un respaldo JSON anterior se
restaura sin problema (la columna nueva queda en NULL). `flask db stamp` de una base
creada con `init_db.py` apunta ahora a `0016_marca_tema`.

**De 1.18.0 a 1.18.1:** sin migración (`pull` + `up -d`). El listado de BIRMM y sus
exports muestran solo los folios capturados (sin filtro «Captura» ni columnas
Estado/Nulo). La sincronización con Google Sheets agrega en la misma hoja la
pestaña `BIRMM` (la crea sola; la cuenta de servicio ya es editora) con lo
capturado. Si viene de 1.17.x, vea antes «De 1.17.1 a 1.18.0» (migración 0015).

**De 1.17.1 a 1.18.0:** **con migración** `0015_defuncion_p14_opciones` (se aplica sola
al arrancar; dump SQL antes, §7). El módulo Datos de defunción pasa a llamarse
**BIRMM** (solo cambia el nombre visible: rutas `/defunciones`, permisos
`defunciones.*` y tablas siguen igual) y la **pregunta 14** deja de ser Sí/No: ahora
son 6 opciones guardadas como código 1–6 (`ck_defuncion_p14`). **Los Sí/No ya
capturados se descartan** (no se pueden convertir con certeza): se conserva la edad
y quién capturó, pero esos folios necesitan su pregunta 14 de nuevo. La edad que
se acepta al capturar o importar es de 10 a 49 años (el CHECK de la base sigue en
0–130, no invalida lo guardado). La importación Excel acepta en `pregunta14` el
número 1–6 o el texto de la opción. Un respaldo JSON anterior a 1.18.0 no restaura
bien la pregunta 14 (verdadero/falso contra códigos 1–6): hágalo antes de
actualizar solo si no necesita esos datos. `flask db stamp` de una base creada con
`init_db.py` apunta ahora a `0015_defuncion_p14_opciones`.

**De 1.17.0 a 1.17.1:** sin migración ni cambios en la app (`pull` + `up -d`); solo
la guía del administrador de la imagen. Si viene de 1.16, vea antes «De 1.16.1 a 1.17.0»
(permiso `defunciones.capturar`).

**De 1.16.1 a 1.17.0:** sin migración (`pull` + `up -d`). **Cambia un permiso por
defecto**: `defunciones.capturar` pasa de operador a admin, y el módulo Datos de
defunción solo abre a admins y usuarios con ese permiso o `defunciones.importar`.
Antes de actualizar, conceda `defunciones.capturar` en Permisos (`/permisos`) a
quienes capturan hoy; si no, pierden el acceso al desplegar. Sus capturas
existentes siguen siendo suyas y las ven. Un usuario no admin solo ve y modifica
lo que él capturó.

**De 1.16.0 a 1.16.1:** sin migración ni cambios en la app (`pull` + `up -d`).
Baje el `docker-compose.deploy.yml` nuevo: publica el puerto 3306 de MariaDB solo
en `127.0.0.1` por defecto (acceso por LAN opcional con `DB_PUBLISH_BIND`, ver
«Acceso a la base desde la LAN»). Guía del administrador con Datos de defunción y
`scripts/db_root_password.sh` para la clave de root.

**De 1.15.0 a 1.16.0:** sin migración (`pull` + `up -d`). Los listados
(Folios, Reportes, Datos de defunción, Entregas, Devoluciones, Recepción) abren
con el **año en curso**; el selector de año tiene «Todos». Un enlace o marcador
sin `anioCert` pasa a significar «año en curso» (con `anioCert=` vacío sigue
siendo «Todos»), y los exports (Excel/PDF), incluido el de Recepción, traen
lo que se ve. Dashboard con filtros de año, centro y tipo, y tendencia por tipo.

**De 1.14.4 a 1.15.0:** **con migración** `0014_datos_defuncion` (se aplica sola
al arrancar; dump SQL antes, §7). Crea `defuncion_datos` y la columna
`tipo_certificados.capturaDefuncion` (activa solo en *Defunciones*). Módulo
Datos de defunción; permisos `defunciones.capturar` / `defunciones.importar`.
Un respaldo JSON anterior a 1.15.0 restaurado deja la captura apagada:
reactivarla en Certificados.

**De 1.14.3 a 1.14.4:** sin migración (`pull` + `up -d`). Anular devolución
registrada por error (admin; permiso `devoluciones.anular`).

**De 1.14.2 a 1.14.3:** sin migración (`pull` + `up -d`). Botón «Reescanear
carpetas» en Escaneos.

**De 1.14.1 a 1.14.2:** sin migración (`pull` + `up -d`). Escaneos sube hasta
2000 JPG por tandas con barra de avance; `ESCANEOS_RATELIMIT` (default
`1000 per hour`) ajusta su límite de peticiones.

**De 1.14.0 a 1.14.1:** sin migración (`pull` + `up -d`). La imagen incluye
las guías PDF de operador y administrador (ES/EN) en `/app/docs/guia/`.

**De 1.13.x a 1.14.0:** con migración `0013_usuario_ultima_actividad`
(columna `usuarios.ultima_actividad`), que `app` aplica sola al arrancar
(`pull` + `up -d`); haga el dump SQL antes (§7). Contador de usuarios en línea
en la barra superior y, en Folios, filtros Digitado/Escaneado propios y
exportación Excel/PDF del listado filtrado.

**De 1.13.0 a 1.13.1:** sin migración (`pull` + `up -d`). Nueva devolución
ya no tiene la selección por rango; los folios se eligen en la lista.

**De 1.12.x a 1.13.0:** sin migración (`pull` + `up -d`). La app pasa a ser
instalable (PWA) en Android e iOS: botón **Instalar app** en la barra superior
y en el login. En Android solo aparece con HTTPS (§8). Nuevas rutas públicas
`/manifest.webmanifest` y `/sw.js`; si un proxy filtra rutas, dejarlas pasar.

**De 1.11.x a 1.12.0:** `pull` + `up -d`; la imagen ya aplica sola la
migración `0012` (columna `entrega_folios.recibidoPor`) al arrancar. Nuevo
campo **Recibido por** en la entrega (obligatorio al crear) y columna
**Entregado a** en los reportes PDF/Excel. Fecha y centro pasan al inicio del
formulario de entrega.

**De 1.11.0 a 1.11.1:** sin migración (`pull` + `up -d`). Corrige los
títulos de sección del menú lateral, invisibles en modo claro cuando el
navegador reusaba un CSS viejo en caché: los CSS/JS propios llevan ahora
`?v=<huella del contenido>` y cambian de URL en cada despliegue.

**De 1.10.x a 1.11.0** (además de lo anterior):

- `flask db upgrade` aplica `0011` (institución y departamento en Marca;
  vacíos = textos actuales, nada cambia hasta editarlos).
- La interfaz ya no carga nada de internet (librerías y fuentes van en la
  imagen) y envía una **Content-Security-Policy**. Si una página dejara de
  funcionar por la política, ponga `CSP_REPORT_ONLY=true` en `.env` y
  `up -d`: el navegador solo informará en la consola (F12) sin bloquear.
- Corrige los diálogos de confirmación (SweetAlert2), que podían no
  aparecer en 1.10.0.

**De 1.9.x a 1.10.0** (además de lo anterior):

- **La imagen cambió de cuenta en Docker Hub:** desde 1.10.0 se publica en
  `m809/folios-gestion` (hasta 1.9.0 era `soportedpss1/folios-gestion`, que
  ya no recibe versiones nuevas). Antes del `pull`, baje el
  `docker-compose.deploy.yml` nuevo y revise que `FOLIOS_IMAGE` en `.env`
  (si lo usa) apunte a `m809/...`:
  ```bash
  curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/docker-compose.deploy.yml
  grep FOLIOS_IMAGE .env   # si aparece soportedpss1/..., cámbielo a m809/folios-gestion:1.10.0
  ```

- `flask db upgrade` aplica `0009` (CHECK de `folios.estado`) y `0010`
  (objetivos por centro). Si `0009` aborta listando estados fuera de
  catálogo, corríjalos con `UPDATE folios SET estado=...` y repita.
- Escaneos: pasan a `scans/<año>/<id del tipo>/<número>.jpg`. Mueva los
  existentes (primero simule, luego aplique) y valide:
  ```bash
  docker compose -f docker-compose.deploy.yml exec app python migrar_escaneos.py
  docker compose -f docker-compose.deploy.yml exec app python migrar_escaneos.py --aplicar
  ```
  Los ambiguos (mismo número y año en varios tipos) se listan y se mueven a
  mano; luego **Folios → Validar Escaneados**.
- Plantilla de importar digitado/nulos: columnas `folio, anio, tipo`
  (el formato viejo de solo `folio` sigue aceptado).
- Subir escaneos ahora pide el tipo de certificado.

## 10. Troubleshooting

| Síntoma | Causa y arreglo |
|---------|-----------------|
| `app` healthy pero cualquier consulta da 500 | credenciales de MariaDB rotadas en `.env` sin `ALTER USER`: el volumen conserva las viejas. Ver README → *Rotar credenciales de MariaDB* |
| Aborta al arrancar: `SECRET_KEY` | falta o es el valor de ejemplo en `.env` |
| Subida de escaneos: "Error al guardar" | `scans/` creada como root → `chown 1000:1000 scans` (§4) |
| Login no persiste tras el proxy | `SESSION_COOKIE_SECURE=true` sin TLS, o falta `TRUST_PROXY=true` (§8) |
| `Can't locate revision` en `flask db upgrade` | `alembic_version` trae una cadena ajena → fijar a `0001_baseline` (README → *DB con cadena de migraciones ajena*) |
| 400 en POST (CSRF) | cookie de sesión perdida o `SECRET_KEY` cambiado: relogin |
| `429 Too Many Requests` | rate limit global (`RATELIMIT_DEFAULT`, default `300 per hour`); subirlo en `.env` |
| Puerto 8089 ocupado | cambiar el lado host del `ports` en compose |
| phpMyAdmin no sube | es opcional y de perfil: `docker compose --profile tools up -d phpmyadmin` |

Checklist post-instalación:

- [ ] `curl -fs http://localhost:8089/health` → `{"status": "ok"}`
- [ ] Login con el usuario `admin` y contraseña de `init_db.py`
- [ ] Crear usuarios con rol `operador`/`lectura` (Usuarios o Permisos)
- [ ] `docker compose -f docker-compose.deploy.yml ps` → todos `healthy`
- [ ] Dump SQL de prueba en `backups/` restaurado en otro host
- [ ] Si hay proxy: login con `SESSION_COOKIE_SECURE=true` persiste
