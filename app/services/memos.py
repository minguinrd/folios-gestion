"""Memorándums de entrega (desde 2027): reservar, anular y la regla de entrega.

Fase actual: Bioestadística numera el memo y manda a soporte el Excel de
reservados (`memo | folio | tipoCert | anioCert | fecha | centro | estado |
usuario`). Importarlo pone cada folio `reservado` con su memo; la entrega
solo acepta reservados al centro de su memo (`reglas_memo.motivo_no_entregable`), y desde
ANIO_CON_MEMO un `disponible` sin memo ya no se entrega. Anular el memo
devuelve sus reservados a `disponible` sin memo.
"""

import json
from datetime import date

from sqlalchemy import and_, func, or_, select

from app.extensions import db
from app.models.centro import Centro
from app.models.devolucion_vacia import DevolucionVacia
from app.models.entrega import Entrega
from app.models.entrega_folio import EntregaFolio
from app.models.folio import ESTADOS_ENTREGABLES, Folio
from app.models.memo import ANIO_CON_MEMO, MEMO_RE, Memo, prefijo_memo
from app.services import movimientos as mov
from app.services.import_excel import COLUMNA_USUARIO, MAX_FOLIOS_POR_ARCHIVO, a_entero, a_fecha
from app.services.movimientos import rangos
from app.services.queries import mapas_importacion
from app.utils import plural, utcnow

HEADERS_RESERVADOS = ['memo', 'tipoCert', 'anioCert', 'folioInicial', 'folioFinal', 'fecha',
                      'centro', 'estado', COLUMNA_USUARIO]


class ErrorMemo(Exception):
    """Operación sobre memos que no escribe nada (mensaje para el flash)."""


def centro_y_memo(f):
    """(centro, memo) como en la hoja de Google: un reservado aún no tiene
    entrega y su centro es el del memo; tras una devolución en blanco el memo
    queda marcado como historial."""
    entrega, memo = f.entrega, f.memo
    if entrega and entrega.centro:
        centro = entrega.centro.name
    elif f.estado == 'reservado' and memo:
        centro = memo.centro.name
    else:
        centro = ''
    if memo is None:
        texto = ''
    elif f.estado == 'devuelto_vacio':
        texto = f'{memo.numero} (devuelto en blanco)'
    else:
        texto = memo.numero
    return centro, texto


# ------------------------------------------------------------------- importación

def _texto(valor):
    return '' if valor is None else str(valor).strip()


def _numeros(nums, maximo=10):
    """[5001, 5002, 5009] → '5001, 5002, 5009' (corta con … tras `maximo`)."""
    nums = sorted(nums)
    return ', '.join(map(str, nums[:maximo])) + (' …' if len(nums) > maximo else '')


