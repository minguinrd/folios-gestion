"""Genera la guía del operador en PDF (español e inglés) con WeasyPrint.

Las capturas salen de docs/guia/capturas.py (docs/guia/img/*.png).

    venv/bin/python docs/guia/build_guia.py            # ambos idiomas
    venv/bin/python docs/guia/build_guia.py es         # solo uno (es | en)

Salida: docs/guia/Guia_Operador_ES.pdf y docs/guia/Operator_User_Guide_EN.pdf
"""
import os
import sys
from datetime import date
from html import escape

from weasyprint import HTML

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
IMG = os.path.join(AQUI, 'img')
FUENTES_CSS = os.path.join(RAIZ, 'app', 'static', 'vendor', 'fira', 'css', 'fonts.css')
VERSION = open(os.path.join(RAIZ, 'VERSION')).read().strip()

MESES = {
    'es': ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
           'septiembre', 'octubre', 'noviembre', 'diciembre'],
    'en': ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
           'September', 'October', 'November', 'December'],
}

CSS = """
@import url('file://%(fuentes)s');
@page { size: A4; margin: 2.2cm 1.9cm 2.2cm 1.9cm;
  @top-left { content: string(titulo-doc); font: 500 8.5pt 'Fira Sans'; color: #64748b; }
  @top-right { content: string(seccion); font: 500 8.5pt 'Fira Sans'; color: #64748b; }
  @bottom-center { content: counter(page); font: 500 9pt 'Fira Sans'; color: #475569; }
}
@page portada { margin: 0; @top-left { content: none } @top-right { content: none } @bottom-center { content: none } }
html { font-family: 'Fira Sans', 'Noto Sans', sans-serif; font-size: 10.5pt; line-height: 1.5; color: #1e293b; }
.titulo-doc { string-set: titulo-doc content(); display: none; }
h1 { string-set: seccion content(); font-size: 22pt; color: #1e40af; margin: 0 0 .4em; padding-bottom: .15em;
     border-bottom: 3px solid #1e40af; break-before: page; }
h2 { font-size: 14pt; color: #0f172a; margin: 1.3em 0 .35em; break-after: avoid; }
h3 { font-size: 11.5pt; color: #1e40af; margin: 1em 0 .25em; break-after: avoid; }
p { margin: .45em 0; }
ul, ol { margin: .4em 0 .6em 1.2em; padding: 0; }
li { margin: .2em 0; }
b, strong { font-weight: 600; }
code, .ui { font-family: 'Fira Sans'; font-weight: 600; background: #e0e7ff; color: #1e3a8a;
            padding: 0 .3em; border-radius: 3px; }
.portada { page: portada; break-after: page; height: 297mm; background: linear-gradient(160deg,#1e40af 0%%,#1d4ed8 55%%,#0f766e 120%%);
           color: #fff; padding: 5.2cm 2.4cm 2cm; box-sizing: border-box; position: relative; }
.portada .marca { font-size: 11pt; letter-spacing: .12em; text-transform: uppercase; opacity: .85; }
.portada .titulo { display: block; font-size: 34pt; font-weight: 600; line-height: 1.12; margin: .5em 0 .3em; color: #fff; }
.portada .sub { font-size: 15pt; opacity: .92; max-width: 13cm; }
.portada .pie { position: absolute; left: 2.4cm; bottom: 2cm; font-size: 10pt; opacity: .85; }
.portada .insignia { display: inline-block; margin-top: 1.4cm; padding: .35em 1em; border: 1.5px solid rgba(255,255,255,.7);
                     border-radius: 99px; font-size: 10pt; }
.toc { break-after: page; }
.toc h2 { font-size: 20pt; color: #1e40af; margin-top: 0; }
.toc a { display: block; overflow: hidden; color: #0f172a; text-decoration: none; padding: .28em 0; border-bottom: 1px dotted #cbd5e1; }
.toc a::after { content: target-counter(attr(href url), page); float: right; color: #1e40af; font-weight: 600; }
.toc .n { display: inline-block; width: 1.8em; color: #1e40af; font-weight: 600; }
.figura { margin: .8em 0 1em; break-inside: avoid; text-align: center; }
.figura img { max-height: 11cm; width: auto; max-width: 100%%; object-fit: contain; border: 1px solid #cbd5e1; border-radius: 6px;
              box-shadow: 0 2px 8px rgba(15,23,42,.12); }
.figura.chica img { max-height: 8cm; }
.figura figcaption { font-size: 9pt; color: #475569; margin-top: .35em; font-style: italic; }
ol.leyenda { list-style: none; margin: .5em 0 1em; padding: 0; counter-reset: l; font-size: 10pt; }
ol.leyenda li { counter-increment: l; padding-left: 2.1em; position: relative; margin: .3em 0; }
ol.leyenda li::before { content: counter(l); position: absolute; left: 0; top: .08em; width: 1.4em; height: 1.4em; line-height: 1.4em;
                        text-align: center; background: #e11d48; color: #fff; border-radius: 50%%; font-size: 9pt; font-weight: 700; }
.nota, .aviso, .consejo { margin: .8em 0; padding: .6em .9em; border-radius: 6px; break-inside: avoid; border-left: 5px solid; font-size: 10pt; }
.nota { background: #eff6ff; border-color: #2563eb; }
.consejo { background: #ecfdf5; border-color: #059669; }
.aviso { background: #fff7ed; border-color: #ea580c; }
.nota b.t, .consejo b.t, .aviso b.t { display: block; margin-bottom: .1em; text-transform: uppercase; font-size: 8.5pt; letter-spacing: .06em; }
.nota b.t { color: #1d4ed8; } .consejo b.t { color: #047857; } .aviso b.t { color: #c2410c; }
table { width: 100%%; border-collapse: collapse; margin: .7em 0 1em; font-size: 9.5pt; break-inside: avoid; }
th { background: #1e40af; color: #fff; text-align: left; padding: .4em .6em; font-weight: 600; }
td { padding: .4em .6em; border-bottom: 1px solid #e2e8f0; vertical-align: top; }
tr:nth-child(even) td { background: #f8fafc; }
.pasos { counter-reset: p; list-style: none; margin-left: 0; }
.pasos > li { counter-increment: p; position: relative; padding: .1em 0 .1em 2.4em; margin: .5em 0; }
.pasos > li::before { content: counter(p); position: absolute; left: 0; top: 0; width: 1.7em; height: 1.7em; line-height: 1.7em;
                      text-align: center; background: #1e40af; color: #fff; border-radius: 50%%; font-weight: 600; font-size: 10pt; }
.badge { display: inline-block; padding: 0 .55em; border-radius: 4px; font-size: 9pt; font-weight: 600; color: #fff; }
.b-disp { background: #6c757d; } .b-ent { background: #0dcaf0; color: #000; } .b-dev { background: #198754; }
.b-perd { background: #ffc107; color: #000; } .b-nulo { background: #dc3545; } .b-res { background: #1e40af; }
.flujo { display: flex; align-items: center; justify-content: center; gap: .5em; margin: 1em 0; font-size: 10pt; }
.flujo .f { text-align: center; } .flujo .a { color: #94a3b8; font-size: 16pt; }
.flujo .paso { font-size: 8.5pt; color: #475569; display: block; margin-top: .2em; }
"""


def fig(archivo, pie, chica=False):
    ruta = os.path.join(IMG, archivo)
    clase = 'figura chica' if chica else 'figura'
    return (f'<figure class="{clase}"><img src="file://{ruta}" alt="{escape(pie)}">'
            f'<figcaption>{escape(pie)}</figcaption></figure>')


def leyenda(*items):
    return '<ol class="leyenda">' + ''.join(f'<li>{i}</li>' for i in items) + '</ol>'


def caja(tipo, titulo, texto):
    return f'<div class="{tipo}"><b class="t">{titulo}</b>{texto}</div>'


def pasos(*items):
    return '<ol class="pasos">' + ''.join(f'<li>{i}</li>' for i in items) + '</ol>'


def tabla(cabecera, filas):
    th = ''.join(f'<th>{c}</th>' for c in cabecera)
    tr = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in fila) + '</tr>' for fila in filas)
    return f'<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


def estado(clase, texto):
    return f'<span class="badge {clase}">{texto}</span>'


def u(texto):
    """Etiqueta literal de la pantalla (siempre en español: la app no está traducida)."""
    return f'<span class="ui">{texto}</span>'


