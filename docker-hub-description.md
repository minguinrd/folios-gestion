# folios-gestion

Sistema de seguimiento de folios de certificados para una Dirección Provincial
de Salud: recepción de rangos, entrega/devolución a centros de salud, escaneos
y reportes. Interfaz en español, Flask + MariaDB.

> **Desde 1.10.0 la imagen se publica aquí (`m809/folios-gestion`).** Hasta
> 1.9.0 estaba en `soportedpss1/folios-gestion`, que ya no recibe versiones.
> Para actualizar un servidor existente vea *Actualizar desde 1.9.x* abajo.

- **App:** Flask 3 + SQLAlchemy + Flask-Login + Flask-WTF + Flask-Limiter
- **UI:** Jinja2 + Bootstrap 5 + jQuery + SweetAlert2 (mensajes como toasts
  flotantes, confirmaciones con tema de la app, responsive)
- **Servidor:** Gunicorn (4 workers) en el puerto `8089`
- **Extras:** Redis (rate limits compartidos), MariaDB 11.4, worker de
  sincronización con Google Sheets (APScheduler)
- **Exports:** PDF (WeasyPrint) y Excel (openpyxl) — las librerías de
  pango/cairo ya vienen en la imagen

## Quickstart

```bash
mkdir -p /opt/folios && cd /opt/folios
#   docker-compose.deploy.yml   compose que usa esta imagen (no compila)
#   .env.example                plantilla de variables
#   docs/despliegue.md          guía completa
# Código y docs: https://github.com/minguinrd/folios-gestion
curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/docker-compose.deploy.yml
curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/.env.example
curl -fsSL -o despliegue.md https://raw.githubusercontent.com/minguinrd/folios-gestion/main/docs/despliegue.md

cp .env.example .env && chmod 600 .env
# editar .env: SECRET_KEY, DB_PASSWORD, DB_ROOT_PASSWORD
echo "SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')"

mkdir -p scans secrets && sudo chown -R 1000:1000 scans secrets

docker compose -f docker-compose.deploy.yml up -d

# Orden correcto: migraciones primero, init_db después
# (init_db hace create_all y dejaría el esquema fuera de alembic_version)
docker compose -f docker-compose.deploy.yml exec -e FLASK_APP=run.py app flask db upgrade
docker compose -f docker-compose.deploy.yml exec app python init_db.py

open http://localhost:8089
```

`init_db.py` crea el usuario **admin** con una contraseña aleatoria que se
imprime **una sola vez** en consola.

El compose de despliegue usa la imagen publicada:

```yaml
services:
  app:
    image: m809/folios-gestion:1.31.0
    ports:
      - "8089:8089"
    env_file: .env
    # ... db (mariadb:11.4) + redis, healthchecks y volúmenes
```

## Configuración (`.env`)

