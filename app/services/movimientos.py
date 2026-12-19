"""Lógica compartida entre entregas y devoluciones de folios.

Ambos blueprints hacen lo mismo con estados espejo: entregar pasa
`disponible -> entregado` y devolver `entregado -> devuelto`. Centralizar aquí
choices y consultas de API evita que un cambio llegue a uno y no al otro.
Ningún edit cambia de folio: los estados solo los tocan la creación.

Excepción: devolver en blanco (`liberar_en_blanco`) mueve la entrega a
`devolucion_vacia_folios` (historial del detalle del folio) y deja el folio
`devuelto_vacio`, que se puede entregar otra vez como uno `disponible`.
"""

from datetime import date
from itertools import groupby

from sqlalchemy import func, text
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
from app.services.queries import numero_contiene, resolver_usuario_nombre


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


def choices_folio_actual(fid):
    """Un solo choice para editar entrega/devolución: el folio de ese registro.

    El folio no se cambia desde editar; cualquier otro valor en el POST queda
    fuera de choices y la validación lo rechaza.
    """
    if not fid:
        return []
    folio = db.session.get(Folio, fid)
    if folio is None:
        return []
    return [(folio.id, f'Folio {folio.folio}')]


def choices_folios_entrega(folio_ids):
    """Choices de creación de entrega: solo los folios enviados y disponibles."""
    if not folio_ids:
        return []
    folios = Folio.query.filter(
        Folio.id.in_(folio_ids),
        Folio.estado.in_(ESTADOS_ENTREGABLES),
        Folio.nulo.is_(False),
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
    query = Folio.query.filter(Folio.estado.in_(ESTADOS_ENTREGABLES), Folio.nulo.is_(False))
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
            if folio.estado not in (ESTADOS_ENTREGABLES if estado == 'disponible' else (estado,)):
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
                fechaDevolucion=fecha, userId=actor.id)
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
                     log_audit, actor=None, extra=None):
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
                           **(extra or {}))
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
                salida.append({'tipo': tipo, 'anio': anio, 'desde': f.folio,
                               'hasta': f.folio, 'cantidad': 1})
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
