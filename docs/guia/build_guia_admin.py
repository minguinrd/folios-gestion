"""Genera la guía del ADMINISTRADOR en PDF (español e inglés).

Reutiliza el diseño y los helpers de build_guia.py (guía del operador) y las
capturas de docs/guia/capturas_admin.py (docs/guia/img/a*.png).

    venv/bin/python docs/guia/build_guia_admin.py          # ambos idiomas
    venv/bin/python docs/guia/build_guia_admin.py es       # solo uno (es | en)

Salida: docs/guia/Guia_Administrador_ES.pdf y docs/guia/Administrator_User_Guide_EN.pdf
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_guia import (VERSION, caja, construir, estado, fig, leyenda, pasos,  # noqa: E402
                        tabla, u)

# (clave, etiqueta ES, etiqueta EN, quién la tiene por defecto)
PERMISOS = [
    ('usuarios.gestionar', 'Gestionar usuarios', 'Manage users', 'a'),
    ('centros.ver', 'Ver centros, su detalle y exportaciones (solo lectura)', 'View centers, their detail and exports (read-only)', 'a'),
    ('centros.gestionar', 'Crear/editar/desactivar centros', 'Create/edit/deactivate centers', 'a'),
    ('centros.importar', 'Importar centros desde Excel', 'Import centers from Excel', 'a'),
    ('recepcion.ver', 'Ver recepción y exportaciones', 'View receptions and exports', 'a'),
    ('recepcion.crear', 'Crear recepciones', 'Create receptions', 'a'),
    ('recepcion.gestionar', 'Editar/eliminar recepciones', 'Edit/delete receptions', 'a'),
    ('recepcion.importar', 'Importar rangos de recepción', 'Import reception ranges', 'a'),
    ('memos.importar', 'Importar memorándums de entrega (reservados)', 'Import delivery memos (reserved folios)', 'a'),
    ('memos.anular', 'Anular memorándums de entrega', 'Void delivery memos', 'a'),
    ('entregas.anular', 'Anular entregas registradas por error', 'Void deliveries recorded by mistake', 'a'),
    ('devoluciones.anular', 'Anular devoluciones registradas por error', 'Void returns recorded by mistake', 'a'),
    ('devoluciones.importar', 'Importar devoluciones', 'Import returns', 'a'),
    ('folios.importar', 'Importar folios (digitado / nulos)', 'Import folios (keyed in / void)', 'a'),
    ('folios.transferir', 'Transferir folios entre centros', 'Transfer folios between centers', 'a'),
    ('folios.perder', 'Marcar folios como perdidos y recuperarlos', 'Mark folios as lost and recover them', 'a'),
    ('certificados.gestionar', 'Gestionar tipos de certificado', 'Manage certificate types', 'a'),
    ('auditoria.ver', 'Ver auditoría', 'View the audit log', 'a'),
    ('inspecciones.ver', 'Ver inspecciones de datos', 'View data inspections', 'a'),
    ('sincronizacion.usar', 'Usar la sincronización con Google Sheets', 'Use the Google Sheets sync', 'a'),
    ('escaneos.subir', 'Subir y validar escaneos', 'Upload and validate scans', 'a'),
    ('defunciones.capturar', 'Capturar BIRMM (edad y preguntas 14 y 22)', 'Enter BIRMM data (age and questions 14 and 22)', 'a'),
    ('defunciones.importar', 'Importar BIRMM desde Excel', 'Import BIRMM from Excel', 'a'),
    ('memos.crear', 'Crear memorándums de entrega', 'Create delivery memos', 'e'),
    ('entregas.gestionar', 'Crear/editar entregas', 'Create/edit deliveries', 'e'),
    ('devoluciones.gestionar', 'Crear/editar devoluciones', 'Create/edit returns', 'e'),
    ('folios.actualizar', 'Marcar folios digitados o nulos', 'Mark folios as keyed in or void', 'e'),
]


def tabla_permisos(idioma):
    es = idioma == 'es'
    solo_admin = 'Solo administrador' if es else 'Administrator only'
    ambos = 'Administrador y operador' if es else 'Administrator and operator'
    filas = [[f'<code>{k}</code>', e if es else n, solo_admin if d == 'a' else ambos]
             for k, e, n, d in PERMISOS]
    cab = ['Permiso', 'Qué permite', 'Por defecto'] if es else ['Permission', 'What it allows', 'By default']
    return tabla(cab, filas)


# --------------------------------------------------------------------------- ESPAÑOL
def contenido_es():
    s = []
    s.append(('1', 'Su papel como administrador', f"""
<p>Un <b>administrador</b> puede hacer todo lo que hace un operador (registrar entregas y devoluciones, consultar folios y
reportes; vea la <i>Guía del Operador</i>) y además <b>prepara y mantiene</b> el sistema: registra los folios que llegan, da de alta
centros, usuarios y tipos de certificado, controla quién puede hacer qué, y vela por que los datos estén correctos y respaldados.</p>
{fig('a01-menu-admin.png', 'Menú lateral de un administrador: tres secciones en acordeón')}
<p>Cada sección se abre o se cierra con un clic en su título. Al cargar una pantalla solo queda abierta la sección donde está.</p>
{leyenda('<b>Operación.</b> Además de Dashboard, Estados (la lista de folios), BIRMM, Memorándums, Entregas, Devoluciones, Centros y Reportes, usted ve ' + u('Recepción Nivel Central') + ' y ' + u('Escaneos') + '. Los operadores no ven Centros ni BIRMM salvo que usted les dé permiso.',
         '<b>Control.</b> ' + u('Auditoría') + ' (quién hizo qué) e ' + u('Inspecciones') + ' (errores detectados en los datos).',
         '<b>Administración.</b> ' + ', '.join(u(x) for x in ['Usuarios', 'Permisos', 'Certificados', 'Marca', 'Temas', 'Copias', 'Sincronización']) + '.')}
<h2>Los tres roles</h2>
{tabla(['Rol', 'Qué puede hacer'], [
    ['<b>Administrador</b>', 'Todo. Es el único rol que ve por defecto los módulos de Administración y Control.'],
    ['<b>Operador</b>', 'Consultar; crear memorándums de entrega; registrar entregas y devoluciones; marcar folios devueltos como digitados o nulos; comentar; exportar.'],
    ['<b>Lectura</b>', 'Solo consultar y exportar. No puede registrar ni modificar nada.']])}
<p>Además, los <b>permisos</b> (sección 8) permiten darle a un usuario concreto una función extra sin convertirlo en administrador.</p>
{caja('aviso', 'Con más poder, más responsabilidad', 'Lo que usted hace afecta a todos: un rango mal registrado, una restauración o un usuario mal configurado se notan de inmediato. El sistema anota todo en la auditoría con su nombre. Mantenga pocos administradores y no comparta su cuenta.')}
<h2>Puesta en marcha: orden recomendado</h2>
<p>Cuando la aplicación es nueva (o cuando un servidor empieza de cero), configúrela en este orden:</p>
{pasos('<b>Marca y temas</b> (sección 12): nombre, institución, logo y colores.',
       '<b>Tipos de certificado</b> (sección 6): defunciones, nacimientos, etc.',
       '<b>Centros de salud</b> (sección 5): a mano o importándolos desde Excel.',
       '<b>Usuarios</b> (sección 7) y, si hace falta, sus <b>permisos</b> (sección 8).',
       '<b>Recepción</b> (sección 2): registre los rangos de folios que ya tiene.',
       'Active la <b>sincronización</b> con Google Sheets si la usan (sección 13) y haga su primera <b>copia de respaldo</b> (sección 11).')}
"""))

    s.append(('2', 'Recepción de folios', f"""
<p>La <b>recepción</b> es el registro de que llegó un <b>rango de folios consecutivos</b> (por ejemplo, del 1200 al 1299 de un tipo de
certificado). Al guardarla, el sistema crea un folio individual por cada número, todos en estado {estado('b-disp', 'Disponible')}.
Sin recepción no hay nada que entregar.</p>
{fig('a02-recepcion-lista.png', 'Lista de recepciones')}
{leyenda('Exporta la lista de recepciones a ' + u('Excel') + ' o ' + u('PDF') + '.', u('Nueva recepción') + ': registra uno o varios rangos.',
         u('Importar') + ': carga varios rangos desde un Excel (ver abajo).',
         'Lápiz (editar) y papelera (eliminar) de cada rango; solo funcionan si ningún folio del rango está en uso.')}
<p>La lista muestra las recepciones de folios del <b>año en curso</b>; para otro año, elíjalo en <b>Año</b> o elija <b>Todos</b>.</p>
<h2>Registrar rangos</h2>
{fig('a03-recepcion-nueva.png', 'Formulario “Nueva recepción de folios”, con un rango de 100 folios')}
{leyenda('<b>Fecha de recepción</b> (dd/mm/aaaa; no puede ser futura).', '<b>Tipo</b> de certificado.', '<b>Año</b> del certificado (entre 2000 y 2100).',
         '<b>Desde:</b> primer folio del rango, y', '<b>Hasta:</b> el último.',
         'El mensaje del renglón dice cuántos folios nuevos se crearán, o por qué no se puede. <b>Léalo antes de guardar.</b>',
         u('Agregar renglón') + ': añade otro rango a la misma recepción (hasta 50).',
         u('Registrar recepción') + ' muestra un resumen para confirmar y crea los folios. Se registran <b>todos</b> los renglones o ninguno.')}
<h3>Reglas que verá aplicarse</h3>
<ul>
<li>El rango no puede <b>solaparse</b> con otro del mismo año y tipo: el sistema lo rechaza indicando con cuál choca.</li>
<li>Un rango puede tener hasta <b>10 000 folios</b>. Para más, use varios renglones.</li>
<li>El mismo número de folio puede existir en años o tipos distintos: lo que identifica a un folio es la combinación <b>año + tipo + número</b>.</li>
</ul>
<h2>Editar o eliminar un rango</h2>
<p>Solo es posible mientras <b>ningún folio del rango esté en uso</b>. Un folio está en uso si se entregó, se devolvió, tiene escaneo, comentarios
o transferencias. En ese caso el sistema se niega y le dice cuáles folios lo impiden (por ejemplo «No se puede eliminar: 3 folios del rango
están en uso…»). Primero hay que resolver esos folios.</p>
{caja('aviso', 'Eliminar no es deshacer', 'Eliminar un rango borra sus folios. Si solo se equivocó de fecha, edite el rango en lugar de eliminarlo. Si ya se usó, no hay vuelta atrás: haga antes una copia de respaldo (sección 11).')}
<h2>Importar varios rangos desde Excel</h2>
<p>Con {u('Importar')} sube un Excel con una fila por rango. El sistema <b>no guarda nada todavía</b>: primero muestra una vista previa que
señala qué filas son válidas y por qué falla cada una (tipo desconocido, rango solapado, etc.). Solo se importan las válidas al pulsar
{u('Confirmar importación')}.</p>
{fig('a04-importar-previa.png', 'Vista previa de una importación: una fila válida y dos con errores')}
<p>Este mismo esquema de «plantilla → validar → revisar → confirmar» se usa en todas las importaciones (sección 3).</p>
"""))

    s.append(('3', 'Importaciones masivas desde Excel', f"""
<p>Para cargar o marcar muchos registros a la vez, el sistema usa siempre el mismo método seguro en dos pasos:</p>
{pasos('Pulse ' + u('Descargar plantilla') + ': obtiene un Excel con las columnas exactas y una fila de ejemplo.',
       'Llénelo, guárdelo como <b>.xlsx</b> y súbalo con ' + u('Validar archivo') + '.',
       '<b>Revise la vista previa.</b> Verde = se importará; rojo = tiene un error y se omitirá (el motivo aparece en la fila).',
       'Si está conforme, pulse ' + u('Confirmar importación') + '. Si no, ' + u('Cancelar') + ' y corrija el archivo: no se ha guardado nada.')}
{fig('a09-memos-importar.png', 'Pantalla de importación (aquí, de reservados para memorándums): plantilla y archivo', chica=False)}
{leyenda(u('Descargar plantilla') + '.', 'Selector del archivo Excel (.xlsx) y botón ' + u('Validar archivo') + '.')}
<h2>Qué se puede importar</h2>
{tabla(['Qué', 'Dónde', 'Columnas de la fila 1', 'Límite'], [
    ['Rangos de recepción', 'Recepción → Importar', 'fecha, anioCert, tipoCert, folioInicial, folioFinal, usuario', '500 filas'],
    ['Centros de salud', 'Centros → Importar', 'nombre, telefono, direccion', '500 filas'],
    ['Existencia objetivo de los centros', 'Centros → Importar objetivos', 'centro, tipo, cantidad', '5 000 filas'],
    ['BIRMM (sección 14)', 'BIRMM → Importar', 'folio, edad, pregunta14, pregunta22, anio, tipo (anio y tipo opcionales)', '5 000 filas'],
    ['Folios <b>digitados</b>', 'Estados → Validar → Validar digitado', 'folio, anio, tipo (anio y tipo opcionales)', '5 000 filas'],
    ['Folios <b>nulos</b>', 'Estados → Validar → Validar nulos', 'folio, anio, tipo (anio y tipo opcionales)', '5 000 filas'],
    ['Memorándums (reservados de Bioestadística)', 'Memorándums → Importar reservados', 'memo, tipoCert, anioCert, folioInicial, folioFinal, fecha, centro, estado, usuario', '5 000 folios'],
    ['Devoluciones', 'Devoluciones → Importar', 'folio, tipoCert, anioCert, fecha, centro, usuario', '5 000 filas']])}
