// Editor de folios de una entrega/devolución (components/editor_folios.html).
// Valida cada renglón contra /<id>/api/folios (los que el encabezado puede
// tener) y avisa los folios del rango que ya están en otro encabezado. Arma
// la confirmación con lo que cambia: agregados y quitados. Solo textContent.
(function () {
    'use strict';
    const cont = document.querySelector('[data-editor-folios]');
    if (!cont) return;
    const form = cont.closest('form');
    const d = cont.dataset;
    const select = document.getElementById('folio-select');
    const aviso = document.getElementById('editor-aviso');
    const originales = JSON.parse(document.getElementById('folios-originales').textContent);
    const idsOriginales = new Set(originales.map(function (o) { return o.id; }));
    const registrar = form.querySelector('[data-factura-registrar]');
    const cache = new Map();

    function datos(tipo, anio) {
        const clave = tipo + '|' + anio;
        if (!cache.has(clave)) {
            const p = fetch(d.url + '?' + new URLSearchParams({tipo: tipo, anio: anio}))
                .then(function (r) {
                    if (!r.ok) throw new Error('HTTP ' + r.status);
                    return r.json();
                });
            p.catch(function () { cache.delete(clave); });  // un error no queda cacheado
            cache.set(clave, p);
        }
        return cache.get(clave);
    }

    const base = FacturaItems.validadorPorFolios(function (tipo, anio) {
        return datos(tipo, anio).then(function (x) { return x.libres; });
    }, d.adjetivo);

    async function validar(fila, ctx) {
        const r = await base.validar(fila, ctx);
        const choques = (await datos(fila.tipo, fila.anio)).ocupados.filter(function (o) {
            return o.folio >= fila.desde && o.folio <= fila.hasta;
        });
        if (choques.length) {
            const en = Array.from(new Set(choques.map(function (o) { return o.encabezado; })))
                .sort(function (a, b) { return a - b; })
                .map(function (n) { return '#' + n; }).join(', ');
            r.mensaje = r.mensaje.replace(/\.$/, '') + '; ' + choques.length
                + (choques.length === 1 ? ' ya está' : ' ya están') + ' en otra ' + d.nombre
                + ' (' + en + '): no se ' + (choques.length === 1 ? 'toma' : 'toman');
        }
        return r;
    }

    function muestra(nums) {
        nums = nums.slice().sort(function (a, b) { return a - b; });
        return nums.slice(0, 10).join(', ') + (nums.length > 10 ? ' …' : '');
    }

    function pintarAviso(clase, texto) {
        aviso.hidden = !texto;
        aviso.className = 'alert py-2 small alert-' + clase;
        aviso.textContent = texto || '';
    }

    function alCambiar(resumen) {
        FacturaItems.llenarSelect(select, resumen.ids, base.itemDe);
        const nuevos = new Set(resumen.ids);
        const quitados = originales.filter(function (o) { return !nuevos.has(o.id); });
        const agregados = resumen.ids.filter(function (id) { return !idsOriginales.has(id); }).length;
        const fijos = quitados.filter(function (o) { return o.fijo; });
        const f = function (n) { return n === 1 ? '1 folio' : n + ' folios'; };

        if (fijos.length) {
            pintarAviso('danger', 'No se pueden quitar ' + f(fijos.length) + ' que ' + d.fijoTexto
                + ' (' + muestra(fijos.map(function (o) { return o.folio; })) + '). Vuelva a incluirlos.');
            if (registrar) registrar.disabled = true;
        } else if (quitados.length) {
            pintarAviso('warning', 'Se quitarán ' + f(quitados.length) + ' de la ' + d.nombre + ' ('
                + muestra(quitados.map(function (o) { return o.folio; })) + '): vuelven a estar '
                + d.vuelven + '.');
        } else {
            pintarAviso('', '');
        }

        const partes = [];
        if (agregados) partes.push('se agregan ' + f(agregados));
        if (quitados.length) partes.push('se quitan ' + f(quitados.length) + ' (vuelven a estar ' + d.vuelven + ')');
        form.setAttribute('data-text', partes.length
            ? 'Cambios en los folios: ' + partes.join(' y ') + '.'
            : 'Los folios no cambian.');
        // Quitar folios es lo delicado: botón de confirmar en rojo.
        form.setAttribute('data-icon', quitados.length ? 'danger' : 'question');
    }

    FacturaItems.iniciar({
        contenedor: cont.querySelector('[data-factura]'),
        maxFilas: 50,
        validar: validar,
        alCambiar: alCambiar,
    });
})();
