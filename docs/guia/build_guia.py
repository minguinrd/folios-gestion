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
table { width: 100%%; border-collapse: collapse; margin: .7em 0 1em; font-size: 9.5pt; }
tr { break-inside: avoid; }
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
.b-vacio { background: #f8f9fa; color: #000; border: 1px solid #cbd5e1; }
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
    ['Consultar el dashboard, los folios y los reportes<br>Crear <b>memorándums de entrega</b><br>Registrar <b>entregas</b> y <b>devoluciones</b> e imprimir el conduce de entrega<br>Marcar folios devueltos como digitados o nulos y dejar comentarios<br>Exportar listas y reportes a Excel y PDF',
     'Registrar la recepción de nuevos rangos de folios<br>Transferir un folio entre centros, marcarlo como perdido o anular una entrega o devolución<br>Crear o desactivar usuarios, centros y tipos de certificado<br>Subir escaneos, importar archivos Excel, ver la auditoría<br>Restablecer contraseñas']]) }
<p>Un administrador puede concederle a usted alguna de esas funciones sin cambiarle el rol, por ejemplo consultar <b>Centros</b> (sección 10) o capturar <b>BIRMM</b>.
En ese caso la sección aparece en su menú.</p>
{caja('nota', 'Idioma de la pantalla', 'La aplicación se muestra en español. Los nombres de botones y campos que aparecen en esta guía con este formato, como ' + u('Registrar entrega') + ', son exactamente los que verá en pantalla.')}
"""))

    s.append(('2', 'Entrar y salir', f"""
<p>Abra la dirección de la aplicación en su navegador (se la da su administrador). Verá la pantalla de inicio de sesión.</p>
{fig('01-login.png', 'Pantalla de inicio de sesión')}
{leyenda('Escriba su <b>Usuario</b> (no distingue entre mayúsculas y minúsculas del nombre que le asignaron).',
         'Escriba su <b>Contraseña</b>. El botón con el ojo permite verla mientras escribe, para comprobar que no hay errores.',
         'Pulse ' + u('Iniciar sesión') + ' (o la tecla Enter).')}
{caja('consejo', 'Si no tiene cuenta', 'El enlace ' + u('Crear una cuenta') + ' registra una solicitud. Un administrador debe aprobarla antes de que pueda entrar; hasta entonces verá un aviso de cuenta no activa.')}
{caja('aviso', 'Contraseña olvidada', 'Pida a un administrador que se la restablezca y, al entrar, cámbiela por una suya en <b>Mi perfil</b> (sección 3). Tras demasiados intentos fallidos seguidos (más de 10 en un minuto) el sistema le pedirá esperar un poco.')}
<h2>Cerrar sesión</h2>
<p>Al terminar, pulse {u('Salir')} en la esquina superior derecha. Por seguridad la sesión también se cierra sola
después de <b>8 horas</b>; si ocurre, solo vuelva a iniciar sesión. En un equipo compartido, <b>siempre</b> cierre la sesión al terminar.</p>
"""))

    s.append(('3', 'Conocer la pantalla principal', f"""
<p>Al entrar llega al <b>Dashboard</b>: un resumen del estado de los folios. Arriba puede filtrarlo por
<b>Año</b> (empieza en el año en curso), <b>Tipo de certificado</b> y <b>Centro de salud</b>.</p>
{fig('02-dashboard.png', 'Dashboard con el menú lateral y las tarjetas de resumen')}
{leyenda('<b>Menú lateral.</b> Aquí cambia de pantalla: ' + ', '.join(u(x) for x in ['Dashboard', 'Devoluciones', 'Memorándums', 'Entregas', 'Estados', 'Reportes']) + ' (Estados es la lista de folios). La pantalla donde está se resalta. Los ítems van agrupados en secciones (como <b>Operación</b>) que se abren y cierran con un clic en su título, como un acordeón; al entrar queda abierta la sección donde está. Con el botón de las tres rayas (arriba a la izquierda) oculta o muestra el menú.',
         '<b>Tarjetas de resumen.</b> Total de folios, digitados, escaneados, nulos, reservados, entregados y devueltos de los filtros elegidos. Si hace clic en una tarjeta se abre su desglose por tipo de certificado.',
         '<b>Usuarios en línea.</b> Cuántas personas están usando la aplicación en este momento (se actualiza solo cada 30 segundos).',
         '<b>Tema claro / oscuro.</b> Cambia los colores de la pantalla; la aplicación recuerda su elección.')}
<p>El recuadro <b>Folios disponibles</b> muestra, por cada tipo de certificado, el <b>siguiente folio</b> por entregar y cuántos quedan.
Debajo de las tarjetas, la gráfica <b>Tendencia mensual</b> cambia entre entregas y devoluciones con sus dos botones, y siguen las listas de
<b>Últimas entregas</b> y <b>Últimas devoluciones</b>.</p>
<h2>La barra superior</h2>
{fig('03-barra-superior.png', 'Barra superior de la aplicación')}
{leyenda('Personas conectadas ahora. Pase el mouse (o toque) para ver quiénes son, con su foto.', 'Botón de tema claro / oscuro.',
         'Su nombre de usuario, con su foto si la puso: abre <b>Mi perfil</b>.',
         'Cierra su sesión.')}
<h2>Mi perfil: su foto, su nombre y su contraseña</h2>
{fig('15-perfil.png', 'Pantalla “Mi perfil”', chica=True)}
{leyenda('<b>Foto de perfil</b> (opcional): elija una imagen PNG, JPG o WEBP. Se recorta al centro y se reduce sola. Los demás usuarios la ven cuando usted está en línea.',
         '<b>Nombre completo.</b>',
         u('Guardar') + ' aplica la foto y el nombre. Con ' + u('Quitar foto') + ' vuelve al ícono.',
         'Para cambiar la <b>contraseña</b>, escriba primero la actual y luego la nueva dos veces (al menos 6 caracteres).',
         u('Cambiar contraseña') + ' la guarda. Desde la próxima entrada use la nueva.')}
<p>Su usuario, su email y su rol se muestran, pero solo los cambia un administrador.</p>
{caja('consejo', 'Instalar como aplicación', 'Si en la barra aparece el botón ' + u('Instalar app') + ' (en Android con conexión segura, o con instrucciones en iPhone/iPad), puede instalarla en el celular y abrirla como cualquier otra aplicación.')}
"""))

    s.append(('4', 'Estados: buscar, filtrar y exportar folios', f"""
