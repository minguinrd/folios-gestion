"""Lógica compartida entre entregas y devoluciones de folios.

Ambos blueprints hacen lo mismo con estados espejo: entregar pasa
`disponible -> entregado` y devolver `entregado -> devuelto`. Centralizar aquí
choices y consultas de API evita que un cambio llegue a uno y no al otro.
Editar un encabezado puede agregar o quitar folios (`editar_folios`).

Excepción: devolver en blanco (`liberar_en_blanco`) mueve la entrega a
`devolucion_vacia_folios` (historial del detalle del folio) y deja el folio
`devuelto_vacio`, que se puede entregar otra vez como uno `disponible`.
"""

import json
from datetime import date
from itertools import groupby

from sqlalchemy import and_, func, or_, text
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models.centro import Centro
from app.models.devolucion import Devolucion
from app.models.devolucion_folio import DevolucionFolio
from app.models.devolucion_vacia import DevolucionVacia
from app.models.entrega import Entrega
from app.models.entrega_folio import EntregaFolio
from app.models.folio import ESTADOS_ENTREGABLES, Folio
from app.models.tipo_certificado import TipoCertificado
from app.services.import_excel import COLUMNA_USUARIO, a_entero, a_fecha
from app.services.memos import (estado_al_revertir_entrega, filtro_entregables,
                                motivo_no_entregable)
from app.services.queries import (anios_con_folios, numero_contiene, resolver_usuario_nombre,
                                  usuario_activo)
from app.utils import plural


# Tope de <option> que se piden de una vez a /entregas/api/folios-disponibles.
# El create pide el total del tipo elegido (no hay búsqueda); editar entrega
# no consume esta API porque allí el folio no se cambia.
MAX_FOLIOS_SELECT = 10000


def choices_centros(actual_id, placeholder=None):
    """Choices de centro: siempre los activos, más el actual aunque esté desactivado.

    Sin el actual, un select con valor fuera de choices cae en la primera opción
    y guardar reasigna el registro a otro centro sin avisar.

    `placeholder` añade una primera opción vacía (value="") para forzar una
    elección explícita en los formularios de creación. Solo con value vacío:
    el coerce de id no admite un valor '' distinto de None.
    """
    activos = Centro.query.filter_by(activo=True).order_by(Centro.name).all()
    choices = [(c.id, c.name) for c in activos]
    if actual_id and not any(cid == actual_id for cid, _ in choices):
        actual = db.session.get(Centro, actual_id)
        if actual:
            choices.append((actual.id, f'{actual.name} (inactivo)'))
    if placeholder:
        choices.insert(0, ('', placeholder))
    return choices


def choices_folios_entrega(folio_ids):
    """Choices de Nueva entrega: solo los folios enviados que se entregan sin
    memo (filtro_entregables: años anteriores a 2027; lo reservado se entrega
    desde su memo)."""
    if not folio_ids:
        return []
    folios = Folio.query.filter(
        Folio.id.in_(folio_ids), filtro_entregables(),
    ).order_by(Folio.folio, Folio.id).all()
    return [(f.id, f'Folio {f.folio}') for f in folios]


def choices_folios_devolucion(folio_ids, centro_id):
    """Choices de creación de devolución: solo los folios enviados que ese
    centro tenga entregados."""
    if not folio_ids or not centro_id:
        return []
    folios = db.session.query(Folio).join(EntregaFolio).options(
        selectinload(Folio.tipo_cert)
    ).filter(
        EntregaFolio.centroId == centro_id,
        Folio.estado == 'entregado',
        Folio.id.in_(folio_ids),
    ).order_by(Folio.folio, Folio.id).all()
    return [(f.id, f'Folio {f.folio} - {f.tipo_cert.name}') for f in folios]


def folios_disponibles(q, tipo_id=None, limit=100, anio=None):
    """(lista, total) de búsqueda para el select de nueva entrega.

    `tipo_id` y `anio` son solo filtros de vista (no se validan en el POST).
    `total` es el conteo sin el límite: el JS detecta con él si el select
    quedó truncado y avisa al usuario.
    """
    query = Folio.query.filter(filtro_entregables())
    if tipo_id:
        query = query.filter_by(tipoCert_id=tipo_id)
    if anio:
        query = query.filter_by(anioCert=anio)
    if q:
        query = query.filter(numero_contiene(Folio.folio, q))
    total = query.count()
    folios = query.options(selectinload(Folio.tipo_cert)) \
        .order_by(Folio.folio, Folio.id).limit(limit).all()
    lista = [{'id': f.id, 'texto': f'Folio {f.folio} - {f.tipo_cert.name}',
             'folio': f.folio, 'anio': f.anioCert, 'tipo': f.tipoCert_id,
             'tipo_nombre': f.tipo_cert.name} for f in folios]
    return lista, total


def folios_entregados_a(centro_id, tipo_id=None):
    """JSON de folios entregados a un centro, para el select de devolución."""
    query = db.session.query(Folio).join(EntregaFolio).filter(
        EntregaFolio.centroId == centro_id,
        Folio.estado == 'entregado',
    )
    if tipo_id:
        query = query.filter(Folio.tipoCert_id == tipo_id)
    folios = query.options(selectinload(Folio.tipo_cert)) \
        .order_by(Folio.folio, Folio.id).all()
    return [{'id': f.id, 'texto': f'Folio {f.folio} - {f.tipo_cert.name}',
             'folio': f.folio, 'anio': f.anioCert, 'tipo': f.tipoCert_id,
             'tipo_nombre': f.tipo_cert.name} for f in folios]