<ul>
<li>La columna <b>usuario</b> es el <i>nombre de usuario</i> de quien realizó el movimiento; una celda vacía o desconocida invalida la fila.</li>
<li>El <b>centro</b> debe escribirse exactamente como en la lista de centros, y las <b>fechas</b> como dd/mm/aaaa (o como fecha de Excel); no pueden ser futuras.</li>
<li>Los nombres de columna deben ser <b>exactamente</b> los de la plantilla. Si falta alguno, el archivo se rechaza completo.</li>
</ul>
{caja('aviso', 'Las entregas ya no se importan', 'Desde los folios de 2027 una entrega se hace solo a través de su memorándum (ver abajo), por eso la importación de entregas se retiró. Las devoluciones se siguen importando.')}
<h2>Memorándums de entrega</h2>
<p>Desde los folios de <b>2027</b>, antes de entregar se <b>reservan</b> folios para un centro en un <b>memorándum de entrega</b> (número
<i>PREFIJO-AAAA-NNNN</i>, por ejemplo DPSS1-2027-0001). Los operadores los crean y los entregan desde <b>Memorándums</b>; cómo hacerlo está
en la <i>Guía del Operador</i>. Como administrador, además:</p>
{fig('a30-memos-lista.png', 'Listado de memorándums de un administrador')}
{leyenda(u('Nuevo memorándum') + ': crea uno en la aplicación (el número lo asigna el sistema).',
         u('Importar reservados') + ': carga el Excel de reservados que prepara Bioestadística.')}
<ul>
<li><b>Importar reservados:</b> el Excel trae una fila por <b>rango</b> de folios con <code>memo, tipoCert, anioCert, folioInicial, folioFinal, fecha, centro, estado, usuario</code>
(<code>estado</code> = reservado; un folio suelto se escribe con inicial = final). La fila se acepta o se rechaza <b>entera</b>: se rechaza si algún folio
del rango no existe, no está disponible, ya está en otro memorándum o viene en otra fila; si mezcla folios devueltos en blanco con disponibles
(los devueltos en blanco van en una fila aparte); si el memorándum es de otro centro o está anulado, si su prefijo no es el vigente o si la fecha no
es del año del número ni de diciembre del anterior (por ejemplo, DPSS1-2027-0001 admite desde el 01/12/2026). El motivo nombra los folios con problema. Las filas con el mismo número forman <b>un solo</b> memorándum: deben traer el mismo centro y la misma
fecha, y si una de ellas tiene error no se importa ninguna fila de ese memorándum.</li>
<li><b>Anular un memorándum:</b> botón {u('Anular memo')} en su detalle. Es todo o nada y solo se puede si ninguno de sus folios se entregó: sus folios
vuelven a estar disponibles, sin memorándum ni centro, y el número queda usado para siempre.</li>
<li>Los permisos <code>memos.importar</code> y <code>memos.anular</code> son solo de administrador por defecto; <code>memos.crear</code> lo tienen también los operadores (sección 8).</li>
<li>Cada entrega genera su <b>conduce de entrega</b> en PDF (botón {u('Conduce de entrega')} en el detalle de la entrega).</li>
</ul>
<h2>Marcar folios como digitados o nulos</h2>
<p>En <b>Estados</b>, el menú ${{V}} agrupa estas operaciones. Son las más usadas del día a día de un administrador.</p>
{fig('a05-folios-validar.png', 'Menú “Validar” de la lista de Estados')}
{leyenda('Menú ' + u('Validar') + '.', u('Validar digitado') + ': marca folios como digitados desde un Excel.',
         u('Validar nulos') + ': marca folios anulados desde un Excel.',
         u('Validar escaneados') + ': concilia la carpeta de escaneos con la base (sección 4).')}
<p>Después de elegir el archivo verá cómo se interpretó cada fila:</p>
{fig('a06-folios-importar-previa.png', 'Vista previa de “Validar digitado”')}
<ul>
<li>{estado('b-dev', 'A marcar')}: el folio existe, es único y se marcará.</li>
<li><b>Ambiguo: indique año y tipo</b>: ese número existe en varios años o tipos (por ejemplo el 1000 de Defunciones y el de Nacimientos). <b>No se marca ninguno</b>; complete las columnas <code>anio</code> y <code>tipo</code> y vuelva a subirlo.</li>
<li><b>No existe</b>: ese folio no está registrado.</li>
<li>La columna <i>Ya digitado</i> indica los que ya tenían la marca (no se tocan).</li>
</ul>
{caja('nota', 'Todo importado queda auditado', 'Cada folio marcado, cada centro o rango creado, deja un registro en la auditoría con su usuario. Si una importación salió mal, la auditoría muestra exactamente qué cambió.')}
""".replace('${V}', u('Validar'))))

    s.append(('4', 'Escaneos', f"""
<p>Cuando un folio se escanea, su imagen (un archivo <b>JPG</b>) se sube al sistema y el folio queda marcado como <b>Escaneado</b>. Hay dos maneras:
subir los archivos desde el navegador, o copiarlos directamente en la carpeta del servidor y luego <i>validar</i>.</p>
<h2>Subir escaneos desde el navegador</h2>
{fig('a07-escaneos.png', 'Formulario “Subir escaneos”')}
{leyenda('<b>Año</b> del certificado.', '<b>Tipo de certificado.</b> Es obligatorio porque un mismo número puede existir en varios tipos.',
         '<b>Archivos JPG.</b> Puede elegir hasta <b>2000</b> a la vez (aquí, tres): se envían por tandas y una barra muestra el avance.', u('Subir escaneos') + '.')}
<p><b>Cómo debe llamarse cada archivo:</b> <code>numero.jpg</code> (o <code>.jpeg</code>), por ejemplo <code>1100.jpg</code>. El número es el del folio
de ese año y tipo. Además, el archivo debe ser <b>realmente una imagen JPEG</b>: un archivo de otro formato con extensión .jpg se rechaza.</p>
{fig('a08-escaneos-resultado.png', 'Resultado de la subida: un renglón por archivo')}
<ul>
<li>{estado('b-dev', 'Marcado')}: el archivo se guardó y el folio quedó escaneado.</li>
<li>Si la conexión falla a mitad de la subida, los archivos restantes salen como <i>No enviado</i>: vuelva a subir solo esos.</li>
<li>Un archivo inválido (nombre incorrecto, no es JPEG) o sin folio coincidente <b>no detiene el lote</b>: se informa por archivo y los demás se procesan.</li>
<li>Si ya existía un escaneo de ese folio, <b>se reemplaza</b> y el resultado lo avisa.</li>
</ul>
<h2>Copiar los archivos al servidor y validar</h2>
<p>Para cargas muy grandes es más cómodo copiar los JPG directamente a la carpeta de escaneos del servidor, con esta estructura:
<code>scans/&lt;año&gt;/&lt;id del tipo&gt;/&lt;número&gt;.jpg</code>. En la pantalla de subida, el desplegable <i>«Carpeta de cada tipo»</i> le dice qué
número de carpeta corresponde a cada tipo de certificado.</p>
<p>Después pulse {u('Reescanear carpetas')} en la pantalla de subida (o <b>Estados → Validar → Validar escaneados</b>). El sistema <b>concilia</b> la carpeta con la base de datos: marca como escaneados los folios
que tienen archivo y <b>desmarca</b> los que ya no lo tienen. Indica cuántos marcó y desmarcó, y avisa de los archivos con la estructura antigua (<code>año/número.jpg</code>)
para que los migre el responsable técnico.</p>
{caja('aviso', 'Si dice “Error al guardar”', 'Casi siempre es un problema de permisos de la carpeta <code>scans</code> en el servidor (el contenedor escribe con el usuario 1000). Avise a quien administra el servidor: debe ejecutar <code>chown 1000:1000 scans</code>.')}
"""))

    s.append(('5', 'Centros de salud', f"""
<p>En <b>Centros</b> usted, además de consultar, administra la lista de centros de salud: los crea, los edita, los <b>desactiva</b> (no se borran, para conservar
su historial) y define cuántos folios debe tener cada uno.</p>
{fig('a10-centros-admin.png', 'Lista de centros vista por un administrador')}
{leyenda(u('Nuevo centro') + '.', u('Importar') + ': carga varios centros desde Excel (sección 3).',
         u('Importar objetivos') + ': fija la existencia objetivo de muchos centros a la vez (ver abajo).',
         'Acciones de cada fila: ver, editar y desactivar.')}
<h2>Crear o editar un centro</h2>
{fig('a11-centro-nuevo.png', 'Formulario “Nuevo centro de salud”')}
{leyenda('<b>Nombre.</b> No puede repetirse (sin importar mayúsculas): así evita duplicados en las listas.', '<b>Teléfono</b> (opcional).', '<b>Dirección</b> (opcional).', u('Guardar') + '.')}
{caja('aviso', 'Compruebe que el centro quede “Activo”', 'Un centro solo aparece en los formularios de memorándum, entrega y devolución si está <b>Activo</b>, y uno creado con este formulario queda <b>Inactivo</b>. Después de crearlo, pulse el lápiz en la lista, marque <b>Activo</b> y guarde. Los centros importados desde Excel sí quedan activos.')}
<h2>La ficha del centro</h2>
<p>Al abrir un centro ve sus datos, el sugerido por tipo y sus folios en tres pestañas: {u('Pendientes')}, {u('Todos entregados')} y {u('Devueltos')}. El filtro <b>Año</b> es el de los
folios y empieza en el año en curso; si hay pendientes de otros años, un aviso lo dice. {u('Excel')} y {u('PDF')} exportan la pestaña abierta con ese año.</p>
<p>Para que un operador consulte los centros sin poder cambiarlos, concédale el permiso <code>centros.ver</code> (sección 8).</p>
<h2>Desactivar un centro</h2>
<p>El botón de desactivar (círculo con raya) lo oculta de los formularios, pero <b>conserva</b> sus entregas, devoluciones e historial. Puede reactivarlo editándolo.</p>
<h2>Existencia objetivo y cantidad sugerida</h2>
<p>Al entregar folios, el sistema sugiere cuántos conviene dar a cada centro. Usted puede dejar que lo calcule solo o fijar un objetivo a mano: abra el
centro y pulse {u('Ajustar objetivos')}.</p>
{fig('a12-centro-objetivos.png', 'Existencia objetivo por tipo de certificado (aquí, 40 para Defunciones)')}
{leyenda('Objetivo manual para este tipo: cuántos folios debería tener <b>disponibles</b> el centro. Vacío = automático.', 'Otro tipo, en «Automático».', u('Guardar objetivos') + '.')}
{tabla(['Concepto', 'Cómo se calcula'], [
    ['Consumo mensual', 'Devoluciones del centro en los últimos <b>6 meses</b>, divididas entre los meses transcurridos desde su primera entrega (máximo 6).'],
    ['Objetivo automático', 'Consumo mensual × <b>3</b> meses de cobertura, redondeado hacia arriba.'],
    ['Objetivo manual', 'Lo que usted escriba. Reemplaza al automático.'],
    ['Sugerido a entregar', 'Objetivo − folios que el centro todavía tiene pendientes (entregados sin devolver) − folios ya reservados para él en memorándums. Nunca es negativo.']])}
<p>Ejemplo: si el objetivo manual de Defunciones es 40 y el centro ya tiene 12 pendientes, el sistema sugiere entregar <b>28</b>. Es solo una ayuda; quien registra la
entrega decide la cantidad real. Los valores de 6 y 3 meses son los predeterminados y los configura el responsable técnico del servidor.</p>
<p>Para muchos centros use {u('Importar objetivos')}: la plantilla ya viene llena con los centros y tipos activos y su objetivo actual. Cambie las cantidades y súbala;
cantidad vacía = automático, y lo que quite del archivo no se toca.</p>
"""))

    s.append(('6', 'Tipos de certificado', f"""
<p>Los <b>tipos de certificado</b> (defunciones, nacimientos nacionales, etc.) clasifican los folios. Cada tipo tiene un color que se usa en las etiquetas de toda la aplicación.</p>
{fig('a14-certificados.png', 'Lista de tipos de certificado')}
{leyenda(u('Nuevo tipo') + '.', 'Editar o desactivar un tipo.')}
{fig('a15-certificado-nuevo.png', 'Formulario “Nuevo tipo de certificado”')}
{leyenda('<b>Nombre.</b> Es el que se verá en todas partes y el que se escribe en las importaciones Excel.', '<b>Descripción</b> (opcional).', '<b>Color de etiqueta.</b> Elija uno que se distinga bien de los demás tipos.', u('Guardar') + '.')}
<ul>
<li>Un tipo <b>desactivado</b> deja de ofrecerse al registrar recepciones, entregas y devoluciones, pero sus folios existentes se conservan y siguen apareciendo en reportes.</li>
<li>Cambiar el nombre de un tipo lo cambia en todos los folios (están vinculados, no copiados).</li>
<li>Los tipos nunca se borran: se desactivan.</li>
</ul>
<h2>Captura BIRMM</h2>
{fig('a29-certificado-captura.png', 'Edición de un tipo: interruptor «Captura BIRMM»')}
{leyenda(u('Captura BIRMM') + ': habilita el registro de <b>edad</b>, <b>pregunta 14</b> y <b>pregunta 22</b> para los folios de este tipo (sección 14). Viene activado solo en <i>Defunciones</i>.')}
<p>Apagarlo impide registrar datos nuevos de ese tipo, pero <b>no borra ni oculta</b> los ya registrados: siguen en el listado, las exportaciones y el detalle del folio.</p>
"""))

    s.append(('7', 'Usuarios', f"""