<p>La sección <b>Estados</b> es el inventario completo de folios. Aquí encuentra cualquiera y ve en qué situación está.</p>
{fig('04-folios-lista.png', 'Lista de folios con sus filtros')}
{leyenda('<b>Estado:</b> Disponible, Reservado, Entregado, Devuelto, Devuelto vacío, Perdido o Nulo.',
         '<b>Digitado</b> (y <b>Escaneado</b>, debajo): ' + u('Sí') + ' o ' + u('No') + ' para ver solo los folios con o sin esa marca.',
         '<b>Buscar folio:</b> escriba parte del número (por ejemplo <i>10</i> muestra 1000, 1010, 1100…).',
         'Botones ' + u('Excel') + ' y ' + u('PDF') + ': descargan <b>exactamente lo que está filtrando</b>.',
         'Número del folio: púlselo para abrir su detalle (igual que el ícono del ojo). La tabla muestra 25 folios por página.',
         'Botones de la fila. En los folios <b>devueltos</b> hay dos más: teclado (Digitado) y círculo con raya (Nulo); ver la sección 6.')}
<p>Después de elegir los filtros pulse {u('Filtrar')}; {u('Limpiar')} los quita. También puede filtrar por <b>Año</b>, <b>Tipo certificado</b> y
<b>Centro de salud</b>, y todos se <b>combinan</b>.</p>
{caja('nota', 'El año en curso, por defecto', 'Los listados de la aplicación abren con los folios del <b>año en curso</b>, incluso al buscar un número. Para ver otro año elíjalo en <b>Año</b>, o elija <b>Todos</b>.')}
<p>Un ejemplo útil:</p>
{fig('05-folios-filtrados.png', 'Folios devueltos, sin digitar y sin escanear: el trabajo pendiente', chica=True)}
{leyenda('Estado: <b>Devuelto</b>.', 'Digitado: <b>No</b>.', 'Escaneado: <b>No</b>.')}
<p>Esta combinación muestra los folios que ya regresaron de los centros y que faltan por digitar y escanear.</p>
{caja('aviso', 'Qué incluyen los filtros', 'El filtro Estado = ' + u('Nulo') + ' muestra los folios anulados. Los demás estados no incluyen folios nulos. Los filtros Digitado y Escaneado, en cambio, no excluyen nulos por sí solos: combínelos con Estado si lo necesita.')}
<h2>Exportar a Excel o PDF</h2>
<p>Los botones {u('Excel')} y {u('PDF')} de la esquina superior derecha generan un archivo con los folios que coinciden con sus filtros:</p>
<ul>
<li><b>Excel</b>: sin límite práctico de filas; ideal para análisis.</li>
<li><b>PDF</b>: para imprimir o enviar; admite hasta <b>5 000 folios</b>. Si hay más, el sistema se lo indica y le sugiere aplicar más filtros o usar Excel.</li>
</ul>
<p>Ambos incluyen centro, estado, fechas de entrega y devolución, quién registró cada paso y el memorándum.</p>
"""))

    s.append(('5', 'El detalle de un folio', f"""
<p>Pulse el número de un folio (o el ícono del ojo) para ver todo sobre él.</p>
{fig('06-folio-detalle.png', 'Detalle de un folio entregado')}
<p>La pantalla se divide en:</p>
<ul>
<li><b>Información del folio:</b> número, tipo de certificado, año, estado, las marcas Digitado, Escaneado y Nulo y, si lo tiene, su memorándum.</li>
<li><b>Entrega</b> / <b>Devolución:</b> centro, fecha y quién la registró (aparece cada una cuando existe). Si el folio se devolvió vacío alguna vez, también se ven sus entregas anteriores.</li>
<li><b>Comentarios:</b> notas del equipo sobre este folio. Escriba el texto y pulse {u('Añadir comentario')}; queda con su nombre y la fecha.</li>
</ul>
<p>El botón {u('Volver')} regresa a la lista.</p>
<h2>Transferencias entre centros</h2>
<p>Un folio entregado puede pasar de un centro a otro sin devolverse. Lo hace un administrador, igual que marcar un folio como <b>perdido</b> o recuperarlo.
Usted puede consultar todas las transferencias (de dónde, a dónde, cuándo, quién y por qué) con el botón {u('Transferencias')} de la lista de Estados.</p>
{caja('consejo', 'Si un folio se extravió o cambió de centro', 'Deje un <b>comentario</b> en su detalle con lo que sabe y avise a un administrador para que lo registre.')}
"""))

    s.append(('6', 'Marcar folios digitados o nulos', f"""
<p>Las marcas <b>Digitado</b> y <b>Nulo</b> se ponen desde la lista de <b>Estados</b>, y solo en folios <b>devueltos</b>.</p>
<h2>Un folio</h2>
<p>En la fila del folio pulse el botón del <b>teclado</b> (Digitado) o el del <b>círculo con raya</b> (Nulo) y confirme. El botón relleno indica que la marca está puesta;
púlselo otra vez para quitarla. Al marcar un nulo puede escribir un comentario con el motivo, que queda en el detalle del folio.</p>
<h2>Varios folios a la vez</h2>
<p>El botón {u('Marcar digitados')}, junto a los filtros, abre una lista de los folios devueltos que faltan por digitar:</p>
{fig('07-marcar-digitados.png', 'Ventana “Marcar digitados” con tres folios elegidos')}
{leyenda('Acote la lista por <b>Centro de salud</b>, <b>Tipo certificado</b> y <b>Año</b>.',
         'Marque los folios ya digitados, o ' + u('Seleccionar todos') + '. Arriba a la derecha se ve cuántos lleva.',
         u('Marcar digitados') + ' los guarda.')}
<p>La marca <b>Escaneado</b> no se pone a mano: aparece cuando se sube la imagen del folio, tarea de un administrador.</p>
{caja('aviso', 'Use “Nulo” con cuidado', 'Un folio nulo deja de contar como entregado o devuelto en el dashboard y los reportes. Márquelo solo cuando el formulario esté realmente anulado, y desmárquelo si fue un error.')}
{caja('nota', 'Todo queda registrado', 'Cada cambio se guarda en la auditoría con su usuario, la fecha y los valores anteriores. Si se equivoca, simplemente corrija; nada se pierde.')}
"""))

    s.append(('7', 'Memorándums de entrega', f"""
