// Tabla de ítems estilo factura (components/factura_items.html).
//
//   const tabla = FacturaItems.iniciar({
//       contenedor: document.querySelector('[data-factura]'),
//       validar: async (fila, ctx) => ({ok, mensaje, cantidad?, ids?}),
//       alCambiar: (resumen) => {},          // opcional
//       maxFilas: 50,
//   });
//
// `fila` = {el, n (1..), tipo, tipoNombre, anio, desde, hasta, vacia}.
// `ctx`  = {anteriores: [filas ya validadas], usados: Map(id → n renglón)}:
// cada cambio revalida TODOS los renglones en orden, así un renglón sabe qué
// tomaron los anteriores (folios repetidos, rangos que se cruzan).
// El resumen queda además en form.facturaResumen() para confirmar.js
// (data-confirm-factura). Solo textContent: los nombres vienen de la DB.
(function () {
    'use strict';

    function entero(v) {
        const n = parseInt(v, 10);
        return Number.isFinite(n) && String(n) === String(v).trim() ? n : null;
    }

    function iniciar(opciones) {
        const cont = opciones.contenedor;
        const tabla = cont.querySelector('table');
        const pie = tabla.querySelector('tfoot');
        const totalEl = pie.querySelector('[data-total]');
        const plantilla = cont.querySelector('template');
        const botonAgregar = cont.querySelector('#factura-agregar');
        const avisoLimite = cont.querySelector('#factura-limite');
        const prefijo = cont.dataset.prefijo || null;
        const form = cont.closest('form');
        const registrar = form ? form.querySelector('[data-factura-registrar]') : null;
        const maxFilas = opciones.maxFilas || 50;
        let habilitada = true;
        let resumen = { filas: [], porTipo: {}, total: 0, ids: [], lineas: [], valido: false };
        let corrida = 0;
        let espera = null;
        let ultimos = new Map();  // renglón (tbody) → último resultado de validar

        const filasEl = () => Array.from(tabla.querySelectorAll('tbody[data-fila]'));
        const campo = (el, nombre) => el.querySelector('[data-campo="' + nombre + '"]');

        function leer(el, i) {
            const tipoSel = campo(el, 'tipo');
            const desde = entero(campo(el, 'desde').value);
            const hasta = entero(campo(el, 'hasta').value);
            return {
                el: el, n: i + 1,
                tipo: tipoSel.value ? Number(tipoSel.value) : null,
                tipoNombre: tipoSel.value ? tipoSel.selectedOptions[0].textContent.trim() : '',
                anio: entero(campo(el, 'anio').value),
                desde: desde, hasta: hasta,
                vacia: !tipoSel.value && !campo(el, 'desde').value && !campo(el, 'hasta').value,
            };
        }

        function pintar(fila, r) {
            const cant = campo(fila.el, 'cantidad');
            if (cant.tagName !== 'INPUT') {
                cant.textContent = r.cantidad || 0;
            } else if (cant !== document.activeElement) {
                cant.value = r.cantidad || '';  // no pisar lo que el usuario está escribiendo
            }
            const msg = campo(fila.el, 'mensaje');
            msg.textContent = r.mensaje || '';
            msg.className = r.ok ? 'text-success' : (fila.vacia ? 'text-muted' : 'text-danger');
            fila.el.classList.toggle('factura-fila-error', !r.ok && !fila.vacia);
        }

        function reindexar() {
            filasEl().forEach(function (el, i) {
                if (!prefijo) return;
                el.querySelectorAll('[name]').forEach(function (c) {
                    c.name = c.name.replace(/^[^-]+-\d+-/, prefijo + '-' + i + '-');
                });
            });
            const n = filasEl().length;
            botonAgregar.disabled = !habilitada || n >= maxFilas;
            avisoLimite.hidden = n < maxFilas;
        }

        function pintarPie() {
            pie.querySelectorAll('tr[data-pie-tipo]').forEach(function (tr) { tr.remove(); });
            const totalTr = pie.querySelector('.factura-pie-total');
            Object.keys(resumen.porTipo).sort().forEach(function (nombre) {
                const tr = document.createElement('tr');
                tr.setAttribute('data-pie-tipo', '');
                tr.className = 'small';
                const etiqueta = document.createElement('td');
                etiqueta.colSpan = totalTr.cells[0].colSpan;  // alineado con la fila Total
                etiqueta.className = 'text-end text-muted';
                etiqueta.textContent = nombre;
                const valor = document.createElement('td');
                valor.className = 'text-end';
                valor.textContent = resumen.porTipo[nombre];
                const resto = document.createElement('td');
                resto.colSpan = totalTr.cells[2].colSpan;
                tr.append(etiqueta, valor, resto);
                pie.insertBefore(tr, totalTr);
            });
            totalEl.textContent = resumen.total;
        }

        async function revalidarTodo() {
            const yo = ++corrida;
            const filas = filasEl().map(leer);
            const usados = new Map();
            const anteriores = [];
            const resultados = [];
            const vistos = new Map();
            for (const fila of filas) {
                let r;
                if (!habilitada) {
                    r = { ok: false, mensaje: '' };
                } else if (fila.vacia) {
                    r = { ok: false, mensaje: filas.length > 1 ? 'Renglón vacío: complételo o quítelo.' : '' };
                } else if (!fila.tipo) {
                    r = { ok: false, mensaje: 'Seleccione el tipo de certificado.' };
                } else if (fila.desde === null || fila.hasta === null) {
                    r = { ok: false, mensaje: 'Indique los folios desde y hasta.' };
                } else if (fila.hasta < fila.desde) {
                    r = { ok: false, mensaje: 'El folio «hasta» debe ser mayor o igual a «desde».' };
                } else {
                    try {
                        r = await opciones.validar(fila, { anteriores: anteriores.slice(), usados: usados });
                    } catch (e) {
                        r = { ok: false, mensaje: 'No se pudo validar el renglón. Intente de nuevo.' };
                    }
                }
                if (yo !== corrida) return;  // otro cambio empezó una corrida nueva
                if (r.cantidad === undefined) {
                    r.cantidad = r.ok ? fila.hasta - fila.desde + 1 : 0;
                }
                if (r.ok && fila.el.dataset.dividido) {
                    r.mensaje += '\nSe dividió en ' + fila.el.dataset.dividido
                        + ' renglones: el rango tenía folios no disponibles.';
                }
                vistos.set(fila.el, r);
                (r.ids || []).forEach(function (id) { if (!usados.has(id)) usados.set(id, fila.n); });
                anteriores.push(fila);
                resultados.push({ fila: fila, r: r });
                pintar(fila, r);
            }
            ultimos = vistos;
            const porTipo = {};
            let total = 0;
            const lineas = [];
            resultados.forEach(function (x) {
                if (!x.r.ok) return;
                porTipo[x.fila.tipoNombre] = (porTipo[x.fila.tipoNombre] || 0) + x.r.cantidad;
                total += x.r.cantidad;
                lineas.push(x.fila.tipoNombre + ' ' + x.fila.anio + ': ' + x.fila.desde
                    + '–' + x.fila.hasta + ' (' + x.r.cantidad + ')');
            });
            resumen = {
                filas: resultados.map(function (x) { return Object.assign({ ok: x.r.ok, cantidad: x.r.cantidad }, x.fila); }),
                porTipo: porTipo, total: total, lineas: lineas,
                ids: Array.from(usados.keys()),
                valido: habilitada && resultados.length > 0 && total > 0
                    && resultados.every(function (x) { return x.r.ok; }),
            };
            pintarPie();
            if (registrar) registrar.disabled = !resumen.valido;
            if (opciones.alCambiar) opciones.alCambiar(resumen);
        }

        function programar() {
            clearTimeout(espera);
            espera = setTimeout(revalidarTodo, 250);
        }

        function agregar(valores, despues) {
            if (filasEl().length >= maxFilas) return null;
            const nueva = plantilla.content.firstElementChild.cloneNode(true);
            nueva.querySelectorAll('[name]').forEach(function (c) {
                c.name = c.name.replace('__i__', '0');
            });
            valores = valores || {};
            const ultima = filasEl().slice(-1)[0];
            // Un renglón nuevo hereda tipo y año del anterior: lo habitual es seguir el talonario.
            const base = ultima ? leer(ultima, 0) : {};
            if (valores.tipo || base.tipo) campo(nueva, 'tipo').value = String(valores.tipo || base.tipo);
            if (valores.anio || base.anio) campo(nueva, 'anio').value = String(valores.anio || base.anio);
            if (valores.desde != null) campo(nueva, 'desde').value = valores.desde;
            if (valores.hasta != null) campo(nueva, 'hasta').value = valores.hasta;
            if (despues) despues.after(nueva); else pie.before(nueva);
            reindexar();
            programar();
            return nueva;
        }

        // Un renglón es siempre un tramo continuo: si el validador encontró
        // huecos (folios no disponibles, ya en otro renglón, devueltos vacíos
        // mezclados), el renglón se reemplaza por uno por tramo, en su lugar.
        // Corre al salir del renglón y tras «Usar sugerido» o la propuesta de
        // «Desde», nunca mientras se escribe. Sin espacio para los renglones (maxFilas) queda como está
        // y el mensaje lista los tramos. `el` ausente: todos los renglones.
        async function dividir(el) {
            // La página puede estar calculando «Hasta» desde «Cantidad».
            if (el && el.calculoPendiente) await el.calculoPendiente;
            clearTimeout(espera);
            await revalidarTodo();
            let cambio = false;
            (el ? [el] : filasEl()).forEach(function (fila) {
                const r = ultimos.get(fila);
                if (!r || !r.ok || !r.tramos || r.tramos.length < 2) return;
                if (filasEl().length + r.tramos.length - 1 > maxFilas) return;
                const datos = leer(fila, 0);
                campo(fila, 'desde').value = r.tramos[0][0];
                campo(fila, 'hasta').value = r.tramos[0][1];
                fila.dataset.dividido = r.tramos.length;
                let ref = fila;
                r.tramos.slice(1).forEach(function (t) {
                    ref = agregar({tipo: datos.tipo, anio: datos.anio, desde: t[0], hasta: t[1]}, ref);
                });
                cambio = true;
            });
            if (cambio) {
                clearTimeout(espera);
                await revalidarTodo();
            }
        }

        function quitar(el) {
            if (filasEl().length === 1) {
                campo(el, 'tipo').value = '';
                campo(el, 'desde').value = '';
                campo(el, 'hasta').value = '';
            } else {
                el.remove();
            }
            reindexar();
            programar();
        }

        // Quita los renglones vacíos (p. ej. antes de que «Usar sugerido» los llene).
        function vaciar() {
            filasEl().forEach(function (el, i) { if (i > 0) el.remove(); });
            const primera = filasEl()[0];
            campo(primera, 'tipo').value = '';
            campo(primera, 'desde').value = '';
            campo(primera, 'hasta').value = '';
            reindexar();
        }

        function habilitar(si) {
            habilitada = si;
            tabla.querySelectorAll('select, input, button').forEach(function (c) { c.disabled = !si; });
            reindexar();
            programar();
        }

        tabla.addEventListener('input', function (e) {
            // Editar el rango a mano borra la nota «Se dividió…» de ese renglón.
            if (e.target.matches('[data-campo=desde], [data-campo=hasta]')) {
                delete e.target.closest('tbody[data-fila]').dataset.dividido;
            }
            programar();
        });
        tabla.addEventListener('change', programar);
        // Se divide al SALIR del renglón (no de cada campo): mientras el foco
        // pasa de Desde a Hasta el rango todavía está a medio escribir.
        tabla.addEventListener('focusout', function (e) {
            const fila = e.target.closest('tbody[data-fila]');
            if (fila && !(e.relatedTarget && fila.contains(e.relatedTarget))) dividir(fila);
        });
        tabla.addEventListener('click', function (e) {
            const boton = e.target.closest('[data-quitar-fila]');
            if (boton) quitar(boton.closest('tbody[data-fila]'));
        });
        // Enter en un renglón no envía el formulario: el envío es solo con Registrar.
        tabla.addEventListener('keydown', function (e) {
            if (e.key === 'Enter' && e.target.matches('input')) e.preventDefault();
        });
        botonAgregar.addEventListener('click', function () {
            const nueva = agregar();
            if (nueva) campo(nueva, 'desde').focus();
        });

        const api = {
            agregar: agregar, quitar: quitar, vaciar: vaciar, habilitar: habilitar, dividir: dividir,
            revalidarTodo: revalidarTodo, filas: function () { return filasEl().map(leer); },
            resumen: function () { return resumen; },
        };
        if (form) form.facturaResumen = api.resumen;
        reindexar();
        if (registrar) registrar.disabled = true;
        revalidarTodo();
        return api;
    }

    // Validador para entrega/devolución: el renglón vale por los folios de la
    // lista (disponibles o pendientes) que caen en su rango. Un rango con huecos
    // registra solo los válidos y lo dice («48 de 50 disponibles; no: 1031, 1040»).
    //   cargar(tipo, anio) → Promise<[{id, folio, texto}]> (la página cachea)
    //   adjetivo: 'disponibles' | 'pendientes'
    // Devuelve {validar, itemDe(id)}.
    function validadorPorFolios(cargar, adjetivo) {
        const porId = new Map();
        const MAX_LISTA = 10;
        async function validar(fila, ctx) {
            const items = await cargar(fila.tipo, fila.anio);
            items.forEach(function (i) { porId.set(i.id, i); });
            const todos = items.filter(function (i) { return i.folio >= fila.desde && i.folio <= fila.hasta; });
            // Devueltos vacíos: solo entran si el renglón es de puros vacíos
            // (pedido explícito); mezclados con la secuencia se saltan.
            const saltados = todos.some(function (i) { return !i.vacio; })
                ? todos.filter(function (i) { return i.vacio; }) : [];
            const enRango = todos.filter(function (i) { return saltados.indexOf(i) < 0; });
            const propios = enRango.filter(function (i) { return !ctx.usados.has(i.id); });
            const repetidos = enRango.filter(function (i) { return ctx.usados.has(i.id); });
            const pedidos = fila.hasta - fila.desde + 1;
            const partes = [propios.length + ' de ' + pedidos + ' ' + adjetivo];
            if (todos.length && todos.length === enRango.length && enRango.every(function (i) { return i.vacio; })) {
                partes[0] += ' (devueltos vacíos)';
            }
            if (saltados.length) {
                partes.push(saltados.length + (saltados.length === 1 ? ' devuelto vacío se salta' : ' devueltos vacíos se saltan')
                    + ' (' + saltados.slice(0, MAX_LISTA).map(function (i) { return i.folio; }).join(', ')
                    + (saltados.length > MAX_LISTA ? '…' : '') + '; para entregarlos, póngalos en un renglón aparte)');
            }
            const faltantes = pedidos - todos.length;
            if (faltantes > 0 && faltantes <= MAX_LISTA) {
                // Pocos huecos: se nombran («28 de 29 disponibles; no: 1040»).
                const hay = new Set(todos.map(function (i) { return i.folio; }));
                const faltan = [];
                for (let n = fila.desde; n <= fila.hasta; n++) {
                    if (!hay.has(n)) faltan.push(n);
                }
                partes.push('no: ' + faltan.join(', '));
            }
            // Muchos huecos (p. ej. el rango salta de un lote a otro): un
            // tramo por línea con su cantidad, para ver qué folios toma.
            let lineas = [];
            if (faltantes > MAX_LISTA && propios.length) {
                const t = tramosDe(propios.map(function (i) { return i.folio; }));
                partes[0] = propios.length + ' ' + adjetivo + (t.length > 1 ? ' en ' + t.length + ' tramos:' : ':');
                lineas = t.slice(0, MAX_LISTA).map(function (x) {
                    const n = x[1] - x[0] + 1;
                    return '• ' + (n > 1 ? x[0] + '–' + x[1] : x[0]) + ' (' + n + (n === 1 ? ' folio)' : ' folios)');
                });
                if (t.length > MAX_LISTA) lineas.push('• … y ' + (t.length - MAX_LISTA) + ' tramos más');
            }
            if (repetidos.length) {
                const n = ctx.usados.get(repetidos[0].id);
                partes.push(repetidos.length + ' ya en el renglón ' + n);
            }
            if (!propios.length) {
                const detalle = partes.slice(1).join('; ');
                return {ok: false, cantidad: 0, mensaje: 'Ninguno ' + adjetivo.replace(/s$/, '')
                    + ' en el rango' + (detalle ? ' (' + detalle + ')' : '') + '.'};
            }
            return {ok: true, cantidad: propios.length, ids: propios.map(function (i) { return i.id; }),
                    tramos: tramosDe(propios.map(function (i) { return i.folio; })),
                    mensaje: [partes.join('; ')].concat(lineas).join('\n')};
        }
        return {validar: validar, itemDe: function (id) { return porId.get(id); }};
    }

    // [1027, 1028, 1029, 1031] → '1027–1029, 1031'; con `max`, solo los
    // primeros `max` tramos y '…'.
    function tramosDe(nums) {  // → [[desde, hasta], …]
        const out = [];
        nums.slice().sort(function (a, b) { return a - b; }).forEach(function (n) {
            const t = out[out.length - 1];
            if (t && n === t[1] + 1) t[1] = n; else if (!t || n !== t[1]) out.push([n, n]);
        });
        return out;
    }

    function tramos(nums, max) {
        const out = tramosDe(nums);
        const texto = out.slice(0, max || out.length).map(function (t) {
            return t[1] > t[0] ? t[0] + '–' + t[1] : String(t[0]);
        });
        return texto.join(', ') + (max && out.length > max ? ', …' : '');
    }

    // Copia los ids del resumen al <select multiple name="folio_ids"> oculto:
    // viaja en el POST y lo lee confirmar.js (data-confirm-lista).
    // Cada opción lleva data-folio/anio/tipo para que el diálogo arme rangos.
    function llenarSelect(select, ids, itemDe) {
        select.replaceChildren();
        ids.forEach(function (id) {
            const item = itemDe(id);
            const opt = document.createElement('option');
            opt.value = id;
            opt.textContent = item.texto;
            opt.dataset.folio = item.folio;
            opt.dataset.anio = item.anio;
            opt.dataset.tipo = item.tipo_nombre;
            opt.selected = true;
            select.appendChild(opt);
        });
    }

    window.FacturaItems = { iniciar: iniciar, validadorPorFolios: validadorPorFolios, llenarSelect: llenarSelect,
                            tramos: tramos };
})();