<p>En <b>Usuarios</b> usted crea las cuentas de su equipo y controla quién puede entrar.</p>
{fig('a17-usuarios-lista.png', 'Gestión de usuarios')}
{leyenda(u('Nuevo usuario') + '.', 'Rol de cada usuario: <b>Admin</b>, <b>Operador</b> o <b>Lectura</b>.',
         'Acciones: editar (lápiz) y desactivar (círculo con raya). Una cuenta pendiente de aprobación muestra además un botón verde ' + u('Aprobar') + '.')}
<h2>Crear un usuario</h2>
{fig('a16-usuario-nuevo.png', 'Formulario “Nuevo usuario”')}
{leyenda('<b>Nombre completo.</b>', '<b>Usuario</b> (con el que inicia sesión; no se repite) y <b>Email</b> (tampoco se repite).',
         '<b>Contraseña</b> (mínimo 6 caracteres; use una más larga) y su confirmación. Entréguesela por un medio seguro y pídale que no la comparta.',
         '<b>Rol:</b> Operador, Administrador o Lectura.', u('Guardar') + '.')}
<h2>Aprobar cuentas</h2>
<p>Quien usa el enlace «Crear una cuenta» de la pantalla de acceso no puede entrar hasta que usted <b>apruebe</b> su cuenta: aparece como inactiva y con el botón ${{A}}.
Al aprobarla se activa. Si no reconoce a la persona, simplemente no la apruebe.</p>
<h2>Cambiar contraseña, rol o estado</h2>
<p>Con el lápiz abre la edición. Si escribe una contraseña nueva, <b>reemplaza</b> la anterior (así se restablece una contraseña olvidada); si deja el campo vacío, se conserva.
Desde ahí también cambia el rol o desactiva la cuenta.</p>
<h2>Desactivar</h2>
<p>Desactivar no borra al usuario ni su historial: solo impide entrar. Su sesión abierta <b>se corta en el acto</b>, aunque estuviera conectado. Se reactiva editándolo.</p>
{caja('aviso', 'Protecciones del sistema', 'No puede desactivar su propia cuenta ni cambiarse el rol desde esta pantalla, y el sistema nunca permite desactivar ni degradar al <b>último administrador activo</b> (así no se queda sin acceso). Un usuario que no es administrador pero tiene el permiso <code>usuarios.gestionar</code> no puede crear ni modificar administradores.')}
{caja('consejo', 'Si pierde el acceso de administrador', 'Quien administre el servidor puede restablecer una contraseña desde la línea de comandos: <code>docker compose exec app python reset_password.py &lt;usuario&gt;</code> (imprime la nueva contraseña si no se indica una).')}
""".replace('${A}', u('Aprobar'))))

    s.append(('8', 'Permisos', f"""
<p>El rol define lo que un usuario puede hacer por defecto. Los <b>permisos</b> sirven para darle <b>una función extra</b> a una persona concreta sin hacerla administradora; por ejemplo,
dejar que una operadora suba escaneos o consulte los centros.</p>
{fig('a18-permisos-lista.png', 'Lista de usuarios con sus permisos', chica=True)}
{leyenda('La llave abre los permisos de ese usuario. La columna <i>Permisos</i> resume cuántos tiene concedidos.')}
{fig('a19-permisos-usuario.png', 'Permisos del usuario “operador”: se le conceden dos funciones extra')}
{leyenda('<b>Rol</b> del usuario (también puede cambiarlo aquí).', '<b>Activo</b>: apague para impedirle entrar.',
         'Casilla marcada: <b>Ver centros, su detalle y exportaciones</b>.', 'Casilla marcada: <b>Subir escaneos</b>.')}
{caja('nota', 'Regla de oro: los permisos solo suman', 'Marcar un permiso <b>añade</b> una capacidad; desmarcarlo solo <b>retira lo que usted había concedido</b>, nunca las capacidades propias del rol. Para <i>quitarle</i> poder a alguien, cambie su rol (por ejemplo a Lectura) o desactívelo. Pulse ' + u('Guardar') + ' al terminar.')}
<h2>Catálogo de permisos</h2>
{tabla_permisos('es')}
{caja('aviso', 'Cuidado con “Gestionar usuarios”', 'Concederlo a alguien que no es administrador le permite crear y editar usuarios, pero <b>no</b> administradores, ni asignar el rol Administrador, ni modificar su propia cuenta.')}
"""))

    s.append(('9', 'Auditoría', f"""
<p>La <b>Bitácora de auditoría</b> es el registro permanente de lo que se hizo en el sistema: quién, cuándo, sobre qué y qué valores cambiaron. Es la herramienta
para aclarar cualquier duda («¿quién marcó este folio?», «¿cuándo se creó este centro?»).</p>
{fig('a20-auditoria.png', 'Bitácora de auditoría con las acciones de esta sesión')}
{leyenda('<b>Usuario:</b> solo lo que hizo esa persona.', '<b>Acción:</b> el tipo de operación (ver tabla abajo).', '<b>Tabla:</b> sobre qué datos (usuarios, centros, folios…).',
         'Buscador rápido dentro de la página que está viendo.', 'Cada fila: fecha y hora <b>locales</b>, usuario, acción, tabla, registro afectado, <b>detalle</b> con los valores y la dirección IP.')}
{tabla(['Acción', 'Significa'], [
    [estado('b-dev', 'INSERT'), 'Se creó algo (un folio, un centro, un usuario…).'],
    [estado('b-perd', 'UPDATE'), 'Se modificó algo. El detalle muestra el valor anterior y el nuevo (por ejemplo <i>escaneado: No → Sí</i>).'],
    [estado('b-nulo', 'DELETE'), 'Se eliminó algo.'],
    ['<b>BACKUP</b> / <b>RESTORE</b>', 'Se descargó o se restauró una copia de respaldo.'],
    ['<b>SYNC</b>', 'Se sincronizó con Google Sheets.']])}
{caja('consejo', 'Cómo la usará más', 'Para investigar un folio: filtre por <b>Tabla = folios</b> y use el buscador con el número (busca solo en la página que está viendo). Para vigilar a un usuario nuevo: filtre por su nombre en <b>Usuario</b>. Tras una importación grande, revise que el número de INSERT/UPDATE coincida con lo esperado.')}
"""))

    s.append(('10', 'Inspecciones', f"""
<p>Los humanos nos equivocamos al registrar. El módulo <b>Inspecciones</b> revisa los datos ya guardados y <b>detecta inconsistencias</b>. No corrige nada por sí solo:
cada hallazgo enlaza con la pantalla donde usted puede arreglarlo.</p>
{fig('a21-inspecciones.png', 'Panel de inspecciones: seis revisiones, todas sin inconsistencias')}
{leyenda('Cada tarjeta es una revisión. Verde, «Sin inconsistencias». Si encuentra algo, muestra la cantidad y el botón ' + u('Ver hallazgos') + '.')}
{tabla(['Revisión', 'Qué busca', 'Cómo suele arreglarse'], [
    ['Entrega anterior a la recepción', 'Entregas con fecha anterior a la recepción que creó el folio.', 'Corregir la fecha de la entrega (o la de la recepción).'],
    ['Devolución anterior a la entrega', 'Devoluciones con fecha anterior a la entrega del mismo folio.', 'Corregir la fecha de la devolución.'],
    ['Fechas futuras', 'Recepciones, entregas o devoluciones con fecha posterior a hoy.', 'Corregir la fecha (suele venir de datos importados).'],
    ['Centro de devolución distinto al de la entrega', 'Devoluciones que apuntan a un centro distinto del que recibió el folio.', 'Corregir el centro, o transferir el folio si de verdad cambió de centro.'],
    ['Rangos de recepción corruptos', 'Rangos con folio final menor que el inicial, o solapados.', 'Editar la recepción.'],
    ['Estado del folio sin coherencia', 'Entregados sin entrega registrada, devueltos sin devolución, o disponibles con una entrega.', 'Corregir el estado del folio o completar el registro que falta.']])}
{caja('consejo', 'Rutina sugerida', 'Pase por Inspecciones después de cada importación grande y, además, una vez por semana. Cuanto antes se detecta un error, más fácil es de explicar y corregir.')}
"""))

    s.append(('11', 'Copias de respaldo', f"""
<p>Una <b>copia de respaldo</b> es un archivo con <b>toda</b> la información de la aplicación: folios, entregas, devoluciones, usuarios, permisos, marca y auditoría. Es su
seguro contra errores graves y es la única forma de volver atrás una restauración o una eliminación equivocada.</p>
{fig('a23-copias.png', 'Copias de respaldo: descargar y restaurar')}
{leyenda(u('Descargar copia') + ': genera un archivo <code>.json</code> y lo descarga a su computadora. <b>No se guarda en el servidor.</b>',
         'Selector del archivo de respaldo (<code>.json</code>, máximo 32 MB) para restaurar.', u('Analizar archivo') + ': primer paso de la restauración (no cambia nada).')}
<p>En la parte inferior, <b>Contenido actual de la base</b> cuenta los registros de cada tabla: útil para comprobar que una copia o una restauración contiene lo esperado.</p>
<h2>Hacer una copia</h2>
{pasos('Entre a <b>Copias</b> y pulse ' + u('Descargar copia') + '.', 'Guarde el archivo en un lugar <b>seguro y fuera del servidor</b> (otro equipo, nube privada).')}
{caja('aviso', 'Proteja el archivo', 'La copia contiene datos de las personas usuarias, incluidas sus contraseñas cifradas. Trátela como información confidencial: no la envíe por correo ni la deje en carpetas compartidas.')}
<h2>Restaurar una copia</h2>
{caja('aviso', 'La restauración reemplaza TODO', 'Restaurar sustituye <b>todos</b> los datos actuales por los de la copia. Lo hecho después de esa copia se pierde. Descargue una copia nueva antes de restaurar.')}
{pasos('Elija el archivo y pulse ' + u('Analizar archivo') + '. El sistema <b>solo analiza</b>: muestra qué contiene, cuántas filas por tabla y si hay problemas. No cambia nada.',
       'Revise el análisis. El archivo queda en espera durante <b>30 minutos</b>; si expira, vuelva a subirlo.',
       'Si todo es correcto, confirme la restauración. Todo ocurre en una sola operación: si algo falla, <b>no se aplica ningún cambio</b>.')}
<p>Garantías del sistema: rechaza copias <b>sin usuarios</b> (dejarían la aplicación sin acceso) y copias de una versión incompatible; si la copia es de una versión anterior,
las columnas nuevas se rellenan con su valor por defecto. Al terminar, la restauración y la copia quedan anotadas en la auditoría (<b>RESTORE</b> / <b>BACKUP</b>).</p>
{caja('consejo', 'Cuándo hacer copias', 'Antes de cada importación grande, antes de eliminar rangos, antes de actualizar la aplicación y de forma periódica (por ejemplo, cada semana). Conserve varias, no solo la última. El responsable técnico puede además programar copias completas de la base (<code>scripts/dump_db.sh</code>) como respaldo de desastre.')}
"""))

    s.append(('12', 'Marca y temas', f"""
<p>En <b>Marca</b> usted personaliza cómo se presenta la aplicación: nombre, institución, logo e ícono. Los cambios se ven en el menú, la pantalla de acceso, la pestaña del navegador y
las cabeceras de los PDF.</p>
{fig('a22-marca.png', 'Configuración de la marca, con vista previa a la derecha')}
{leyenda('<b>Nombre de la aplicación:</b> título del menú, de la pantalla de acceso y de la pestaña. También hay <i>sufijo del título</i> y <i>subtítulo</i> (línea pequeña bajo el nombre).',
         '<b>Institución</b> (barra superior, pantalla de acceso y primera línea de los PDF) y <b>Departamento</b>. Si los deja vacíos se usan los valores predeterminados.',
         '<b>Logo</b> y <b>Favicon</b> (ícono de la pestaña): PNG, JPG o WEBP, de hasta <b>512 KB</b>. No se admiten SVG (por seguridad).', u('Guardar') + '.')}
<ul>
<li>El logo aparece también en la cabecera de los PDF de Reportes, Recepción y Centros.</li>
<li><b>Abreviatura de la institución (memorándums)</b>: el prefijo del número de los memorándums de entrega (<i>PREFIJO-AAAA-NNNN</i>). Vacío = <b>DPSS1</b>. Cambiarlo no reinicia la secuencia del año, y la importación de reservados exige el prefijo vigente.</li>
<li>Los botones ${{Q}} y ${{QF}} (a la derecha) vuelven a la imagen predeterminada.</li>
<li>Los cambios se aplican a <b>todos los usuarios</b> al instante. Si alguien no los ve, que recargue con Ctrl + F5.</li>
</ul>
<h2>Temas: colores y letra</h2>
<p>En <b>Temas</b> elige el aspecto de toda la aplicación.</p>
{fig('a32-temas.png', 'Temas: paletas de colores disponibles')}
{leyenda('<b>Colores:</b> 16 paletas para botones, enlaces y menú lateral. Elija una y pulse ' + u('Aplicar tema') + '.',
         '<b>Fuentes:</b> tipo de letra y tamaño del texto (Pequeño, Normal o Grande).',
         'Cada tarjeta muestra una vista previa del tema. La marcada es la que está en uso.')}