<p>Desde los folios del año <b>2027</b>, una entrega empieza por un <b>memorándum de entrega</b>: un documento numerado que
<b>reserva</b> folios para un centro de salud. Mientras el memorándum no se entregue, sus folios quedan {estado('b-res', 'Reservado')}:
apartados para ese centro y fuera de los disponibles. Entre a <b>Memorándums</b> en el menú lateral y pulse {u('Nuevo memorándum')}.</p>
{fig('m01-memo-nuevo.png', 'Formulario “Nuevo memorándum de entrega”')}
{leyenda('<b>Centro de salud</b> al que se reservan los folios. Un memorándum es para <b>un solo</b> centro.',
         '<b>Tipo</b> y <b>Año</b> de los folios de este renglón. Para otro tipo u otro rango pulse ' + u('Agregar renglón') + '.',
         '<b>Cantidad:</b> calcula <b>Hasta</b> a partir de <b>Desde</b>, que propone el primer folio libre. También puede escribir Desde y Hasta.',
         'El renglón le dice cuántos folios del rango están libres (por ejemplo <i>«25 de 25 disponibles»</i>). Si el rango tiene huecos, se divide solo en varios renglones con los folios libres.',
         u('Crear memorándum') + ' pide confirmación y guarda.')}
<p>El <b>número</b> del memorándum (por ejemplo <i>DPSS1-2027-0001</i>) lo asigna la aplicación al guardar: es el siguiente del <b>año de los folios</b>, por eso un memorándum lleva folios de un solo año.
La fecha puede ser de ese año o de <b>diciembre del anterior</b>: en diciembre de 2027 ya se pueden hacer los primeros de 2028 (folios de 2028 → DPSS1-2028-0001).
Al guardar se abre el detalle del memorándum.</p>
<p>En el listado, un memorándum está <b>Vigente</b> (pendiente de entregar), <b>Entregado</b> o <b>Anulado</b>; puede filtrar por ese estado, por número y por centro.</p>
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
<b>Entregas</b>: verá el historial y, arriba a la derecha, el botón {u('Nueva entrega')}. El primer campo, <b>Memorándum</b>,
decide cómo se hace la entrega.</p>
<h2>Con memorándum (folios de 2027 en adelante)</h2>
{fig('m03-entrega-memo.png', 'Nueva entrega con un memorándum elegido')}
{leyenda('<b>Memorándum:</b> elija uno de los memorándums pendientes de entrega.',
         'El <b>Centro de salud</b> queda fijo: es el del memorándum.',
         'El aviso recuerda que se entregan los folios reservados del memorándum. Para cambiarlos, use el enlace <b>edite el memo</b>.',
         'Los renglones muestran los rangos del memorándum y no se pueden cambiar aquí.')}
<p>Complete la <b>Fecha de entrega</b> y <b>Recibido por</b> y pulse {u('Registrar entrega')}. Es lo mismo que la tarjeta
<b>Entregar este memo</b> del detalle del memorándum: un memorándum se entrega siempre <b>completo</b> y una sola vez.</p>
<h2>Sin memorándum (folios de 2026 y anteriores)</h2>
{fig('08-entrega-nueva.png', 'Nueva entrega sin memorándum, con un renglón de 20 folios')}
{leyenda('<b>Fecha de entrega</b> en formato dd/mm/aaaa. Al pulsar el campo se abre un calendario. No puede ser posterior a hoy.',
         '<b>Centro de salud</b> que recibe los folios.',
         '<b>Recibido por:</b> nombre de la persona del centro que los recibe. Es obligatorio.',
         '<b>Memorándum:</b> déjelo en <i>«Sin memorándum (folios de 2026 y anteriores)»</i>.',
         '<b>Sugerido para este centro</b> (ver abajo).',
         'Cada <b>renglón</b> es un rango: Tipo, Año, y Desde/Hasta (o la Cantidad, que calcula Hasta). Debajo dice cuántos están disponibles; si el rango tiene folios no disponibles, al salir del renglón se divide en varios, uno por cada tramo continuo de folios disponibles.',
         '<b>Totales</b> por tipo y total de folios. Con ' + u('Agregar renglón') + ' entrega otro tipo u otro rango en la misma entrega.',
         u('Registrar entrega') + ' muestra un resumen para confirmar y guarda.')}
{pasos('Pulse ' + u('Nueva entrega') + '.',
       'Deje <b>Memorándum</b> en «Sin memorándum», revise la fecha y elija el <b>Centro de salud</b>.',
       'Escriba quién <b>recibe</b> los folios.',
       'En el renglón elija <b>Tipo</b> y <b>Año</b> y escriba <b>Desde</b> y <b>Hasta</b> (o la <b>Cantidad</b>).',
       'Verifique el mensaje del renglón y los <b>totales</b>.',
       'Pulse ' + u('Registrar entrega') + ' y confirme.')}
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
{caja('consejo', 'Corregir una entrega', 'Si cometió un error (fecha, centro, quién recibió o los folios), abra la entrega y pulse ' + u('Editar') + '. Un folio ya devuelto no se puede quitar. En una entrega con memorándum los folios son siempre los del memorándum: para cambiarlos, edite el memorándum. El centro de una entrega con memorándum no se cambia. Si la entrega completa fue un error, pida a un administrador que la anule.')}
{caja('aviso', 'Si no ve folios', 'Los folios de 2027 en adelante no se pueden entregar sin memorándum: créelo primero en <b>Memorándums</b>. Si no aparecen folios de años anteriores, no quedan disponibles de ese tipo (o aún no se registró su recepción): avise a un administrador.')}
"""))

    s.append(('9', 'Registrar una devolución', f"""
<p>Una <b>devolución</b> ocurre cuando un centro devuelve folios que le habían entregado (por ejemplo, ya usados). En el menú, entre a
<b>Devoluciones</b> y pulse {u('Nueva devolución')}.</p>
{fig('10-devolucion-nueva.png', 'Formulario “Nueva devolución de folios”, con un renglón de 5 folios')}
{leyenda('<b>Centro de salud</b> que devuelve. Al elegirlo aparece el recuadro <b>Pendientes de devolución en este centro</b>, con los rangos que todavía tiene.',
         '<b>Fecha de devolución</b> (dd/mm/aaaa, no posterior a hoy).',
         '<b>Folios en blanco</b> (casilla opcional, ver abajo).',
         'Cada <b>renglón</b> es un rango: Tipo, Año, Desde y Hasta.',
         'El renglón dice cuántos de esos folios están pendientes en el centro. Si el rango tiene folios que no lo están, se divide solo en varios renglones.',
         u('Registrar devolución') + ' muestra un resumen para confirmar y guarda.')}
{pasos('Elija el <b>Centro de salud</b> y confirme la <b>fecha</b>.',
       'En el renglón elija <b>Tipo</b> y <b>Año</b> y escriba <b>Desde</b> y <b>Hasta</b>. Con ' + u('Agregar renglón') + ' añade otro rango u otro tipo.',
       'Verifique el mensaje de cada renglón y el <b>total</b>.',
       'Pulse ' + u('Registrar devolución') + ' y confirme.')}