| Variable | Requerida | Notas |
|----------|-----------|-------|
| `SECRET_KEY` | sí | sin ella (o con valor de ejemplo) la app no arranca |
| `DB_HOST` | sí | `db` (nombre del servicio MariaDB en compose) |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` | sí | usuario de app con privilegios solo sobre `DB_NAME` |
| `DB_ROOT_PASSWORD` | sí | solo se usa en el primer arranque del volumen |
| `SESSION_COOKIE_SECURE` / `TRUST_PROXY` | no | `true` solo detrás de reverse proxy con TLS |
| `TZ` | no | default `America/Santo_Domingo`; timestamps en UTC, UI en local |
| `RATELIMIT_DEFAULT` | no | default `300 per hour` (`/health` exento) |
| `GOOGLE_SHEET_ID` / `GOOGLE_SERVICE_ACCOUNT_JSON` | no | sincronización con Google Sheets |
| `REPORTE_PDF_MAX_FILAS` | no | default `5000`; tope de filas del PDF de Reportes (el Excel no tiene tope) |
| `SUGERIDO_VENTANA_MESES` / `SUGERIDO_MESES_COBERTURA` | no | default `6` / `3`; cálculo de la cantidad sugerida por centro |

## Notas de operación

- **Puerto:** `8089` (HTTP). Detrás de proxy TLS activar
  `SESSION_COOKIE_SECURE=true` + `TRUST_PROXY=true`.
- **Carpeta `scans/`:** debe pertenecer a UID `1000` (`chown 1000:1000 scans`)
  — el contenedor corre como `appuser`; si Docker la crea como root, las
  subidas de escaneos fallan. Estructura: `scans/<año>/<id del tipo>/<número>.jpg`.
- **Healthchecks:** `app` responde `GET /health`; `sync-worker` se marca
  unhealthy si su scheduler deja de latir (>10 min).
- **Permisos:** roles `admin` / `operador` / `lectura` más permisos
  granulares por usuario (Usuarios → Permisos). Recepción y escaneos son de
  admin por defecto; un admin puede concederlos.
- **Copias:** respaldo JSON desde la UI (Copias) o dump SQL desde el
  contenedor `db` con `mariadb-dump` (ver `docs/despliegue.md`).
- **Migraciones:** desde 1.12.0 el contenedor `app` las aplica solo al
  arrancar (`[auto-migrate]` en `docker compose logs app`;
  `AUTO_MIGRATE=false` lo desactiva); bases creadas con `init_db.py` (sin `alembic_version`) requieren
  `flask db stamp <revisión>` una vez — ver README → "Síntoma Table '…'
  already exists".
- **Rotar credenciales MariaDB:** cambiar `.env` no cambia la contraseña ya
  inicializada en el volumen — ver README (Rotar credenciales de MariaDB).

## Actualizar desde 1.10.x / 1.11.x / 1.12.x

```bash
cd /opt/folios
# respaldo y compose nuevo (tag 1.31.0); las migraciones se aplican solas al arrancar
docker compose -f docker-compose.deploy.yml exec db sh -c \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mariadb-dump -uroot "$MYSQL_DATABASE"' > respaldo_pre_1.14.sql
curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/docker-compose.deploy.yml
docker compose -f docker-compose.deploy.yml pull && docker compose -f docker-compose.deploy.yml up -d
docker compose -f docker-compose.deploy.yml logs app | grep auto-migrate
```

Novedades de 1.31.0 (sin migración): **diseño nuevo de los PDF y Excel**: hoja carta que aprovecha
los márgenes, membrete con logo, encabezado repetido y páginas numeradas. En los Excel exportados
la tabla empieza en la **fila 6** (antes en la 1), con filtros y paneles fijos; las plantillas de
importación no cambian de formato.

Novedades de 1.30.0 (sin migración): página **Acerca de**, al pie del menú lateral: versión,
institución, autor, colaboradores, licencia y código fuente. La ve todo usuario con sesión.

Novedades de 1.29.1 (sin migración): al pulsar **Salir**, el usuario deja de figurar **en línea** al
momento (antes seguía en la lista hasta unos 2 minutos).

Novedades de 1.29.0 (sin migración): el contador de **usuarios en línea** muestra al pasar el mouse
**quiénes** están conectados, con su foto (o un ícono genérico). Lo ve todo usuario con sesión.

Novedades de 1.28.0 (**con migración** `0025_usuario_foto`, se aplica sola): **Mi perfil**, en la
barra superior: cada usuario cambia su **foto**, su **nombre** y su **contraseña** (pide la actual).

Novedades de 1.27.1 (sin migración): los **centros** y **tipos de certificado** creados desde su
formulario nacen **activos** (antes quedaban inactivos y no salían en las entregas; los ya creados así
se activan editándolos). Guías de operador y administrador al día con la interfaz.

Novedades de 1.27.0 (sin migración): el detalle de cada **centro** se filtra por el **año
del folio** (pestañas, Excel y PDF; por defecto el año en curso, con aviso de pendientes de otros
años) y hay un permiso granular nuevo, **ver centros** (solo lectura). Interfaz renovada: tarjetas,
tablas, dashboard y login más sobrios y con mejor contraste en los 16 temas. Un memorándum entregado
se muestra como **Entregado**.

Novedades de 1.26.5 (sin migración): el **filtro de año de Devoluciones** usa el año de los
folios (no el de la fecha de devolución), igual que Entregas.

Novedades de 1.26.4 (sin migración): en Nuevo memorándum, Nueva entrega/devolución y el
editor de folios, **un renglón es siempre un tramo continuo**: si el rango (escrito a mano, con
«Cantidad» o con «Usar sugerido») cruza folios no disponibles, al salir del renglón se divide en un
renglón por tramo. Nuevo memorándum propone el año 2027 como mínimo. El **filtro de año de Entregas**
usa el año de los folios (no el de la fecha de entrega).

Novedades de 1.26.3 (sin migración): la **fecha de un memorándum** puede ser de su año o de
**diciembre del anterior** (los primeros del año se hacen en diciembre), al importar, crear y editar;
Nuevo memorándum numera con el **año de los folios** (uno solo por memo). En la importación, las filas
con el mismo número forman **un solo memorándum**: misma fecha y todo o nada (si una fila falla, no
se importa ninguna de ese memo).

Novedades de 1.26.2 (sin migración): la **importación de memorándums** (reservados de
Bioestadística) lee **rangos de folios**: una fila = `memo, tipoCert, anioCert, folioInicial,
folioFinal, fecha, centro, estado, usuario`. Cada fila se acepta o se rechaza entera y el motivo
nombra los folios con problema. El formato viejo de un folio por fila ya no se acepta: use la
plantilla nueva.

Novedades de 1.26.1 (sin migración): la numeración de los **memorándums** empieza
en 2027 (`DPSS1-2027-0001`), aunque se creen antes. Los folios **devueltos vacíos** ya
no entran por la secuencia de Nuevo memorándum/Nueva entrega (ni en «Desde», ni con
«Cantidad» o «Usar sugerido», ni dentro de un rango con disponibles): se vuelven a
entregar solo poniéndolos en un renglón propio.

Novedades de 1.26.0 (**con migraciones 0021–0024**, automáticas al arrancar; haga
un dump SQL antes): **Memorándums de entrega** (menú propio): se crean en la app o se
importan de Bioestadística, reservan los folios para un centro y se entregan completos;
desde 2027 un folio solo se entrega a través de su memorándum (ya no hay «importar
entregas»). **Entregas y devoluciones** se ven y editan como un movimiento completo con
sus folios, y se pueden **anular** completas. Nuevo **conduce de entrega** en PDF y
memorándum en PDF con el escudo. El menú lateral se agrupa en secciones plegables.

Novedades de 1.25.0 (sin migración): en **Centros**, la **existencia objetivo**
se puede **importar desde Excel** (botón «Importar objetivos»). La plantilla viene
llena con todos los centros y tipos activos y su objetivo actual: se edita y se
vuelve a subir, con vista previa antes de guardar (cantidad vacía = automático).
El módulo de recepción ahora se llama **«Recepción Nivel Central»**.

Novedades de 1.24.0 (**con migración 0020**, automática al arrancar; haga un
dump SQL antes): en **Devoluciones**, los folios devueltos **en blanco** quedan en
el estado nuevo **«Devuelto vacío»**: se pueden entregar a otro centro y cuentan
como disponibles, y la entrega anterior ya no se pierde: queda como movimiento en
el detalle del folio (centro, fechas y quién recibió). En **Nueva recepción** el
año se escribe a mano, así se pueden registrar folios del próximo año.

Novedades de 1.23.0 (**con migración 0019**, automática al arrancar; haga un
dump SQL antes): **BIRMM** suma la **pregunta 22** (manera de la muerte, 9
opciones); los registros ya capturados quedan sin ella hasta completarlos. La
captura, la importación (columna `pregunta22`, descargue la plantilla nueva) y
los exports la incluyen. Los **administradores** pueden **editar y eliminar**
registros desde el listado. En móviles, la captura tiene un botón **Buscar** para
el folio. Corrección: las confirmaciones de borrado ya no muestran error en consola.

Novedades de 1.22.0 (**con migración 0018**, automática al arrancar; haga un
dump SQL antes): en Nueva entrega, la **Cantidad** de cada renglón va antes de
«Desde» y se puede escribir: **calcula «Hasta»** con los folios disponibles
(salta nulos y ya entregados). En Estados, el detalle de un folio escaneado
muestra una **miniatura del escaneo**; un clic la abre completa en otra pestaña.
**BIRMM**: la pregunta 14 suma la opción 7, «Vacía». Corrección: ocultar y
mostrar el menú lateral ya no deja la página fuera de pantalla.

Novedades de 1.21.2 (sin migración): en Nueva entrega, **«Desde» se actualiza al
cambiar el tipo o el año** del renglón. Correcciones: los botones **Digitado/Nulo**
ya no deshacen lo que marcó otro usuario; una **devolución** no puede ser anterior
a su entrega ni cambiar de centro al editarla; editar o eliminar una **recepción**
ya no borra folios nulos o digitados. Entregas y devoluciones grandes se registran
**más rápido**, corregir el estado a mano avisa si deja el folio inconsistente y
buscar «%» o «_» ya no lista todos los folios.

Novedades de 1.21.1 (sin migración): **más contraste** entre los elementos y el
fondo. En modo claro, fondo gris azulado suave, tarjetas con borde visible y
bordes de campos, selectores y casillas a 3:1 (WCAG); en modo oscuro, tarjetas,
tablas y bordes más claros en todos los temas.

Novedades de 1.21.0 (**con migración 0017**, automática al arrancar; haga un
dump SQL antes): **Transferir** folios y **marcar perdido/recuperar** pasan a ser
solo de administradores o de quien tenga `folios.transferir`/`folios.perder`
(conceda el permiso antes de actualizar a los operadores que lo usen). Nueva
recepción, entrega y devolución son **estilo factura** (un renglón por rango) y
Nueva devolución muestra los rangos pendientes del centro. **Temas** suma la
pestaña **Fuentes** (familia y tamaño del texto). El Dashboard muestra los
**folios disponibles por tipo** con el siguiente a usar. En **Estados**, botones
**Digitado** y **Nulo** (con comentario opcional) en los devueltos, **Marcar
Digitados** en lote por centro, y se corrige el error al filtrar por centro y
estado a la vez. El año en curso se mantiene al buscar un número o fechas.

Novedades de 1.20.0 (sin migración): el módulo **Folios** pasa a llamarse
**Estados** (ruta y permisos iguales) y suma el filtro por **centro de salud**
(también en sus exports Excel/PDF). «Editar estado» ya no ofrece **Escaneado**:
solo lo marcan la subida de escaneos y «Validar Escaneados». La selección de
folios en Nueva entrega y Nueva devolución es una **lista con casillas**.

Novedades de 1.19.0 (**con migración 0016**, automática al arrancar; haga un
dump SQL antes): nuevo módulo **Temas** (admin): 16 paletas de colores para toda
la app, con vista previa y modo oscuro teñido del tema elegido. **Registrar
recepción, entrega y devolución** piden confirmación con el centro y los folios
afectados. **Centros** queda solo para administradores o usuarios con permiso
`centros.gestionar`/`centros.importar` (conceda el permiso antes de actualizar a
quien lo use). Nueva entrega filtra los folios por año (el actual por defecto) y
Reportes ya no muestra Disponibles.

Novedades de 1.18.1 (sin migración): el listado de **BIRMM** (y sus exports
Excel/PDF) muestra **solo los folios capturados**, sin el filtro «Captura» ni las
columnas Estado y Nulo. La **sincronización con Google Sheets** escribe además una
pestaña **BIRMM** (se crea sola en la misma hoja) con los datos capturados: folio,
año, tipo, centro, edad, pregunta 14, quién la capturó y cuándo.

Novedades de 1.18.0 (**con migración 0015**, automática al arrancar; haga un
dump SQL antes): el módulo **Datos de defunción pasa a llamarse BIRMM** (rutas,
permisos y tablas no cambian). La **pregunta 14** tiene ahora **6 opciones** en
lugar de Sí/No: El Embarazo, El Parto, Puerperio (0 a 42 días), 43 días a 11
meses después del parto o aborto, No estuvo embarazada en los 11 meses previos
y Ignorado. La captura rápida las elige con las teclas 1 a 6 (Enter en la edad
pasa a la pregunta 14) y la importación Excel acepta el número o el texto de la
opción. La **edad** válida es de 10 a 49 años. **Atención:** los Sí/No ya
capturados se descartan en la migración (la edad se conserva) y hay que volver a
capturar la pregunta 14 de esos folios. La guía del administrador de la imagen
describe el módulo con su nombre nuevo. También: «Cancelar» y errores fijos en
la pantalla de captura, y el botón Guardar protegido contra el doble envío.

Novedades de 1.17.1 (sin migración, sin cambios en la app): la **guía del
administrador** (PDF, ES/EN) que trae la imagen describe el nuevo acceso a Datos de
defunción (solo admin y usuarios con permiso; cada uno ve lo que capturó), con un
aviso para quien actualiza desde 1.16. Si viene de 1.16, lea antes las novedades
de 1.17.0: hay que conceder `defunciones.capturar` a quienes capturan hoy.

Novedades de 1.17.0 (sin migración): **Datos de defunción pasa a ser un módulo
cerrado**. Solo lo usan los administradores y los usuarios con el permiso
`defunciones.capturar` o `defunciones.importar` (antes `capturar` lo tenía todo
operador). Quien no es admin ve, exporta y modifica únicamente los folios que él
capturó, y no puede sobrescribir los de otro usuario. **Antes de actualizar**,
conceda `defunciones.capturar` en Permisos a los operadores que capturan hoy.

Novedades de 1.16.1 (sin migración, sin cambios en la app): la **guía del
administrador** (PDF, ES/EN) que trae la imagen incluye el módulo Datos de
defunción; nuevo `scripts/db_root_password.sh` para verificar o restablecer la
clave de root de MariaDB (README → «Clave de root perdida o desincronizada»); y
el compose de despliegue publica el puerto 3306 **solo en `127.0.0.1`** por
defecto, con acceso desde la LAN opcional (`DB_PUBLISH_BIND` en `.env`, vea
`docs/despliegue.md`). Baje el compose nuevo antes de `up -d`.

Novedades de 1.16.0 (sin migración): los listados —Folios, Reportes, Datos de
defunción, Entregas, Devoluciones y Recepción— abren con el **año en curso**;
«Todos» en el selector de año muestra el histórico completo. Buscar un número
de folio (o dar un rango de fechas en Entregas/Devoluciones) no queda
escondido tras el año. Los exports siguen el año que se ve. El **Dashboard**
filtra por año, **centro de salud** y **tipo de certificado**, y su tendencia
dibuja una serie por tipo con botón Entregas/Devoluciones (con «Todos», un
punto por año).

Novedades de 1.15.0 (**con migración 0014**, automática al arrancar): módulo
**Datos de defunción** — edad (años) y pregunta 14 (Sí/No) de los folios de
*Defunciones*: captura rápida por teclado, importación Excel y listado con
Excel/PDF. Los folios nulos se bloquean. Se activa por tipo en Certificados
(«Captura datos de defunción»; la migración la enciende solo para
*Defunciones*). Permisos nuevos `defunciones.capturar` (operador) y
`defunciones.importar` (admin).

Novedades de 1.14.4 (sin migración): **Devoluciones** permite a los
administradores **anular** una devolución registrada por error (el folio vuelve a
entregado; queda en auditoría). Permiso nuevo `devoluciones.anular`, concedible a
otros usuarios desde Permisos.

Novedades de 1.14.3 (sin migración): **Escaneos** tiene el botón **Reescanear
carpetas** (misma validación que Folios → Validar → Validar Escaneados, con
confirmación; el resultado se muestra en Escaneos).

Novedades de 1.14.2 (sin migración): **Escaneos** sube hasta **2000 JPG** a la
vez, enviados por tandas con **barra de avance** y botón Cancelar. Límite de tasa
propio `ESCANEOS_RATELIMIT` (default `1000 per hour`); con nginx basta
`client_max_body_size 32m`.

Novedades de 1.14.1 (sin migración): la imagen incluye las **guías de usuario
en PDF** (operador y administrador, español e inglés) en `/app/docs/guia/`.
Cópielas con `docker compose exec app ls /app/docs/guia` y
`docker compose cp app:/app/docs/guia/Guia_Operador_ES.pdf .`.

Novedades de 1.14.0 (**incluye una migración**, se aplica sola al arrancar):

- **Contador de usuarios en línea** en la barra superior, a la izquierda del
  selector de tema (usuarios con actividad en los últimos 90 s). Migración
  `0013`: columna `usuarios.ultima_actividad`.
- **Folios**: *Digitado* y *Escaneado* son filtros propios (Todos/Sí/No),
  combinables con Estado, y el listado tiene botones **Excel** y **PDF** que
  exportan los folios filtrados. `?estado=digitado|escaneado` ya no filtra.

Novedades de 1.13.1: el formulario **Nueva devolución** ya no tiene la
selección por rango (Desde / Hasta); los folios se eligen en la lista. Nueva
entrega la conserva. Sin migración.

Novedades de 1.13.0:

- **App instalable (PWA)** en Android e iOS: botón **Instalar app** en la
  barra superior y en el login (en iPhone/iPad explica Compartir → Agregar a
  pantalla de inicio). En Android **requiere HTTPS** (reverse proxy con TLS,
  ver `docs/despliegue.md` §8). Sin red muestra un aviso "Sin conexión"; no
  guarda datos en el dispositivo. Sin migración.

Novedades de 1.12.0:

- **Recibido por** en la nueva entrega: nombre de quien recibe los folios
  (obligatorio al crear, editable después). Aparece en el listado de entregas
  y como columna **Entregado a** en los reportes PDF y Excel. Migración `0012`.
- Fecha y centro al inicio del formulario de entrega, con el panel de
  sugeridos debajo.
- **Migraciones automáticas** al arrancar el contenedor `app` (el
  `sync-worker` no migra). Si fallan, el contenedor no arranca.

Novedades de 1.11.1: los títulos de sección del menú lateral ya no quedan
invisibles en modo claro tras actualizar (el navegador reusaba CSS viejo en
caché; ahora los CSS/JS propios llevan una huella del contenido en la URL).
No requiere migración.

Novedades de 1.11.0:

- **Corrige los diálogos de confirmación** (SweetAlert2): en 1.10.0 y
  anteriores el navegador podía bloquear el script por un cambio en el CDN.
- **Sin dependencia de internet:** Bootstrap, íconos, calendarios, tablas,
  gráficos y fuentes se sirven desde la propia imagen.
- **Content-Security-Policy** con nonce por petición. Si alguna página
  fallara por la política, `CSP_REPORT_ONLY=true` en `.env` la deja solo
  informando, sin redesplegar.
- Institución y departamento configurables en **Marca** (barra superior,
  acceso y PDF).
- Interfaz: menú lateral por secciones, migas de pan, conteo de resultados y
  "Limpiar" en los listados, selección de folios por rango y "Usar
  sugerido" al entregar, menú "Validar" en Folios, colores de estado
  coherentes (Entregado azul, Nulo rojo).

## Actualizar desde 1.9.x

Pasar primero por los pasos de 1.10 (abajo) y luego los de 1.11 (arriba).

```bash
cd /opt/folios
docker compose -f docker-compose.deploy.yml exec db sh -c \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mariadb-dump -uroot "$MYSQL_DATABASE"' > respaldo_pre_1.10.sql
# compose nuevo (apunta a m809/folios-gestion) y revisar FOLIOS_IMAGE en .env
curl -fsSLO https://raw.githubusercontent.com/minguinrd/folios-gestion/main/docker-compose.deploy.yml
docker compose -f docker-compose.deploy.yml pull && docker compose -f docker-compose.deploy.yml up -d
docker compose -f docker-compose.deploy.yml exec -e FLASK_APP=run.py app flask db upgrade
# escaneos al formato por tipo: primero simula, luego mueve
docker compose -f docker-compose.deploy.yml exec app python migrar_escaneos.py
docker compose -f docker-compose.deploy.yml exec app python migrar_escaneos.py --aplicar
```

Novedades de 1.10.0: cantidad sugerida de certificados por tipo en cada
centro (y como ayuda al entregar), escaneos separados por tipo de
certificado, importación de digitado/nulos con columnas `anio`/`tipo` (las
filas ambiguas ya no marcan todos los años y tipos) y export Excel completo
en reportes grandes. Detalle en `docs/despliegue.md` §9.

## Tags

- `m809/folios-gestion:1.31.0` — versión fija, recomendada en
  producción
- `m809/folios-gestion:latest` — última build, para pruebas

Para probar otra versión sin editar el compose: `FOLIOS_IMAGE=...:tag` en el
`.env`.

## Documentación

La guía completa de despliegue (`.env` anotado, reverse proxy TLS, copias y
restauración, actualización y troubleshooting) vive en `docs/despliegue.md`
del proyecto, junto a `docker-compose.deploy.yml` y `.env.example`.
