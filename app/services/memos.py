"""Memorándums de entrega (desde 2027): reservar, anular y la regla de entrega.

Fase actual: Bioestadística numera el memo y manda a soporte el Excel de
reservados (`memo | folio | tipoCert | anioCert | fecha | centro | estado |
usuario`). Importarlo pone cada folio `reservado` con su memo; la entrega
solo acepta reservados al centro de su memo (`motivo_no_entregable`), y desde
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
from app.models.tipo_certificado import TipoCertificado
from app.services.import_excel import COLUMNA_USUARIO, MAX_FOLIOS_POR_ARCHIVO, a_entero, a_fecha
from app.utils import plural, utcnow

HEADERS_RESERVADOS = ['memo', 'folio', 'tipoCert', 'anioCert', 'fecha', 'centro', 'estado',
                      COLUMNA_USUARIO]


class ErrorMemo(Exception):
    """Operación sobre memos que no escribe nada (mensaje para el flash)."""


# --------------------------------------------------------------- regla de entrega

def motivo_no_entregable(folio, centro_id, memo=None):
    """None si `folio` puede entregarse a `centro_id`; si no, el motivo.

    Reservado → solo entregando SU memo (`memo`; vigente, mismo centro): la
    entrega de un memo se registra desde el memo, nunca desde Nueva entrega.
    Disponible / devuelto vacío → solo sin memo y si es de un año anterior a
    ANIO_CON_MEMO. Nulo, nunca.
    """
    if folio.nulo:
        return 'El folio está marcado como nulo.'
    if folio.estado == 'reservado':
        propio = folio.memo
        if propio is None or propio.anulado:
            return 'El folio está reservado sin un memo vigente.'
        if memo is None or memo.id != propio.id:
            return f'Reservado en el memo {propio.numero}: se entrega desde ese memo.'
        if propio.centroId != centro_id:
            return f'Reservado en el memo {propio.numero} para {propio.centro.name}.'
        return None
    if memo is not None:
        return 'El folio no está reservado en este memo.'

    if folio.estado not in ESTADOS_ENTREGABLES:
        return 'El folio no está disponible.'
    if folio.anioCert >= ANIO_CON_MEMO:
        return (f'Folio de {folio.anioCert}: debe estar reservado en un memorándum '
                'para entregarse.')
    return None


def filtro_entregables():
    """Lo que se entrega SIN memo (Nueva entrega, editar una entrega sin memo):
    misma regla que motivo_no_entregable(memo=None), como condición SQL."""
    return and_(Folio.nulo.is_(False), Folio.estado.in_(ESTADOS_ENTREGABLES),
                Folio.anioCert < ANIO_CON_MEMO)


def estado_al_revertir_entrega(folio, hubo_devolucion_vacia):
    """Al anular/quitar una entrega: con memo vigente vuelve a reservado."""
    if folio.memo is not None and not folio.memo.anulado:
        return 'reservado'
    return 'devuelto_vacio' if hubo_devolucion_vacia else 'disponible'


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


def resolver_reservados(filas):
    """Filas del Excel de reservados → (preview, payload).

    preview: una entrada por fila con 'error' (motivo en español) o None.
    payload: [{'id', 'memo', 'fecha', 'centroId', 'elaboradoPor'}] de las
    válidas. Se rechaza la fila si el folio no está disponible (o devuelto en
    blanco), si ya está en otro memo, o si el memo es de otro centro o está
    anulado; un memo es para UN solo centro (también dentro del archivo).
    """
    tipos = {t.name.strip().lower(): t.id
             for t in TipoCertificado.query.filter_by(activo=True).all()}
    centros = {c.name: c for c in Centro.query.all()}
    prefijo = prefijo_memo()
    numeros = {_texto(r.get('memo')).upper() for r in filas}
    existentes = {m.numero: m for m in Memo.query.filter(Memo.numero.in_(numeros))} \
        if numeros else {}

    preview, pendientes = [], []
    centro_en_archivo = {}  # memo → centro_id de su primera fila válida
    for n, row in enumerate(filas, 1):
        numero = _texto(row.get('memo')).upper()
        num = a_entero(row.get('folio'))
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
        elif num is None or num < 1:
            error = 'Número de folio inválido.'
        elif anio is None or not 2000 <= anio <= 2100:
            error = 'Año fuera de rango (2000-2100).'
        elif tipo_id is None:
            error = f'Tipo de certificado desconocido: {nombre or "vacío"}.'
        elif fecha is None:
            error = 'Fecha inválida (use dd/mm/aaaa).'
        elif fecha > date.today():
            error = 'La fecha no puede ser posterior a hoy.'
        elif int(MEMO_RE.match(numero).group(2)) != fecha.year:
            error = (f'El año del memo {numero} no coincide con su fecha '
                     f'({fecha.strftime("%d/%m/%Y")}).')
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
        preview.append({
            'n': n, 'memo': numero or None,
            'etiqueta': f'Folio {num if num is not None else "?"} - {nombre or "?"} {anio or ""}',
            'fecha': fecha, 'centro': texto_centro or None,
            'centro_id': centro.id if centro else None,
            'elaborado': _texto(row.get(COLUMNA_USUARIO)) or None, 'error': error,
        })
        if error is None:
            pendientes.append((len(preview) - 1, num, anio, tipo_id))

    if pendientes:
        encontrados = Folio.query.filter(
            Folio.anioCert.in_({p[2] for p in pendientes}),
            Folio.tipoCert_id.in_({p[3] for p in pendientes}),
            Folio.folio.in_({p[1] for p in pendientes}),
        ).all()
        mapa = {(f.anioCert, f.tipoCert_id, f.folio): f for f in encontrados}
        vistos = set()
        for idx, num, anio, tipo_id in pendientes:
            p = preview[idx]
            folio = mapa.get((anio, tipo_id, num))
            if folio is None:
                p['error'] = 'El folio no existe.'
                continue
            if folio.id in vistos:
                p['error'] = 'Folio repetido en el archivo.'
                continue
            vistos.add(folio.id)
            p['error'] = motivo_no_reservable(folio, p['memo'])
            if p['error'] is None:
                p['id'] = folio.id

    payload = [{'id': p['id'], 'memo': p['memo'], 'fecha': p['fecha'].isoformat(),
                'centroId': p['centro_id'], 'elaboradoPor': p['elaborado']}
               for p in preview if 'id' in p]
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

def siguiente_numero(anio):
    """(número, secuencia) del próximo memo del año: la mayor secuencia ya
    registrada (creada aquí o importada de Bioestadística, anuladas incluidas)
    + 1, con el prefijo vigente de la Marca."""
    ultima = db.session.query(func.max(Memo.secuencia)).filter(Memo.anio == anio).scalar() or 0
    if ultima >= 9999:
        raise ErrorMemo(f'Se agotó la secuencia de memorándums de {anio} (9999).')
    return f'{prefijo_memo()}-{anio}-{ultima + 1:04d}', ultima + 1


def crear(*, centro_id, fecha, folio_ids, actor, log_audit):
    """Hace un memo en la app: numera (siguiente_numero del año en curso) y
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
    anio = date.today().year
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
    return [_item(f) for f in folios]