def resolver_folios_para_importar(filas, *, estado, excluir_nulos=False):
    """Resuelve filas {folio, tipoCert, anioCert, fecha, centro, usuario} de un .xlsx.

    Compartido por importar de entregas y devoluciones. Devuelve
    (preview, payload): preview tiene una entrada por fila con 'error' en
    español o None, la fecha, el centro y el responsable ('usuario'); payload
    es la lista de {'id': folio_id, 'usuarioId': uid, 'fecha': iso,
    'centroId': cid} de las filas válidas — la columna `fecha` es obligatoria
    por fila (formato dd/mm/aaaa o aaaa-mm-dd, o celda de fecha de Excel) y
    `usuario` TAMBIÉN: celda vacía → 'Usuario vacío.'; desconocida o inactiva
    → la fila queda inválida.

    El centro TAMBIÉN viene por fila (columna obligatoria `centro`) y se
    compara EXACTAMENTE con Centro.name: vacío, desconocido o inactivo deja
    la fila inválida. Para devoluciones (estado='entregado') solo pasa el
    folio si el centro de su fila lo tiene entregado. El folio no es único
    solo por número: se busca por (anioCert, tipoCert_id, folio).
    """
    tipos = {t.name.strip().lower(): t.id
             for t in TipoCertificado.query.filter_by(activo=True).all()}
    centros = {c.name: c for c in Centro.query.all()}

    preview = []
    pendientes = []  # (índice en preview, folio, anio, tipo_id, centro_id)
    for n, row in enumerate(filas, 1):
        num = a_entero(row.get('folio'))
        anio = a_entero(row.get('anioCert'))
        nombre = str(row.get('tipoCert') or '').strip()
        tipo_id = tipos.get(nombre.lower())
        fecha = a_fecha(row.get('fecha'))
        crudo = row.get('centro')
        texto_centro = crudo if isinstance(crudo, str) else (
            '' if crudo is None else str(crudo))
        etiqueta = f'Folio {num if num is not None else "?"} - {nombre or "?"} {anio or ""}'
        error = None
        usuario = None
        centro_id = None
        if num is None or num < 1:
            error = 'Número de folio inválido.'
        elif anio is None or not 2000 <= anio <= 2100:
            error = 'Año fuera de rango (2000-2100).'
        elif tipo_id is None:
            error = f'Tipo de certificado desconocido: {nombre or "vacío"}.'
        elif fecha is None:
            error = 'Fecha inválida (use dd/mm/aaaa).'
        elif fecha > date.today():
            error = 'La fecha no puede ser posterior a hoy.'
        if error is None:
            if not texto_centro.strip():
                error = 'Centro de salud vacío.'
            else:
                centro = centros.get(texto_centro)
                if centro is None:
                    error = f'Centro de salud desconocido: {texto_centro}.'
                elif not centro.activo:
                    error = f'Centro de salud inactivo: {texto_centro}.'
                else:
                    centro_id = centro.id
        if error is None:
            usuario, error = resolver_usuario_nombre(
                row.get(COLUMNA_USUARIO))
        preview.append({
            'n': n,
            'etiqueta': etiqueta,
            'fecha': fecha,
            'centro': texto_centro or None,
            'centro_id': centro_id,
            'usuario': usuario.username if usuario else None,
            'usuario_id': usuario.id if usuario else None,
            'error': error,
        })
        if error is None:
            pendientes.append((len(preview) - 1, num, anio, tipo_id, centro_id))

    if pendientes:
        encontrados = Folio.query.filter(
            Folio.anioCert.in_({p[2] for p in pendientes}),
            Folio.tipoCert_id.in_({p[3] for p in pendientes}),
            Folio.folio.in_({p[1] for p in pendientes}),
        ).all()
        mapa = {(f.anioCert, f.tipoCert_id, f.folio): f for f in encontrados}

        entregado_en = {}  # (folio_id, centro_id) → fecha de la entrega
        if estado == 'entregado' and encontrados:
            entregado_en = {
                (e.folio_id, e.centroId): e.fechaEntrega for e in EntregaFolio.query.filter(
                    EntregaFolio.folio_id.in_([f.id for f in encontrados]),
                    EntregaFolio.centroId.in_({p[4] for p in pendientes}),
                ).all()
            }

        vistos = set()
        for idx, num, anio, tipo_id, centro_id in pendientes:
            folio = mapa.get((anio, tipo_id, num))
            if folio is None:
                preview[idx]['error'] = 'El folio no existe.'
                continue
            clave = (anio, tipo_id, num)
            if clave in vistos:
                preview[idx]['error'] = 'Folio repetido en el archivo.'
                continue
            vistos.add(clave)
            if estado == 'disponible':
                motivo = motivo_no_entregable(folio, centro_id)
                if motivo:
                    preview[idx]['error'] = motivo
                    continue
            elif folio.estado != estado:
                preview[idx]['error'] = f'El folio no está {estado}.'
                continue
            if excluir_nulos and folio.nulo:
                preview[idx]['error'] = 'El folio está marcado como nulo.'
                continue
            if estado == 'entregado' and (folio.id, centro_id) not in entregado_en:
                preview[idx]['error'] = 'Ese centro no lo tiene entregado.'
                continue
            if estado == 'entregado' and preview[idx]['fecha'] < entregado_en[(folio.id, centro_id)]:
                preview[idx]['error'] = MSG_DEVOLUCION_ANTES_ENTREGA + '.'
                continue
            preview[idx]['id'] = folio.id

    payload = [{'id': p['id'], 'usuarioId': p['usuario_id'],
                'fecha': p['fecha'].isoformat(), 'centroId': p['centro_id']}
               for p in preview if 'id' in p]
    return preview, payload