<p>Se aplica a todos los usuarios. El modo claro u oscuro sigue siendo personal: lo elige cada quien en la barra superior.</p>
""".replace('${Q}', u('Quitar logo')).replace('${QF}', u('Quitar favicon'))))

    s.append(('13', 'Sincronización con Google Sheets', f"""
<p>Este módulo mantiene una <b>hoja de cálculo de Google</b> al día con la tabla de folios, útil para quienes prefieren consultar o filtrar en Sheets.
La sincronización es de <b>un solo sentido</b>: de la aplicación hacia la hoja.</p>
{fig('a24-sincronizacion.png', 'Sincronización con Google Sheets')}
{leyenda(u('Sincronizar ahora') + ': ejecuta una sincronización inmediata.', 'Casilla de <b>sincronización automática</b>.',
         '<b>Frecuencia</b> en minutos, entre 5 y 10 080 (7 días).')}
<h2>Qué copia y cómo</h2>
<ul>
<li>Toda la tabla de <b>folios</b>, con las mismas columnas del Excel de Reportes (incluido el memorándum) más el <b>ID</b> del folio, hacia la pestaña de la hoja configurada.</li>
<li>Solo se actualizan las celdas que <b>cambiaron</b> (el formato manual de la hoja se conserva), se agregan los folios nuevos al final y se <b>eliminan</b> las filas de folios que ya no existen.</li>
</ul>
{caja('aviso', 'No escriba datos en la hoja', 'La hoja es un espejo de solo lectura: lo que alguien escriba en esas columnas se sobrescribe en la próxima sincronización. Los datos se corrigen siempre en la aplicación.')}
<h2>Requisitos (los configura el responsable técnico)</h2>
<ul>
<li>Una <b>cuenta de servicio</b> de Google con su archivo JSON, y la hoja <b>compartida</b> con el correo de esa cuenta con permiso de edición.</li>
<li>Las variables del servidor <code>GOOGLE_SERVICE_ACCOUNT_JSON</code>, <code>GOOGLE_SHEET_ID</code> y <code>GOOGLE_SHEET_WORKSHEET</code>. Si faltan, la pantalla lo indica en vez de sincronizar.</li>
</ul>
<h2>Uso diario</h2>
{pasos('Active la <b>sincronización automática</b>, elija la frecuencia y pulse ' + u('Guardar') + '. Un servicio en segundo plano (<code>sync-worker</code>) la ejecuta sin reiniciar nada.',
       'La tarjeta <b>Estado</b> muestra la hoja de destino, el próximo intento, el último intento y su resultado (por ejemplo «12 agregadas, 3 actualizadas»).',
       'Quienes tienen este permiso ven además una <b>cuenta atrás</b> a la próxima sincronización en la barra superior.')}
<p>Si el último intento falló, el motivo aparece en <b>Último resultado</b>. Una sincronización manual o automática queda anotada en la auditoría como <b>SYNC</b>.</p>
"""))

    s.append(('14', 'BIRMM', f"""
<p>Para los folios de <b>Defunciones</b> el sistema guarda tres datos copiados del certificado en papel: la <b>edad</b> de la persona fallecida
(en años, de <b>10 a 49</b>), la <b>pregunta 14</b> (relación de la muerte con el embarazo, <b>7 opciones</b>) y la <b>pregunta 22</b> (manera de la muerte, <b>9 opciones</b>). Los tres son obligatorios. Se registran uno a uno con el teclado, o en bloque desde Excel.
Qué tipos admiten estos datos se decide en Certificados (sección 6). El módulo lo usan los administradores y las personas a quienes usted conceda permiso (ver el recuadro al final de esta sección).</p>
{fig('a25-defunciones-lista.png', 'Listado «BIRMM»')}
{leyenda(u('Excel') + ' / ' + u('PDF') + ': exportan lo que se ve, con los filtros aplicados.',
         u('Importar') + ': carga masiva desde Excel (solo administradores, o quien tenga el permiso <code>defunciones.importar</code>).',
         u('Capturar') + ': la pantalla de captura rápida.',
         '<b>Centro de salud</b>: solo los folios de ese centro.',
         '<b>Pregunta 14</b>: filtre por la opción (1 a 7).',
         'Lápiz (corregir los datos) y papelera (borrarlos: el folio vuelve a quedar sin capturar). Solo los ven los administradores.')}
<p>El listado y sus exportaciones traen únicamente folios <b>ya capturados</b>, con su edad, las dos respuestas y quién los registró. Una raya en la pregunta 22 indica un registro anterior
a que existiera esa pregunta: complétela con el lápiz.</p>
<h2>Captura rápida con el teclado</h2>
<p>Pensada para trabajar una pila de certificados sin tocar el ratón:</p>
{fig('a26-defunciones-captura.png', 'Pantalla «Capturar BIRMM»')}
{leyenda('<b>Año</b> de los certificados (por defecto, el actual).',
         '<b>Tipo de certificado.</b> Solo aparecen los tipos con captura activada.',
         '<b>Número de folio.</b> Escríbalo y pulse <b>Enter</b>.',
         'Datos del folio encontrado: centro y estado, para confirmar que es el correcto.',
         '<b>Edad</b> en años, de 10 a 49. Con otro valor la pantalla avisa y no avanza.',
         '<b>Pregunta 14</b>: elija la opción o pulse su número, <b>1</b> a <b>7</b>.',
         '<b>Pregunta 22</b>: igual, con las teclas <b>1</b> a <b>9</b>.',
         u('Guardar y siguiente') + ' (o <b>Enter</b>): guarda y deja el cursor listo para el próximo folio.',
         '<b>Últimos guardados</b>: los 10 más recientes de su sesión; cada número abre el folio.')}
{pasos('Escriba el número de folio y pulse <b>Enter</b>.', 'Escriba la edad y pulse <b>Enter</b>.', 'Pulse la tecla <b>1</b> a <b>7</b> de la pregunta 14 y <b>Enter</b>.', 'Pulse la tecla <b>1</b> a <b>9</b> de la pregunta 22 y <b>Enter</b>. El folio pasa a la lista de últimos guardados y puede seguir con el próximo.')}
<ul>
<li>Si el folio ya tenía datos, se muestran y la pantalla avisa que se <b>sobrescribirán</b> al guardar.</li>
<li>Si cambia el número, el año o el tipo sin pulsar Enter, la pantalla <b>suelta</b> el folio anterior: nunca se guarda en un folio distinto del que está escrito.</li>
<li>«Ambiguo: indique año y tipo»: ese número existe en varios años o tipos; elija el año y el tipo correctos arriba.</li>
</ul>
{fig('a27-defunciones-nulo.png', 'Un folio nulo no admite datos')}
{leyenda('Los folios <b>nulos</b> se bloquean: la pantalla avisa y no deja escribir. El servidor también lo rechaza, aunque se intente por otra vía.')}
{caja('nota', 'Las 7 opciones de la pregunta 14', '<b>1</b> El Embarazo · <b>2</b> El Parto · <b>3</b> Puerperio (0 a 42 días después del parto o aborto) · <b>4</b> Los 43 días a 11 meses después del parto o aborto · <b>5</b> No estuvo embarazada durante los 11 meses previos a la muerte · <b>6</b> Ignorado · <b>7</b> Vacía.')}
{caja('nota', 'Las 9 opciones de la pregunta 22', '<b>1</b> Accidente de trabajo · <b>2</b> Accidente de tránsito · <b>3</b> Otro tipo de accidente · <b>4</b> Homicidio · <b>5</b> Suicidio · <b>6</b> No Violenta · <b>7</b> Indeterminado · <b>8</b> Se ignora · <b>9</b> Vacía.')}
<h2>Importar desde Excel</h2>
<p>Descargue la plantilla con {u('Descargar plantilla')}. Columnas: <code>folio</code>, <code>edad</code>, <code>pregunta14</code>, <code>pregunta22</code> y, opcionalmente
juntas, <code>anio</code> y <code>tipo</code>. Las preguntas 14 y 22 aceptan el <b>número</b> de la opción o su texto exacto (sin importar mayúsculas ni acentos). La edad debe estar entre 10 y 49.
Sin columna <code>tipo</code>, el número se busca primero entre los tipos con captura activada.</p>
{fig('a28-defunciones-importar-previa.png', 'Vista previa de una importación de BIRMM')}
<ul>
<li>{estado('b-dev', 'Nuevo')}: el folio no tenía datos; se guardarán.</li>
<li>{estado('b-perd', 'Sobrescribe')}: ya tenía datos distintos; se reemplazarán por los del archivo.</li>
<li>{estado('b-disp', 'Sin cambios')}: ya tenía exactamente esos datos; no se toca.</li>
<li>En rojo, filas que <b>no</b> se guardan: <i>Folio nulo</i>, <i>Edad inválida</i> (fuera de 10 a 49, o por ejemplo «45 años»: escriba solo el número), <i>Pregunta 14</i> o <i>22 inválida</i>, <i>Tipo sin captura</i>, <i>No existe</i> o <i>Ambiguo</i>.</li>
</ul>
<p>Nada se guarda hasta pulsar {u('Confirmar importación')}. Al confirmar, el sistema vuelve a comprobar cada folio: si alguno se marcó nulo
mientras tanto, se <b>omite</b> y el mensaje final lo cuenta.</p>
{caja('nota', 'Quién puede hacer qué', '<b>El módulo es solo para administradores y usuarios con permiso.</b> Un operador (o lector) no ve «BIRMM» en el menú hasta que usted le conceda <code>defunciones.capturar</code> (capturar) o <code>defunciones.importar</code> (importar) en Permisos, sección 8. Los administradores ven y exportan <b>todo</b>. Un usuario con permiso ve, exporta y corrige <b>solo los folios que él mismo capturó</b>: no ve los datos de otras personas, y el sistema le impide sobrescribirlos («Folio capturado por otro usuario»). Si un administrador corrige un folio, pasa a ser suyo. Cada registro queda en la Auditoría con el número de folio.')}
{caja('aviso', 'Si actualiza desde una versión anterior', 'Hasta la 1.16 todo operador podía capturar. Desde la 1.17 ese permiso es solo de administrador: <b>antes de actualizar</b>, conceda <code>defunciones.capturar</code> a quienes capturan hoy, o perderán el acceso. Lo que ya capturaron sigue siendo suyo y lo siguen viendo.')}
{caja('aviso', 'Al actualizar a BIRMM (migración 0015)', 'La pregunta 14 pasa de Sí/No a opciones numeradas. Las respuestas Sí/No ya capturadas <b>se descartan</b> (no se pueden convertir con certeza); la edad y quién capturó se conservan. Esos folios deben volver a recibir su pregunta 14. Una copia de respaldo anterior a este cambio no restaura bien la pregunta 14.')}
{caja('aviso', 'Restaurar copias antiguas', 'Si restaura una copia de respaldo hecha antes de la versión 1.15.0, la captura queda apagada en todos los tipos: vuelva a activarla en Certificados → Defunciones.')}
"""))

    s.append(('15', 'Correcciones: transferir, perdidos y anular', f"""
<p>Estas correcciones son solo de administrador (o de quien tenga el permiso indicado). Todas quedan en la auditoría.</p>
<h2>Transferir un folio o marcarlo como perdido</h2>
<p>Abra el detalle de un folio desde <b>Estados</b>:</p>
{fig('a31-folio-transferir.png', 'Detalle de un folio entregado, con el panel “Transferir” abierto')}
{leyenda(u('Marcar como perdido') + ': el folio se extravió. Solo con folios <b>Disponibles</b> o <b>Entregados</b>. Se deshace con ' + u('Recuperar folio') + ', que lo devuelve a su estado anterior. Permiso <code>folios.perder</code>.',
         u('Transferir') + ' pasa un folio <b>entregado</b> a otro centro sin devolverlo primero. Elija el <b>centro destino</b>.',
         'Escriba el <b>motivo</b> (obligatorio, hasta 500 caracteres) y pulse ' + u('Transferir') + '. Permiso <code>folios.transferir</code>.')}
<p>El botón {u('Transferencias')} de la lista de Estados muestra el historial: fecha, folio, centros de origen y destino, motivo y quién la registró.</p>
<h2>Anular una entrega o una devolución</h2>
<p>Cuando el registro completo fue un error, abra su detalle y pulse {u('Anular entrega')} o {u('Anular devolución')}. Para cambiar solo la fecha o algunos folios use {u('Editar')}.</p>
{tabla(['Al anular', 'Los folios quedan', 'No se puede si'], [
    ['Una <b>entrega</b> (<code>entregas.anular</code>)', 'Disponibles; los de un memorándum vuelven a <b>Reservado</b> y el memorándum a <b>Vigente</b>.', 'Alguno de sus folios ya se devolvió, se perdió o cambió de estado: anule antes esa devolución o recupere el folio.'],
    ['Una <b>devolución</b> (<code>devoluciones.anular</code>)', 'Entregados, otra vez pendientes en su centro.', 'Alguno de sus folios ya no está devuelto.']])}
{caja('aviso', 'Todo o nada', 'Se anulan todos los folios del registro o ninguno. El registro desaparece del listado y solo queda en la auditoría.')}
"""))

    s.append(('16', 'Problemas comunes y buenas prácticas', f"""
