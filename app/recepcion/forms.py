import re

from flask import request
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import FieldList, Form, FormField, IntegerField, SelectField, SubmitField
from wtforms.validators import DataRequired, NumberRange
from datetime import date

from app.form_fields import FechaLatinaField, NoFutura
from app.services.mensajes import msg_solape

# Tope de folios por recepción: sin él un solo POST puede pedir un rango de
# millones y dejar el servidor insertando filas durante minutos.
MAX_FOLIOS_POR_RECEPCION = 10000

# Columnas `folioInicial`/`folioFinal` son db.Integer: más allá del máximo
# de INT, MariaDB en modo strict tira DataError (500) al hacer flush.
FOLIO_MAX = 2147483647

# Renglones por envío en Nueva recepción (estilo factura).
MAX_RENGLONES_RECEPCION = 50


def detectar_solape(anioCert, tipoCert_id, folioInicial, folioFinal,
                    excluir_id=None, bloquear=False):
    """Devuelve el rango existente que se cruza con estos valores, o None.

    `excluir_id` ignora una recepción propia: al editar, su rango actual se
    cruza siempre consigo mismo.

    `bloquear=True` hace lectura de bloqueo (FOR UPDATE): bajo REPEATABLE
    READ (default de MariaDB) una lectura consistente normal ve el snapshot
    de la primera lectura de la transacción, anterior al lock, y se perdería
    un commit concurrente. Solo aporta en MariaDB; SQLite (tests) lo ignora.
    """
    from app.models.recepcion_folio import RecepcionFolio
    query = RecepcionFolio.query.filter(
        RecepcionFolio.anioCert == anioCert,
        RecepcionFolio.tipoCert_id == tipoCert_id,
        RecepcionFolio.folioInicial <= folioFinal,
        RecepcionFolio.folioFinal >= folioInicial,
    )
    if excluir_id is not None:
        query = query.filter(RecepcionFolio.id != excluir_id)
    if bloquear:
        query = query.with_for_update()
    return query.first()


class RecepcionForm(FlaskForm):
    fecha = FechaLatinaField('Fecha de Recepción', validators=[
        DataRequired(message='Seleccione una fecha.'),
        NoFutura(),
    ], default=date.today)
    anioCert = IntegerField('Año del Certificado', validators=[
        DataRequired(message='Este campo es obligatorio.'),
        NumberRange(min=2000, max=2100, message='Ingrese un año entre 2000 y 2100.'),
    ])
    tipoCert = SelectField('Tipo de Certificado', coerce=int, validators=[
        DataRequired(message='Seleccione un tipo de certificado.'),
    ])
    folioInicial = IntegerField('Folio Inicial', validators=[
        DataRequired(message='Este campo es obligatorio.'),
        NumberRange(min=1, max=FOLIO_MAX,
                    message=f'Ingrese un número de folio entre 1 y {FOLIO_MAX}.'),
    ])
    folioFinal = IntegerField('Folio Final', validators=[
        DataRequired(message='Este campo es obligatorio.'),
        NumberRange(min=1, max=FOLIO_MAX,
                    message=f'Ingrese un número de folio entre 1 y {FOLIO_MAX}.'),
    ])
    submit = SubmitField('Registrar Recepción')
    # Las ediciones lo sobrescriben por instancia: su propio rango no cuenta
    # como solape.
    excluir_id = None

    @property
    def total_folios(self):
        if self.folioInicial.data is None or self.folioFinal.data is None:
            return None
        return self.folioFinal.data - self.folioInicial.data + 1

    def validate_on_submit(self):
        if not super().validate_on_submit():
            return False
        if self.folioFinal.data < self.folioInicial.data:
            self.folioFinal.errors.append('El folio final debe ser mayor o igual al folio inicial.')
            return False

        total = self.total_folios
        if total > MAX_FOLIOS_POR_RECEPCION:
            self.folioFinal.errors.append(
                f'El rango no puede superar {MAX_FOLIOS_POR_RECEPCION} folios '
                f'(pidió {total}). Divida la recepción en varias.'
            )
            return False

        solape = detectar_solape(self.anioCert.data, self.tipoCert.data,
                                 self.folioInicial.data, self.folioFinal.data,
                                 excluir_id=self.excluir_id)
        if solape:
            self.folioInicial.errors.append(msg_solape(
                self.folioInicial.data, self.folioFinal.data,
                solape.folioInicial, solape.folioFinal,
            ))
            return False
        return True