def folios_devolubles(folios_centros, fechas=None):
    """{folio_id: centro_id} → ids que el centro de su fila tiene entregados.

    Revalidación del confirm de importar de devoluciones: el centro viene por
    fila, así que el par (folio, centro) se comprueba uno a uno (el hidden es
    editable y el estado pudo cambiar desde la vista previa). Con `fechas`
    ({folio_id: fecha de devolución}) descarta además las previas a la entrega.
    """
    if not folios_centros:
        return []
    filas = db.session.query(
        EntregaFolio.folio_id, EntregaFolio.centroId, EntregaFolio.fechaEntrega
    ).join(Folio, Folio.id == EntregaFolio.folio_id).filter(
        EntregaFolio.folio_id.in_(folios_centros),
        EntregaFolio.centroId.in_(set(folios_centros.values())),
        Folio.estado == 'entregado',
    ).all()
    entregado = {(f, c): fe for f, c, fe in filas}
    return [fid for fid, cid in folios_centros.items() if (fid, cid) in entregado
            and not (fechas and fechas[fid] < entregado[(fid, cid)])]


MSG_DEVOLUCION_ANTES_ENTREGA = 'La fecha de devolución no puede ser anterior a la entrega'


def entregados_despues_de(folio_ids, fecha):
    """{folio_id: número} de los folios cuya entrega es posterior a `fecha`.

    Una devolución previa a su entrega invierte la línea de tiempo (Inspecciones
    la detecta como «devolución anterior a la entrega»): se rechaza al registrar.
    """
    if not folio_ids:
        return {}
    filas = db.session.query(Folio.id, Folio.folio).join(
        EntregaFolio, EntregaFolio.folio_id == Folio.id).filter(
        Folio.id.in_(list(folio_ids)), EntregaFolio.fechaEntrega > fecha).all()
    return dict(filas)


def liberar_en_blanco(*, folio_ids, fecha, actor, log_audit):
    """Cierra la entrega de folios que volvieron en blanco (sin llenar).

    Copia la entrega a `devolucion_vacia_folios` (con la fecha de esta
    devolución y quién la registra), la borra —y una devolución huérfana,
    dejada por una corrección manual de estado— y deja el folio
    `devuelto_vacio`. Sin la entrega vigente no choca
    uq_entrega_folios_folio_id y el folio puede entregarse a otro centro.
    Devuelve (liberados, omitidos): un folio se omite si ya no estaba
    entregado (misma semántica que crear_movimiento).
    """
    folio_ids = list(dict.fromkeys(folio_ids))
    liberados = 0
    for folio_id in folio_ids:
        folio = db.session.get(Folio, folio_id)
        if folio is None or folio.estado != 'entregado':
            continue
        entrega = folio.entrega
        if entrega is not None:
            historial = DevolucionVacia(
                folio_id=folio.id, centroId=entrega.centroId,
                fechaEntrega=entrega.fechaEntrega,
                recibidoPor=entrega.recibidoPor,
                entregadoPorId=entrega.userId,
                fechaDevolucion=fecha, userId=actor.id, memoId=folio.memoId)
            db.session.add(historial)
            datos = entrega.to_dict()
            db.session.delete(entrega)
            log_audit(actor.id, 'DELETE', 'entrega_folios', entrega.id,
                      datos, None)
            db.session.flush()  # id del historial para la auditoría
            log_audit(actor.id, 'INSERT', 'devolucion_vacia_folios',
                      historial.id, None, historial.to_dict())
            borrar_encabezado_si_vacio(entrega.encabezado, actor, log_audit)
        devolucion = folio.devolucion
        if devolucion is not None:
            datos = devolucion.to_dict()
            db.session.delete(devolucion)
            log_audit(actor.id, 'DELETE', 'devolucion_folios', devolucion.id,
                      datos, None)
            db.session.flush()
            borrar_encabezado_si_vacio(devolucion.encabezado, actor, log_audit)
        old = {'estado': folio.estado}
        folio.estado = 'devuelto_vacio'
        log_audit(actor.id, 'UPDATE', 'folios', folio.id, old,
                  {'estado': 'devuelto_vacio'})
        liberados += 1
    return liberados, len(folio_ids) - liberados


def crear_movimiento(*, modelo, fecha_field, folio_ids, fecha, centro_id, user,
                     estado_origen, estado_destino, excluir_nulos, tabla_audit,
                     log_audit, actor=None, extra=None, memo=None):
    """Registra un lote de entregas o devoluciones en una sola transacción.

    `estado_origen`: un estado o una tupla de ellos (entregar acepta
    ESTADOS_ENTREGABLES). Devuelve (creados, omitidos). Un folio se omite si otra operación ya cambió
    su estado entre la validación del form y este bucle; el llamador lo avisa.

    `user` es el responsable del registro (userId); `actor` quien ejecuta la
    operación y aparece en audit_logs (por defecto, el mismo). `extra`:
    columnas adicionales comunes a todo el lote (p. ej. recibidoPor).

    El lote queda bajo un encabezado nuevo (Entrega/Devolucion): una fila del
    listado. Sin folios registrados no se crea encabezado.
    """
    # IDs repetidos en el POST: el segundo encuentro vería el estado ya
    # mutado y contaría un "omitido" inexistente en el flash.
    folio_ids = list(dict.fromkeys(folio_ids))
    origenes = (estado_origen,) if isinstance(estado_origen, str) else estado_origen
    # Un SELECT y un flush para todo el lote (antes: uno de cada por folio).
    folios = {f.id: f for f in Folio.query.filter(Folio.id.in_(folio_ids))} if folio_ids else {}
    registros = []
    for folio_id in folio_ids:
        folio = folios.get(folio_id)
        if folio is None or folio.estado not in origenes:
            continue
        if excluir_nulos and folio.nulo:
            continue
        if modelo is EntregaFolio:
            if motivo_no_entregable(folio, centro_id, memo):
                continue
            if folio.estado != 'reservado':
                folio.memoId = None  # memo de una devolución en blanco: queda en su historial
        registros.append(modelo(
            folio_id=folio_id,
            **{fecha_field: fecha},
            centroId=centro_id,
            userId=user.id,
            **(extra or {}),
        ))
        folio.estado = estado_destino
    if registros:
        clase, fk = ENCABEZADOS[modelo]
        encabezado = clase(fecha=fecha, centroId=centro_id, userId=user.id,
                           **(extra or {}), **({'memoId': memo.id} if memo else {}))
        db.session.add(encabezado)
        db.session.flush()
        log_audit((actor or user).id, 'INSERT', clase.__tablename__, encabezado.id,
                  None, {**encabezado.to_dict(), 'folios': len(registros)})
        for registro in registros:
            setattr(registro, fk, encabezado.id)
    db.session.add_all(registros)
    db.session.flush()  # asigna los ids que la auditoría necesita
    for registro in registros:
        log_audit((actor or user).id, 'INSERT', tabla_audit, registro.id, None,
                  registro.to_dict())
    return len(registros), len(folio_ids) - len(registros)