<h2>Problemas comunes</h2>
{tabla(['Qué ve', 'Causa y solución'], [
    ['Un centro no aparece en Nueva entrega', 'Está <b>Inactivo</b>. Edítelo y marque Activo.'],
    ['No se pueden entregar folios de 2027', 'Desde 2027 se entregan solo con memorándum: créelo (o impórtelo) en Memorándums y entréguelo desde su detalle o desde Nueva entrega.'],
    ['No encuentro folios de otro año', 'Los listados muestran el <b>año en curso</b> por defecto. Elija otro <b>Año</b>, o <b>Todos</b>, y pulse Filtrar.'],
    ['Un operador no ve «Centros»', 'Es lo normal: concédale <code>centros.ver</code> en Permisos (sección 8).'],
    ['«El memo … no se puede anular: N folios ya fueron entregados…»', 'Un memorándum con folios entregados no se anula: anule antes su entrega, o corrija el memorándum con «Editar folios».'],
    ['«No se puede eliminar/editar la recepción: N folios están en uso»', 'Algunos folios del rango ya se entregaron, devolvieron, escanearon o tienen comentarios. Resuélvalos primero o no toque el rango.'],
    ['«El rango se solapa con la recepción existente…»', 'Ya registró folios de ese año y tipo en esos números. Revise la lista de recepciones.'],
    ['En una importación, una fila sale «Ambiguo»', 'El número existe en varios años o tipos. Complete las columnas <code>anio</code> y <code>tipo</code>.'],
    ['«Folio nulo: no admite datos de defunción»', 'El folio está anulado y no se le registran datos. Si fue un error, quítele primero la marca Nulo en Estados.'],
    ['No aparece un tipo en Capturar BIRMM', 'Ese tipo tiene apagada la captura. Actívela en Certificados (sección 6).'],
    ['Un usuario no ve «BIRMM» en el menú', 'El módulo es solo para administradores y quien tenga <code>defunciones.capturar</code> o <code>defunciones.importar</code>. Concédaselo en Permisos (sección 8).'],
    ['«Folio capturado por otro usuario»', 'Quien no es administrador solo puede corregir lo que él capturó. Pídale a un administrador que lo modifique.'],
    ['«Tipo de certificado desconocido»', 'El nombre del tipo no coincide exactamente con el de la lista de Certificados.'],
    ['Subir escaneos falla con «Error al guardar»', 'Permisos de la carpeta <code>scans</code> del servidor. Avise al responsable técnico.'],
    ['Un usuario dice que no puede entrar', 'Revise que su cuenta esté <b>Activa</b> (o pendiente de aprobar) y restablezca su contraseña si hace falta.'],
    ['La restauración dice que el análisis expiró', 'Pasaron más de 30 minutos. Suba el archivo de nuevo y repita el análisis.'],
    ['Sincronización con error', 'Mire <b>Último resultado</b>. Lo habitual: la hoja no está compartida con la cuenta de servicio o faltan variables del servidor.']])}
<h2>Buenas prácticas</h2>
<ul>
<li><b>Pocos administradores</b>, cada uno con su propia cuenta. Dé a los demás el rol mínimo que necesiten, y un permiso extra solo si hace falta.</li>
<li><b>Copia de respaldo antes de lo irreversible</b>: restaurar, eliminar rangos, importaciones grandes, actualizar la aplicación.</li>
<li><b>Desactive, no borre.</b> Usuarios, centros y tipos se desactivan y conservan su historial.</li>
<li><b>Revise Inspecciones y Auditoría</b> con regularidad; los errores pequeños detectados a tiempo no crecen.</li>
<li><b>Verifique antes de confirmar</b>: la vista previa de las importaciones y el resumen de «se crearán N folios» existen para eso.</li>
<li><b>Retire el acceso</b> de quien deja el equipo: desactive su usuario el mismo día.</li>
<li>Registre las entregas y devoluciones de forma <b>inmediata</b>; los datos retrasados son la principal causa de inconsistencias.</li>
</ul>
<h2>Glosario adicional</h2>
{tabla(['Término', 'Significado'], [
    ['Recepción', 'Registro de un rango de folios que llegó; crea un folio disponible por número.'],
    ['Plantilla', 'Excel con las columnas exactas que acepta una importación.'],
    ['Vista previa', 'Revisión, antes de guardar, de qué filas de un Excel se importarán y cuáles tienen error.'],
    ['Grant (permiso concedido)', 'Función extra dada a un usuario; solo suma al rol, nunca resta.'],
    ['Auditoría', 'Historial permanente de quién hizo qué y cuándo.'],
    ['Copia de respaldo', 'Archivo con todos los datos de la aplicación, para recuperarlos si algo sale mal.'],
    ['Espejo (Sheets)', 'Hoja de Google que refleja los folios de la aplicación, sin editarse a mano.']])}
"""))
    return s


# --------------------------------------------------------------------------- ENGLISH
def contenido_en():
    s = []
    s.append(('1', 'Your role as an administrator', f"""
<p>An <b>administrator</b> can do everything an operator does (record deliveries and returns, look up folios and reports; see the
<i>Operator User Guide</i>) and also <b>sets up and maintains</b> the system: records incoming folios, creates centers, users and certificate
types, controls who can do what, and makes sure the data is correct and backed up.</p>
{fig('a01-menu-admin.png', 'An administrator’s side menu: three accordion sections')}
<p>Each section opens or closes with a click on its title. When a page loads, only the section of the current screen is open.</p>
{leyenda('<b>Operación</b> (Operations). Besides Dashboard, Estados (the folio list), BIRMM, Memorándums (delivery memos), Entregas, Devoluciones, Centros and Reportes, you also see ' + u('Recepción Nivel Central') + ' (Reception) and ' + u('Escaneos') + ' (Scans). Operators do not see Centros or BIRMM unless you grant them permission.',
         '<b>Control.</b> ' + u('Auditoría') + ' (the audit log: who did what) and ' + u('Inspecciones') + ' (inspections: errors detected in the data).',
         '<b>Administración</b> (Administration). ' + ', '.join(u(x) for x in ['Usuarios', 'Permisos', 'Certificados', 'Marca', 'Temas', 'Copias', 'Sincronización']) + ' (Users, Permissions, Certificates, Branding, Themes, Backups, Sync).')}
{caja('nota', 'The screen is in Spanish', 'The application is displayed in Spanish. Button and field names in this guide, written like ' + u('Nueva recepción') + ', are exactly what you will see on screen; the English meaning is given next to them.')}
<h2>The three roles</h2>
{tabla(['Role', 'What it can do'], [
    ['<b>Administrador</b> (Administrator)', 'Everything. It is the only role that sees the Administration and Control modules by default.'],
    ['<b>Operador</b> (Operator)', 'Look things up; create delivery memos; record deliveries and returns; mark returned folios as keyed in or void; comment; export.'],
    ['<b>Lectura</b> (Read-only)', 'Look up and export only. Cannot record or change anything.']])}
<p>In addition, <b>permissions</b> (section 8) let you give one specific user an extra function without making them an administrator.</p>
{caja('aviso', 'More power, more responsibility', 'What you do affects everyone: a wrongly recorded range, a restore or a badly configured user shows up immediately. The system records everything in the audit log under your name. Keep the number of administrators small and never share your account.')}
<h2>Getting started: recommended order</h2>
<p>When the application is new (or a server starts from scratch), set it up in this order:</p>
{pasos('<b>Branding and themes</b> (section 12): name, institution, logo and colors.',
       '<b>Certificate types</b> (section 6): death certificates, birth certificates, and so on.',
       '<b>Health centers</b> (section 5): by hand or imported from Excel.',
       '<b>Users</b> (section 7) and, if needed, their <b>permissions</b> (section 8).',
       '<b>Reception</b> (section 2): record the folio ranges you already hold.',
       'Turn on the <b>Google Sheets sync</b> if you use it (section 13) and take your first <b>backup</b> (section 11).')}
"""))

    s.append(('2', 'Receiving folios', f"""
<p>A <b>reception</b> (<i>recepción</i>) is the record that a <b>range of consecutive folios</b> arrived (for example, folios 1200 to 1299 of one
certificate type). When you save it, the system creates one individual folio per number, all with status {estado('b-disp', 'Disponible')} (available).
Without a reception there is nothing to deliver.</p>
{fig('a02-recepcion-lista.png', 'List of receptions')}
{leyenda('Exports the list of receptions to ' + u('Excel') + ' or ' + u('PDF') + '.', u('Nueva recepción') + ' (New reception): records one or more ranges.',
         u('Importar') + ' (Import): loads several ranges from an Excel file (see below).',
         'Pencil (edit) and trash can (delete) for each range; they only work if no folio in the range is in use.')}
<p>The list shows receptions of the <b>current year</b>’s folios; for another year, choose it under <b>Año</b> or choose <b>Todos</b> (all).</p>
<h2>Recording ranges</h2>
{fig('a03-recepcion-nueva.png', '“Nueva recepción de folios” form, with one range of 100 folios')}
{leyenda('<b>Fecha de recepción</b> (reception date; dd/mm/yyyy; cannot be in the future).', '<b>Tipo</b> (certificate type).', '<b>Año</b> (certificate year; between 2000 and 2100).',
         '<b>Desde</b> (from): first folio of the range, and', '<b>Hasta</b> (to): the last one.',
         'The row’s message says how many new folios will be created, or why it is not possible. <b>Read it before saving.</b>',
         u('Agregar renglón') + ' (Add row): adds another range to the same reception (up to 50).',
         u('Registrar recepción') + ' (Record reception) shows a summary to confirm and creates the folios. <b>All</b> the rows are recorded, or none.')}
<h3>Rules you will see applied</h3>
<ul>
<li>A range cannot <b>overlap</b> another one of the same year and type: the system rejects it and tells you which one it clashes with.</li>
<li>A range can hold up to <b>10,000 folios</b>. For more, use several rows.</li>
<li>The same folio number can exist in different years or types: what identifies a folio is the combination <b>year + type + number</b>.</li>
</ul>
<h2>Editing or deleting a range</h2>
<p>Only possible while <b>no folio in the range is in use</b>. A folio is in use if it was delivered, returned, scanned, or has comments or transfers. In that case
the system refuses and tells you which folios are blocking it (for example “No se puede eliminar: 3 folios del rango están en uso…” — cannot delete: 3 folios of the range are in use).
Those folios have to be dealt with first.</p>
{caja('aviso', 'Deleting cannot be undone', 'Deleting a range deletes its folios. If you only got the date wrong, edit the range instead of deleting it. Once folios have been used there is no way back: take a backup first (section 11).')}
<h2>Importing several ranges from Excel</h2>
<p>With {u('Importar')} you upload an Excel file with one row per range. The system <b>does not save anything yet</b>: it first shows a preview that
marks which rows are valid and why each failing one fails (unknown type, overlapping range, and so on). Only the valid rows are imported when you click
{u('Confirmar importación')} (Confirm import).</p>
{fig('a04-importar-previa.png', 'Import preview: one valid row and two with errors')}
<p>This same “template → validate → review → confirm” scheme is used for every import (section 3).</p>
"""))

    s.append(('3', 'Bulk imports from Excel', f"""
<p>To load or mark many records at once, the system always uses the same safe two-step method:</p>
{pasos('Click ' + u('Descargar plantilla') + ' (Download template): you get an Excel file with the exact columns and an example row.',
       'Fill it in, save it as <b>.xlsx</b> and upload it with ' + u('Validar archivo') + ' (Validate file).',
       '<b>Review the preview.</b> Green = will be imported; red = has an error and will be skipped (the reason is shown on the row).',
       'If you are happy with it, click ' + u('Confirmar importación') + '. If not, ' + u('Cancelar') + ' and fix the file: nothing has been saved.')}
{fig('a09-memos-importar.png', 'Import screen (here, reserved folios for memos): template and file')}
{leyenda(u('Descargar plantilla') + '.', 'Excel (.xlsx) file selector and the ' + u('Validar archivo') + ' button.')}
<h2>What can be imported</h2>
{tabla(['What', 'Where', 'Columns in row 1', 'Limit'], [
    ['Reception ranges', 'Recepción → Importar', 'fecha, anioCert, tipoCert, folioInicial, folioFinal, usuario', '500 rows'],
    ['Health centers', 'Centros → Importar', 'nombre, telefono, direccion', '500 rows'],
    ['Centers’ target stock', 'Centros → Importar objetivos', 'centro, tipo, cantidad', '5,000 rows'],
    ['BIRMM (section 14)', 'BIRMM → Importar', 'folio, edad, pregunta14, pregunta22, anio, tipo (anio and tipo optional)', '5,000 rows'],
    ['<b>Keyed-in</b> folios', 'Estados → Validar → Validar digitado', 'folio, anio, tipo (anio and tipo optional)', '5,000 rows'],
    ['<b>Void</b> folios', 'Estados → Validar → Validar nulos', 'folio, anio, tipo (anio and tipo optional)', '5,000 rows'],
    ['Delivery memos (Biostatistics reserved folios)', 'Memorándums → Importar reservados', 'memo, tipoCert, anioCert, folioInicial, folioFinal, fecha, centro, estado, usuario', '5,000 folios'],
    ['Returns', 'Devoluciones → Importar', 'folio, tipoCert, anioCert, fecha, centro, usuario', '5,000 rows']])}
