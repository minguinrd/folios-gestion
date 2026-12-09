# Datos de defunción — diseño

## Intención

Personal de la Dirección transcribe, desde el certificado en papel, tres datos de
cada folio de tipo **Defunciones**: **edad** y la respuesta a la
**Pregunta 14 (Sí/No)**. (El sexo se descartó por decisión del usuario.) Hoy `Folio` solo registra ciclo de vida (estado +
banderas); estos son los primeros datos del *contenido* del certificado.

## Objetivos

- Captura rápida, uno tras otro, desde una pila de certificados (teclado, sin
  navegar el listado).
- Importación masiva desde Excel, emparejando por número de folio.
- Exportación a Excel y PDF de los datos capturados.
- Ver los dos valores (solo lectura) en el detalle del folio.

## No-objetivos

- Edad en meses/días/horas (decidido: **solo años**).
- Sexo u otras preguntas del certificado; estadísticas/gráficos por edad.
- Captura en tipos distintos de los habilitados (p. ej. Defunciones Fetales).

## Anti-objetivos

- Escribir datos en el folio equivocado: un número que coincide con más de un
  folio (año/tipo) **nunca** se escribe — se reporta "Ambiguo".
- Capturar datos en un folio **nulo**: se avisa y se **bloquea** (pantalla,
  guardado e importación).
- Detectar el tipo por nombre ("Defunciones" atraparía "Defunciones Fetales").

## Enfoques considerados

- **A. Pantalla de captura rápida** (elegido por el usuario): folio → Enter →
  edad/P14 → "Guardar y siguiente", foco vuelve al número.
- B. Campos en el detalle del folio: menos código, lento para una pila.
- C. Solo importación Excel: no encaja con transcripción directa.
  Se añade la importación como **complemento** de A.

Almacenamiento (decisión del constructor): tabla 1:1 `defuncion_datos` en lugar
de columnas en `folios` — no toca la tabla caliente ni sus índices, y deja
claro que solo existe para tipos habilitados.

## Diseño

### Datos

- `tipo_certificados.capturaDefuncion` Boolean NOT NULL default false.
  Migración `0014_datos_defuncion` lo pone en `true` para el tipo cuyo nombre
  sea exactamente "Defunciones" (si existe). Editable en `/certificados`
  ("Captura datos de defunción").
- Tabla `defuncion_datos`: `id`, `folio_id` (FK `folios.id`, UNIQUE), `edad`
  SmallInteger NULL (0–130, CHECK), `pregunta14` Boolean NULL, `user_id` (FK usuarios, último que guardó),
  `createAt`/`updateAt` UTC naive. Campos nulos = no capturado; una fila se
  crea al primer guardado.
- `defuncion_datos` va en `TABLAS_ORDEN` después de `folios`/`usuarios`
  (junto a `folio_comentarios`).

### Módulo `app/defunciones/` (`/defunciones`)

- `GET /defunciones/` — pantalla de captura. Filtro año (default actual, via
  `anios_con_folios()`) y tipo (solo tipos con `capturaDefuncion`, preselecciona
  si hay uno). Campo folio; al Enter busca `GET /defunciones/api/folio?…`
  (JSON: id, centro, estado, datos actuales o error "No existe"/"Ambiguo"/
  "Tipo sin captura"/"Folio nulo"). Si el folio es nulo se muestra aviso
  y los campos quedan deshabilitados. Edad numérica, P14 Sí/No (radios con
  atajos de teclado). `POST /defunciones/guardar` (form CSRF; con
  `Accept: application/json` devuelve JSON) rechaza folios nulos (el chequeo
  del servidor es el gate real, no el JS) → audita UPDATE/CREATE en
  `defuncion_datos`, foco vuelve a folio. Lista "Últimos guardados" (sesión,
  últimos 10) con enlace al folio. Sin JS cae a POST normal + redirect.
- `GET/POST /defunciones/importar` + `/importar/confirmar` + `/plantilla`:
  columnas `folio, edad, pregunta14` + opcionales `anio, tipo`. Reusa
  `leer_filas` y la lógica de emparejamiento de `_preview_flag` (extraer a una
  función compartida que devuelva el folio único o el error). Errores por fila:
  número/edad/P14 inválidos, tipo sin captura, **folio nulo**, no existe,
  ambiguo, repetido. Previa muestra "Nuevo" / "Sobrescribe" / "Sin cambios". Payload =
  lista de `{id, edad, p14}`; el confirm revalida todo en servidor (incluido
  que el folio no se haya vuelto nulo desde la previa: se omite y se cuenta).
  Acepta P14 `Sí/Si/No/1/0`.
- `GET /defunciones/listado` — tabla paginada de folios de tipos habilitados con
  filtros año, tipo, centro, P14, "capturado/pendiente"; botones
  Exportar Excel / PDF con los mismos filtros. Excel `write_only` + lotes
  keyset + `celda_segura`; PDF con `encabezado_pdf`, tope
  `REPORTE_PDF_MAX_FILAS`. Columnas: folio, año, tipo, centro, estado, nulo, edad,
  P14, capturado por, fecha.
- Detalle del folio (`folios/details.html`): tarjeta "Datos de defunción" solo
  lectura cuando el tipo tiene captura, con enlace a capturar.

### Permisos (`app/services/permisos.py`)

- `defunciones.capturar` — base `edit` (pantalla + guardar).
- `defunciones.importar` — base `admin`.
- Listado/exports: cualquier usuario autenticado (igual que reportes).
- Entrada en sidebar "Datos de defunción".

### Restricciones del proyecto

CSP con nonce (sin `onclick`, JS en `static/js/defunciones_captura.js`), fechas
dd/mm/aaaa, textos en español, `|localtime`, sin CDN, DataTables solo si se usa
con su include, rate limit global aplica. Actualizar AGENTS.md y guía si
corresponde.

### Pruebas

Unitarias (modelo/CHECKs, emparejamiento ambiguo, import preview/confirm,
bloqueo de folio nulo en guardado/import/confirm, permisos, exports Excel; PDF en Docker), test de migración (`flask db check`),
y ampliar e2e con una captura en la pantalla rápida.

## Decisiones tomadas por el constructor (revisar)

- Tabla 1:1 en vez de columnas en `folios`.
- Bandera por tipo configurable, activada solo para "Defunciones".
- Permisos y su rol base; exports abiertos a todo usuario autenticado.
- La captura admite cualquier estado salvo **nulo** (decisión del usuario).
  Si un folio con datos se marca nulo después, los datos se conservan pero ya
  no se pueden editar; el listado los muestra con la columna Nulo.
- Edad y Pregunta 14 son obligatorias al guardar (pantalla e importación);
  NULL en la tabla solo significa "no capturado".