# Encabezado y FK de cada tabla por folio.
ENCABEZADOS = {EntregaFolio: (Entrega, 'entregaId'),
               DevolucionFolio: (Devolucion, 'devolucionId')}


def borrar_encabezado_si_vacio(encabezado, actor, log_audit):
    """Un encabezado sin folios (todos devueltos en blanco o anulados) no tiene
    qué mostrar: se borra con auditoría. Devuelve True si lo borró."""
    if encabezado is None:
        return False
    db.session.flush()
    db.session.expire(encabezado, ['folios'])
    if encabezado.folios:
        return False
    log_audit(actor.id, 'DELETE', encabezado.__tablename__, encabezado.id,
              encabezado.to_dict(), None)
    db.session.delete(encabezado)
    return True


def agrupar_sin_encabezado():
    """Crea encabezados para registros por folio que no tienen (respaldo
    anterior a la migración 0021): uno por (fecha, centro, responsable[,
    recibió]). Misma regla que el backfill de esa migración. No hace commit."""
    grupos = (('entregas', 'entrega_folios', 'entregaId', 'fechaEntrega', ('recibidoPor',)),
              ('devoluciones', 'devolucion_folios', 'devolucionId', 'fechaDevolucion', ()))
    for enc, det, fk, fecha, extra in grupos:
        cols = ['centroId', 'userId', *extra]
        tope = db.session.execute(text(f'SELECT COALESCE(MAX(id), 0) FROM {enc}')).scalar()
        db.session.execute(text(
            f'INSERT INTO {enc} (fecha, {", ".join(cols)}, created_at, updated_at) '
            f'SELECT {fecha}, {", ".join(cols)}, MIN(created_at), MAX(updated_at) '
            f'FROM {det} WHERE {fk} IS NULL GROUP BY {fecha}, {", ".join(cols)}'))
        iguales = ' AND '.join(
            [f'e.fecha = {det}.{fecha}', f'e.centroId = {det}.centroId', f'e.userId = {det}.userId']
            + [f'(e.{c} = {det}.{c} OR (e.{c} IS NULL AND {det}.{c} IS NULL))' for c in extra])
        db.session.execute(text(
            f'UPDATE {det} SET {fk} = (SELECT MIN(e.id) FROM {enc} e '
            f'WHERE e.id > :tope AND {iguales}) WHERE {fk} IS NULL'), {'tope': tope})


def rangos(folios):
    """Folios → [{tipo, anio, desde, hasta, cantidad}] con números consecutivos
    del mismo tipo y año juntos (detalle de entrega/devolución)."""
    orden = sorted(folios, key=lambda f: (f.tipo_cert.name, f.anioCert, f.folio))
    salida = []
    for (tipo, anio), grupo in groupby(orden, key=lambda f: (f.tipo_cert.name, f.anioCert)):
        for f in grupo:
            ultimo = salida[-1] if salida else None
            if ultimo and (ultimo['tipo'], ultimo['anio']) == (tipo, anio) \
                    and f.folio == ultimo['hasta'] + 1:
                ultimo['hasta'] = f.folio
                ultimo['cantidad'] += 1
            else:
                salida.append({'tipo': tipo, 'tipo_id': f.tipoCert_id, 'anio': anio,
                               'desde': f.folio, 'hasta': f.folio, 'cantidad': 1})
    return salida


def pagina_encabezados(modelo, *, busqueda, centro_id, anio, desde, hasta, page):
    """Listado de Entregas/Devoluciones: una fila por encabezado.

    `modelo` = EntregaFolio o DevolucionFolio. Devuelve (pagination,
    {encabezado_id: cantidad de folios}). Buscar un número muestra los
    encabezados que tienen algún folio que lo contenga.
    """
    clase, fk = ENCABEZADOS[modelo]
    columna_fk = getattr(modelo, fk)
    query = clase.query.options(selectinload(clase.centro), selectinload(clase.usuario))
    if busqueda:
        query = query.filter(clase.id.in_(
            db.session.query(columna_fk).join(Folio, Folio.id == modelo.folio_id)
            .filter(numero_contiene(Folio.folio, busqueda))))
    if centro_id:
        query = query.filter(clase.centroId == centro_id)
    if anio:
        query = query.filter(clase.fecha >= date(anio, 1, 1), clase.fecha <= date(anio, 12, 31))
    if desde:
        query = query.filter(clase.fecha >= desde)
    if hasta:
        query = query.filter(clase.fecha <= hasta)
    pagination = query.order_by(clase.fecha.desc(), clase.id.desc()) \
        .paginate(page=page, per_page=25, error_out=False)
    ids = [e.id for e in pagination.items]
    cantidades = dict(
        db.session.query(columna_fk, func.count(modelo.id))
        .filter(columna_fk.in_(ids)).group_by(columna_fk).all()) if ids else {}
    return pagination, cantidades