# --------------------------------------------------------------------------- ESPAÑOL
def contenido_es():
    s = []
    s.append(('1', 'Qué es esta aplicación', f"""
<p><b>Gestión de Folios</b> es el sistema con el que la Dirección Provincial de Salud Santiago 1
lleva el control de los <b>folios</b> de los certificados (defunciones, nacimientos, etc.): qué folios
llegaron, a qué centro de salud se entregaron, cuáles ya fueron devueltos y cuáles se perdieron o se anularon.</p>
<p>Un <b>folio</b> es el número impreso de un formulario de certificado. Cada folio pasa por un recorrido
sencillo, y su tarea como <b>operador</b> es registrar cada paso a medida que ocurre:</p>
<div class="flujo">
  <div class="f">{estado('b-disp', 'Disponible')}<span class="paso">En almacén</span></div><div class="a">➜</div>
  <div class="f">{estado('b-res', 'Reservado')}<span class="paso">En un memorándum (desde 2027)</span></div><div class="a">➜</div>
  <div class="f">{estado('b-ent', 'Entregado')}<span class="paso">Entrega a un centro</span></div><div class="a">➜</div>
  <div class="f">{estado('b-dev', 'Devuelto')}<span class="paso">Devolución del centro</span></div>
</div>
<p>Desde los folios del año <b>2027</b>, antes de entregarlos se <b>reservan</b> para un centro en un <b>memorándum de entrega</b>,
y la entrega se hace siempre a través de ese memorándum. Los folios de 2026 y anteriores se siguen entregando directamente.</p>
<p>Además, un folio puede quedar como {estado('b-perd', 'Perdido')} (no se sabe dónde está) o marcarse como
{estado('b-nulo', 'Nulo')} (formulario anulado). Y tiene dos marcas independientes: <b>Digitado</b>
(ya se transcribió al sistema de registro) y <b>Escaneado</b> (ya existe su imagen escaneada).</p>
<h2>Qué puede hacer un operador</h2>
{tabla(['Puede', 'No puede (lo hace un administrador)'], [
    ['Consultar el dashboard, los folios, centros y reportes<br>Crear <b>memorándums de entrega</b><br>Registrar <b>entregas</b> y <b>devoluciones</b> e imprimir el conduce de entrega<br>Corregir el estado de un folio<br>Marcar un folio como perdido, transferirlo entre centros y dejar comentarios<br>Exportar listas y reportes a Excel y PDF',
     'Registrar la recepción de nuevos rangos de folios<br>Crear o desactivar usuarios, centros y tipos de certificado<br>Subir escaneos, importar archivos Excel, ver la auditoría<br>Restablecer contraseñas']]) }
{caja('nota', 'Idioma de la pantalla', 'La aplicación se muestra en español. Los nombres de botones y campos que aparecen en esta guía con este formato, como ' + u('Registrar Entrega') + ', son exactamente los que verá en pantalla.')}
"""))

    s.append(('2', 'Entrar y salir', f"""
<p>Abra la dirección de la aplicación en su navegador (se la da su administrador). Verá la pantalla de inicio de sesión.</p>
{fig('01-login.png', 'Pantalla de inicio de sesión')}
{leyenda('Escriba su <b>Usuario</b> (no distingue entre mayúsculas y minúsculas del nombre que le asignaron).',
         'Escriba su <b>Contraseña</b>. El botón con el ojo permite verla mientras escribe, para comprobar que no hay errores.',
         'Pulse ' + u('Iniciar Sesión') + ' (o la tecla Enter).')}
{caja('consejo', 'Si no tiene cuenta', 'El enlace ' + u('Crear una cuenta') + ' registra una solicitud. Un administrador debe aprobarla antes de que pueda entrar; hasta entonces verá un aviso de cuenta no activa.')}
{caja('aviso', 'Contraseña olvidada', 'Usted no puede cambiar su contraseña desde la aplicación. Pida a un administrador que se la restablezca. Tras demasiados intentos fallidos seguidos (más de 10 en un minuto) el sistema le pedirá esperar un poco.')}
<h2>Cerrar sesión</h2>
<p>Al terminar, pulse {u('Salir')} en la esquina superior derecha. Por seguridad la sesión también se cierra sola
después de <b>8 horas</b>; si ocurre, solo vuelva a iniciar sesión. En un equipo compartido, <b>siempre</b> cierre la sesión al terminar.</p>
"""))

    s.append(('3', 'Conocer la pantalla principal', f"""
<p>Al entrar llega al <b>Dashboard</b>: un resumen del estado de todos los folios del año.</p>
{fig('02-dashboard.png', 'Dashboard con el menú lateral y las tarjetas de resumen')}
{leyenda('<b>Menú lateral.</b> Aquí cambia de pantalla: ' + ', '.join(u(x) for x in ['Dashboard', 'Devoluciones', 'Memorándums', 'Entregas', 'Estados', 'Reportes']) + ' (Estados es la lista de folios). La pantalla donde está se resalta. Los ítems van agrupados en secciones (como <b>Operación</b>) que se abren y cierran con un clic en su título, como un acordeón; al entrar queda abierta la sección donde está. Con el botón de las tres rayas (arriba a la izquierda) oculta o muestra el menú.',
         '<b>Tarjetas de resumen.</b> Total de folios, digitados, escaneados, nulos, reservados, entregados y devueltos (los disponibles aparecen arriba, por tipo). Si hace clic en una tarjeta se abre el detalle de ese grupo.',
         '<b>Usuarios en línea.</b> Cuántas personas están usando la aplicación en este momento (se actualiza solo cada 30 segundos).',
         '<b>Tema claro / oscuro.</b> Cambia los colores de la pantalla; la aplicación recuerda su elección.')}
<p>Debajo de las tarjetas hay una gráfica con la <b>tendencia mensual</b> de entregas y devoluciones y las listas de
<b>Últimas Entregas</b> y <b>Últimas Devoluciones</b>.</p>
<h2>La barra superior</h2>
{fig('03-barra-superior.png', 'Barra superior de la aplicación')}
{leyenda('Personas conectadas ahora.', 'Botón de tema claro / oscuro.',
         'Cierra su sesión. A su izquierda se ve su nombre de usuario y su rol (' + u('Operador') + ').')}
{caja('consejo', 'Instalar como aplicación', 'Si en la barra aparece el botón ' + u('Instalar app') + ' (en Android con conexión segura, o con instrucciones en iPhone/iPad), puede instalarla en el celular y abrirla como cualquier otra aplicación.')}
"""))

    s.append(('4', 'Folios: buscar, filtrar y exportar', f"""
<p>La sección <b>Folios</b> es el inventario completo. Aquí encuentra cualquier folio y ve en qué situación está.</p>
{fig('04-folios-lista.png', 'Lista de folios con sus filtros')}
{leyenda('<b>Estado:</b> Disponible, Entregado, Devuelto, Perdido o Nulo.',
         '<b>Digitado</b> (y <b>Escaneado</b>, a su derecha): ' + u('Sí') + ' o ' + u('No') + ' para ver solo los folios con o sin esa marca.',
         '<b>Buscar Folio:</b> escriba parte del número (por ejemplo <i>10</i> muestra 1000, 1010, 1100…).',
         'Botones ' + u('Excel') + ' y ' + u('PDF') + ': descargan <b>exactamente lo que está filtrando</b>.',
         'Tabla de resultados, 25 por página (use la paginación al final). Los íconos del ojo y del lápiz de cada fila abren el detalle y la edición de estado.')}
<p>Después de elegir los filtros pulse {u('Filtrar')}; para volver a ver todo use {u('Limpiar')}. Año, Tipo Certificado, Estado, Digitado y Escaneado se
pueden <b>combinar</b>. Un ejemplo útil:</p>
{fig('05-folios-filtrados.png', 'Folios entregados, sin digitar y sin escanear: el trabajo pendiente', chica=True)}
{leyenda('Estado: <b>Entregado</b>.', 'Digitado: <b>No</b>.', 'Escaneado: <b>No</b>.')}
<p>Esta combinación muestra los folios que ya están en los centros pero cuyo trabajo de digitación y escaneo aún no se ha hecho.</p>
{caja('aviso', 'Qué incluyen los filtros', 'El filtro Estado = ' + u('Nulo') + ' muestra los folios anulados. Los demás estados no incluyen folios nulos. Los filtros Digitado y Escaneado, en cambio, no excluyen nulos por sí solos: combínelos con Estado si lo necesita.')}
<h2>Exportar a Excel o PDF</h2>
<p>Los botones {u('Excel')} y {u('PDF')} de la esquina superior derecha generan un archivo con los folios que coinciden con sus filtros:</p>
<ul>
<li><b>Excel</b>: sin límite práctico de filas; ideal para análisis.</li>
<li><b>PDF</b>: para imprimir o enviar; admite hasta <b>5 000 folios</b>. Si hay más, el sistema se lo indica y le sugiere aplicar más filtros o usar Excel.</li>
</ul>
<p>Ambos incluyen centro, estado, fechas de entrega y devolución y quién registró cada paso.</p>
"""))

    s.append(('5', 'El detalle de un folio', f"""
<p>Pulse el número de un folio (o el ícono del ojo) para ver todo sobre él.</p>
{fig('06-folio-detalle.png', 'Detalle de un folio entregado')}
<p>La pantalla se divide en:</p>
<ul>
<li><b>Información del Folio:</b> número, tipo de certificado, año, estado y las marcas Digitado, Escaneado y Nulo.</li>
<li><b>Entrega</b> / <b>Devolución:</b> centro, fecha y quién la registró (aparece cada una cuando existe).</li>
<li><b>Comentarios:</b> notas del equipo sobre este folio. Escriba el texto y pulse {u('Añadir comentario')}; queda con su nombre y la fecha.</li>
</ul>
<h2>Botones del encabezado</h2>
{tabla(['Botón', 'Para qué sirve'], [
    [u('Marcar como perdido'), 'El folio se extravió. Solo se puede con folios <b>Disponibles</b> o <b>Entregados</b>. Es reversible: el mismo lugar ofrece el botón para recuperarlo y el folio vuelve a su estado anterior.'],
    [u('Transferir'), 'Pasa un folio <b>entregado</b> de un centro a otro (ver abajo).'],
    [u('Volver'), 'Regresa a la lista con sus filtros.']])}
<h2>Transferir un folio entre centros</h2>
<p>Úselo cuando un folio ya entregado debe pasar a otro centro de salud sin devolverse primero.</p>
{fig('14-folio-transferir.png', 'Panel de transferencia de un folio')}
{leyenda('Elija el <b>centro destino</b> (no incluye el centro actual).', 'Escriba el <b>motivo</b>: es obligatorio (hasta 500 caracteres).')}
<p>Pulse {u('Transferir')}. Queda un registro permanente con quién, cuándo, de dónde, a dónde y por qué. El botón {u('Transferencias')} de la lista de Folios muestra el seguimiento de todas las transferencias.</p>
{caja('aviso', 'Solo folios entregados', 'Un folio disponible, devuelto o perdido no se puede transferir: el sistema lo rechaza con un aviso.')}
"""))

    s.append(('6', 'Corregir el estado de un folio', f"""
<p>Cuando una marca está mal (por ejemplo, un folio ya digitado que figura como no digitado), corríjala desde la lista de Folios:
pulse el ícono del lápiz de su fila.</p>
{fig('07-folio-estado.png', 'Ventana “Actualizar Estado”')}
{leyenda('<b>Digitado:</b> marque si ya se transcribió.', '<b>Escaneado:</b> marque si ya existe la imagen escaneada.',
         u('Guardar') + ' aplica el cambio. La tercera casilla, <b>Nulo</b>, marca un formulario anulado.')}
{caja('aviso', 'Use “Nulo” con cuidado', 'Un folio nulo deja de contar como disponible, entregado o devuelto en el dashboard y los reportes. Márquelo solo cuando el formulario esté realmente anulado, y desmárquelo si fue un error.')}
{caja('nota', 'Todo queda registrado', 'Cada cambio se guarda en la auditoría con su usuario, la fecha y los valores anteriores. Si se equivoca, simplemente corrija; nada se pierde.')}
"""))

    s.append(('7', 'Memorándums de entrega', f"""
<p>Desde los folios del año <b>2027</b>, una entrega empieza por un <b>memorándum de entrega</b>: un documento numerado que
<b>reserva</b> folios para un centro de salud. Mientras el memorándum no se entregue, sus folios quedan {estado('b-res', 'Reservado')}:
apartados para ese centro y fuera de los disponibles. Entre a <b>Memorándums</b> en el menú lateral y pulse {u('Nuevo memorándum')}.</p>
{fig('m01-memo-nuevo.png', 'Formulario “Nuevo memorándum de entrega”')}
{leyenda('<b>Centro de Salud</b> al que se reservan los folios. Un memorándum es para <b>un solo</b> centro.',
         '<b>Tipo</b> y <b>Año</b> de los folios de este renglón. Para otro tipo u otro rango pulse ' + u('Agregar renglón') + '.',
         '<b>Cantidad:</b> calcula <b>Hasta</b> a partir de <b>Desde</b>, que propone el primer folio libre. También puede escribir Desde y Hasta.',
         'El renglón le dice cuántos folios del rango están libres (por ejemplo <i>«25 de 25 disponibles»</i>) y nombra los que no lo están.',
         u('Crear memorándum') + ' pide confirmación y guarda.')}
<p>El <b>número</b> del memorándum (por ejemplo <i>DPSS1-2027-0001</i>) lo asigna la aplicación al guardar: es el siguiente del <b>año de los folios</b>, por eso un memorándum lleva folios de un solo año.
La fecha puede ser de ese año o de <b>diciembre del anterior</b>: en diciembre de 2027 ya se pueden hacer los primeros de 2028 (folios de 2028 → DPSS1-2028-0001).
Al guardar se abre el detalle del memorándum.</p>
<h2>El detalle del memorándum</h2>
{fig('m02-memo-detalle.png', 'Detalle de un memorándum pendiente de entrega')}
{leyenda(u('Memorándum PDF') + ': el documento para imprimir y firmar, con sus rangos de folios.',
         u('Editar folios') + ': agrega o quita folios del memorándum. Si el memorándum ya se entregó, su entrega se ajusta igual: un folio agregado queda entregado y uno quitado vuelve a estar disponible.',
         '<b>Entregar este memo:</b> escriba la fecha y quién recibe, y pulse ' + u('Registrar entrega') + '. Se entregan <b>todos</b> los folios reservados del memorándum (ver la sección siguiente).')}
{caja('aviso', 'Un folio devuelto no se quita', 'Si el memorándum ya se entregó, no se puede quitar un folio que el centro ya devolvió.')}
{caja('nota', 'Anular un memorándum', 'Lo hace un administrador, y solo si ninguno de sus folios se entregó. Sus folios vuelven a estar disponibles, pero el número queda usado para siempre.')}
"""))

    s.append(('8', 'Registrar una entrega', f"""
<p>Una <b>entrega</b> ocurre cuando folios se entregan a un centro de salud. En el menú lateral entre a
<b>Entregas</b>: verá el historial y, arriba a la derecha, el botón {u('Nueva Entrega')}. El primer campo, <b>Memorándum</b>,
decide cómo se hace la entrega.</p>
<h2>Con memorándum (folios de 2027 en adelante)</h2>
{fig('m03-entrega-memo.png', 'Nueva entrega con un memorándum elegido')}
{leyenda('<b>Memorándum:</b> elija uno de los memorándums pendientes de entrega.',
         'El <b>Centro de Salud</b> queda fijo: es el del memorándum.',
         'El aviso recuerda que se entregan los folios reservados del memorándum. Para cambiarlos, use el enlace <b>edite el memo</b>.',
         'Los renglones muestran los rangos del memorándum y no se pueden cambiar aquí.')}
<p>Complete la <b>Fecha de Entrega</b> y <b>Recibido por</b> y pulse {u('Registrar Entrega')}. Es lo mismo que la tarjeta
<b>Entregar este memo</b> del detalle del memorándum: un memorándum se entrega siempre <b>completo</b> y una sola vez.</p>
<h2>Sin memorándum (folios de 2026 y anteriores)</h2>
{fig('08-entrega-nueva.png', 'Nueva entrega sin memorándum, con un renglón de 20 folios')}
{leyenda('<b>Fecha de Entrega</b> en formato dd/mm/aaaa. Al pulsar el campo se abre un calendario. No puede ser posterior a hoy.',
         '<b>Centro de Salud</b> que recibe los folios.',
         '<b>Recibido por:</b> nombre de la persona del centro que los recibe. Es obligatorio.',
         '<b>Memorándum:</b> déjelo en <i>«Sin memorándum (folios de 2026 y anteriores)»</i>.',
         '<b>Sugerido para este centro</b> (ver abajo).',
         'Cada <b>renglón</b> es un rango: Tipo, Año, y Desde/Hasta (o la Cantidad, que calcula Hasta). Debajo dice cuántos están disponibles; si alguno del rango no lo está, lo nombra y se entregan solo los válidos.',
         '<b>Totales</b> por tipo y total de folios. Con ' + u('Agregar renglón') + ' entrega otro tipo u otro rango en la misma entrega.',
         u('Registrar Entrega') + ' muestra un resumen para confirmar y guarda.')}
{pasos('Pulse ' + u('Nueva Entrega') + '.',
       'Deje <b>Memorándum</b> en «Sin memorándum», revise la fecha y elija el <b>Centro de Salud</b>.',
       'Escriba quién <b>recibe</b> los folios.',
       'En el renglón elija <b>Tipo</b> y <b>Año</b> y escriba <b>Desde</b> y <b>Hasta</b> (o la <b>Cantidad</b>).',
       'Verifique el mensaje del renglón y los <b>totales</b>.',
       'Pulse ' + u('Registrar Entrega') + ' y confirme.')}
<h2>Ayuda: la cantidad sugerida</h2>
<p>Al elegir el centro aparece el recuadro <b>«Sugerido para este centro»</b>. Calcula cuántos folios de cada tipo conviene entregarle según
cuánto consume (sus devoluciones de los últimos meses) y cuántos tiene todavía pendientes o reservados. Si el sugerido es mayor que cero aparece el botón
<b>Usar sugerido</b>, que arma los renglones con esa cantidad. Es solo una ayuda: puede entregar más o menos.</p>
<h2>Después de registrar: el conduce de entrega</h2>
<p>Al guardar, la aplicación abre el <b>detalle de la entrega</b> con un aviso verde, por ejemplo <i>«1 entrega registrada con 20 folios»</i>.</p>
{fig('09-entrega-detalle.png', 'Detalle de la entrega recién registrada')}
{leyenda(u('Conduce de entrega') + ' descarga el PDF para imprimir.')}
{fig('m04-conduce.png', 'Conduce de entrega en PDF', chica=True)}
<p>El conduce lleva el tipo de certificado marcado, el año, la fecha, el centro que recibe, los rangos entregados con su total
y las firmas: <b>Entregado por</b> (usted) y <b>Recibido por</b>, con su cédula. Imprímalo y que lo firme quien recibe. Puede volver a
descargarlo cuando quiera desde el detalle de la entrega.</p>
{caja('consejo', 'Corregir una entrega', 'Si cometió un error (fecha, centro o quién recibió), abra la entrega y pulse ' + u('Editar') + '. En una entrega con memorándum los folios son siempre los del memorándum: para cambiarlos, edite el memorándum. El centro de una entrega con memorándum no se cambia.')}
{caja('aviso', 'Si no ve folios', 'Los folios de 2027 en adelante no se pueden entregar sin memorándum: créelo primero en <b>Memorándums</b>. Si no aparecen folios de años anteriores, no quedan disponibles de ese tipo (o aún no se registró su recepción): avise a un administrador.')}
"""))

    s.append(('9', 'Registrar una devolución', f"""
<p>Una <b>devolución</b> ocurre cuando un centro devuelve folios que le habían entregado (por ejemplo, ya usados). En el menú, entre a
<b>Devoluciones</b> y pulse {u('Nueva Devolución')}.</p>
{fig('10-devolucion-nueva.png', 'Formulario “Nueva Devolución de Folios”')}
{leyenda('<b>Centro de Salud</b> que devuelve.', '<b>Tipo de certificado.</b> Aparecen solo los folios <b>pendientes de devolución</b> de ese centro y tipo.',
         '<b>Folios:</b> haga clic en uno; con <b>Mayús (Shift)</b> + clic elige un tramo y con <b>Ctrl/Cmd</b> + clic agrega uno suelto. El contador y el resumen se actualizan.',
         '<b>Fecha de Devolución</b> (dd/mm/aaaa, no posterior a hoy).',
         '<b>Folios en blanco</b> (casilla opcional, ver abajo).',
         u('Registrar Devolución') + ' guarda.')}
{pasos('Elija el <b>Centro de Salud</b> y el <b>Tipo de certificado</b>.',
       'En la lista, seleccione los folios que el centro devuelve.',
       'Confirme la <b>fecha</b>.',
       'Pulse ' + u('Registrar Devolución') + '.')}
<h2>Folios devueltos en blanco</h2>
<p>A veces un centro devuelve folios que <b>nunca se usaron</b>. Si marca la casilla {u('Folios en blanco (sin llenar): liberar para reasignar')}, esos folios <b>no quedan como devolución</b>:
se libera la entrega y el folio vuelve a estar <b>Disponible</b> para asignarlo a otro centro. El historial queda en la auditoría.</p>
{caja('aviso', 'Marque “en blanco” solo si es cierto', 'Una devolución normal indica que el centro usó el folio; una devolución en blanco lo deja como si nunca hubiera salido. Si duda, no marque la casilla y consulte a su supervisor.')}
{caja('consejo', 'Si la lista sale vacía', 'El mensaje «No hay folios pendientes de devolución para este centro» significa que ese centro no tiene folios entregados de ese tipo sin devolver.')}
"""))

    s.append(('10', 'Centros de salud', f"""
<p>La sección <b>Centros</b> lista los centros de salud con sus datos de contacto y estado. Úsela para consultar a qué centro pertenece
cada folio y cómo va su consumo.</p>
{fig('11-centros.png', 'Lista de centros de salud')}
<p>Pulse el nombre de un centro para abrir su ficha:</p>
{fig('12-centro-detalle.png', 'Ficha de un centro con su sugerido y sus folios')}
<ul>
<li><b>Información del Centro:</b> nombre, teléfono, dirección y estado.</li>
<li><b>Sugerido por tipo de certificado:</b> consumo mensual, pendientes en el centro, existencia objetivo, cantidad sugerida a entregar y folios disponibles en almacén.</li>
<li><b>Pestañas:</b> {u('Pendientes')} (aún en el centro, con los días que llevan allí), {u('Todos Entregados')} (todo lo entregado) y {u('Devueltos')} (lo devuelto).</li>
<li>Los botones {u('Excel')} y {u('PDF')} de arriba exportan la ficha completa; la pestaña activa se exporta por separado si la elige.</li>
</ul>
{caja('nota', 'Datos de centros', 'Crear, editar o desactivar centros y fijar su objetivo de existencia lo hace un administrador.')}
"""))

    s.append(('11', 'Reportes', f"""
<p>La sección <b>Reportes</b> es el lugar para responder preguntas como «¿qué folios tiene el Hospital Central?» o «¿cuántos se entregaron este año?».</p>
{fig('13-reportes.png', 'Reportes: filtros, totales y detalle de folios')}
{leyenda('Descarga el reporte filtrado en ' + u('Excel') + '.', 'Descarga el reporte filtrado en ' + u('PDF') + ' (hasta 5 000 folios).')}
<p>Elija los filtros (<b>Año, Tipo Certificado, Centro, Estado</b>) y pulse {u('Filtrar')}. Las cuatro tarjetas de colores se recalculan con el mismo filtro:
total, disponibles, entregados y devueltos. La tabla <b>Detalle de Folios</b> permite además buscar dentro de los resultados con el campo
«Buscar en tabla».</p>
<p>A diferencia de la lista de Folios, aquí puede filtrar por <b>Centro</b>, y cada fila muestra fechas de entrega y devolución y quién las registró.</p>
"""))

    s.append(('12', 'Estados y marcas: guía rápida', f"""
{tabla(['Estado', 'Significa', 'Cómo se llega'], [
    [estado('b-disp', 'Disponible'), 'El folio está en almacén y se puede entregar.', 'Lo registra el administrador al recibir folios; o una devolución «en blanco».'],
    [estado('b-res', 'Reservado'), 'Apartado para un centro en un memorándum (folios de 2027 en adelante). No cuenta como disponible.', 'Un <b>Memorándum de entrega</b>.'],
    [estado('b-ent', 'Entregado'), 'El folio está en un centro de salud.', 'Una <b>Entrega</b> (desde 2027, la de su memorándum).'],
    [estado('b-dev', 'Devuelto'), 'El centro lo devolvió.', 'Una <b>Devolución</b>.'],
    [estado('b-perd', 'Perdido'), 'Se extravió.', '<b>Marcar como perdido</b> en el detalle (reversible).'],
    [estado('b-nulo', 'Nulo'), 'Formulario anulado.', 'Casilla <b>Nulo</b> al actualizar estado.']])}
{tabla(['Marca', 'Significa'], [
    ['<b>Digitado</b>', 'El folio ya se transcribió al registro oficial. Es independiente del estado.'],
    ['<b>Escaneado</b>', 'Ya existe la imagen escaneada del folio (la sube un administrador). Independiente del estado.']])}
<h2>Qué hacer en cada situación</h2>
{tabla(['Si necesita…', 'Haga esto'], [
    ['Reservar folios de 2027 en adelante para un centro', 'Memorándums → ' + u('Nuevo memorándum')],
    ['Entregar un memorándum', 'Detalle del memorándum → <b>Entregar este memo</b>, o Entregas → ' + u('Nueva Entrega') + ' → Memorándum'],
    ['Entregar folios de 2026 o anteriores', 'Entregas → ' + u('Nueva Entrega') + ' (sin memorándum)'],
    ['Imprimir el conduce de una entrega', 'Detalle de la entrega → ' + u('Conduce de entrega')],
    ['Registrar lo que un centro devuelve', 'Devoluciones → ' + u('Nueva Devolución')],
    ['Saber dónde está un folio', 'Folios → ' + u('Buscar Folio') + ' → abrir el detalle'],
    ['Ver lo pendiente de digitar o escanear', 'Folios → Estado, Digitado = No, Escaneado = No'],
    ['Un listado para imprimir o enviar', 'Folios o Reportes → ' + u('PDF') + ' / ' + u('Excel')],
    ['Mover un folio entre centros', 'Detalle del folio → ' + u('Transferir')],
    ['Corregir una entrega equivocada', 'Detalle de la entrega → ' + u('Editar') + ' (los folios de una entrega con memorándum se cambian editando el memorándum)'],
    ['Reportar un folio extraviado', 'Detalle del folio → ' + u('Marcar como perdido')]])}
"""))

    s.append(('13', 'Preguntas frecuentes y buenas prácticas', f"""
<h2>Problemas comunes</h2>
{tabla(['Qué ve', 'Qué significa / qué hacer'], [
    ['«Usuario o contraseña incorrectos»', 'Revise mayúsculas y el ojo del campo contraseña. Si persiste, pida a un administrador restablecerla.'],
    ['«Su cuenta no está activa»', 'Un administrador debe aprobar o activar su cuenta.'],
    ['«La fecha no puede ser posterior a hoy»', 'Las fechas de entrega y devolución no pueden ser futuras. Use dd/mm/aaaa.'],
    ['No aparecen folios al elegir el tipo', 'No hay folios disponibles (entrega) o pendientes (devolución) de ese tipo / centro.'],
    ['No puedo entregar folios de 2027', 'Desde 2027 se entregan solo con memorándum: créelo en Memorándums y elíjalo en el campo Memorándum de Nueva entrega.'],
    ['La página se ve rara tras una actualización', 'Pulse Ctrl + F5 (Cmd + Shift + R en Mac) para recargar sin caché.'],
    ['Acceso denegado a una sección', 'No tiene permiso para esa función. Pídala a un administrador si la necesita.'],
    ['La sesión se cerró sola', 'Es normal tras 8 horas, o si un administrador desactivó su cuenta. Inicie sesión de nuevo.']])}
<h2>Buenas prácticas</h2>
<ul>
<li><b>Registre en el momento.</b> Una entrega o devolución registrada el mismo día evita confusiones y descuadres.</li>
<li><b>Verifique el resumen</b> (folio inicial, final y cantidad) antes de pulsar el botón de guardar.</li>
<li><b>Anote bien «Recibido por».</b> Es la única constancia de quién recibió los folios en el centro.</li>
<li><b>Use los comentarios</b> del folio para dejar el contexto de una situación rara (por ejemplo, por qué se perdió).</li>
<li><b>No comparta su usuario.</b> Todo lo que hace queda registrado con su nombre.</li>
<li><b>Cierre la sesión</b> en equipos compartidos.</li>
<li>Ante cualquier duda, <b>consulte antes de borrar o anular</b>: las correcciones se pueden hacer, pero un folio nulo o devuelto «en blanco» cambia los totales.</li>
</ul>
<h2>Glosario</h2>
{tabla(['Término', 'Significado'], [
    ['Folio', 'Número impreso e individual de un formulario de certificado.'],
    ['Rango', 'Grupo de folios consecutivos que llegan juntos (por ejemplo, del 1000 al 1199).'],
    ['Recepción', 'Registro de la llegada de un rango nuevo de folios (lo hace un administrador).'],
    ['Memorándum de entrega', 'Documento numerado (por ejemplo DPSS1-2027-0001) que reserva folios para un centro antes de entregarlos. Obligatorio desde los folios de 2027.'],
    ['Reservado', 'Estado de un folio que está en un memorándum todavía no entregado.'],
    ['Entrega', 'Salida de folios hacia un centro de salud.'],
    ['Conduce de entrega', 'PDF de una entrega con sus rangos y las firmas de quien entrega y quien recibe.'],
    ['Devolución', 'Regreso de folios desde un centro de salud.'],
    ['Existencia objetivo', 'Cantidad de folios que conviene que el centro tenga siempre en su poder.'],
    ['Sugerido', 'Folios que faltan para llegar a la existencia objetivo.'],
    ['Auditoría', 'Historial de quién hizo qué y cuándo, que consultan los administradores.']])}
"""))
    return s