def resolver_reservados(filas):
    """Filas del Excel de reservados (una por rango) → (preview, payload).

    preview: una entrada por fila con 'error' (motivo en español) o None.
    payload: [{'id', 'memo', 'fecha', 'centroId', 'elaboradoPor'}], un elemento
    por folio de las filas válidas. Cada fila es todo o nada: se rechaza entera
    si algún folio del rango no existe, no está disponible, ya está en otro
    memo o viene en otra fila, y si mezcla devueltos en blanco con disponibles
    (un devuelto en blanco se reserva solo en una fila de puros devueltos en
    blanco). Varias filas con el mismo número son UN memo: un solo centro, una
    sola fecha (también contra un memo ya existente) y todo o nada — si una de
    sus filas falla, no se importa ninguna.
    """
    tipos, centros = mapas_importacion()
    prefijo = prefijo_memo()
    numeros = {_texto(r.get('memo')).upper() for r in filas}
    existentes = {m.numero: m for m in Memo.query.filter(Memo.numero.in_(numeros))} \
        if numeros else {}

    preview, pendientes = [], []
    centro_en_archivo = {}  # memo → centro_id de su primera fila válida
    fecha_en_archivo = {}   # memo → fecha de su primera fila válida
    for n, row in enumerate(filas, 1):
        numero = _texto(row.get('memo')).upper()
        inicial, final = a_entero(row.get('folioInicial')), a_entero(row.get('folioFinal'))
        anio = a_entero(row.get('anioCert'))
        nombre = _texto(row.get('tipoCert'))
        tipo_id = tipos.get(nombre.lower())
        fecha = a_fecha(row.get('fecha'))
        texto_centro = _texto(row.get('centro'))
        estado = _texto(row.get('estado')).lower()
        centro = centros.get(texto_centro)
        error = None
        if not MEMO_RE.match(numero) or MEMO_RE.match(numero).group(1) != prefijo:
            error = f'Número de memo inválido: {numero or "vacío"} (use {prefijo}-AAAA-NNNN).'
        elif inicial is None or final is None or inicial < 1 or final < 1:
            error = 'Folio inicial o final inválido.'
        elif final < inicial:
            error = 'El folio final debe ser mayor o igual al inicial.'
        elif final - inicial + 1 > MAX_FOLIOS_POR_ARCHIVO:
            error = f'El rango supera el máximo de {MAX_FOLIOS_POR_ARCHIVO} folios.'
        elif anio is None or not 2000 <= anio <= 2100:
            error = 'Año fuera de rango (2000-2100).'
        elif tipo_id is None:
            error = f'Tipo de certificado desconocido: {nombre or "vacío"}.'
        elif fecha is None:
            error = 'Fecha inválida (use dd/mm/aaaa).'
        elif fecha > date.today():
            error = 'La fecha no puede ser posterior a hoy.'
        elif not fecha_admitida(int(MEMO_RE.match(numero).group(2)), fecha):
            error = (f'El año del memo {numero} no coincide con su fecha '
                     f'({fecha.strftime("%d/%m/%Y")}): {msg_fecha(int(MEMO_RE.match(numero).group(2)))}')
        elif estado != 'reservado':
            error = f'Estado «{estado or "vacío"}»: el archivo solo trae reservados.'
        elif not texto_centro:
            error = 'Centro de salud vacío.'
        elif centro is None:
            error = f'Centro de salud desconocido: {texto_centro}.'
        elif not centro.activo:
            error = f'Centro de salud inactivo: {texto_centro}.'
        elif numero in existentes and existentes[numero].anulado:
            error = f'El memo {numero} está anulado: su número no se reutiliza.'
        elif numero in existentes and existentes[numero].centroId != centro.id:
            error = f'El memo {numero} es de {existentes[numero].centro.name}.'
        elif centro_en_archivo.setdefault(numero, centro.id) != centro.id:
            error = f'El memo {numero} trae otro centro en una fila anterior: un memo es para un solo centro.'
        elif numero in existentes and existentes[numero].fecha != fecha:
            error = (f'El memo {numero} ya existe con fecha '
                     f'{existentes[numero].fecha.strftime("%d/%m/%Y")}: un memo tiene una sola fecha.')
        elif fecha_en_archivo.setdefault(numero, fecha) != fecha:
            error = (f'El memo {numero} trae otra fecha ({fecha_en_archivo[numero].strftime("%d/%m/%Y")}) '
                     'en una fila anterior: un memo tiene una sola fecha.')
        if inicial is not None and final is not None and final != inicial:
            rango = f'{inicial}–{final}'
        else:
            rango = str(inicial if inicial is not None else '?')
        preview.append({
            'n': n, 'memo': numero or None,
            'etiqueta': f'{rango} - {nombre or "?"} {anio or ""}',
            'fecha': fecha, 'centro': texto_centro or None,
            'centro_id': centro.id if centro else None,
            'elaborado': _texto(row.get(COLUMNA_USUARIO)) or None, 'error': error,
        })
        if error is None:
            pendientes.append((preview[-1], inicial, final, anio, tipo_id))

    # Una consulta por (tipo, año), acotada al menor/mayor folio pedido.
    limites = {}
    for _, inicial, final, anio, tipo_id in pendientes:
        bajo, alto = limites.get((tipo_id, anio), (inicial, final))
        limites[(tipo_id, anio)] = (min(bajo, inicial), max(alto, final))
    mapa = {}
    for (tipo_id, anio), (bajo, alto) in limites.items():
        for f in Folio.query.filter(Folio.tipoCert_id == tipo_id, Folio.anioCert == anio,
                                    Folio.folio.between(bajo, alto)):
            mapa[(tipo_id, anio, f.folio)] = f

    tomados = {}  # folio.id → fila que lo reservó
    total = 0
    for p, inicial, final, anio, tipo_id in pendientes:
        pedidos = range(inicial, final + 1)
        folios = [mapa.get((tipo_id, anio, num)) for num in pedidos]
        faltan = [num for num, f in zip(pedidos, folios) if f is None]
        folios = [f for f in folios if f is not None]
        repetidos = [f for f in folios if f.id in tomados]
        no_aptos = {}
        for f in folios:
            motivo = motivo_no_reservable(f, p['memo'])
            if motivo:
                no_aptos.setdefault(motivo, []).append(f.folio)
        vacios = [f.folio for f in folios if f.estado == 'devuelto_vacio']
        if faltan:
            p['error'] = f'No existen los folios: {_numeros(faltan)}.'
        elif repetidos:
            p['error'] = (f'Folios repetidos en el archivo (fila {tomados[repetidos[0].id]}): '
                          f'{_numeros(f.folio for f in repetidos)}.')
        elif no_aptos:
            p['error'] = ' '.join(f'{motivo[:-1]}: {_numeros(nums)}.'
                                  for motivo, nums in no_aptos.items())
        elif vacios and len(vacios) < len(folios):
            p['error'] = (f'El rango mezcla devueltos en blanco ({_numeros(vacios)}) con '
                          'disponibles: póngalos en una fila aparte.')
        elif total + len(folios) > MAX_FOLIOS_POR_ARCHIVO:
            p['error'] = f'El archivo supera el máximo de {MAX_FOLIOS_POR_ARCHIVO} folios.'
        if p['error'] is None:
            total += len(folios)
            for f in folios:
                tomados[f.id] = p['n']
            p['ids'] = [f.id for f in folios]

    # Un memo es todo o nada: una fila con error deja fuera todas las suyas.
    con_error = {p['memo'] for p in preview if p['error'] and p['memo']}
    for p in preview:
        if p['error'] is None and p['memo'] in con_error:
            p['error'] = f'El memo {p["memo"]} tiene filas con error: no se importa ninguna de sus filas.'
            p.pop('ids', None)

    payload = [{'id': fid, 'memo': p['memo'], 'fecha': p['fecha'].isoformat(),
                'centroId': p['centro_id'], 'elaboradoPor': p['elaborado']}
               for p in preview for fid in p.get('ids', ())]
    return preview, payload