<ul>
<li>The <b>usuario</b> column is the <i>username</i> of whoever carried out the movement; an empty or unknown cell invalidates the row.</li>
<li>The <b>centro</b> must be typed exactly as in the list of centers, and <b>dates</b> as dd/mm/yyyy (or as an Excel date); they cannot be in the future.</li>
<li>Column names must be <b>exactly</b> those of the template. If one is missing, the whole file is rejected.</li>
</ul>
{caja('aviso', 'Deliveries are no longer imported', 'From the 2027 folios onward a delivery is made only through its memo (see below), so the delivery import was removed. Returns can still be imported.')}
<h2>Delivery memos</h2>
<p>From the <b>2027</b> folios onward, folios are first <b>reserved</b> for a center in a <b>delivery memo</b> (<i>memorándum de entrega</i>, numbered
<i>PREFIX-YYYY-NNNN</i>, for example DPSS1-2027-0001). Operators create and deliver them from <b>Memorándums</b>; how to do it is in the
<i>Operator Guide</i>. As an administrator you can also:</p>
{fig('a30-memos-lista.png', 'An administrator’s list of delivery memos')}
{leyenda(u('Nuevo memorándum') + ' (New memo): creates one in the application (the system assigns the number).',
         u('Importar reservados') + ' (Import reserved folios): loads the reserved-folios Excel prepared by Biostatistics.')}
<ul>
<li><b>Importing reserved folios:</b> the Excel has one row per folio <b>range</b> with <code>memo, tipoCert, anioCert, folioInicial, folioFinal, fecha, centro, estado, usuario</code>
(<code>estado</code> = reservado; a single folio has start = end). Each row is accepted or rejected <b>as a whole</b>: it is rejected if any folio in
the range does not exist, is not available, is already in another memo or appears in another row; if it mixes folios returned blank with available
ones (blank-returned folios go in a separate row); if the memo belongs to another center or is void, if its prefix is not the current one, or if the
date is neither in the number's year nor in December of the previous one (for example, DPSS1-2027-0001 accepts dates from 01/12/2026). The reason names the folios at fault. Rows with the same number make up <b>one</b> memo: they must have the same center and the same date,
and if any of them has an error, none of that memo's rows is imported.</li>
<li><b>Voiding a memo:</b> the {u('Anular memo')} button on its detail page. It is all or nothing and only possible if none of its folios has been delivered: its folios
become available again, with no memo or center, and the number stays used forever.</li>
<li>The <code>memos.importar</code> and <code>memos.anular</code> permissions are administrator-only by default; operators also have <code>memos.crear</code> (section 8).</li>
<li>Every delivery produces its <b>delivery slip</b> (<i>conduce de entrega</i>) as a PDF (the {u('Conduce de entrega')} button on the delivery detail page).</li>
</ul>
<h2>Marking folios as keyed in or void</h2>
<p>In <b>Estados</b>, the {u('Validar')} (Validate) menu groups these operations. They are the ones an administrator uses most day to day.</p>
{fig('a05-folios-validar.png', '“Validar” menu on the Estados list')}
{leyenda(u('Validar') + ' menu.', u('Validar digitado') + ': marks folios as keyed in from an Excel file.',
         u('Validar nulos') + ': marks voided folios from an Excel file.',
         u('Validar escaneados') + ': reconciles the scan folder with the database (section 4).')}
<p>After choosing the file you will see how each row was interpreted:</p>
{fig('a06-folios-importar-previa.png', 'Preview of “Validar digitado”')}
<ul>
<li>{estado('b-dev', 'A marcar')} (to mark): the folio exists, is unique and will be marked.</li>
<li><b>Ambiguo: indique año y tipo</b> (ambiguous: give year and type): that number exists in several years or types (for example folio 1000 of Defunciones and of Nacimientos). <b>None is marked</b>; fill in the <code>anio</code> and <code>tipo</code> columns and upload again.</li>
<li><b>No existe</b> (does not exist): that folio is not registered.</li>
<li>The <i>Ya digitado</i> (already keyed in) column shows those that already had the mark (they are not touched).</li>
</ul>
{caja('nota', 'Everything imported is audited', 'Every folio marked, and every center or range created, leaves a record in the audit log under your user. If an import went wrong, the audit log shows exactly what changed.')}
"""))

    s.append(('4', 'Scans', f"""
<p>When a folio is scanned, its image (a <b>JPG</b> file) is uploaded to the system and the folio is marked <b>Escaneado</b> (scanned). There are two ways:
upload the files from the browser, or copy them straight into the server’s folder and then <i>validate</i>.</p>
<h2>Uploading scans from the browser</h2>
{fig('a07-escaneos.png', '“Subir escaneos” (Upload scans) form')}
{leyenda('<b>Año</b> (year) of the certificate.', '<b>Tipo de certificado.</b> Required because the same number can exist in several types.',
         '<b>Archivos JPG</b> (JPG files). You can pick up to <b>2000</b> at once (here, three): they are sent in batches and a bar shows the progress.', u('Subir escaneos') + ' (Upload scans).')}
<p><b>How each file must be named:</b> <code>number.jpg</code> (or <code>.jpeg</code>), for example <code>1100.jpg</code>. The number is the folio’s number for that year and type.
The file must also <b>really be a JPEG image</b>: a file of another format with a .jpg extension is rejected.</p>
{fig('a08-escaneos-resultado.png', 'Upload result: one line per file')}
<ul>
<li>{estado('b-dev', 'Marcado')} (marked): the file was saved and the folio is now scanned.</li>
<li>If the connection fails halfway, the remaining files are listed as <i>No enviado</i> (not sent): upload just those again.</li>
<li>An invalid file (wrong name, not a JPEG) or one with no matching folio <b>does not stop the batch</b>: it is reported per file and the others are processed.</li>
<li>If a scan of that folio already existed, it is <b>replaced</b> and the result says so.</li>
</ul>
<h2>Copying files to the server and validating</h2>
<p>For very large loads it is easier to copy the JPGs straight into the server’s scans folder, with this structure:
<code>scans/&lt;year&gt;/&lt;type id&gt;/&lt;number&gt;.jpg</code>. On the upload screen, the <i>“Carpeta de cada tipo”</i> (folder of each type) drop-down tells you
which folder number belongs to each certificate type.</p>
<p>Then click {u('Reescanear carpetas')} (Rescan folders) on the upload screen (or <b>Estados → Validar → Validar escaneados</b>). The system <b>reconciles</b> the folder with the database: it marks as scanned the folios that have a file and
<b>unmarks</b> those that no longer do. It reports how many it marked and unmarked, and warns about files using the old structure (<code>year/number.jpg</code>)
so that the technical person can migrate them.</p>
{caja('aviso', 'If it says “Error al guardar”', 'It is almost always a permissions problem on the <code>scans</code> folder on the server (the container writes as user 1000). Tell whoever runs the server: they must run <code>chown 1000:1000 scans</code>.')}
"""))

    s.append(('5', 'Health centers', f"""
<p>In <b>Centros</b> you can, besides looking things up, manage the list of health centers: create them, edit them, <b>deactivate</b> them (they are never deleted, to keep their history)
and set how many folios each one should hold.</p>
{fig('a10-centros-admin.png', 'The centers list as an administrator sees it')}
{leyenda(u('Nuevo centro') + ' (New center).', u('Importar') + ': loads several centers from Excel (section 3).',
         u('Importar objetivos') + ' (Import targets): sets the target stock of many centers at once (see below).',
         'Actions on each row: view, edit and deactivate.')}
<h2>Creating or editing a center</h2>
{fig('a11-centro-nuevo.png', '“Nuevo centro de salud” form')}
{leyenda('<b>Nombre</b> (name). It cannot repeat (regardless of capitals), which prevents duplicates in the lists.', '<b>Teléfono</b> (phone; optional).', '<b>Dirección</b> (address; optional).', u('Guardar') + ' (Save).')}
{caja('aviso', 'Check that the center ends up “Activo”', 'A center only appears in the memo, delivery and return forms if it is <b>Activo</b> (active), and one created with this form starts as <b>Inactivo</b>. After creating it, click the pencil in the list, tick <b>Activo</b> and save. Centers imported from Excel do come out active.')}
<h2>A center’s page</h2>
<p>Opening a center shows its details, the suggested quantity per type and its folios in three tabs: {u('Pendientes')} (pending), {u('Todos entregados')} (all delivered) and {u('Devueltos')} (returned).
The <b>Año</b> filter is the folios’ year and starts on the current one; if folios from other years are pending, a notice says so. {u('Excel')} and {u('PDF')} export the open tab for that year.</p>
<p>To let an operator view centers without changing them, grant the <code>centros.ver</code> permission (section 8).</p>
<h2>Deactivating a center</h2>
<p>The deactivate button (circle with a slash) hides it from the forms but <b>keeps</b> its deliveries, returns and history. You can reactivate it by editing it.</p>
<h2>Target stock and suggested quantity</h2>
<p>When delivering folios, the system suggests how many to give each center. You can let it work that out by itself or set a target by hand: open the
center and click {u('Ajustar objetivos')} (Adjust targets).</p>
{fig('a12-centro-objetivos.png', 'Target stock per certificate type (here, 40 for Defunciones)')}
{leyenda('Manual target for this type: how many folios the center should have <b>available</b>. Empty = automatic.', 'Another type, left on “Automático”.', u('Guardar objetivos') + ' (Save targets).')}
{tabla(['Concept', 'How it is calculated'], [
    ['Monthly consumption', 'The center’s returns over the last <b>6 months</b>, divided by the months elapsed since its first delivery (at most 6).'],
    ['Automatic target', 'Monthly consumption × <b>3</b> months of coverage, rounded up.'],
    ['Manual target', 'Whatever you type. It replaces the automatic one.'],
    ['Suggested to deliver', 'Target − folios the center still has pending (delivered, not returned) − folios already reserved for it in memos. Never negative.']])}
<p>Example: if the manual target for Defunciones is 40 and the center already has 12 pending, the system suggests delivering <b>28</b>. It is only a guide; whoever records the
delivery decides the real quantity. The 6- and 3-month values are the defaults and are configured by the technical person running the server.</p>
<p>For many centers use {u('Importar objetivos')}: the template comes pre-filled with the active centers and types and their current target. Change the quantities and upload it;
an empty quantity = automatic, and whatever you remove from the file is left untouched.</p>
"""))

    s.append(('6', 'Certificate types', f"""
<p><b>Certificate types</b> (death certificates, national birth certificates, and so on) classify folios. Each type has a color used in labels all over the application.</p>
{fig('a14-certificados.png', 'List of certificate types')}
{leyenda(u('Nuevo tipo') + ' (New type).', 'Edit or deactivate a type.')}
{fig('a15-certificado-nuevo.png', '“Nuevo tipo de certificado” form')}
{leyenda('<b>Nombre</b> (name). It is what is shown everywhere and what you type in Excel imports.', '<b>Descripción</b> (optional).', '<b>Color de etiqueta</b> (label color). Pick one that stands out from the other types.', u('Guardar') + '.')}
<ul>
<li>A <b>deactivated</b> type is no longer offered when recording receptions, deliveries and returns, but its existing folios are kept and still appear in reports.</li>
<li>Renaming a type renames it on all its folios (they are linked, not copied).</li>
<li>Types are never deleted: they are deactivated.</li>
</ul>
<h2>BIRMM data entry</h2>
{fig('a29-certificado-captura.png', 'Editing a type: the “Captura BIRMM” switch')}
{leyenda(u('Captura BIRMM') + ' (record BIRMM data): enables entering <b>age</b>, <b>question 14</b> and <b>question 22</b> for this type’s folios (section 14). It comes switched on only for <i>Defunciones</i>.')}
<p>Switching it off stops new entries for that type, but it <b>does not delete or hide</b> the data already entered: it stays in the list, the exports and the folio’s detail page.</p>
"""))

    s.append(('7', 'Users', f"""
<p>In <b>Usuarios</b> you create your team’s accounts and control who can sign in.</p>
{fig('a17-usuarios-lista.png', 'User management')}
{leyenda(u('Nuevo usuario') + ' (New user).', 'Each user’s role: <b>Admin</b>, <b>Operador</b> or <b>Lectura</b>.',
         'Actions: edit (pencil) and deactivate (circle with a slash). An account awaiting approval also shows a green ' + u('Aprobar') + ' (Approve) button.')}
<h2>Creating a user</h2>
{fig('a16-usuario-nuevo.png', '“Nuevo usuario” form')}
{leyenda('<b>Nombre completo</b> (full name).', '<b>Usuario</b> (username they sign in with; must be unique) and <b>Email</b> (also unique).',
         '<b>Contraseña</b> (password; minimum 6 characters — use a longer one) and its confirmation. Hand it over through a secure channel and ask them not to share it.',
         '<b>Rol:</b> Operador, Administrador or Lectura.', u('Guardar') + '.')}