def folios_del_memo(memo):
    """Folios vigentes del memo (los devueltos en blanco solo lo guardan como historial)."""
    return Folio.query.filter(Folio.memoId == memo.id, Folio.estado != 'devuelto_vacio') \
        .order_by(Folio.folio, Folio.id).all()


def entrega_del_memo(memo):
    return Entrega.query.filter_by(memoId=memo.id).first()


def _item(f):
    """Forma de un folio en los selectores de renglones (factura_items)."""
    return {'id': f.id, 'texto': f'Folio {f.folio} - {f.tipo_cert.name}', 'folio': f.folio,
            'anio': f.anioCert, 'tipo': f.tipoCert_id, 'tipo_nombre': f.tipo_cert.name}


def pendientes_de_entrega():
    """Memos vigentes sin entrega y con reservados, para elegir uno en Nueva
    entrega: [{id, numero, centroId, centro, folios: [item…]}]."""
    entregados = select(Entrega.memoId).where(Entrega.memoId.isnot(None))
    memos = Memo.query.filter(Memo.anulado.is_(False), Memo.id.notin_(entregados)) \
        .order_by(Memo.anio, Memo.secuencia).all()
    reservados = {}
    if memos:
        for f in Folio.query.filter(Folio.memoId.in_([m.id for m in memos]),
                                    Folio.estado == 'reservado') \
                .order_by(Folio.folio, Folio.id):
            reservados.setdefault(f.memoId, []).append(_item(f))
    return [{'id': m.id, 'numero': m.numero, 'centroId': m.centroId, 'centro': m.centro.name,
             'folios': reservados[m.id]} for m in memos if m.id in reservados]


def entregar(memo, *, fecha, recibido_por, actor, log_audit):
    """Entrega TODOS los reservados del memo a su centro: la única forma de
    entregar un reservado (una entrega por memo; después sus folios cambian
    editando el memo). Lanza ErrorMemo; no hace commit. (creados, omitidos)."""
    from app.services import movimientos as mov  # movimientos importa este módulo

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
    from app.services.movimientos import rangos  # movimientos importa este módulo

    if memo.anulado:
        raise ErrorMemo(f'El memo {memo.numero} está anulado.')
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