def motivo_no_reservable(folio, numero):
    if folio.estado == 'reservado':
        actual = folio.memo.numero if folio.memo else '¿?'
        return ('Ya está reservado en este memo.' if actual == numero
                else f'Ya está reservado en otro memo ({actual}).')
    if folio.nulo:
        return 'El folio está marcado como nulo.'
    if folio.estado not in ESTADOS_ENTREGABLES:
        return f'El folio no está disponible (estado: {folio.estado}).'
    return None


def parsear_payload(texto):
    """Hidden del confirm → {memo: {'centroId', 'fecha', 'elaboradoPor', 'ids'}}.
    Lanza ErrorMemo si el JSON no tiene la forma esperada (el hidden es editable)."""
    invalido = ErrorMemo('Datos de importación inválidos. Repita la operación.')
    try:
        datos = json.loads(texto or '')
    except (TypeError, ValueError):
        raise invalido
    if not isinstance(datos, list) or not datos or len(datos) > MAX_FOLIOS_POR_ARCHIVO:
        raise invalido
    grupos = {}
    for d in datos:
        if not isinstance(d, dict):
            raise invalido
        fid, cid, numero = d.get('id'), d.get('centroId'), str(d.get('memo') or '')
        fecha = a_fecha(d.get('fecha'))
        if (not isinstance(fid, int) or isinstance(fid, bool) or fid <= 0
                or not isinstance(cid, int) or isinstance(cid, bool)
                or not MEMO_RE.match(numero) or fecha is None or fecha > date.today()):
            raise invalido
        g = grupos.setdefault(numero, {'centroId': cid, 'fecha': fecha, 'ids': [],
                                       'elaboradoPor': str(d.get('elaboradoPor') or '')[:120] or None})
        if g['centroId'] != cid:
            raise invalido
        g['ids'].append(fid)
    return grupos