<h2>Approving accounts</h2>
<p>Anyone using the “Crear una cuenta” link on the sign-in screen cannot sign in until you <b>approve</b> the account: it shows as inactive with an {u('Aprobar')} button.
Approving it activates it. If you do not recognize the person, simply do not approve it.</p>
<h2>Changing a password, role or status</h2>
<p>The pencil opens the editor. If you type a new password it <b>replaces</b> the old one (this is how a forgotten password is reset); if you leave the field empty, the current one is kept.
From there you can also change the role or deactivate the account.</p>
<h2>Deactivating</h2>
<p>Deactivating does not delete the user or their history: it only blocks sign-in. Their open session is <b>cut off immediately</b>, even if they were connected. Edit them to reactivate.</p>
{caja('aviso', 'System safeguards', 'You cannot deactivate your own account or change your own role from this screen, and the system never allows deactivating or demoting the <b>last active administrator</b> (so you are never locked out). A non-administrator who has the <code>usuarios.gestionar</code> permission cannot create or modify administrators.')}
{caja('consejo', 'If you lose administrator access', 'Whoever runs the server can reset a password from the command line: <code>docker compose exec app python reset_password.py &lt;username&gt;</code> (it prints the new password if you do not give one).')}
"""))

    s.append(('8', 'Permissions', f"""
<p>The role defines what a user can do by default. <b>Permissions</b> let you give a specific person <b>one extra function</b> without making them an administrator; for example,
letting an operator upload scans or view the centers.</p>
{fig('a18-permisos-lista.png', 'List of users with their permissions', chica=True)}
{leyenda('The key opens that user’s permissions. The <i>Permisos</i> column summarizes how many they have been granted.')}
{fig('a19-permisos-usuario.png', 'Permissions of the user “operador”: two extra functions are granted')}
{leyenda('The user’s <b>Rol</b> (you can also change it here).', '<b>Activo</b> (active): switch off to stop them signing in.',
         'Box ticked: <b>Ver centros, su detalle y exportaciones</b> (view centers, their detail and exports).', 'Box ticked: <b>Subir escaneos</b> (upload scans).')}
{caja('nota', 'Golden rule: permissions only add', 'Ticking a permission <b>adds</b> a capability; unticking only <b>withdraws what you had granted</b>, never the role’s own capabilities. To <i>take power away</i> from someone, change their role (for example to Lectura) or deactivate them. Click ' + u('Guardar') + ' (Save) when done.')}
<h2>Permission catalog</h2>
{tabla_permisos('en')}
{caja('aviso', 'Be careful with “Manage users”', 'Granting it to a non-administrator lets them create and edit users, but <b>not</b> administrators, nor assign the Administrator role, nor modify their own account.')}
"""))

    s.append(('9', 'Audit log', f"""
<p>The <b>Bitácora de auditoría</b> (audit log) is the permanent record of what was done in the system: who, when, on what, and which values changed. It is the tool
for settling any doubt (“who marked this folio?”, “when was this center created?”).</p>
{fig('a20-auditoria.png', 'Audit log with this session’s actions')}
{leyenda('<b>Usuario</b> (user): only what that person did.', '<b>Acción</b> (action): the kind of operation (see the table below).', '<b>Tabla</b> (table): on which data (users, centers, folios…).',
         'Quick search within the page you are viewing.', 'Each row: <b>local</b> date and time, user, action, table, affected record, <b>detail</b> with the values, and the IP address.')}
{tabla(['Action', 'Means'], [
    [estado('b-dev', 'INSERT'), 'Something was created (a folio, a center, a user…).'],
    [estado('b-perd', 'UPDATE'), 'Something was changed. The detail shows the old and the new value (for example <i>escaneado: No → Sí</i>).'],
    [estado('b-nulo', 'DELETE'), 'Something was deleted.'],
    ['<b>BACKUP</b> / <b>RESTORE</b>', 'A backup was downloaded or restored.'],
    ['<b>SYNC</b>', 'A Google Sheets sync ran.']])}
{caja('consejo', 'How you will use it most', 'To investigate a folio: filter by <b>Tabla = folios</b> and use the search box with its number (it only searches the page you are viewing). To keep an eye on a new user: filter by their name under <b>Usuario</b>. After a large import, check that the number of INSERT/UPDATE rows matches what you expected.')}
"""))

    s.append(('10', 'Inspections', f"""
<p>People make mistakes when recording data. The <b>Inspecciones</b> module checks the data already saved and <b>detects inconsistencies</b>. It does not fix anything by itself:
each finding links to the screen where you can fix it.</p>
{fig('a21-inspecciones.png', 'Inspections panel: six checks, all clean')}
{leyenda('Each card is a check. Green, “Sin inconsistencias” (no inconsistencies). If it finds something, it shows the count and a ' + u('Ver hallazgos') + ' (View findings) button.')}
{tabla(['Check', 'What it looks for', 'How it is usually fixed'], [
    ['Delivery before reception', 'Deliveries dated earlier than the reception that created the folio.', 'Correct the delivery date (or the reception’s).'],
    ['Return before delivery', 'Returns dated earlier than the same folio’s delivery.', 'Correct the return date.'],
    ['Future dates', 'Receptions, deliveries or returns dated later than today.', 'Correct the date (often comes from imported data).'],
    ['Return center different from delivery center', 'Returns pointing to a center other than the one that received the folio.', 'Correct the center, or transfer the folio if it really changed center.'],
    ['Corrupt reception ranges', 'Ranges whose last folio is lower than the first, or that overlap.', 'Edit the reception.'],
    ['Folio status without coherence', 'Delivered with no delivery recorded, returned with no return, or available with a delivery.', 'Correct the folio’s status or complete the missing record.']])}
{caja('consejo', 'Suggested routine', 'Go through Inspecciones after every large import and also once a week. The sooner an error is detected, the easier it is to explain and fix.')}
"""))

    s.append(('11', 'Backups', f"""
<p>A <b>backup</b> is a file with <b>all</b> the application’s information: folios, deliveries, returns, users, permissions, branding and audit log. It is your
insurance against serious mistakes and the only way to roll back a wrong restore or a wrong deletion.</p>
{fig('a23-copias.png', 'Backups: download and restore')}
{leyenda(u('Descargar copia') + ' (Download backup): generates a <code>.json</code> file and downloads it to your computer. <b>It is not kept on the server.</b>',
         'Backup file selector (<code>.json</code>, up to 32 MB) for restoring.', u('Analizar archivo') + ' (Analyze file): first step of a restore (changes nothing).')}
<p>At the bottom, <b>Contenido actual de la base</b> (current database contents) counts the records in each table: useful to check that a backup or a restore holds what you expect.</p>
<h2>Taking a backup</h2>
{pasos('Go to <b>Copias</b> and click ' + u('Descargar copia') + '.', 'Save the file somewhere <b>safe and off the server</b> (another computer, a private cloud).')}
{caja('aviso', 'Protect the file', 'The backup contains users’ data, including their hashed passwords. Treat it as confidential: do not email it or leave it in shared folders.')}
<h2>Restoring a backup</h2>
{caja('aviso', 'A restore replaces EVERYTHING', 'Restoring replaces <b>all</b> current data with the backup’s. Anything done after that backup is lost. Download a fresh backup before restoring.')}
{pasos('Choose the file and click ' + u('Analizar archivo') + '. The system <b>only analyzes</b>: it shows what the file contains, how many rows per table and whether there are problems. It changes nothing.',
       'Review the analysis. The file waits for <b>30 minutes</b>; if it expires, upload it again.',
       'If everything is right, confirm the restore. It all happens in a single operation: if anything fails, <b>no change is applied</b>.')}
<p>System guarantees: it rejects backups <b>without users</b> (they would leave the application with no access) and backups from an incompatible version; if the backup comes from an older version,
the new columns are filled with their default value. When it finishes, the restore and the backup are recorded in the audit log (<b>RESTORE</b> / <b>BACKUP</b>).</p>
{caja('consejo', 'When to take backups', 'Before every large import, before deleting ranges, before updating the application, and periodically (for example weekly). Keep several, not only the latest. The technical person can also schedule full database dumps (<code>scripts/dump_db.sh</code>) as a disaster backup.')}
"""))

    s.append(('12', 'Branding and themes', f"""
<p>In <b>Marca</b> (Branding) you customize how the application presents itself: name, institution, logo and icon. Changes show in the menu, the sign-in screen, the browser tab and
the PDF headers.</p>
{fig('a22-marca.png', 'Branding settings, with a preview on the right')}
{leyenda('<b>Nombre de la aplicación</b> (application name): title of the menu, the sign-in screen and the tab. There is also a <i>title suffix</i> and a <i>subtitle</i> (small line under the name).',
         '<b>Institución</b> (top bar, sign-in screen and first line of the PDFs) and <b>Departamento</b>. If left empty, the defaults are used.',
         '<b>Logo</b> and <b>Favicon</b> (tab icon): PNG, JPG or WEBP, up to <b>512 KB</b>. SVG is not allowed (for security).', u('Guardar') + '.')}
<ul>
<li>The logo also appears in the header of the Reports, Reception and Centers PDFs.</li>
<li><b>Abreviatura de la institución (memorándums)</b> (institution abbreviation): the prefix of the delivery memo numbers (<i>PREFIX-YYYY-NNNN</i>). Empty = <b>DPSS1</b>. Changing it does not restart the year’s sequence, and importing reserved folios requires the current prefix.</li>
<li>The {u('Quitar logo')} and {u('Quitar favicon')} buttons (on the right) go back to the default image.</li>
<li>Changes apply to <b>all users</b> at once. If someone does not see them, ask them to reload with Ctrl + F5.</li>
</ul>
<h2>Themes: colors and font</h2>
<p>In <b>Temas</b> (Themes) you choose the look of the whole application.</p>
{fig('a32-temas.png', 'Themes: the available color palettes')}
{leyenda('<b>Colores</b> (colors): 16 palettes for buttons, links and the side menu. Choose one and click ' + u('Aplicar tema') + ' (Apply theme).',
         '<b>Fuentes</b> (fonts): typeface and text size (Pequeño small, Normal, or Grande large).',
         'Each card previews the theme. The selected one is in use.')}
<p>It applies to all users. Light or dark mode is still personal: each person chooses it in the top bar.</p>
"""))

    s.append(('13', 'Google Sheets sync', f"""
<p>This module keeps a <b>Google spreadsheet</b> up to date with the folios table, useful for people who prefer to look things up or filter in Sheets.
The sync is <b>one-way</b>: from the application to the sheet.</p>
{fig('a24-sincronizacion.png', 'Google Sheets sync')}
{leyenda(u('Sincronizar ahora') + ' (Sync now): runs an immediate sync.', '<b>Automatic sync</b> checkbox.',
         '<b>Frecuencia</b> (frequency) in minutes, between 5 and 10,080 (7 days).')}
<h2>What it copies and how</h2>
<ul>
<li>The whole <b>folios</b> table, with the same columns as the Reports Excel (including the memo) plus the folio <b>ID</b>, into the configured sheet tab.</li>
<li>Only cells that <b>changed</b> are updated (manual formatting in the sheet is preserved), new folios are added at the end and rows for folios that no longer exist are <b>removed</b>.</li>
</ul>
{caja('aviso', 'Do not type data into the sheet', 'The sheet is a read-only mirror: whatever someone types in those columns is overwritten on the next sync. Data is always corrected in the application.')}
<h2>Requirements (set up by the technical person)</h2>
<ul>
<li>A Google <b>service account</b> with its JSON file, and the sheet <b>shared</b> with that account’s email with edit permission.</li>
<li>The server variables <code>GOOGLE_SERVICE_ACCOUNT_JSON</code>, <code>GOOGLE_SHEET_ID</code> and <code>GOOGLE_SHEET_WORKSHEET</code>. If they are missing, the screen says so instead of syncing.</li>
</ul>
<h2>Day-to-day use</h2>
{pasos('Turn on <b>automatic sync</b>, pick the frequency and click ' + u('Guardar') + '. A background service (<code>sync-worker</code>) runs it without restarting anything.',
       'The <b>Estado</b> (status) card shows the destination sheet, the next attempt, the last attempt and its result (for example “12 agregadas, 3 actualizadas” — 12 added, 3 updated).',
       'People with this permission also see a <b>countdown</b> to the next sync in the top bar.')}
<p>If the last attempt failed, the reason appears under <b>Último resultado</b> (last result). Every manual or automatic sync is recorded in the audit log as <b>SYNC</b>.</p>
"""))

    s.append(('14', 'BIRMM', f"""
<p>For <b>Defunciones</b> (death certificate) folios the system stores three items copied from the paper certificate: the deceased’s
<b>age</b> (in years, <b>10 to 49</b>), <b>question 14</b> (how the death relates to pregnancy, <b>7 options</b>) and <b>question 22</b> (manner of death, <b>9 options</b>). All three are required. They are entered one by one with the keyboard, or in bulk
from Excel. Which types accept this data is set in Certificados (section 6). The module is used by administrators and by the people you grant permission to (see the box at the end of this section).</p>
{fig('a25-defunciones-lista.png', 'The “BIRMM” list')}
{leyenda(u('Excel') + ' / ' + u('PDF') + ': export what you see, with the filters applied.',
         u('Importar') + ' (import): bulk load from Excel (administrators only, or whoever has the <code>defunciones.importar</code> permission).',
         u('Capturar') + ' (enter): the quick-entry screen.',
         '<b>Centro de salud</b> (health center): only that center’s folios.',
         '<b>Pregunta 14</b>: filter by the option (1 to 7).',
         'Pencil (correct the data) and trash can (delete it: the folio goes back to not entered). Only administrators see them.')}