# --------------------------------------------------------------------------- ENGLISH
def contenido_en():
    s = []
    s.append(('1', 'What this application is', f"""
<p><b>Folio Management</b> (<i>Gestión de Folios</i>) is the system the Santiago 1 Provincial Health Directorate uses to keep track of
certificate <b>folios</b> (death certificates, birth certificates, and so on): which folios arrived, which health center each one was
delivered to, which have been returned, and which were lost or voided.</p>
<p>A <b>folio</b> is the printed serial number of a certificate form. Every folio follows a simple journey, and your job as an
<b>operator</b> is to record each step as it happens:</p>
<div class="flujo">
  <div class="f">{estado('b-disp', 'Disponible')}<span class="paso">Available — in storage</span></div><div class="a">➜</div>
  <div class="f">{estado('b-res', 'Reservado')}<span class="paso">Reserved — in a memo (from 2027)</span></div><div class="a">➜</div>
  <div class="f">{estado('b-ent', 'Entregado')}<span class="paso">Delivered — to a center</span></div><div class="a">➜</div>
  <div class="f">{estado('b-dev', 'Devuelto')}<span class="paso">Returned — by the center</span></div>
</div>
<p>From the year <b>2027</b> folios onward, folios are first <b>reserved</b> for a center in a <b>delivery memo</b>
(<i>memorándum de entrega</i>), and the delivery is always made through that memo. Folios from 2026 and earlier are still delivered directly.</p>
<p>A folio can also be {estado('b-perd', 'Perdido')} (<i>lost</i>: nobody knows where it is) or flagged {estado('b-nulo', 'Nulo')}
(<i>void</i>: the form was cancelled). And it carries two independent marks: <b>Digitado</b> (<i>keyed in</i> — already transcribed
into the official record) and <b>Escaneado</b> (<i>scanned</i> — its scanned image exists).</p>
{caja('nota', 'The screen is in Spanish', 'The application is displayed in Spanish. Throughout this guide, button and field names written like ' + u('Registrar Entrega') + ' are exactly what you will see on screen; the English meaning is given next to them. Section names are also translated the first time: <b>Entregas</b> = Deliveries, <b>Devoluciones</b> = Returns, <b>Centros</b> = Centers, <b>Reportes</b> = Reports.')}
<h2>What an operator can do</h2>
{tabla(['Can do', 'Cannot do (an administrator does it)'], [
    ['View the dashboard, folios, centers and reports<br>Create <b>delivery memos</b><br>Record <b>deliveries</b> and <b>returns</b> and print the delivery slip<br>Correct a folio’s status<br>Mark a folio as lost, transfer it between centers and leave comments<br>Export lists and reports to Excel and PDF',
     'Record the arrival of new folio ranges<br>Create or deactivate users, centers and certificate types<br>Upload scans, import Excel files, view the audit log<br>Reset passwords']])}
"""))

    s.append(('2', 'Signing in and out', f"""
<p>Open the application’s address in your browser (your administrator will give it to you). You will see the sign-in screen.</p>
{fig('01-login.png', 'Sign-in screen')}
{leyenda('Type your <b>Usuario</b> (username).', 'Type your <b>Contraseña</b> (password). The eye button lets you see it while you type, to check for mistakes.',
         'Click ' + u('Iniciar Sesión') + ' (Sign in) or press Enter.')}
{caja('consejo', 'If you do not have an account', 'The ' + u('Crear una cuenta') + ' (Create an account) link submits a request. An administrator must approve it before you can sign in; until then you will see a message saying the account is not active.')}
{caja('aviso', 'Forgot your password?', 'You cannot change your password from within the application. Ask an administrator to reset it. After too many failed attempts in a row (more than 10 in a minute) the system will ask you to wait a little.')}
<h2>Signing out</h2>
<p>When you finish, click {u('Salir')} (Sign out) at the top right. For security, the session also ends by itself after <b>8 hours</b>; if that
happens, simply sign in again. On a shared computer, <b>always</b> sign out when you are done.</p>
"""))

    s.append(('3', 'Getting to know the main screen', f"""
<p>After signing in you land on the <b>Dashboard</b>: a summary of the status of all the year’s folios.</p>
{fig('02-dashboard.png', 'Dashboard with the side menu and summary cards')}
{leyenda('<b>Side menu.</b> Switch screens here: ' + ', '.join(u(x) for x in ['Dashboard', 'Devoluciones', 'Memorándums', 'Entregas', 'Estados', 'Reportes']) + ' (Estados is the folio list). The current screen is highlighted. Items are grouped in sections (such as <b>Operación</b>) that open and close with a click on their title, like an accordion; when a page loads, only the section of the current screen is open. The three-bar button (top left) hides or shows the menu.',
         '<b>Summary cards.</b> Total folios, keyed in, scanned, void, reserved, delivered and returned (available folios are shown above, by type). Click a card to open the detail of that group.',
         '<b>Users online.</b> How many people are using the application right now (it refreshes by itself every 30 seconds).',
         '<b>Light / dark theme.</b> Changes the screen colors; the application remembers your choice.')}
<p>Below the cards there is a chart with the <b>monthly trend</b> of deliveries and returns (<i>Tendencia mensual</i>) and the lists of the
<b>Últimas Entregas</b> (latest deliveries) and <b>Últimas Devoluciones</b> (latest returns).</p>
<h2>The top bar</h2>
{fig('03-barra-superior.png', 'The application’s top bar')}
{leyenda('People connected now.', 'Light / dark theme button.',
         'Signs you out. To its left you can see your username and your role (' + u('Operador') + ' = Operator).')}
{caja('consejo', 'Install it as an app', 'If the ' + u('Instalar app') + ' (Install app) button appears in the bar (on Android over a secure connection, or with on-screen instructions on iPhone/iPad), you can install it on your phone and open it like any other app.')}
"""))

    s.append(('4', 'Folios: search, filter and export', f"""
<p>The <b>Folios</b> section is the complete inventory. Here you can find any folio and see what its situation is.</p>
{fig('04-folios-lista.png', 'Folio list with its filters')}
{leyenda('<b>Estado</b> (status): Disponible, Entregado, Devuelto, Perdido or Nulo.',
         '<b>Digitado</b> (keyed in), and <b>Escaneado</b> (scanned) to its right: ' + u('Sí') + ' (yes) or ' + u('No') + ' to see only folios with or without that mark.',
         '<b>Buscar Folio</b> (search folio): type part of the number (for example <i>10</i> shows 1000, 1010, 1100…).',
         u('Excel') + ' and ' + u('PDF') + ' buttons: they download <b>exactly what you are filtering</b>.',
         'Results table, 25 per page (use the page controls at the bottom). The eye and pencil icons on each row open the detail and the status editor.')}
<p>After choosing your filters click {u('Filtrar')} (Filter); to see everything again use {u('Limpiar')} (Clear). Year, certificate type,
status, Digitado and Escaneado can be <b>combined</b>. A useful example:</p>
{fig('05-folios-filtrados.png', 'Delivered folios that are not keyed in and not scanned: the pending work', chica=True)}
{leyenda('Estado: <b>Entregado</b>.', 'Digitado: <b>No</b>.', 'Escaneado: <b>No</b>.')}
<p>This combination shows the folios that are already at the centers but whose keying-in and scanning have not been done yet.</p>
{caja('aviso', 'What the filters include', 'Estado = ' + u('Nulo') + ' shows voided folios. The other statuses leave void folios out. The Digitado and Escaneado filters, however, do not exclude void folios on their own: combine them with Estado if you need to.')}
<h2>Exporting to Excel or PDF</h2>
<p>The {u('Excel')} and {u('PDF')} buttons at the top right generate a file with the folios that match your filters:</p>
<ul>
<li><b>Excel</b>: no practical row limit; ideal for analysis.</li>
<li><b>PDF</b>: for printing or sending; holds up to <b>5,000 folios</b>. If there are more, the system tells you and suggests adding filters or using Excel.</li>
</ul>
<p>Both include the center, status, delivery and return dates, and who recorded each step.</p>
"""))

    s.append(('5', 'A folio’s detail page', f"""
<p>Click a folio’s number (or the eye icon) to see everything about it.</p>
{fig('06-folio-detalle.png', 'Detail of a delivered folio')}
<p>The screen is divided into:</p>
<ul>
<li><b>Información del Folio</b> (folio information): number, certificate type, year, status and the Digitado, Escaneado and Nulo marks.</li>
<li><b>Entrega</b> (delivery) / <b>Devolución</b> (return): center, date and who recorded it (each appears once it exists).</li>
<li><b>Comentarios</b> (comments): team notes about this folio. Type the text and click {u('Añadir comentario')} (Add comment); it is saved with your name and the date.</li>
</ul>
<h2>Header buttons</h2>
{tabla(['Button', 'What it does'], [
    [u('Marcar como perdido') + '<br>(Mark as lost)', 'The folio went missing. Only possible for <b>Disponible</b> or <b>Entregado</b> folios. It is reversible: the same place offers a button to recover it, and the folio goes back to its previous status.'],
    [u('Transferir') + '<br>(Transfer)', 'Moves a <b>delivered</b> folio from one center to another (see below).'],
    [u('Volver') + '<br>(Back)', 'Returns to the list with your filters.']])}
<h2>Transferring a folio between centers</h2>
<p>Use it when an already delivered folio must go to another health center without being returned first.</p>
{fig('14-folio-transferir.png', 'A folio’s transfer panel')}
{leyenda('Choose the <b>destination center</b> (the current center is not offered).', 'Type the <b>reason</b> (<i>motivo</i>): it is required (up to 500 characters).')}
<p>Click {u('Transferir')}. A permanent record is kept of who, when, from where, to where and why. The {u('Transferencias')} button on the Folios list shows the tracking of all transfers.</p>
{caja('aviso', 'Delivered folios only', 'An available, returned or lost folio cannot be transferred: the system rejects it with a message.')}
"""))

    s.append(('6', 'Correcting a folio’s status', f"""
<p>When a mark is wrong (for example, a folio that was already keyed in shows as not keyed in), correct it from the Folios list:
click the pencil icon on its row.</p>
{fig('07-folio-estado.png', '“Actualizar Estado” (Update status) window')}
{leyenda('<b>Digitado:</b> tick it if the folio has already been keyed in.', '<b>Escaneado:</b> tick it if the scanned image already exists.',
         u('Guardar') + ' (Save) applies the change. The third box, <b>Nulo</b>, marks a voided form.')}
{caja('aviso', 'Use “Nulo” carefully', 'A void folio stops counting as available, delivered or returned on the dashboard and in the reports. Tick it only when the form is truly cancelled, and untick it if it was a mistake.')}
{caja('nota', 'Everything is recorded', 'Every change is saved in the audit log with your user, the date and the previous values. If you make a mistake, just correct it; nothing is lost.')}
"""))

    s.append(('7', 'Delivery memos', f"""
<p>From the year <b>2027</b> folios onward, a delivery starts with a <b>delivery memo</b> (<i>memorándum de entrega</i>): a numbered document that
<b>reserves</b> folios for a health center. Until the memo is delivered, its folios are {estado('b-res', 'Reservado')} (reserved):
set aside for that center and no longer counted as available. Go to <b>Memorándums</b> in the side menu and click {u('Nuevo memorándum')} (New memo).</p>
{fig('m01-memo-nuevo.png', 'The “Nuevo memorándum de entrega” form')}
{leyenda('<b>Centro de Salud</b> (health center) the folios are reserved for. A memo is for <b>one</b> center only.',
         '<b>Tipo</b> (type) and <b>Año</b> (year) of the folios in this row. For another type or range click ' + u('Agregar renglón') + ' (Add row).',
         '<b>Cantidad</b> (quantity): calculates <b>Hasta</b> (to) from <b>Desde</b> (from), which proposes the first free folio. You can also type Desde and Hasta.',
         'The row tells you how many folios of the range are free (for example <i>“25 de 25 disponibles”</i>, 25 of 25 available) and names any that are not.',
         u('Crear memorándum') + ' (Create memo) asks for confirmation and saves.')}
<p>The memo <b>number</b> (for example <i>DPSS1-2027-0001</i>) is assigned by the application when saving: the next one of the <b>folios' year</b>, so a memo holds folios of a single year.
The date can be in that year or in <b>December of the previous one</b>: in December 2027 the first 2028 memos can already be made (2028 folios → DPSS1-2028-0001).
After saving, the memo detail page opens.</p>
<h2>The memo detail page</h2>
{fig('m02-memo-detalle.png', 'Detail of a memo pending delivery')}
{leyenda(u('Memorándum PDF') + ': the document to print and sign, with its folio ranges.',
         u('Editar folios') + ' (Edit folios): adds or removes folios from the memo. If the memo has already been delivered, its delivery is adjusted too: an added folio becomes delivered and a removed one becomes available again.',
         '<b>Entregar este memo</b> (Deliver this memo): type the date and who receives, then click ' + u('Registrar entrega') + '. <b>All</b> the memo’s reserved folios are delivered (see the next section).')}
{caja('aviso', 'A returned folio cannot be removed', 'If the memo has already been delivered, a folio the center has already returned cannot be removed.')}
{caja('nota', 'Voiding a memo', 'An administrator does it, and only if none of its folios has been delivered. Its folios become available again, but the number stays used forever.')}
"""))

    s.append(('8', 'Recording a delivery', f"""
<p>A <b>delivery</b> (<i>entrega</i>) happens when folios are handed to a health center. In the side menu go to
<b>Entregas</b>: you will see the history and, at the top right, the {u('Nueva Entrega')} (New delivery) button. The first field,
<b>Memorándum</b>, decides how the delivery is made.</p>
<h2>With a memo (folios from 2027 onward)</h2>
{fig('m03-entrega-memo.png', 'New delivery with a memo selected')}
{leyenda('<b>Memorándum:</b> choose one of the memos pending delivery.',
         'The <b>Centro de Salud</b> is locked: it is the memo’s center.',
         'The notice reminds you that the memo’s reserved folios are delivered. To change them, use the <b>edite el memo</b> (edit the memo) link.',
         'The rows show the memo’s ranges and cannot be changed here.')}
<p>Fill in <b>Fecha de Entrega</b> (delivery date) and <b>Recibido por</b> (received by) and click {u('Registrar Entrega')}. It is the same as the
<b>Entregar este memo</b> card on the memo detail page: a memo is always delivered <b>complete</b> and only once.</p>
<h2>Without a memo (folios from 2026 and earlier)</h2>
{fig('08-entrega-nueva.png', 'New delivery without a memo, with one row of 20 folios')}
{leyenda('<b>Fecha de Entrega</b> (delivery date) in dd/mm/yyyy format. Clicking the field opens a calendar. It cannot be later than today.',
         '<b>Centro de Salud</b> (health center) that receives the folios.',
         '<b>Recibido por</b> (received by): the name of the person at the center who receives them. Required.',
         '<b>Memorándum:</b> leave it on <i>“Sin memorándum (folios de 2026 y anteriores)”</i> (no memo).',
         '<b>Sugerido para este centro</b> (suggested for this center; see below).',
         'Each <b>row</b> is a range: Tipo, Año, and Desde/Hasta (or the Cantidad, which calculates Hasta). Below it, the row says how many are available; if some folio of the range is not, it names it and only the valid ones are delivered.',
         '<b>Totals</b> per type and overall. With ' + u('Agregar renglón') + ' (Add row) you deliver another type or range in the same delivery.',
         u('Registrar Entrega') + ' (Record delivery) shows a summary to confirm and saves.')}
{pasos('Click ' + u('Nueva Entrega') + '.',
       'Leave <b>Memorándum</b> on “Sin memorándum”, check the date and choose the <b>Centro de Salud</b>.',
       'Type who <b>receives</b> the folios.',
       'In the row choose <b>Tipo</b> and <b>Año</b> and type <b>Desde</b> and <b>Hasta</b> (or the <b>Cantidad</b>).',
       'Check the row message and the <b>totals</b>.',
       'Click ' + u('Registrar Entrega') + ' and confirm.')}
<h2>Help: the suggested quantity</h2>
<p>When you choose the center, a box <b>“Sugerido para este centro”</b> (suggested for this center) appears. It calculates how many folios of each
type it makes sense to deliver, based on how many the center uses (its returns over the last months) and how many it still has pending or reserved. If the
suggestion is above zero, a <b>Usar sugerido</b> (Use suggested) button appears and builds the rows with that quantity. It is only a guide: you can
deliver more or fewer.</p>
<h2>After recording: the delivery slip</h2>
<p>When saved, the application opens the <b>delivery detail page</b> with a green notice, for example <i>“1 entrega registrada con 20 folios”</i> (1 delivery recorded with 20 folios).</p>
{fig('09-entrega-detalle.png', 'Detail of the delivery just recorded')}
{leyenda(u('Conduce de entrega') + ' (delivery slip) downloads the PDF to print.')}
{fig('m04-conduce.png', 'The delivery slip (conduce de entrega) as a PDF', chica=True)}
<p>The slip shows the certificate type checked, the year, the date, the receiving center, the delivered ranges with their total
and the signatures: <b>Entregado por</b> (delivered by: you) and <b>Recibido por</b> (received by), with their ID number (<i>cédula</i>). Print it and have the
recipient sign it. You can download it again at any time from the delivery detail page.</p>
{caja('consejo', 'Correcting a delivery', 'If you made a mistake (date, center or who received), open the delivery and click ' + u('Editar') + ' (Edit). In a delivery with a memo the folios are always the memo’s: to change them, edit the memo. The center of a delivery with a memo cannot be changed.')}
{caja('aviso', 'If you see no folios', 'Folios from 2027 onward cannot be delivered without a memo: create one first in <b>Memorándums</b>. If folios from earlier years do not appear, none of that type are available (or their arrival has not been recorded yet): tell an administrator.')}
"""))

    s.append(('9', 'Recording a return', f"""
<p>A <b>return</b> (<i>devolución</i>) happens when a center sends back folios that had been delivered to it (for example, used ones). In the menu, go to
<b>Devoluciones</b> and click {u('Nueva Devolución')} (New return).</p>
{fig('10-devolucion-nueva.png', 'The “Nueva Devolución de Folios” form')}
{leyenda('<b>Centro de Salud</b> that is returning.', '<b>Tipo de certificado.</b> Only the folios <b>pending return</b> for that center and type are listed.',
         '<b>Folios:</b> click one; <b>Shift</b> + click selects a stretch and <b>Ctrl/Cmd</b> + click adds a single one. The counter and summary update.',
         '<b>Fecha de Devolución</b> (return date; dd/mm/yyyy, not later than today).',
         '<b>Folios en blanco</b> (blank folios; optional box, see below).',
         u('Registrar Devolución') + ' (Record return) saves.')}
{pasos('Choose the <b>Centro de Salud</b> and the <b>Tipo de certificado</b>.',
       'In the list, select the folios the center is returning.',
       'Confirm the <b>date</b>.',
       'Click ' + u('Registrar Devolución') + '.')}
<h2>Folios returned blank</h2>
<p>Sometimes a center returns folios that were <b>never used</b>. If you tick the box {u('Folios en blanco (sin llenar): liberar para reasignar')}
(<i>Blank folios: release for reassignment</i>), those folios are <b>not recorded as a return</b>: the delivery is released and the folio becomes
<b>Disponible</b> again so it can be assigned to another center. The history stays in the audit log.</p>
{caja('aviso', 'Tick “blank” only if it is true', 'A normal return says the center used the folio; a blank return leaves it as if it had never left. If in doubt, leave the box unticked and ask your supervisor.')}
{caja('consejo', 'If the list is empty', 'The message “No hay folios pendientes de devolución para este centro” (no folios pending return for this center) means that center has no delivered folios of that type left to return.')}
"""))

    s.append(('10', 'Health centers', f"""
<p>The <b>Centros</b> (Centers) section lists the health centers with their contact details and status. Use it to check which center each folio
belongs to and how its consumption is going.</p>
{fig('11-centros.png', 'List of health centers')}
<p>Click a center’s name to open its page:</p>
{fig('12-centro-detalle.png', 'A center’s page with its suggested quantity and its folios')}
<ul>
<li><b>Información del Centro</b> (center information): name, phone, address and status.</li>
<li><b>Sugerido por tipo de certificado</b> (suggested by certificate type): monthly consumption, pending at the center, target stock, suggested quantity to deliver and folios available in storage.</li>
<li><b>Tabs:</b> {u('Pendientes')} (still at the center, with how many days they have been there), {u('Todos Entregados')} (everything delivered) and {u('Devueltos')} (what was returned).</li>
<li>The {u('Excel')} and {u('PDF')} buttons at the top export the whole page; the active tab can be exported on its own if you choose it.</li>
</ul>
{caja('nota', 'Center data', 'Creating, editing or deactivating centers and setting their target stock is done by an administrator.')}
"""))

    s.append(('11', 'Reports', f"""
<p>The <b>Reportes</b> (Reports) section is the place to answer questions such as “which folios does Hospital Central have?” or “how many were delivered this year?”.</p>
{fig('13-reportes.png', 'Reports: filters, totals and folio detail')}
{leyenda('Downloads the filtered report as ' + u('Excel') + '.', 'Downloads the filtered report as ' + u('PDF') + ' (up to 5,000 folios).')}
<p>Choose the filters (<b>Año</b> year, <b>Tipo Certificado</b> certificate type, <b>Centro</b> center, <b>Estado</b> status) and click {u('Filtrar')}. The four colored
cards are recalculated with the same filter: total, available, delivered and returned. The <b>Detalle de Folios</b> (folio detail) table also lets you search within the results
using the “Buscar en tabla” (search in table) field.</p>
<p>Unlike the Folios list, here you can filter by <b>Centro</b>, and each row shows delivery and return dates and who recorded them.</p>
"""))

    s.append(('12', 'Statuses and marks: quick guide', f"""
{tabla(['Status', 'Means', 'How a folio gets there'], [
    [estado('b-disp', 'Disponible') + '<br>Available', 'The folio is in storage and can be delivered.', 'Recorded by the administrator when folios arrive; or a “blank” return.'],
    [estado('b-res', 'Reservado') + '<br>Reserved', 'Set aside for a center in a memo (folios from 2027 onward). Not counted as available.', 'A <b>delivery memo</b>.'],
    [estado('b-ent', 'Entregado') + '<br>Delivered', 'The folio is at a health center.', 'A <b>delivery</b> (from 2027, the one of its memo).'],
    [estado('b-dev', 'Devuelto') + '<br>Returned', 'The center sent it back.', 'A <b>return</b>.'],
    [estado('b-perd', 'Perdido') + '<br>Lost', 'It went missing.', '<b>Marcar como perdido</b> on the detail page (reversible).'],
    [estado('b-nulo', 'Nulo') + '<br>Void', 'The form is cancelled.', '<b>Nulo</b> box when updating the status.']])}
{tabla(['Mark', 'Means'], [
    ['<b>Digitado</b> (keyed in)', 'The folio has already been transcribed into the official record. Independent of the status.'],
    ['<b>Escaneado</b> (scanned)', 'The folio’s scanned image already exists (an administrator uploads it). Independent of the status.']])}
<h2>What to do in each situation</h2>
{tabla(['If you need to…', 'Do this'], [
    ['Reserve folios from 2027 onward for a center', 'Memorándums → ' + u('Nuevo memorándum')],
    ['Deliver a memo', 'Memo detail → <b>Entregar este memo</b>, or Entregas → ' + u('Nueva Entrega') + ' → Memorándum'],
    ['Deliver folios from 2026 or earlier', 'Entregas → ' + u('Nueva Entrega') + ' (no memo)'],
    ['Print a delivery’s slip', 'Delivery detail → ' + u('Conduce de entrega')],
    ['Record what a center returns', 'Devoluciones → ' + u('Nueva Devolución')],
    ['Find out where a folio is', 'Folios → ' + u('Buscar Folio') + ' → open the detail'],
    ['See what is pending keying-in or scanning', 'Folios → Estado, Digitado = No, Escaneado = No'],
    ['A list to print or send', 'Folios or Reportes → ' + u('PDF') + ' / ' + u('Excel')],
    ['Move a folio between centers', 'Folio detail → ' + u('Transferir')],
    ['Correct a wrong delivery', 'Delivery detail → ' + u('Editar') + ' (the folios of a delivery with a memo are changed by editing the memo)'],
    ['Report a missing folio', 'Folio detail → ' + u('Marcar como perdido')]])}
"""))

    s.append(('13', 'FAQ and good practices', f"""
<h2>Common problems</h2>
{tabla(['What you see', 'What it means / what to do'], [
    ['“Usuario o contraseña incorrectos” (wrong username or password)', 'Check capital letters and use the eye in the password field. If it persists, ask an administrator to reset it.'],
    ['“Su cuenta no está activa” (your account is not active)', 'An administrator must approve or activate your account.'],
    ['“La fecha no puede ser posterior a hoy” (the date cannot be later than today)', 'Delivery and return dates cannot be in the future. Use dd/mm/yyyy.'],
    ['No folios appear after choosing the type', 'There are no available (delivery) or pending (return) folios of that type / center.'],
    ['I cannot deliver 2027 folios', 'From 2027 they are delivered only with a memo: create it in Memorándums and choose it in the Memorándum field of Nueva entrega.'],
    ['The page looks odd after an update', 'Press Ctrl + F5 (Cmd + Shift + R on Mac) to reload without the cache.'],
    ['Access denied to a section', 'You do not have permission for that function. Ask an administrator if you need it.'],
    ['The session closed by itself', 'Normal after 8 hours, or if an administrator deactivated your account. Sign in again.']])}
<h2>Good practices</h2>
<ul>
<li><b>Record things when they happen.</b> A delivery or return recorded the same day avoids confusion and mismatched counts.</li>
<li><b>Check the summary</b> (first folio, last folio and quantity) before clicking the save button.</li>
<li><b>Fill in “Recibido por” carefully.</b> It is the only proof of who received the folios at the center.</li>
<li><b>Use folio comments</b> to leave the context of an unusual situation (for example, why one was lost).</li>
<li><b>Do not share your username.</b> Everything you do is recorded under your name.</li>
<li><b>Sign out</b> on shared computers.</li>
<li>When in doubt, <b>ask before voiding</b>: corrections can be made, but a void folio or a “blank” return changes the totals.</li>
</ul>
<h2>Glossary</h2>
{tabla(['Term', 'Meaning'], [
    ['Folio', 'The individual printed serial number of a certificate form.'],
    ['Range (<i>rango</i>)', 'A group of consecutive folios that arrive together (for example, 1000 to 1199).'],
    ['Reception (<i>recepción</i>)', 'Recording the arrival of a new range of folios (done by an administrator).'],
    ['Delivery memo (<i>memorándum de entrega</i>)', 'A numbered document (for example DPSS1-2027-0001) that reserves folios for a center before delivering them. Required from the 2027 folios onward.'],
    ['Reserved (<i>reservado</i>)', 'Status of a folio that is in a memo not yet delivered.'],
    ['Delivery (<i>entrega</i>)', 'Folios going out to a health center.'],
    ['Delivery slip (<i>conduce de entrega</i>)', 'PDF of a delivery with its ranges and the signatures of who delivers and who receives.'],
    ['Return (<i>devolución</i>)', 'Folios coming back from a health center.'],
    ['Target stock (<i>existencia objetivo</i>)', 'The number of folios the center should always have on hand.'],
    ['Suggested (<i>sugerido</i>)', 'The folios still missing to reach the target stock.'],
    ['Audit log (<i>auditoría</i>)', 'The history of who did what and when, reviewed by administrators.']])}
"""))
    return s