def reservar(grupos, *, actor, log_audit):
    """Confirm de la importación: reserva los folios de cada memo (crea el
    memo si es nuevo). Revalida contra la DB (el estado pudo cambiar desde la
    vista previa): los folios que ya no se pueden reservar se omiten.
    Devuelve (memos, reservados, omitidos). No hace commit."""
    centros = {c.id: c for c in Centro.query.filter(
        Centro.id.in_({g['centroId'] for g in grupos.values()}))}
    memos = reservados = omitidos = 0
    for numero, g in grupos.items():
        centro = centros.get(g['centroId'])
        if centro is None or not centro.activo:
            raise ErrorMemo('Centro de salud inválido.')
        memo = Memo.query.filter_by(numero=numero).first()
        if memo is not None and (memo.anulado or memo.centroId != centro.id):
            omitidos += len(g['ids'])
            continue
        # FOR UPDATE: una entrega concurrente no se cuela (SQLite lo ignora).
        folios = db.session.query(Folio).filter(Folio.id.in_(g['ids'])).with_for_update().all()
        aptos = [f for f in folios if motivo_no_reservable(f, numero) is None]
        omitidos += len(g['ids']) - len(aptos)
        if not aptos:
            continue
        if memo is None:
            _, anio, secuencia = MEMO_RE.match(numero).groups()
            anio, secuencia = int(anio), int(secuencia)
            memo = Memo(numero=numero, anio=anio, secuencia=secuencia, fecha=g['fecha'],
                        centroId=centro.id, elaboradoPor=g['elaboradoPor'], userId=actor.id)
            db.session.add(memo)
            db.session.flush()
            log_audit(actor.id, 'INSERT', 'memos', memo.id, None, memo.to_dict())
        for f in aptos:
            f.estado, f.memoId = 'reservado', memo.id
        log_audit(actor.id, 'UPDATE', 'memos', memo.id, None,
                  {'reservados': [f.id for f in aptos], 'estado': 'reservado'})
        memos += 1
        reservados += len(aptos)
    return memos, reservados, omitidos


# ------------------------------------------------------------- crear en la app

def fecha_admitida(anio, fecha):
    """La fecha de un memo del año `anio`: de ese año o de diciembre del
    anterior (los primeros de enero se hacen en diciembre)."""
    return fecha.year == anio or (fecha.year == anio - 1 and fecha.month == 12)


def msg_fecha(anio):
    return f'la fecha debe ser de {anio} o de diciembre de {anio - 1}.'


def anio_numeracion():
    """Año con el que se numera un memo nuevo: el en curso, pero nunca antes
    de ANIO_CON_MEMO (la medida empieza ahí: la serie arranca en PREFIJO-2027-0001)."""
    return max(date.today().year, ANIO_CON_MEMO)


def siguiente_numero(anio):
    """(número, secuencia) del próximo memo del año: la mayor secuencia ya
    registrada (creada aquí o importada de Bioestadística, anuladas incluidas)
    + 1, con el prefijo vigente de la Marca."""
    ultima = db.session.query(func.max(Memo.secuencia)).filter(Memo.anio == anio).scalar() or 0
    if ultima >= 9999:
        raise ErrorMemo(f'Se agotó la secuencia de memorándums de {anio} (9999).')
    return f'{prefijo_memo()}-{anio}-{ultima + 1:04d}', ultima + 1


def crear(*, centro_id, fecha, folio_ids, actor, log_audit):
    """Hace un memo en la app: numera (siguiente_numero del año de los folios) y
    reserva los folios para el centro. Todo o nada: si algún folio ya no se
    puede reservar, no crea nada y lo dice. No hace commit; un número
    duplicado por una creación simultánea sale como IntegrityError al flush."""
    centro = db.session.get(Centro, centro_id)
    if centro is None or not centro.activo:
        raise ErrorMemo('Centro de salud inválido.')
    folio_ids = list(dict.fromkeys(folio_ids))
    if not folio_ids:
        raise ErrorMemo('Seleccione al menos un folio.')
    folios = db.session.query(Folio).filter(Folio.id.in_(folio_ids)).with_for_update().all()
    if len(folios) != len(folio_ids):
        raise ErrorMemo('Algún folio elegido ya no existe. Refresque la página.')
    no_aptos = sorted(f.folio for f in folios if motivo_no_reservable(f, None))
    if no_aptos:
        n = len(no_aptos)
        raise ErrorMemo(f'{n} {plural(n, "folio ya no está disponible", "folios ya no están disponibles")} '
                        f'({", ".join(map(str, no_aptos[:10]))}{" …" if n > 10 else ""}). '
                        'Refresque la página.')
    # El número toma el año de los folios (nunca antes de ANIO_CON_MEMO).
    anios = {max(f.anioCert, ANIO_CON_MEMO) for f in folios}
    if len(anios) > 1:
        raise ErrorMemo('Un memorándum lleva folios de un solo año: '
                        f'vienen de {", ".join(map(str, sorted({f.anioCert for f in folios})))}.')
    anio = anios.pop()
    if not fecha_admitida(anio, fecha):
        raise ErrorMemo(f'Memorándum de {anio}: {msg_fecha(anio)}')
    numero, secuencia = siguiente_numero(anio)
    memo = Memo(numero=numero, anio=anio, secuencia=secuencia, fecha=fecha, centroId=centro.id,
                elaboradoPor=actor.username, userId=actor.id)
    db.session.add(memo)
    db.session.flush()
    for f in folios:
        f.estado, f.memoId = 'reservado', memo.id
    log_audit(actor.id, 'INSERT', 'memos', memo.id, None,
              {**memo.to_dict(), 'reservados': [f.id for f in folios]})
    return memo