def registros_de(modelo, encabezado_id):
    """Registros por folio de un encabezado, con folio, tipo y movimientos
    del folio precargados, ordenados por tipo, año y número."""
    fk = getattr(modelo, ENCABEZADOS[modelo][1])
    registros = modelo.query.filter(fk == encabezado_id).options(
        selectinload(modelo.folio).selectinload(Folio.tipo_cert),
        selectinload(modelo.folio).selectinload(Folio.entrega),
        selectinload(modelo.folio).selectinload(Folio.devolucion),
        selectinload(modelo.centro),
    ).all()
    return sorted(registros, key=lambda r: (r.folio.tipo_cert.name, r.folio.anioCert, r.folio.folio))


class ErrorEdicion(Exception):
    """Cambio de folios de una entrega/devolución que no puede aplicarse."""


def _no_reversibles(modelo, folios):
    """Números de los folios cuyo movimiento ya no se puede deshacer (quitar o
    anular): en una entrega, si el folio ya no está entregado o tiene
    devolución (antes hay que anularla); en una devolución, si ya no está devuelto."""
    if modelo is EntregaFolio:
        return [f.folio for f in folios if f.estado != 'entregado' or f.devolucion]
    return [f.folio for f in folios if f.estado != 'devuelto']


def _revertir(modelo, folio):
    """Estado del folio al deshacer su movimiento: una entrega vuelve a
    reservado si tiene memo vigente, si no a disponible (o devuelto vacío si
    ya tuvo una devolución en blanco); una devolución, a entregado."""
    if modelo is EntregaFolio:
        vacia = DevolucionVacia.query.filter_by(folio_id=folio.id).first()
        folio.estado = estado_al_revertir_entrega(folio, vacia is not None)
    else:
        folio.estado = 'entregado'


def _muestra(numeros, tope=10):
    numeros = sorted(numeros)
    return ', '.join(map(str, numeros[:tope])) + (' …' if len(numeros) > tope else '')


def candidatos_edicion(modelo, encabezado, tipo_id, anio):
    """Para el editor de folios de una entrega/devolución: (libres, ocupados).

    libres: los folios del tipo/año que el encabezado puede tener (los suyos
    + disponibles no nulos para una entrega; + pendientes de su centro para
    una devolución). ocupados: [{folio, encabezado}] de los que ya están en
    OTRO encabezado del mismo modelo (la superposición que se avisa).
    """
    clase, fk = ENCABEZADOS[modelo]
    columna_fk = getattr(modelo, fk)
    base = Folio.query.options(selectinload(Folio.tipo_cert)).filter(
        Folio.tipoCert_id == tipo_id, Folio.anioCert == anio)
    propios = base.join(modelo, modelo.folio_id == Folio.id).filter(columna_fk == encabezado.id)
    if modelo is EntregaFolio:
        otros = base.filter(filtro_entregables())
    else:
        otros = base.join(EntregaFolio, EntregaFolio.folio_id == Folio.id).filter(
            EntregaFolio.centroId == encabezado.centroId, Folio.estado == 'entregado')
    folios = {f.id: f for f in [*propios, *otros]}
    libres = [{'id': f.id, 'texto': f'Folio {f.folio} - {f.tipo_cert.name}',
               'folio': f.folio, 'anio': f.anioCert, 'tipo': f.tipoCert_id,
               'tipo_nombre': f.tipo_cert.name}
              for f in sorted(folios.values(), key=lambda f: (f.folio, f.id))]
    ocupados = conflictos(modelo, encabezado, rangos=[
        {'tipo': tipo_id, 'anio': anio, 'desde': 0, 'hasta': 2**31 - 1}])
    return libres, [{'folio': c[0], 'encabezado': c[1], 'centro': c[2]} for c in ocupados]


MAX_RANGOS_EDICION = 50


def leer_rangos(texto):
    """JSON [{tipo, anio, desde, hasta}] que manda el editor de folios → lista
    validada. Ausente → [] (sin JS solo viajan los ids). Lanza ErrorEdicion."""
    if not texto:
        return []
    try:
        datos = json.loads(texto)
        rangos = [{k: int(r[k]) for k in ('tipo', 'anio', 'desde', 'hasta')} for r in datos]
    except (ValueError, TypeError, KeyError):
        raise ErrorEdicion('Los rangos enviados no son válidos. Refresque la página.')
    if len(rangos) > MAX_RANGOS_EDICION or any(r['hasta'] < r['desde'] for r in rangos):
        raise ErrorEdicion('Los rangos enviados no son válidos. Refresque la página.')
    return rangos


def conflictos(modelo, encabezado, *, rangos=(), folio_ids=()):
    """Folios de los rangos/ids que están en OTRO encabezado del mismo modelo
    (la superposición): [(número, encabezado_id, centro, tipo, año)]."""
    columna_fk = getattr(modelo, ENCABEZADOS[modelo][1])
    condiciones = [and_(Folio.tipoCert_id == r['tipo'], Folio.anioCert == r['anio'],
                        Folio.folio.between(r['desde'], r['hasta'])) for r in rangos]
    if folio_ids:
        condiciones.append(Folio.id.in_(list(folio_ids)))
    if not condiciones:
        return []
    return db.session.query(
        Folio.folio, columna_fk, Centro.name, TipoCertificado.name, Folio.anioCert
    ).join(modelo, modelo.folio_id == Folio.id
    ).join(Centro, Centro.id == modelo.centroId
    ).join(TipoCertificado, TipoCertificado.id == Folio.tipoCert_id
    ).filter(or_(*condiciones),
             or_(columna_fk != encabezado.id, columna_fk.is_(None))
    ).order_by(columna_fk, Folio.folio).all()