<p>The list and its exports only include folios <b>already entered</b>, with their age, both answers and who recorded them. A dash under question 22 means the record is older
than that question: complete it with the pencil.</p>
<h2>Quick entry with the keyboard</h2>
<p>Designed to work through a stack of certificates without touching the mouse:</p>
{fig('a26-defunciones-captura.png', 'The “Capturar BIRMM” screen')}
{leyenda('<b>Año</b> (year) of the certificates (the current one by default).',
         '<b>Tipo de certificado</b> (type). Only types with data entry switched on are listed.',
         '<b>Número de folio</b> (folio number). Type it and press <b>Enter</b>.',
         'The folio found: center and status, so you can confirm it is the right one.',
         '<b>Edad</b>: age in years, 10 to 49. Any other value shows a warning and does not move on.',
         '<b>Pregunta 14</b>: pick the option or press its number, <b>1</b> to <b>7</b>.',
         '<b>Pregunta 22</b>: the same, with keys <b>1</b> to <b>9</b>.',
         u('Guardar y siguiente') + ' (save and next), or <b>Enter</b>: saves and leaves the cursor ready for the next folio.',
         '<b>Últimos guardados</b> (last saved): the 10 most recent in your session; each number opens the folio.')}
{pasos('Type the folio number and press <b>Enter</b>.', 'Type the age and press <b>Enter</b>.', 'Press the <b>1</b> to <b>7</b> key for question 14 and <b>Enter</b>.', 'Press the <b>1</b> to <b>9</b> key for question 22 and <b>Enter</b>. The folio joins the last-saved list and you can carry on with the next one.')}
<ul>
<li>If the folio already had data, it is shown and the screen warns that saving will <b>overwrite</b> it.</li>
<li>If you change the number, year or type without pressing Enter, the screen <b>lets go</b> of the previous folio: data is never saved to a folio other than the one typed.</li>
<li>“Ambiguo: indique año y tipo” (ambiguous): the number exists in several years or types; pick the right year and type at the top.</li>
</ul>
{fig('a27-defunciones-nulo.png', 'A void folio does not accept data')}
{leyenda('<b>Void</b> (<i>nulo</i>) folios are blocked: the screen warns and does not let you type. The server also refuses it, whatever route is tried.')}
{caja('nota', 'The 7 options of question 14', '<b>1</b> El Embarazo (pregnancy) · <b>2</b> El Parto (childbirth) · <b>3</b> Puerperio (0 to 42 days after childbirth or abortion) · <b>4</b> Los 43 días a 11 meses después del parto o aborto (43 days to 11 months after) · <b>5</b> No estuvo embarazada durante los 11 meses previos a la muerte (not pregnant in the 11 months before death) · <b>6</b> Ignorado (unknown) · <b>7</b> Vacía (left blank).')}
{caja('nota', 'The 9 options of question 22', '<b>1</b> Accidente de trabajo (work accident) · <b>2</b> Accidente de tránsito (traffic accident) · <b>3</b> Otro tipo de accidente (other accident) · <b>4</b> Homicidio (homicide) · <b>5</b> Suicidio (suicide) · <b>6</b> No Violenta (non-violent) · <b>7</b> Indeterminado (undetermined) · <b>8</b> Se ignora (unknown) · <b>9</b> Vacía (left blank).')}
<h2>Importing from Excel</h2>
<p>Download the template with {u('Descargar plantilla')} (download template). Columns: <code>folio</code>, <code>edad</code>, <code>pregunta14</code>, <code>pregunta22</code> and, optionally
together, <code>anio</code> and <code>tipo</code>. Questions 14 and 22 accept the option’s <b>number</b> or its exact text (case and accents ignored). Age must be between 10 and 49.
Without a <code>tipo</code> column, the number is looked up first among types with data entry switched on.</p>
{fig('a28-defunciones-importar-previa.png', 'Preview of a BIRMM import')}
<ul>
<li>{estado('b-dev', 'Nuevo')} (new): the folio had no data; it will be saved.</li>
<li>{estado('b-perd', 'Sobrescribe')} (overwrites): it had different data; it will be replaced by the file’s.</li>
<li>{estado('b-disp', 'Sin cambios')} (no changes): it already had exactly that data; left untouched.</li>
<li>In red, rows that are <b>not</b> saved: <i>Folio nulo</i> (void), <i>Edad inválida</i> (invalid age: outside 10 to 49, or e.g. “45 años”: type the number only), <i>Pregunta 14</i> or <i>22 inválida</i> (invalid), <i>Tipo sin captura</i> (type without data entry), <i>No existe</i> (does not exist) or <i>Ambiguo</i>.</li>
</ul>
<p>Nothing is saved until you press {u('Confirmar importación')} (confirm import). On confirming, the system checks each folio again: if one was
marked void in the meantime, it is <b>skipped</b> and the final message counts it.</p>
{caja('nota', 'Who can do what', '<b>The module is only for administrators and users who have been granted access.</b> An operator (or reader) does not see “BIRMM” in the menu until you grant <code>defunciones.capturar</code> (enter data) or <code>defunciones.importar</code> (import) in Permisos, section 8. Administrators see and export <b>everything</b>. A user with permission sees, exports and corrects <b>only the folios they entered themselves</b>: they do not see other people’s data, and the system stops them from overwriting it (“Folio capturado por otro usuario”). If an administrator corrects a folio, it becomes theirs. Every entry is recorded in the Audit log with the folio number.')}
{caja('aviso', 'When updating from an earlier version', 'Up to 1.16 every operator could enter data. From 1.17 that permission is administrator-only: <b>before updating</b>, grant <code>defunciones.capturar</code> to the people who enter data today, or they lose access. What they already entered stays theirs and they keep seeing it.')}
{caja('aviso', 'When updating to BIRMM (migration 0015)', 'Question 14 changes from Sí/No to numbered options. Sí/No answers already entered <b>are discarded</b> (they cannot be converted reliably); the age and who entered it are kept. Those folios need their question 14 entered again. A backup made before this change does not restore question 14 correctly.')}
{caja('aviso', 'Restoring old backups', 'If you restore a backup made before version 1.15.0, data entry ends up switched off for every type: switch it back on in Certificados → Defunciones.')}
"""))

    s.append(('15', 'Corrections: transfer, lost folios and voiding', f"""
<p>These corrections are for administrators only (or whoever has the permission shown). They are all recorded in the audit log.</p>
<h2>Transferring a folio or marking it as lost</h2>
<p>Open a folio’s detail page from <b>Estados</b>:</p>
{fig('a31-folio-transferir.png', 'Detail of a delivered folio, with the “Transferir” panel open')}
{leyenda(u('Marcar como perdido') + ' (Mark as lost): the folio went missing. Only for <b>Disponible</b> or <b>Entregado</b> folios. ' + u('Recuperar folio') + ' (Recover folio) undoes it and restores the previous status. Permission <code>folios.perder</code>.',
         u('Transferir') + ' (Transfer) moves a <b>delivered</b> folio to another center without returning it first. Choose the <b>destination center</b>.',
         'Type the <b>reason</b> (required, up to 500 characters) and click ' + u('Transferir') + '. Permission <code>folios.transferir</code>.')}
<p>The {u('Transferencias')} (Transfers) button on the Estados list shows the history: date, folio, origin and destination centers, reason and who recorded it.</p>
<h2>Voiding a delivery or a return</h2>
<p>When the whole record was a mistake, open its detail page and click {u('Anular entrega')} (Void delivery) or {u('Anular devolución')} (Void return). To change only the date or some folios use {u('Editar')} (Edit).</p>
{tabla(['Voiding', 'The folios become', 'Not possible if'], [
    ['A <b>delivery</b> (<code>entregas.anular</code>)', 'Available; those of a memo go back to <b>Reservado</b> and the memo to <b>Vigente</b>.', 'Any of its folios was already returned, lost or changed status: void that return first, or recover the folio.'],
    ['A <b>return</b> (<code>devoluciones.anular</code>)', 'Delivered, pending again at their center.', 'Any of its folios is no longer returned.']])}
{caja('aviso', 'All or nothing', 'Either every folio of the record is voided or none is. The record disappears from the list and remains only in the audit log.')}
"""))

    s.append(('16', 'Common problems and good practices', f"""
<h2>Common problems</h2>
{tabla(['What you see', 'Cause and fix'], [
    ['A center does not appear in New delivery', 'It is <b>Inactivo</b>. Edit it and tick Activo.'],
    ['2027 folios cannot be delivered', 'From 2027 they are delivered only with a memo: create (or import) it in Memorándums and deliver it from its detail page or from Nueva entrega.'],
    ['I cannot find folios from another year', 'Lists show the <b>current year</b> by default. Choose another <b>Año</b>, or <b>Todos</b> (all), and click Filtrar.'],
    ['An operator does not see “Centros”', 'That is normal: grant <code>centros.ver</code> in Permisos (section 8).'],
    ['“El memo … no se puede anular: N folios ya fueron entregados…” (the memo cannot be voided: N folios were delivered)', 'A memo with delivered folios cannot be voided: void its delivery first, or fix the memo with “Editar folios”.'],
    ['“No se puede eliminar/editar la recepción: N folios están en uso”', 'Some folios in the range were already delivered, returned, scanned or have comments. Deal with them first, or leave the range alone.'],
    ['“El rango se solapa con la recepción existente…” (the range overlaps…)', 'You already recorded folios of that year and type at those numbers. Check the list of receptions.'],
    ['In an import, a row shows “Ambiguo”', 'The number exists in several years or types. Fill in the <code>anio</code> and <code>tipo</code> columns.'],
    ['“Folio nulo: no admite datos de defunción” (void folio)', 'The folio is void and takes no data. If that was a mistake, first remove its Nulo mark in Estados.'],
    ['A type is missing from Capturar BIRMM', 'Data entry is switched off for that type. Switch it on in Certificados (section 6).'],
    ['A user does not see “BIRMM” in the menu', 'The module is only for administrators and anyone with <code>defunciones.capturar</code> or <code>defunciones.importar</code>. Grant it in Permisos (section 8).'],
    ['“Folio capturado por otro usuario” (folio entered by another user)', 'Anyone who is not an administrator can only correct what they entered themselves. Ask an administrator to change it.'],
    ['“Tipo de certificado desconocido” (unknown certificate type)', 'The type name does not exactly match the one in the Certificados list.'],
    ['Uploading scans fails with “Error al guardar”', 'Permissions on the server’s <code>scans</code> folder. Tell the technical person.'],
    ['A user says they cannot sign in', 'Check that their account is <b>Activo</b> (or awaiting approval) and reset their password if needed.'],
    ['The restore says the analysis expired', 'More than 30 minutes passed. Upload the file again and repeat the analysis.'],
    ['Sync shows an error', 'Look at <b>Último resultado</b>. Usually: the sheet is not shared with the service account, or server variables are missing.']])}
<h2>Good practices</h2>
<ul>
<li><b>Few administrators</b>, each with their own account. Give everyone else the minimum role they need, and an extra permission only when required.</li>
<li><b>Back up before anything irreversible</b>: restoring, deleting ranges, large imports, updating the application.</li>
<li><b>Deactivate, do not delete.</b> Users, centers and types are deactivated and keep their history.</li>
<li><b>Review Inspections and the Audit log</b> regularly; small errors caught in time do not grow.</li>
<li><b>Check before confirming</b>: the import previews and the “N folios will be created” summary exist for that.</li>
<li><b>Remove access</b> from anyone leaving the team: deactivate their user the same day.</li>
<li>Record deliveries and returns <b>immediately</b>; delayed data is the main cause of inconsistencies.</li>
</ul>
<h2>Additional glossary</h2>
{tabla(['Term', 'Meaning'], [
    ['Reception (<i>recepción</i>)', 'Record of a range of folios that arrived; creates one available folio per number.'],
    ['Template (<i>plantilla</i>)', 'An Excel file with the exact columns an import accepts.'],
    ['Preview (<i>vista previa</i>)', 'A check, before saving, of which rows of an Excel file will be imported and which have errors.'],
    ['Grant (permission)', 'An extra function given to a user; it only adds to the role, never subtracts.'],
    ['Audit log (<i>auditoría</i>)', 'Permanent history of who did what and when.'],
    ['Backup (<i>copia de respaldo</i>)', 'A file with all the application’s data, to recover it if something goes wrong.'],
    ['Mirror (Sheets)', 'A Google sheet that reflects the application’s folios and is never edited by hand.']])}
"""))
    return s


TEXTOS = {
    'es': dict(
        titulo='Guía del Administrador', sub='Cómo preparar, controlar y mantener el sistema de folios',
        marca='Gestión de Folios · Dirección Provincial de Salud Santiago 1',
        docname='Guía del Administrador — Gestión de Folios', indice='Contenido',
        insignia='Para usuarios con rol Administrador', pie=f'Versión de la aplicación {VERSION}',
        contenido=contenido_es, salida='Guia_Administrador_ES.pdf', html_lang='es'),
    'en': dict(
        titulo='Administrator User Guide', sub='How to set up, control and maintain the folio system',
        marca='Folio Management · Santiago 1 Provincial Health Directorate',
        docname='Administrator User Guide — Folio Management', indice='Contents',
        insignia='For users with the Administrator role', pie=f'Application version {VERSION}',
        contenido=contenido_en, salida='Administrator_User_Guide_EN.pdf', html_lang='en'),
}

if __name__ == '__main__':
    for i in (sys.argv[1:] or ['es', 'en']):
        construir(i, TEXTOS)