def folios_reservables(tipo_id, anio, memo_id=None):
    """Para Nuevo/Editar memorándum: los folios del tipo/año que se pueden
    reservar (disponibles o devueltos en blanco, no nulos) y, al editar, los
    que ya son del memo (salvo los devueltos en blanco, que son historial)."""
    condicion = and_(Folio.estado.in_(ESTADOS_ENTREGABLES), Folio.nulo.is_(False))
    if memo_id:
        condicion = or_(condicion, and_(Folio.memoId == memo_id,
                                        Folio.estado != 'devuelto_vacio'))
    folios = Folio.query.filter(Folio.tipoCert_id == tipo_id, Folio.anioCert == anio, condicion) \
        .order_by(Folio.folio, Folio.id).all()
    return [mov.item_folio(f) for f in folios]


def folios_del_memo(memo):
    """Folios vigentes del memo (los devueltos en blanco solo lo guardan como historial)."""
    return Folio.query.filter(Folio.memoId == memo.id, Folio.estado != 'devuelto_vacio') \
        .order_by(Folio.folio, Folio.id).all()


def entrega_del_memo(memo):
    return Entrega.query.filter_by(memoId=memo.id).first()


def ids_entregados():
    """Subconsulta con los ids de los memos que ya tienen su entrega."""
    return select(Entrega.memoId).where(Entrega.memoId.isnot(None))


def pendientes_de_entrega():
    """Memos vigentes sin entrega y con reservados, para elegir uno en Nueva
    entrega: [{id, numero, centroId, centro, folios: [item…]}]."""
    memos = Memo.query.filter(Memo.anulado.is_(False), Memo.id.notin_(ids_entregados())) \
        .order_by(Memo.anio, Memo.secuencia).all()
    reservados = {}
    if memos:
        for f in Folio.query.filter(Folio.memoId.in_([m.id for m in memos]),
                                    Folio.estado == 'reservado') \
                .order_by(Folio.folio, Folio.id):
            reservados.setdefault(f.memoId, []).append(mov.item_folio(f))
    return [{'id': m.id, 'numero': m.numero, 'centroId': m.centroId, 'centro': m.centro.name,
             'folios': reservados[m.id]} for m in memos if m.id in reservados]


def entregar(memo, *, fecha, recibido_por, actor, log_audit):
    """Entrega TODOS los reservados del memo a su centro: la única forma de
    entregar un reservado (una entrega por memo; después sus folios cambian
    editando el memo). Lanza ErrorMemo; no hace commit. (creados, omitidos)."""
    if memo.anulado:
        raise ErrorMemo(f'El memo {memo.numero} está anulado.')
    if entrega_del_memo(memo):
        raise ErrorMemo(f'El memo {memo.numero} ya se entregó: para cambiar sus folios, '
                        'edite el memo.')
    ids = [f.id for f in Folio.query.filter_by(memoId=memo.id, estado='reservado')
           .with_for_update()]
    if not ids:
        raise ErrorMemo(f'El memo {memo.numero} no tiene folios reservados por entregar.')
    return mov.crear_movimiento(
        modelo=EntregaFolio, folio_ids=ids, fecha=fecha, centro_id=memo.centroId,
        user=actor, log_audit=log_audit, extra={'recibidoPor': recibido_por}, memo=memo,
        **mov.REGISTRO[EntregaFolio])