<h2>Folios devueltos en blanco</h2>
<p>A veces un centro devuelve folios que <b>nunca se usaron</b>. Marque la casilla {u('Folios en blanco (sin llenar): devolver vacíos para reasignar')}: esos folios
quedan como {estado('b-vacio', 'Devuelto vacío')}, cuentan como disponibles y se pueden entregar a otro centro. La entrega anterior se conserva en el detalle del folio.</p>
<p>Para volver a entregarlos escriba su número en un renglón propio: la aplicación no los propone sola ni los mezcla con folios que nunca salieron. Los de 2027 en adelante
necesitan un memorándum nuevo.</p>
{caja('aviso', 'Marque “en blanco” solo si es cierto', 'Una devolución normal indica que el centro usó el folio; una en blanco lo deja listo para entregarse otra vez. La casilla vale para <b>todos</b> los renglones: si el centro trae usados y vacíos, registre dos devoluciones.')}
{caja('consejo', 'Corregir una devolución', 'Abra la devolución y pulse ' + u('Editar') + ' para cambiar la fecha o los folios. Si toda la devolución fue un error, pida a un administrador que la anule.')}
"""))

    s.append(('10', 'Centros de salud', f"""
{caja('nota', 'Necesita permiso', 'Los operadores no ven <b>Centros</b> en el menú hasta que un administrador les concede el permiso <i>«Ver centros, su detalle y exportaciones»</i>. Es solo de consulta.')}
<p>La sección <b>Centros</b> lista los centros de salud con sus datos de contacto, su última entrega, su última devolución y su estado.</p>
{fig('11-centros.png', 'Lista de centros de salud')}
<p>Pulse el nombre de un centro para abrir su ficha:</p>
{fig('12-centro-detalle.png', 'Ficha de un centro con su sugerido y sus folios')}
{leyenda('<b>Año</b> de los folios (el del certificado, no el de la fecha de entrega). Empieza en el año en curso; con <b>Todos</b> ve todos los años. Si quedan folios pendientes de otros años, un aviso lo dice.',
         '<b>Pestañas:</b> ' + u('Pendientes') + ' (aún en el centro, con los días que llevan allí), ' + u('Todos entregados') + ' y ' + u('Devueltos') + '. El número entre paréntesis sigue al año elegido.',
         u('Excel') + ' y ' + u('PDF') + ' exportan la <b>pestaña abierta</b>, con el año elegido.')}
<p>Arriba están la <b>Información del centro</b> (nombre, teléfono, dirección y estado) y el <b>Sugerido por tipo de certificado</b>: consumo mensual, pendientes en el
centro, reservados en memorándums, existencia objetivo, sugerido a entregar y disponibles en almacén. Este cuadro siempre cuenta todos los años.</p>
{caja('nota', 'Datos de centros', 'Crear, editar o desactivar centros y fijar su existencia objetivo lo hace un administrador.')}
"""))

    s.append(('11', 'Reportes', f"""
<p>La sección <b>Reportes</b> es el lugar para responder preguntas como «¿qué folios tiene el Hospital Central?» o «¿cuántos se entregaron este año?».</p>
{fig('13-reportes.png', 'Reportes: filtros, totales y detalle de folios')}
{leyenda('Descarga el reporte filtrado en ' + u('Excel') + '.', 'Descarga el reporte filtrado en ' + u('PDF') + ' (hasta 5 000 folios).')}
<p>Elija los filtros (<b>Año, Tipo certificado, Centro, Estado</b>) y pulse {u('Filtrar')}. Las tres tarjetas se recalculan con el mismo filtro:
total de folios, entregados y devueltos. La tabla <b>Detalle de folios</b> permite además buscar dentro de los resultados con el campo
«Buscar en tabla».</p>
<p>Cada fila muestra las fechas de entrega y devolución, quién las registró y el memorándum del folio.</p>
"""))

    s.append(('12', 'Estados y marcas: guía rápida', f"""
{tabla(['Estado', 'Significa', 'Cómo se llega'], [
    [estado('b-disp', 'Disponible'), 'El folio está en almacén y se puede entregar.', 'Lo registra el administrador al recibir folios.'],
    [estado('b-res', 'Reservado'), 'Apartado para un centro en un memorándum (folios de 2027 en adelante). No cuenta como disponible.', 'Un <b>Memorándum de entrega</b>.'],
    [estado('b-ent', 'Entregado'), 'El folio está en un centro de salud.', 'Una <b>Entrega</b> (desde 2027, la de su memorándum).'],
    [estado('b-dev', 'Devuelto'), 'El centro lo devolvió.', 'Una <b>Devolución</b>.'],
    [estado('b-vacio', 'Devuelto vacío'), 'El centro lo devolvió sin usar. Cuenta como disponible y se puede entregar a otro centro.', 'Una devolución con la casilla <b>Folios en blanco</b>.'],
    [estado('b-perd', 'Perdido'), 'Se extravió.', 'Lo marca un administrador en el detalle del folio (reversible).'],
    [estado('b-nulo', 'Nulo'), 'Formulario anulado.', 'Botón <b>Nulo</b> de la fila de un folio devuelto.']])}
{tabla(['Marca', 'Significa'], [
    ['<b>Digitado</b>', 'El folio ya se transcribió al registro oficial. Solo se marca en folios devueltos.'],
    ['<b>Escaneado</b>', 'Ya existe la imagen escaneada del folio (la sube un administrador). Independiente del estado.']])}
<h2>Qué hacer en cada situación</h2>
{tabla(['Si necesita…', 'Haga esto'], [
    ['Reservar folios de 2027 en adelante para un centro', 'Memorándums → ' + u('Nuevo memorándum')],
    ['Entregar un memorándum', 'Detalle del memorándum → <b>Entregar este memo</b>, o Entregas → ' + u('Nueva entrega') + ' → Memorándum'],
    ['Entregar folios de 2026 o anteriores', 'Entregas → ' + u('Nueva entrega') + ' (sin memorándum)'],
    ['Imprimir el conduce de una entrega', 'Detalle de la entrega → ' + u('Conduce de entrega')],
    ['Registrar lo que un centro devuelve', 'Devoluciones → ' + u('Nueva devolución')],
    ['Saber dónde está un folio', 'Estados → ' + u('Buscar folio') + ' → abrir el detalle'],
    ['Ver lo pendiente de digitar o escanear', 'Estados → Estado = Devuelto, Digitado = No, Escaneado = No'],
    ['Marcar varios folios como digitados', 'Estados → ' + u('Marcar digitados')],
    ['Un listado para imprimir o enviar', 'Estados o Reportes → ' + u('PDF') + ' / ' + u('Excel')],
    ['Corregir una entrega equivocada', 'Detalle de la entrega → ' + u('Editar') + ' (los folios de una entrega con memorándum se cambian editando el memorándum)'],
    ['Mover un folio a otro centro, o reportarlo extraviado', 'Avise a un administrador, con el número, el año y el tipo del folio']])}