TEXTOS = {
    'es': dict(
        titulo='Guía del Operador', sub='Cómo registrar, consultar y exportar folios paso a paso',
        marca='Gestión de Folios · Dirección Provincial de Salud Santiago 1', docname='Guía del Operador — Gestión de Folios',
        indice='Contenido', insignia='Para usuarios con rol Operador', pie=f'Versión de la aplicación {VERSION}',
        contenido=contenido_es, salida='Guia_Operador_ES.pdf', html_lang='es'),
    'en': dict(
        titulo='Operator User Guide', sub='How to record, look up and export folios, step by step',
        marca='Folio Management · Santiago 1 Provincial Health Directorate', docname='Operator User Guide — Folio Management',
        indice='Contents', insignia='For users with the Operator role', pie=f'Application version {VERSION}',
        contenido=contenido_en, salida='Operator_User_Guide_EN.pdf', html_lang='en'),
}


def construir(idioma, textos=None):
    t = (textos or TEXTOS)[idioma]
    hoy = date.today()
    fecha = (f'{hoy.day} de {MESES["es"][hoy.month - 1]} de {hoy.year}' if idioma == 'es'
             else f'{MESES["en"][hoy.month - 1]} {hoy.day}, {hoy.year}')
    secciones = t['contenido']()
    toc = ''.join(f'<a href="#s{n}"><span class="n">{n}</span>{escape(titulo)}</a>' for n, titulo, _ in secciones)
    cuerpo = ''.join(f'<h1 id="s{n}">{n}. {escape(titulo)}</h1>{html}' for n, titulo, html in secciones)
    doc = f"""<!DOCTYPE html><html lang="{t['html_lang']}"><head><meta charset="utf-8">
<title>{escape(t['docname'])}</title><style>{CSS % {'fuentes': FUENTES_CSS}}</style></head><body>
<span class="titulo-doc">{escape(t['docname'])}</span>
<section class="portada">
  <div class="marca">{escape(t['marca'])}</div>
  <div class="titulo">{escape(t['titulo'])}</div>
  <div class="sub">{escape(t['sub'])}</div>
  <div class="insignia">{escape(t['insignia'])}</div>
  <div class="pie">{escape(t['pie'])} · {fecha}</div>
</section>
<nav class="toc"><h2>{escape(t['indice'])}</h2>{toc}</nav>
{cuerpo}
</body></html>"""
    destino = os.path.join(AQUI, t['salida'])
    HTML(string=doc, base_url=RAIZ).write_pdf(destino)
    print(f'  ✓ {destino}  ({os.path.getsize(destino) // 1024} KB)')


if __name__ == '__main__':
    pedidos = sys.argv[1:] or ['es', 'en']
    for i in pedidos:
        construir(i)