def _tramos(numeros):
    """[1027, 1028, 1029, 1031] → '1027–1029, 1031'."""
    salida = []
    for n in sorted(set(numeros)):
        if salida and n == salida[-1][1] + 1:
            salida[-1][1] = n
        else:
            salida.append([n, n])
    return ', '.join(f'{a}–{b}' if b > a else str(a) for a, b in salida)


def msg_conflictos(es_entrega, filas):
    """Error que nombra los folios y centros con los que se cruza la edición."""
    nombre = 'entrega' if es_entrega else 'devolución'
    grupos = {}
    for numero, enc, centro, tipo, anio in filas:
        grupos.setdefault((enc, centro, tipo, anio), []).append(numero)
    detalle = '; '.join(
        f'{nombre} {"#" + str(enc) if enc else "sin número"} ({centro}): {tipo} {anio} {_tramos(nums)}'
        for (enc, centro, tipo, anio), nums in grupos.items())
    n = len({(f[0], f[3], f[4]) for f in filas})
    return (f'No se guardó: {n} {"folio se cruza" if n == 1 else "folios se cruzan"} con '
            f'{("otra " + nombre) if len(grupos) == 1 else ("otras entregas" if es_entrega else "otras devoluciones")} '
            f'— {detalle}. Quite esos folios de los renglones.')


def editar_folios(*, modelo, encabezado, folio_ids, actor, log_audit, rangos=()):
    """Deja en `encabezado` exactamente los folios `folio_ids`. Todo o nada.

    Quitar: el registro se borra y el folio vuelve atrás (entrega → disponible
    o devuelto vacío si ya tuvo una devolución en blanco; devolución →
    entregado). No se quita un folio de entrega ya devuelto (antes hay que
    anular su devolución) ni uno que ya no esté en el estado del movimiento.
    Agregar: como crear_movimiento, con fecha/centro/recibió del encabezado;
    si un folio de `rangos` (lo que el usuario escribió) o de los agregados
    está en otro encabezado (superposición), no se guarda nada y el error
    nombra los folios y sus centros (msg_conflictos).
    Lanza ErrorEdicion; no hace commit. Devuelve (agregados, quitados).
    """
    es_entrega = modelo is EntregaFolio
    fk = ENCABEZADOS[modelo][1]
    actuales = {r.folio_id: r for r in registros_de(modelo, encabezado.id)}
    nuevos = set(folio_ids)
    if not nuevos:
        raise ErrorEdicion('La ' + ('entrega' if es_entrega else 'devolución')
                           + ' debe quedar con al menos un folio'
                           + ('.' if es_entrega else '; para deshacerla entera use «Anular».'))
    quitar = set(actuales) - nuevos
    agregar = nuevos - set(actuales)
    memo = getattr(encabezado, 'memo', None) if es_entrega else None
    if memo is not None and (quitar or agregar):
        raise ErrorEdicion(f'Los folios de esta entrega son los del memo {memo.numero}: '
                           'agréguelos o quítelos editando el memo.')
    cruces = conflictos(modelo, encabezado, rangos=rangos, folio_ids=agregar)
    if cruces:
        raise ErrorEdicion(msg_conflictos(es_entrega, cruces))
    # FOR UPDATE: un cambio de estado concurrente no se cuela entre la
    # validación y la escritura (SQLite lo ignora).
    folios = {f.id: f for f in db.session.query(Folio).filter(
        Folio.id.in_(quitar | agregar)).with_for_update()} if quitar | agregar else {}

    bloqueados = _no_reversibles(modelo, [folios[i] for i in quitar])
    motivo = ('ya fueron devueltos o cambiaron de estado: anule antes su '
              'devolución para quitarlos') if es_entrega else 'ya no están devueltos'
    if bloqueados:
        raise ErrorEdicion(f'No se pueden quitar {len(bloqueados)} '
                           f'{"folio" if len(bloqueados) == 1 else "folios"} que {motivo} '
                           f'({_muestra(bloqueados)}).')

    faltan = [i for i in agregar if i not in folios]
    if faltan:
        raise ErrorEdicion('Algún folio elegido ya no existe. Refresque la página.')
    if es_entrega:
        motivos = {i: m for i in agregar if (m := motivo_no_entregable(folios[i], encabezado.centroId))}
        if motivos:
            n = len(motivos)
            raise ErrorEdicion(f'{n} {plural(n, "folio no se puede", "folios no se pueden")} agregar '
                               f'({_muestra(folios[i].folio for i in motivos)}): '
                               f'{next(iter(motivos.values()))}')
        ajenos = []
    else:
        ajenos = [f for i in agregar if (f := folios[i]).estado != 'entregado'
                  or f.entrega is None or f.entrega.centroId != encabezado.centroId]
    if ajenos:
        raise ErrorEdicion(f'{len(ajenos)} {"folio" if len(ajenos) == 1 else "folios"} '
                           f'ya no se pueden agregar (cambiaron de estado): '
                           f'{_muestra(f.folio for f in ajenos)}. Refresque la página.')
    if not es_entrega:
        antes = entregados_despues_de(agregar, encabezado.fecha)
        if antes:
            raise ErrorEdicion(f'{MSG_DEVOLUCION_ANTES_ENTREGA} (folios {_muestra(antes.values())}).')

    for i in quitar:
        registro, folio = actuales[i], folios[i]
        log_audit(actor.id, 'DELETE', modelo.__tablename__, registro.id, registro.to_dict(), None)
        db.session.delete(registro)
        _revertir(modelo, folio)
    registros = []
    for i in agregar:
        if es_entrega and folios[i].estado != 'reservado':
            folios[i].memoId = None  # memo de una devolución en blanco: queda en su historial
        datos = {'fechaEntrega': encabezado.fecha, 'recibidoPor': encabezado.recibidoPor} \
            if es_entrega else {'fechaDevolucion': encabezado.fecha}
        registros.append(modelo(folio_id=i, centroId=encabezado.centroId,
                                userId=encabezado.userId, **{fk: encabezado.id}, **datos))
        folios[i].estado = 'entregado' if es_entrega else 'devuelto'
    db.session.add_all(registros)
    db.session.flush()
    for registro in registros:
        log_audit(actor.id, 'INSERT', modelo.__tablename__, registro.id, None, registro.to_dict())
    return len(agregar), len(quitar)