"""))

    s.append(('13', 'Preguntas frecuentes y buenas prácticas', f"""
<h2>Problemas comunes</h2>
{tabla(['Qué ve', 'Qué significa / qué hacer'], [
    ['«Usuario o contraseña incorrectos»', 'Revise mayúsculas y el ojo del campo contraseña. Si persiste, pida a un administrador restablecerla.'],
    ['«Su cuenta no está activa»', 'Un administrador debe aprobar o activar su cuenta.'],
    ['«La fecha no puede ser posterior a hoy»', 'Las fechas de entrega y devolución no pueden ser futuras. Use dd/mm/aaaa.'],
    ['No encuentro un folio de otro año', 'Los listados muestran el <b>año en curso</b> hasta que elija otro. Ponga Año = <b>Todos</b> y pulse Filtrar.'],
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
    ['Renglón', 'Cada línea de un formulario de memorándum, entrega o devolución: un rango continuo de folios de un tipo y un año.'],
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
{caja('nota', 'The screen is in Spanish', 'The application is displayed in Spanish. Throughout this guide, button and field names written like ' + u('Registrar entrega') + ' are exactly what you will see on screen; the English meaning is given next to them. Section names are also translated the first time: <b>Entregas</b> = Deliveries, <b>Devoluciones</b> = Returns, <b>Centros</b> = Centers, <b>Reportes</b> = Reports.')}
<h2>What an operator can do</h2>
{tabla(['Can do', 'Cannot do (an administrator does it)'], [
    ['View the dashboard, folios and reports<br>Create <b>delivery memos</b><br>Record <b>deliveries</b> and <b>returns</b> and print the delivery slip<br>Mark returned folios as keyed in or void, and leave comments<br>Export lists and reports to Excel and PDF',
     'Record the arrival of new folio ranges<br>Transfer a folio between centers, mark it as lost, or void a delivery or return<br>Create or deactivate users, centers and certificate types<br>Upload scans, import Excel files, view the audit log<br>Reset passwords']])}
<p>An administrator can grant you some of those functions without changing your role, for example viewing <b>Centros</b> (centers, section 10) or entering
<b>BIRMM</b> data. The section then appears in your menu.</p>
"""))

    s.append(('2', 'Signing in and out', f"""
<p>Open the application’s address in your browser (your administrator will give it to you). You will see the sign-in screen.</p>
{fig('01-login.png', 'Sign-in screen')}
{leyenda('Type your <b>Usuario</b> (username).', 'Type your <b>Contraseña</b> (password). The eye button lets you see it while you type, to check for mistakes.',
         'Click ' + u('Iniciar sesión') + ' (Sign in) or press Enter.')}
{caja('consejo', 'If you do not have an account', 'The ' + u('Crear una cuenta') + ' (Create an account) link submits a request. An administrator must approve it before you can sign in; until then you will see a message saying the account is not active.')}
{caja('aviso', 'Forgot your password?', 'Ask an administrator to reset it and, once you are in, change it to one of your own in <b>Mi perfil</b> (My profile, section 3). After too many failed attempts in a row (more than 10 in a minute) the system will ask you to wait a little.')}
<h2>Signing out</h2>
<p>When you finish, click {u('Salir')} (Sign out) at the top right. For security, the session also ends by itself after <b>8 hours</b>; if that
happens, simply sign in again. On a shared computer, <b>always</b> sign out when you are done.</p>
"""))

    s.append(('3', 'Getting to know the main screen', f"""
<p>After signing in you land on the <b>Dashboard</b>: a summary of the status of the folios. At the top you can filter it by
<b>Año</b> (year; it starts on the current one), <b>Tipo de certificado</b> (certificate type) and <b>Centro de salud</b> (health center).</p>
{fig('02-dashboard.png', 'Dashboard with the side menu and summary cards')}
{leyenda('<b>Side menu.</b> Switch screens here: ' + ', '.join(u(x) for x in ['Dashboard', 'Devoluciones', 'Memorándums', 'Entregas', 'Estados', 'Reportes']) + ' (Estados is the folio list). The current screen is highlighted. Items are grouped in sections (such as <b>Operación</b>) that open and close with a click on their title, like an accordion; when a page loads, only the section of the current screen is open. The three-bar button (top left) hides or shows the menu.',
         '<b>Summary cards.</b> Total folios, keyed in, scanned, void, reserved, delivered and returned for the chosen filters. Click a card to open its breakdown by certificate type.',
         '<b>Users online.</b> How many people are using the application right now (it refreshes by itself every 30 seconds).',
         '<b>Light / dark theme.</b> Changes the screen colors; the application remembers your choice.')}
<p>The <b>Folios disponibles</b> (available folios) box shows, for each certificate type, the <b>next folio</b> to deliver (<i>Siguiente folio</i>) and how many are left.
Below the cards, the <b>Tendencia mensual</b> (monthly trend) chart switches between deliveries and returns with its two buttons, followed by the lists of the
<b>Últimas entregas</b> (latest deliveries) and <b>Últimas devoluciones</b> (latest returns).</p>
<h2>The top bar</h2>
{fig('03-barra-superior.png', 'The application’s top bar')}
{leyenda('People connected now. Hover over it (or tap it) to see who they are, with their photo.', 'Light / dark theme button.',
         'Your username, with your photo if you added one: opens <b>Mi perfil</b> (My profile).',
         'Signs you out.')}
<h2>My profile: your photo, name and password</h2>
{fig('15-perfil.png', 'The “Mi perfil” screen', chica=True)}
{leyenda('<b>Foto de perfil</b> (profile photo, optional): choose a PNG, JPG or WEBP image. It is cropped to the center and reduced by itself. Other users see it while you are online.',
         '<b>Nombre completo</b> (full name).',
         u('Guardar') + ' (Save) applies the photo and the name. ' + u('Quitar foto') + ' (Remove photo) brings the icon back.',
         'To change your <b>password</b>, type the current one first and then the new one twice (at least 6 characters).',
         u('Cambiar contraseña') + ' (Change password) saves it. Use the new one from your next sign-in.')}
<p>Your username, email and role are shown, but only an administrator can change them.</p>
{caja('consejo', 'Install it as an app', 'If the ' + u('Instalar app') + ' (Install app) button appears in the bar (on Android over a secure connection, or with on-screen instructions on iPhone/iPad), you can install it on your phone and open it like any other app.')}
"""))

    s.append(('4', 'Estados: search, filter and export folios', f"""
<p>The <b>Estados</b> (Statuses) section is the complete inventory of folios. Here you can find any folio and see what its situation is.</p>
{fig('04-folios-lista.png', 'Folio list with its filters')}
{leyenda('<b>Estado</b> (status): Disponible, Reservado, Entregado, Devuelto, Devuelto vacío, Perdido or Nulo (see section 12).',
         '<b>Digitado</b> (keyed in), and <b>Escaneado</b> (scanned) below: ' + u('Sí') + ' (yes) or ' + u('No') + ' to see only folios with or without that mark.',
         '<b>Buscar folio</b> (search folio): type part of the number (for example <i>10</i> shows 1000, 1010, 1100…).',
         u('Excel') + ' and ' + u('PDF') + ' buttons: they download <b>exactly what you are filtering</b>.',
         'Folio number: click it to open its detail page (same as the eye icon). The table shows 25 folios per page.',
         'Row buttons. <b>Returned</b> folios have two more: keyboard (Digitado) and circle with a slash (Nulo); see section 6.')}
<p>After choosing your filters click {u('Filtrar')} (Filter); {u('Limpiar')} (Clear) removes them. You can also filter by <b>Año</b> (year), <b>Tipo certificado</b>
(certificate type) and <b>Centro de salud</b> (health center), and they can all be <b>combined</b>.</p>
{caja('nota', 'The current year, by default', 'The application’s lists open with the folios of the <b>current year</b>, even when you search for a number. To see another year choose it under <b>Año</b>, or choose <b>Todos</b> (all).')}
<p>A useful example:</p>
{fig('05-folios-filtrados.png', 'Returned folios that are not keyed in and not scanned: the pending work', chica=True)}
{leyenda('Estado: <b>Devuelto</b>.', 'Digitado: <b>No</b>.', 'Escaneado: <b>No</b>.')}
<p>This combination shows the folios that are back from the centers and still have to be keyed in and scanned.</p>
{caja('aviso', 'What the filters include', 'Estado = ' + u('Nulo') + ' shows voided folios. The other statuses leave void folios out. The Digitado and Escaneado filters, however, do not exclude void folios on their own: combine them with Estado if you need to.')}
<h2>Exporting to Excel or PDF</h2>
<p>The {u('Excel')} and {u('PDF')} buttons at the top right generate a file with the folios that match your filters:</p>
<ul>
<li><b>Excel</b>: no practical row limit; ideal for analysis.</li>
<li><b>PDF</b>: for printing or sending; holds up to <b>5,000 folios</b>. If there are more, the system tells you and suggests adding filters or using Excel.</li>
</ul>
<p>Both include the center, status, delivery and return dates, who recorded each step and the memo.</p>
"""))

    s.append(('5', 'A folio’s detail page', f"""
<p>Click a folio’s number (or the eye icon) to see everything about it.</p>
{fig('06-folio-detalle.png', 'Detail of a delivered folio')}
<p>The screen is divided into:</p>
<ul>
<li><b>Información del folio</b> (folio information): number, certificate type, year, status, the Digitado, Escaneado and Nulo marks and, if it has one, its memo.</li>
<li><b>Entrega</b> (delivery) / <b>Devolución</b> (return): center, date and who recorded it (each appears once it exists). If the folio was ever returned blank, its earlier deliveries are listed too.</li>
<li><b>Comentarios</b> (comments): team notes about this folio. Type the text and click {u('Añadir comentario')} (Add comment); it is saved with your name and the date.</li>
</ul>
<p>The {u('Volver')} (Back) button returns to the list.</p>
<h2>Transfers between centers</h2>
<p>A delivered folio can move from one center to another without being returned. An administrator does it, as well as marking a folio as <b>lost</b> or recovering it.
You can review every transfer (from where, to where, when, who and why) with the {u('Transferencias')} (Transfers) button on the Estados list.</p>
{caja('consejo', 'If a folio went missing or changed center', 'Leave a <b>comment</b> on its detail page with what you know and tell an administrator, who will record it.')}
"""))

    s.append(('6', 'Marking folios as keyed in or void', f"""
<p>The <b>Digitado</b> (keyed in) and <b>Nulo</b> (void) marks are set from the <b>Estados</b> list, and only on <b>returned</b> folios.</p>
<h2>One folio</h2>
<p>On the folio’s row click the <b>keyboard</b> button (Digitado) or the <b>circle with a slash</b> (Nulo) and confirm. A filled button means the mark is on;
click it again to remove it. When voiding you can type a comment with the reason, which is kept on the folio’s detail page.</p>
<h2>Several folios at once</h2>
<p>The {u('Marcar digitados')} (Mark as keyed in) button, next to the filters, opens a list of the returned folios still to be keyed in:</p>
{fig('07-marcar-digitados.png', 'The “Marcar digitados” window with three folios selected')}
{leyenda('Narrow the list by <b>Centro de salud</b> (center), <b>Tipo certificado</b> (type) and <b>Año</b> (year).',
         'Tick the folios already keyed in, or ' + u('Seleccionar todos') + ' (Select all). The count is shown at the top right.',
         u('Marcar digitados') + ' saves them.')}
<p>The <b>Escaneado</b> (scanned) mark is not set by hand: it appears when the folio’s image is uploaded, which an administrator does.</p>
{caja('aviso', 'Use “Nulo” carefully', 'A void folio stops counting as delivered or returned on the dashboard and in the reports. Set it only when the form is truly cancelled, and remove it if it was a mistake.')}
{caja('nota', 'Everything is recorded', 'Every change is saved in the audit log with your user, the date and the previous values. If you make a mistake, just correct it; nothing is lost.')}
"""))

    s.append(('7', 'Delivery memos', f"""
<p>From the year <b>2027</b> folios onward, a delivery starts with a <b>delivery memo</b> (<i>memorándum de entrega</i>): a numbered document that
<b>reserves</b> folios for a health center. Until the memo is delivered, its folios are {estado('b-res', 'Reservado')} (reserved):
set aside for that center and no longer counted as available. Go to <b>Memorándums</b> in the side menu and click {u('Nuevo memorándum')} (New memo).</p>
{fig('m01-memo-nuevo.png', 'The “Nuevo memorándum de entrega” form')}
{leyenda('<b>Centro de salud</b> (health center) the folios are reserved for. A memo is for <b>one</b> center only.',
         '<b>Tipo</b> (type) and <b>Año</b> (year) of the folios in this row. For another type or range click ' + u('Agregar renglón') + ' (Add row).',
         '<b>Cantidad</b> (quantity): calculates <b>Hasta</b> (to) from <b>Desde</b> (from), which proposes the first free folio. You can also type Desde and Hasta.',
         'The row tells you how many folios of the range are free (for example <i>“25 de 25 disponibles”</i>, 25 of 25 available). If the range has gaps, it splits by itself into several rows with the free folios.',
         u('Crear memorándum') + ' (Create memo) asks for confirmation and saves.')}
<p>The memo <b>number</b> (for example <i>DPSS1-2027-0001</i>) is assigned by the application when saving: the next one of the <b>folios' year</b>, so a memo holds folios of a single year.
The date can be in that year or in <b>December of the previous one</b>: in December 2027 the first 2028 memos can already be made (2028 folios → DPSS1-2028-0001).
After saving, the memo detail page opens.</p>
<p>In the list, a memo is <b>Vigente</b> (pending delivery), <b>Entregado</b> (delivered) or <b>Anulado</b> (void); you can filter by that status, by number and by center.</p>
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
<b>Entregas</b>: you will see the history and, at the top right, the {u('Nueva entrega')} (New delivery) button. The first field,
<b>Memorándum</b>, decides how the delivery is made.</p>
<h2>With a memo (folios from 2027 onward)</h2>
{fig('m03-entrega-memo.png', 'New delivery with a memo selected')}
{leyenda('<b>Memorándum:</b> choose one of the memos pending delivery.',
         'The <b>Centro de salud</b> is locked: it is the memo’s center.',
         'The notice reminds you that the memo’s reserved folios are delivered. To change them, use the <b>edite el memo</b> (edit the memo) link.',
         'The rows show the memo’s ranges and cannot be changed here.')}
<p>Fill in <b>Fecha de entrega</b> (delivery date) and <b>Recibido por</b> (received by) and click {u('Registrar entrega')}. It is the same as the
<b>Entregar este memo</b> card on the memo detail page: a memo is always delivered <b>complete</b> and only once.</p>
<h2>Without a memo (folios from 2026 and earlier)</h2>
{fig('08-entrega-nueva.png', 'New delivery without a memo, with one row of 20 folios')}
{leyenda('<b>Fecha de entrega</b> (delivery date) in dd/mm/yyyy format. Clicking the field opens a calendar. It cannot be later than today.',
         '<b>Centro de salud</b> (health center) that receives the folios.',
         '<b>Recibido por</b> (received by): the name of the person at the center who receives them. Required.',
         '<b>Memorándum:</b> leave it on <i>“Sin memorándum (folios de 2026 y anteriores)”</i> (no memo).',
         '<b>Sugerido para este centro</b> (suggested for this center; see below).',
         'Each <b>row</b> is a range: Tipo, Año, and Desde/Hasta (or the Cantidad, which calculates Hasta). Below it, the row says how many are available; if the range includes folios that are not available, it splits into several rows when you leave it, one per continuous stretch of available folios.',
         '<b>Totals</b> per type and overall. With ' + u('Agregar renglón') + ' (Add row) you deliver another type or range in the same delivery.',
         u('Registrar entrega') + ' (Record delivery) shows a summary to confirm and saves.')}
{pasos('Click ' + u('Nueva entrega') + '.',
       'Leave <b>Memorándum</b> on “Sin memorándum”, check the date and choose the <b>Centro de salud</b>.',
       'Type who <b>receives</b> the folios.',
       'In the row choose <b>Tipo</b> and <b>Año</b> and type <b>Desde</b> and <b>Hasta</b> (or the <b>Cantidad</b>).',
       'Check the row message and the <b>totals</b>.',
       'Click ' + u('Registrar entrega') + ' and confirm.')}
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
{caja('consejo', 'Correcting a delivery', 'If you made a mistake (date, center, who received or the folios), open the delivery and click ' + u('Editar') + ' (Edit). A folio that was already returned cannot be removed. In a delivery with a memo the folios are always the memo’s: to change them, edit the memo. The center of a delivery with a memo cannot be changed. If the whole delivery was a mistake, ask an administrator to void it.')}
{caja('aviso', 'If you see no folios', 'Folios from 2027 onward cannot be delivered without a memo: create one first in <b>Memorándums</b>. If folios from earlier years do not appear, none of that type are available (or their arrival has not been recorded yet): tell an administrator.')}
"""))

    s.append(('9', 'Recording a return', f"""
<p>A <b>return</b> (<i>devolución</i>) happens when a center sends back folios that had been delivered to it (for example, used ones). In the menu, go to
<b>Devoluciones</b> and click {u('Nueva devolución')} (New return).</p>
{fig('10-devolucion-nueva.png', 'The “Nueva devolución de folios” form, with one row of 5 folios')}
{leyenda('<b>Centro de salud</b> (health center) that is returning. Choosing it opens the <b>Pendientes de devolución en este centro</b> box (pending return), with the ranges it still holds.',
         '<b>Fecha de devolución</b> (return date; dd/mm/yyyy, not later than today).',
         '<b>Folios en blanco</b> (blank folios; optional box, see below).',
         'Each <b>row</b> is a range: Tipo (type), Año (year), Desde (from) and Hasta (to).',
         'The row says how many of those folios are pending at the center. If the range includes some that are not, it splits by itself into several rows.',
         u('Registrar devolución') + ' (Record return) shows a summary to confirm and saves.')}
{pasos('Choose the <b>Centro de salud</b> and confirm the <b>date</b>.',
       'In the row choose <b>Tipo</b> and <b>Año</b> and type <b>Desde</b> and <b>Hasta</b>. ' + u('Agregar renglón') + ' (Add row) adds another range or type.',
       'Check each row’s message and the <b>total</b>.',
       'Click ' + u('Registrar devolución') + ' and confirm.')}
<h2>Folios returned blank</h2>
<p>Sometimes a center returns folios that were <b>never used</b>. Tick the box {u('Folios en blanco (sin llenar): devolver vacíos para reasignar')}
(<i>Blank folios: return empty for reassignment</i>): those folios become {estado('b-vacio', 'Devuelto vacío')} (returned blank), count as available and can be delivered to
another center. The earlier delivery is kept on the folio’s detail page.</p>
<p>To deliver them again, type their number in a row of their own: the application does not propose them or mix them with folios that never left. Those from 2027 onward need a
new memo.</p>
{caja('aviso', 'Tick “blank” only if it is true', 'A normal return says the center used the folio; a blank one leaves it ready to be delivered again. The box applies to <b>all</b> the rows: if the center brings used and blank folios, record two returns.')}
{caja('consejo', 'Correcting a return', 'Open the return and click ' + u('Editar') + ' (Edit) to change the date or the folios. If the whole return was a mistake, ask an administrator to void it.')}
"""))

    s.append(('10', 'Health centers', f"""
{caja('nota', 'You need permission', 'Operators do not see <b>Centros</b> (Centers) in the menu until an administrator grants them the <i>“Ver centros, su detalle y exportaciones”</i> permission (view centers, their detail and exports). It is read-only.')}
<p>The <b>Centros</b> section lists the health centers with their contact details, latest delivery, latest return and status.</p>
{fig('11-centros.png', 'List of health centers')}
<p>Click a center’s name to open its page:</p>
{fig('12-centro-detalle.png', 'A center’s page with its suggested quantity and its folios')}
{leyenda('<b>Año</b> (year) of the folios: the certificate’s, not the delivery date’s. It starts on the current year; <b>Todos</b> shows them all. If folios from other years are still pending, a notice says so.',
         '<b>Tabs:</b> ' + u('Pendientes') + ' (still at the center, with how many days they have been there), ' + u('Todos entregados') + ' (everything delivered) and ' + u('Devueltos') + ' (returned). The number in brackets follows the chosen year.',
         u('Excel') + ' and ' + u('PDF') + ' export the <b>open tab</b>, for the chosen year.')}
<p>At the top are <b>Información del centro</b> (name, phone, address and status) and <b>Sugerido por tipo de certificado</b> (suggested by certificate type): monthly
consumption, pending at the center, reserved in memos, target stock, suggested to deliver and available in storage. This table always counts every year.</p>
{caja('nota', 'Center data', 'Creating, editing or deactivating centers and setting their target stock is done by an administrator.')}
"""))

    s.append(('11', 'Reports', f"""
<p>The <b>Reportes</b> (Reports) section is the place to answer questions such as “which folios does Hospital Central have?” or “how many were delivered this year?”.</p>
{fig('13-reportes.png', 'Reports: filters, totals and folio detail')}
{leyenda('Downloads the filtered report as ' + u('Excel') + '.', 'Downloads the filtered report as ' + u('PDF') + ' (up to 5,000 folios).')}
<p>Choose the filters (<b>Año</b> year, <b>Tipo certificado</b> certificate type, <b>Centro</b> center, <b>Estado</b> status) and click {u('Filtrar')}. The three
cards are recalculated with the same filter: total folios, delivered and returned. The <b>Detalle de folios</b> (folio detail) table also lets you search within the results
using the “Buscar en tabla” (search in table) field.</p>
<p>Each row shows the delivery and return dates, who recorded them and the folio’s memo.</p>
"""))

    s.append(('12', 'Statuses and marks: quick guide', f"""
{tabla(['Status', 'Means', 'How a folio gets there'], [
    [estado('b-disp', 'Disponible') + '<br>Available', 'The folio is in storage and can be delivered.', 'Recorded by the administrator when folios arrive.'],
    [estado('b-res', 'Reservado') + '<br>Reserved', 'Set aside for a center in a memo (folios from 2027 onward). Not counted as available.', 'A <b>delivery memo</b>.'],
    [estado('b-ent', 'Entregado') + '<br>Delivered', 'The folio is at a health center.', 'A <b>delivery</b> (from 2027, the one of its memo).'],
    [estado('b-dev', 'Devuelto') + '<br>Returned', 'The center sent it back.', 'A <b>return</b>.'],
    [estado('b-vacio', 'Devuelto vacío') + '<br>Returned blank', 'The center sent it back unused. It counts as available and can be delivered to another center.', 'A return with the <b>Folios en blanco</b> box ticked.'],
    [estado('b-perd', 'Perdido') + '<br>Lost', 'It went missing.', 'An administrator marks it on the folio’s detail page (reversible).'],
    [estado('b-nulo', 'Nulo') + '<br>Void', 'The form is cancelled.', '<b>Nulo</b> button on the row of a returned folio.']])}
{tabla(['Mark', 'Means'], [
    ['<b>Digitado</b> (keyed in)', 'The folio has already been transcribed into the official record. It is only set on returned folios.'],
    ['<b>Escaneado</b> (scanned)', 'The folio’s scanned image already exists (an administrator uploads it). Independent of the status.']])}
<h2>What to do in each situation</h2>
{tabla(['If you need to…', 'Do this'], [
    ['Reserve folios from 2027 onward for a center', 'Memorándums → ' + u('Nuevo memorándum')],
    ['Deliver a memo', 'Memo detail → <b>Entregar este memo</b>, or Entregas → ' + u('Nueva entrega') + ' → Memorándum'],
    ['Deliver folios from 2026 or earlier', 'Entregas → ' + u('Nueva entrega') + ' (no memo)'],
    ['Print a delivery’s slip', 'Delivery detail → ' + u('Conduce de entrega')],
    ['Record what a center returns', 'Devoluciones → ' + u('Nueva devolución')],
    ['Find out where a folio is', 'Estados → ' + u('Buscar folio') + ' → open the detail'],
    ['See what is pending keying-in or scanning', 'Estados → Estado = Devuelto, Digitado = No, Escaneado = No'],
    ['Mark several folios as keyed in', 'Estados → ' + u('Marcar digitados')],
    ['A list to print or send', 'Estados or Reportes → ' + u('PDF') + ' / ' + u('Excel')],
    ['Correct a wrong delivery', 'Delivery detail → ' + u('Editar') + ' (the folios of a delivery with a memo are changed by editing the memo)'],
    ['Move a folio to another center, or report it missing', 'Tell an administrator, giving the folio’s number, year and type']])}
"""))

    s.append(('13', 'FAQ and good practices', f"""
<h2>Common problems</h2>
{tabla(['What you see', 'What it means / what to do'], [
    ['“Usuario o contraseña incorrectos” (wrong username or password)', 'Check capital letters and use the eye in the password field. If it persists, ask an administrator to reset it.'],
    ['“Su cuenta no está activa” (your account is not active)', 'An administrator must approve or activate your account.'],
    ['“La fecha no puede ser posterior a hoy” (the date cannot be later than today)', 'Delivery and return dates cannot be in the future. Use dd/mm/yyyy.'],
    ['I cannot find a folio from another year', 'Lists show the <b>current year</b> until you choose another. Set Año = <b>Todos</b> (all) and click Filtrar.'],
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
    ['Row (<i>renglón</i>)', 'Each line of a memo, delivery or return form: one continuous range of folios of one type and year.'],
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