class RecepcionItemForm(Form):
    """Un renglón (rango) de Nueva recepción. Sin CSRF: va dentro de RecepcionLoteForm."""
    anioCert = IntegerField('Año', validators=[
        DataRequired(message='Indique el año.'),
        NumberRange(min=2000, max=2100, message='Ingrese un año entre 2000 y 2100.'),
    ])
    tipoCert = SelectField('Tipo', coerce=int, validators=[
        DataRequired(message='Seleccione un tipo de certificado.'),
    ])
    folioInicial = IntegerField('Desde', validators=[
        DataRequired(message='Indique el folio inicial.'),
        NumberRange(min=1, max=FOLIO_MAX,
                    message=f'Ingrese un número de folio entre 1 y {FOLIO_MAX}.'),
    ])
    folioFinal = IntegerField('Hasta', validators=[
        DataRequired(message='Indique el folio final.'),
        NumberRange(min=1, max=FOLIO_MAX,
                    message=f'Ingrese un número de folio entre 1 y {FOLIO_MAX}.'),
    ])


class RecepcionLoteForm(FlaskForm):
    """Nueva recepción: fecha + renglones; se guardan todos o ninguno."""
    fecha = FechaLatinaField('Fecha de Recepción', validators=[
        DataRequired(message='Seleccione una fecha.'),
        NoFutura(),
    ], default=date.today)
    items = FieldList(FormField(RecepcionItemForm), min_entries=1,
                      max_entries=MAX_RENGLONES_RECEPCION)
    submit = SubmitField('Registrar Recepción')

    def set_tipos(self, choices):
        for item in self.items:
            item.tipoCert.choices = choices

    def validate_on_submit(self):
        # FieldList descarta en silencio los renglones por encima de max_entries:
        # se cuentan los enviados para rechazar en vez de guardar a medias.
        enviados = {m.group(1) for k in request.form
                    if (m := re.match(r'items-(\d+)-', k))}
        if len(enviados) > MAX_RENGLONES_RECEPCION:
            super().validate_on_submit()
            self.items.errors.append(
                f'Una recepción admite hasta {MAX_RENGLONES_RECEPCION} renglones '
                f'(envió {len(enviados)}).')
            return False
        if not super().validate_on_submit():
            return False
        ok = True
        vistos = []  # (n.º renglón, año, tipo, inicial, final)
        for n, item in enumerate(self.items, start=1):
            ini, fin = item.folioInicial.data, item.folioFinal.data
            anio, tipo = item.anioCert.data, item.tipoCert.data
            if fin < ini:
                item.folioFinal.errors.append('El folio final debe ser mayor o igual al inicial.')
                ok = False
                continue
            if fin - ini + 1 > MAX_FOLIOS_POR_RECEPCION:
                item.folioFinal.errors.append(
                    f'Un renglón no puede superar {MAX_FOLIOS_POR_RECEPCION} folios '
                    f'(pidió {fin - ini + 1}).')
                ok = False
                continue
            cruce = next((m for m, a, t, i, f in vistos
                          if a == anio and t == tipo and i <= fin and f >= ini), None)
            if cruce:
                item.folioInicial.errors.append(f'Se cruza con el renglón {cruce}.')
                ok = False
            solape = detectar_solape(anio, tipo, ini, fin)
            if solape:
                item.folioInicial.errors.append(msg_solape(
                    ini, fin, solape.folioInicial, solape.folioFinal))
                ok = False
            vistos.append((n, anio, tipo, ini, fin))
        return ok


class EditarRecepcionForm(RecepcionForm):
    """RecepcionForm + responsable. La vista carga los choices de tipoCert y
    usuario (create no tiene usuario, por eso no vive en la clase base)."""
    usuario = SelectField('Responsable', coerce=int, validators=[
        DataRequired(message='Seleccione un responsable.'),
    ])
    submit = SubmitField('Guardar cambios')


class ImportarRecepcionForm(FlaskForm):
    archivo = FileField('Archivo Excel (.xlsx)', validators=[
        FileRequired(message='Seleccione un archivo.'),
        FileAllowed(['xlsx'], message='El archivo debe ser un Excel (.xlsx).'),
    ])
    submit = SubmitField('Validar archivo')