def contexto_editor(registros):
    """Tipos, años y renglones iniciales del editor de folios (factura_items):
    los rangos actuales del encabezado, con sus tipos y años aunque estén
    inactivos o fuera de la lista habitual."""
    actuales = rangos([r.folio for r in registros])
    ids = {r['tipo_id'] for r in actuales}
    tipos = TipoCertificado.query.filter(
        (TipoCertificado.activo.is_(True)) | (TipoCertificado.id.in_(ids))
    ).order_by(TipoCertificado.name).all()
    anios = sorted(set(anios_con_folios()) | {r['anio'] for r in actuales}, reverse=True)
    filas = [{'tipo': r['tipo_id'], 'anio': r['anio'], 'desde': r['desde'], 'hasta': r['hasta']}
             for r in actuales]
    # fijo: no se puede quitar (misma regla que editar_folios).
    originales = [{'id': r.folio_id, 'folio': r.folio.folio, 'anio': r.folio.anioCert,
                   'tipo_nombre': r.folio.tipo_cert.name,
                   'fijo': bool(_no_reversibles(type(r), [r.folio]))}
                  for r in registros]
    return {'tipos': tipos, 'anios': anios, 'filas': filas, 'originales': originales,
            'anio_defecto': filas[0]['anio'] if filas else date.today().year}


def resumen_cambios(agregados, quitados, vuelven):
    """«: 3 folios agregados y 2 quitados (vuelven a estar <vuelven>s)» para el flash."""
    partes = []
    if agregados:
        partes.append(f'{agregados} {"folio agregado" if agregados == 1 else "folios agregados"}')
    if quitados:
        n = '' if quitados == 1 else 'n'
        partes.append(f'{quitados} {"quitado" if quitados == 1 else "quitados"} '
                      f'(vuelve{n} a estar {vuelven}{"" if quitados == 1 else "s"})')
    return (': ' + ' y '.join(partes)) if partes else ''


# Cómo se registra cada movimiento (crear_movimiento): de qué estado a cuál.
REGISTRO = {
    EntregaFolio: dict(fecha_field='fechaEntrega', estado_origen=ESTADOS_ENTREGABLES + ('reservado',),
                       estado_destino='entregado', excluir_nulos=True,
                       tabla_audit='entrega_folios'),
    DevolucionFolio: dict(fecha_field='fechaDevolucion', estado_origen='entregado',
                          estado_destino='devuelto', excluir_nulos=False,
                          tabla_audit='devolucion_folios'),
}


def aviso_registro(modelo, encabezados, folios, omitidos):
    """(mensaje, categoría) del flash tras registrar: cuenta entregas o
    devoluciones (encabezados) y aparte sus folios."""
    if modelo is EntregaFolio:
        nombre, estado = plural(encabezados, 'entrega'), 'disponibles'
    else:
        nombre, estado = plural(encabezados, 'devolución', 'devoluciones'), 'entregados'
    msg = (f'{encabezados} {nombre} {plural(encabezados, "registrada")} '
           f'con {folios} {plural(folios, "folio")}')
    if omitidos:
        return (f'{msg}; {omitidos} {plural(omitidos, "folio")} {plural(omitidos, "omitido")} '
                f'porque ya no estaban {estado}. Refresque la lista.', 'warning')
    return msg + '.', 'success'


class ErrorImportacion(Exception):
    """Confirmación de importación que no registra nada (`categoria` del flash)."""

    def __init__(self, mensaje, categoria='danger'):
        super().__init__(mensaje)
        self.categoria = categoria


def registrar_importacion(modelo, items, *, actor, log_audit):
    """Confirm de importar entregas/devoluciones: `items` de parsear_confirmacion
    [(folio_id, usuario_id, fecha, centro_id)] → (encabezados, folios, omitidos).

    El payload viaja en un hidden editable y el estado pudo cambiar desde la
    vista previa: revalida centros y folios contra la DB (duplicado: gana la
    última fila). Un encabezado por (centro, responsable, fecha), como manda el
    Excel por fila; responsable inválido → el actor, que firma la auditoría.
    Lanza ErrorImportacion; no hace commit.
    """
    cids = {cid for *_, cid in items}
    centros = {c.id: c for c in Centro.query.filter(Centro.id.in_(cids))}
    if any(cid not in centros or not centros[cid].activo for cid in cids):
        raise ErrorImportacion('Centro de salud inválido.')
    mapa = {fid: (uid, fecha, cid) for fid, uid, fecha, cid in items}
    if modelo is EntregaFolio:
        folios = Folio.query.filter(Folio.id.in_(list(mapa))).all()
        validos = [f.id for f in folios if motivo_no_entregable(f, mapa[f.id][2]) is None]
        vacio = 'Ningún folio sigue disponible para entrega.'
    else:
        validos = folios_devolubles({fid: cid for fid, (_, _, cid) in mapa.items()},
                                    fechas={fid: f for fid, (_, f, _) in mapa.items()})
        vacio = 'Ningún folio sigue entregado a su centro.'
    if not validos:
        raise ErrorImportacion(vacio, 'warning')
    grupos = {}
    for fid in validos:
        uid, fecha, cid = mapa[fid]
        grupos.setdefault((cid, uid, fecha), []).append(fid)
    encabezados = registrados = omitidos = 0
    for (cid, uid, fecha), fids in grupos.items():
        creados, sin_registrar = crear_movimiento(
            modelo=modelo, folio_ids=fids, fecha=fecha, centro_id=cid,
            user=usuario_activo(uid, actor), actor=actor, log_audit=log_audit,
            **REGISTRO[modelo])
        encabezados += bool(creados)
        registrados += creados
        omitidos += sin_registrar
    return encabezados, registrados, omitidos


