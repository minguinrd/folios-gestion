// Editor de folios de una entrega/devolución (components/editor_folios.html).
// Valida cada renglón contra /<id>/api/folios (los que el encabezado puede
// tener); un rango con folios de otro encabezado es un error del renglón. Arma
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
            // Superposición: el renglón queda inválido (no deja guardar) y nombra
            // los folios y el centro de cada entrega/devolución con que choca.
            const grupos = new Map();
            choques.forEach(function (o) {
                const clave = o.encabezado + '|' + o.centro;
                if (!grupos.has(clave)) grupos.set(clave, {enc: o.encabezado, centro: o.centro, nums: []});
                grupos.get(clave).nums.push(o.folio);
            });
            const detalle = Array.from(grupos.values()).map(function (g) {
                return (g.enc ? '#' + g.enc : 'sin número') + ' (' + g.centro + '): ' + tramos(g.nums);
            }).join('; ');
            return {ok: false, cantidad: 0, mensaje: (choques.length === 1 ? '1 folio se cruza' : choques.length + ' folios se cruzan')
                + ' con otra ' + d.nombre + ' — ' + detalle + '. Quítelos del rango para poder guardar.'};
        }
        return r;
    }

    // [1027, 1028, 1029, 1031] → '1027–1029, 1031'
    function tramos(nums) {
        const out = [];
        nums.slice().sort(function (a, b) { return a - b; }).forEach(function (n) {
            const t = out[out.length - 1];
            if (t && n === t[1] + 1) t[1] = n; else if (!t || n !== t[1]) out.push([n, n]);
        });
        return out.map(function (t) { return t[1] > t[0] ? t[0] + '–' + t[1] : String(t[0]); }).join(', ');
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
        document.getElementById('editor-rangos').value = JSON.stringify(resumen.filas
            .filter(function (x) { return x.tipo && x.anio && x.desde !== null && x.hasta !== null; })
            .map(function (x) { return {tipo: x.tipo, anio: x.anio, desde: x.desde, hasta: x.hasta}; }));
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