def editar(memo, *, folio_ids, fecha, actor, log_audit):
    """Deja el memo con exactamente `folio_ids` (y la fecha). Todo o nada.

    La entrega de un memo tiene siempre sus mismos folios: si el memo ya se
    entregó, un folio agregado entra a esa entrega (entregado, con su fecha y
    quién recibió) y uno quitado sale de ella. Quitado vuelve al stock sin memo
    (disponible, o devuelto vacío si ya tuvo una devolución en blanco). No se
    quita un folio ya devuelto. Lanza ErrorMemo; no hace commit. Devuelve
    (agregados, quitados).
    """
    if memo.anulado:
        raise ErrorMemo(f'El memo {memo.numero} está anulado.')
    if not fecha_admitida(memo.anio, fecha):
        raise ErrorMemo(f'Memorándum {memo.numero}: {msg_fecha(memo.anio)}')
    folio_ids = list(dict.fromkeys(folio_ids))
    if not folio_ids:
        raise ErrorMemo('El memo debe quedar con al menos un folio; para deshacerlo '
                        'entero use «Anular memo».')
    actuales = {f.id: f for f in folios_del_memo(memo)}
    quitar = [f for i, f in actuales.items() if i not in set(folio_ids)]
    nuevos = [i for i in folio_ids if i not in actuales]
    agregar = db.session.query(Folio).filter(Folio.id.in_(nuevos)).with_for_update().all() \
        if nuevos else []
    if len(agregar) != len(nuevos):
        raise ErrorMemo('Algún folio elegido ya no existe. Refresque la página.')
    no_aptos = sorted(f.folio for f in agregar if motivo_no_reservable(f, memo.numero))
    if no_aptos:
        raise ErrorMemo(f'No se pueden agregar {len(no_aptos)} '
                        f'{plural(len(no_aptos), "folio que ya no está disponible", "folios que ya no están disponibles")} '
                        f'({", ".join(map(str, no_aptos[:10]))}). Refresque la página.')
    devueltos = sorted(f.folio for f in quitar if f.estado not in ('reservado', 'entregado'))
    if devueltos:
        raise ErrorMemo(f'No se pueden quitar {len(devueltos)} '
                        f'{plural(len(devueltos), "folio que ya fue devuelto", "folios que ya fueron devueltos")} '
                        f'({", ".join(map(str, devueltos[:10]))}).')

    entrega = entrega_del_memo(memo)
    anteriores = memo.to_dict() | {'rangos': rangos(list(actuales.values()))}
    for f in quitar:
        if f.estado == 'entregado' and f.entrega is not None:
            log_audit(actor.id, 'DELETE', 'entrega_folios', f.entrega.id, f.entrega.to_dict(), None)
            db.session.delete(f.entrega)
        vacia = DevolucionVacia.query.filter_by(folio_id=f.id).first()
        f.estado, f.memoId = ('devuelto_vacio' if vacia else 'disponible'), None
    registros = []
    for f in agregar:
        f.memoId = memo.id
        if entrega is None:
            f.estado = 'reservado'
            continue
        f.estado = 'entregado'
        registros.append(EntregaFolio(folio_id=f.id, fechaEntrega=entrega.fecha,
                                      centroId=entrega.centroId, userId=entrega.userId,
                                      recibidoPor=entrega.recibidoPor, entregaId=entrega.id))
    db.session.add_all(registros)
    memo.fecha = fecha
    db.session.flush()
    for r in registros:
        log_audit(actor.id, 'INSERT', 'entrega_folios', r.id, None, r.to_dict())
    final = folios_del_memo(memo)
    log_audit(actor.id, 'UPDATE', 'memos', memo.id, anteriores,
              memo.to_dict() | {'rangos': rangos(final), 'agregados': len(agregar),
                                'quitados': len(quitar)})
    return len(agregar), len(quitar)


# --------------------------------------------------------------------- anulación

def anular(memo, *, actor, log_audit):
    """Anula el memo: sus folios reservados vuelven a `disponible` sin memo.

    Todo o nada: con algún folio ya entregado (o devuelto) no toca ninguno;
    antes hay que anular esa entrega. El número queda usado. No hace commit.
    Devuelve la cantidad de folios liberados."""
    if memo.anulado:
        raise ErrorMemo(f'El memo {memo.numero} ya está anulado.')
    folios = db.session.query(Folio).filter(Folio.memoId == memo.id).with_for_update().all()
    # Los devueltos en blanco solo guardan el memo como historial.
    vigentes = [f for f in folios if f.estado != 'devuelto_vacio']
    entregados = [f.folio for f in vigentes if f.estado != 'reservado']
    if entregados:
        n = len(entregados)
        raise ErrorMemo(f'El memo {memo.numero} no se puede anular: {n} '
                        f'{plural(n, "folio ya fue entregado", "folios ya fueron entregados")} '
                        f'({", ".join(map(str, sorted(entregados)[:10]))}). Anule antes la entrega.')
    for f in vigentes:
        f.estado, f.memoId = 'disponible', None
    memo.anulado, memo.anuladoAt = True, utcnow()
    log_audit(actor.id, 'UPDATE', 'memos', memo.id, {'anulado': False},
              {'anulado': True, 'liberados': [f.id for f in vigentes]})
    return len(vigentes)