def editar_encabezado(modelo, encabezado, *, fecha, actor, log_audit, centro_id=None,
                      recibido_por=None, folio_ids=None, rangos_pedidos=()):
    """Edita una entrega/devolución completa. Todo o nada: lanza ErrorEdicion;
    no hace commit. Devuelve (agregados, quitados).

    El encabezado (fecha; en una entrega además centro y recibió) se copia a
    TODOS sus registros por folio. Con `folio_ids` deja exactamente esos folios
    (editar_folios); None = los folios no se tocan (Inspecciones solo corrige el
    encabezado). El centro de una devolución no se edita: es el de la entrega.
    """
    es_entrega = modelo is EntregaFolio
    registros = registros_de(modelo, encabezado.id)
    anteriores = encabezado.to_dict() | {'rangos': rangos([r.folio for r in registros])}
    # Las reglas del encabezado miran los folios que quedan en él.
    ids = set(folio_ids) if folio_ids is not None else {r.folio_id for r in registros}
    quedan = [r for r in registros if r.folio_id in ids]
    if es_entrega:
        devoluciones = [r.folio.devolucion for r in quedan if r.folio.devolucion]
        cambia_centro = centro_id != encabezado.centroId
        # Con folios ya devueltos, re-apuntar el centro haría divergir para
        # siempre Reportes y Devoluciones; uno transferido ya tiene otro centro.
        if cambia_centro and devoluciones:
            raise ErrorEdicion('Hay folios de esta entrega ya devueltos: '
                               'no puede cambiarse el centro.')
        if cambia_centro and any(r.folio.memoId for r in quedan):
            raise ErrorEdicion('Hay folios de esta entrega con memorándum: el centro '
                               'es el del memo y no puede cambiarse.')
        if cambia_centro and any(r.centroId != encabezado.centroId for r in quedan):
            raise ErrorEdicion('Hay folios de esta entrega transferidos a otro '
                               'centro: no puede cambiarse el centro.')
        if devoluciones and fecha > min(d.fechaDevolucion for d in devoluciones):
            raise ErrorEdicion('La fecha de entrega no puede ser posterior a una '
                               'devolución registrada de sus folios.')
        encabezado.centroId = centro_id
        encabezado.recibidoPor = recibido_por
    else:
        entregas = [r.folio.entrega for r in quedan if r.folio.entrega]
        if entregas and fecha < max(e.fechaEntrega for e in entregas):
            raise ErrorEdicion(MSG_DEVOLUCION_ANTES_ENTREGA + ' de alguno de sus folios.')
    encabezado.fecha = fecha
    for r in registros:
        if es_entrega:
            r.fechaEntrega, r.recibidoPor = fecha, recibido_por
            if cambia_centro:
                r.centroId = centro_id
        else:
            r.fechaDevolucion = fecha
    agregados, quitados = editar_folios(
        modelo=modelo, encabezado=encabezado, folio_ids=folio_ids, actor=actor,
        log_audit=log_audit, rangos=rangos_pedidos) if folio_ids is not None else (0, 0)
    db.session.flush()
    final = registros_de(modelo, encabezado.id)
    log_audit(actor.id, 'UPDATE', encabezado.__tablename__, encabezado.id, anteriores,
              {**encabezado.to_dict(), 'folios': len(final),
               'rangos': rangos([r.folio for r in final]),
               'agregados': agregados, 'quitados': quitados})
    return agregados, quitados


def anular(modelo, encabezado, *, actor, log_audit):
    """Deshace una entrega/devolución completa registrada por error (todos sus
    rangos): borra sus registros y el encabezado, revierte el estado de cada
    folio (_revertir) y audita un solo DELETE con folio_ids y rangos.

    Todo o nada: si algún folio ya no puede revertirse (_no_reversibles) no
    toca ninguno y lanza ErrorEdicion con sus números. FOR UPDATE sobre los
    folios evita la carrera con un cambio de estado concurrente (SQLite lo
    ignora). No hace commit. Devuelve la cantidad de folios.
    """
    es_entrega = modelo is EntregaFolio
    registros = registros_de(modelo, encabezado.id)
    folios = db.session.query(Folio).filter(
        Folio.id.in_([r.folio_id for r in registros])).with_for_update().all()
    bloqueados = _no_reversibles(modelo, folios)
    if bloqueados:
        n = len(bloqueados)
        if es_entrega:
            motivo = plural(n, 'folio ya fue devuelto o cambió de estado',
                            'folios ya fueron devueltos o cambiaron de estado')
        else:
            motivo = plural(n, 'folio ya no está devuelto', 'folios ya no están devueltos')
        nombre = 'La entrega' if es_entrega else 'La devolución'
        raise ErrorEdicion(f'{nombre} #{encabezado.id} no se puede anular: {n} {motivo} '
                           f'({_muestra(bloqueados)}).'
                           + (' Anule antes su devolución.' if es_entrega else ''))
    anteriores = encabezado.to_dict() | {'folio_ids': [r.folio_id for r in registros],
                                         'rangos': rangos([r.folio for r in registros])}
    for f in folios:
        _revertir(modelo, f)
    for r in registros:
        db.session.delete(r)
    db.session.delete(encabezado)
    log_audit(actor.id, 'DELETE', encabezado.__tablename__, encabezado.id, anteriores, None)
    return len(registros)
