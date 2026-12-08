/*
 * Subida de escaneos por tandas con barra de avance.
 *
 * El formulario admite hasta data-max-archivos JPG a la vez. Un solo POST con
 * miles de archivos no cabe en MAX_CONTENT_LENGTH (32 MB) ni en el límite de
 * partes de formulario de Werkzeug, así que se envían en peticiones
 * secuenciales (LOTE_ARCHIVOS archivos o LOTE_BYTES, lo que se alcance
 * primero) al mismo endpoint, que responde JSON con Accept: application/json.
 * El servidor sigue siendo el único que valida nombre y contenido.
 *
 * Sin JavaScript el formulario envía un POST normal (hasta data-max-peticion
 * archivos). Todo el DOM dinámico se arma con textContent (CSP, sin innerHTML).
 */
(function () {
    'use strict';

    const form = document.getElementById('form-escaneos');
    if (!form) return;

    const MAX_ARCHIVOS = parseInt(form.dataset.maxArchivos, 10) || 2000;
    const LOTE_ARCHIVOS = Math.min(50, parseInt(form.dataset.maxPeticion, 10) || 50);
    // Margen bajo los 32 MB de MAX_CONTENT_LENGTH por la cabecera multipart.
    const LOTE_BYTES = 24 * 1024 * 1024;

    const entrada = document.getElementById('archivos');
    const botonEnviar = form.querySelector('[type="submit"]');
    const errorCampo = document.getElementById('archivos-error');
    const panel = document.getElementById('progreso-escaneos');
    const textoAvance = document.getElementById('progreso-texto');
    const textoPct = document.getElementById('progreso-porcentaje');
    const barra = document.getElementById('progreso-barra');
    const aviso = document.getElementById('progreso-aviso');
    const botonCancelar = document.getElementById('progreso-cancelar');
    const resultado = document.getElementById('resultado-js');
    const resumen = document.getElementById('resultado-js-resumen');
    const filas = document.getElementById('resultado-js-filas');
    const reporteServidor = document.getElementById('reporte-servidor');

    const ETIQUETAS = {
        marcado: ['Marcado', 'bg-success'],
        sin_coincidencia: ['Sin coincidencia', 'bg-warning text-dark'],
        nombre_invalido: ['Nombre inválido', 'bg-danger'],
        contenido_invalido: ['No es un JPG', 'bg-danger'],
        error_guardar: ['Error al guardar', 'bg-danger'],
        no_enviado: ['No enviado', 'bg-secondary']
    };

    let enCurso = false;
    let cancelado = false;
    let xhrActual = null;

    function formatoNumero(n) {
        return n.toLocaleString('es-DO');
    }

    function mostrarError(msg) {
        errorCampo.textContent = msg;
        errorCampo.hidden = !msg;
    }

    function armarTandas(archivos) {
        const tandas = [];
        let actual = [];
        let bytes = 0;
        archivos.forEach(function (f) {
            if (actual.length && (actual.length >= LOTE_ARCHIVOS || bytes + f.size > LOTE_BYTES)) {
                tandas.push(actual);
                actual = [];
                bytes = 0;
            }
            actual.push(f);
            bytes += f.size;
        });
        if (actual.length) tandas.push(actual);
        return tandas;
    }

    function pintarAvance(subidos, totalArchivos, bytesHechos, bytesTotal) {
        const pct = bytesTotal ? Math.min(100, Math.floor(bytesHechos * 100 / bytesTotal)) : 100;
        barra.style.width = pct + '%';
        barra.setAttribute('aria-valuenow', String(pct));
        textoPct.textContent = pct + ' %';
        textoAvance.textContent = 'Subiendo… ' + formatoNumero(subidos) + ' de ' +
            formatoNumero(totalArchivos) + ' archivos';
    }

    // Una petición: resuelve {ok, datos, mensaje}. Nunca rechaza.
    function enviarTanda(tanda, alProgreso) {
        return new Promise(function (resolve) {
            const datos = new FormData();
            datos.append('csrf_token', form.querySelector('[name="csrf_token"]').value);
            datos.append('anio', form.elements.anio.value);
            datos.append('tipo', form.elements.tipo.value);
            tanda.forEach(function (f) { datos.append('archivos', f, f.name); });

            const xhr = new XMLHttpRequest();
            xhrActual = xhr;
            xhr.open('POST', form.getAttribute('action') || window.location.href);
            xhr.setRequestHeader('Accept', 'application/json');
            xhr.upload.addEventListener('progress', function (e) {
                if (e.lengthComputable) alProgreso(e.loaded / e.total);
            });
            xhr.addEventListener('load', function () {
                let cuerpo = null;
                try { cuerpo = JSON.parse(xhr.responseText); } catch (err) { /* HTML: sesión vencida, proxy… */ }
                if (xhr.status === 200 && cuerpo && Array.isArray(cuerpo.resultados)) {
                    resolve({ok: true, datos: cuerpo});
                    return;
                }
                let msg = (cuerpo && cuerpo.error) || '';
                if (!msg) {
                    if (xhr.status === 413) msg = 'La tanda supera el tamaño máximo permitido por el servidor.';
                    else if (xhr.status === 429) msg = 'Demasiadas peticiones; espere unos minutos.';
                    else if (xhr.status === 200) msg = 'Respuesta inesperada (¿la sesión venció?). Recargue e inicie sesión.';
                    else msg = 'El servidor respondió con error ' + xhr.status + '.';
                }
                resolve({ok: false, mensaje: msg, fatal: xhr.status !== 500 && xhr.status !== 502 &&
                         xhr.status !== 503 && xhr.status !== 504});
            });
            xhr.addEventListener('error', function () {
                resolve({ok: false, mensaje: 'Se perdió la conexión con el servidor.', fatal: false});
            });
            xhr.addEventListener('abort', function () {
                resolve({ok: false, mensaje: 'Subida cancelada.', fatal: true, cancelada: true});
            });
            xhr.send(datos);
        });
    }

    function celda(tr, texto) {
        const td = document.createElement('td');
        td.textContent = texto;
        tr.appendChild(td);
        return td;
    }

    function pintarFila(r) {
        const tr = document.createElement('tr');
        celda(tr, r.nombre);
        celda(tr, r.numero !== null && r.numero !== undefined ? String(r.numero) : '—');
        celda(tr, r.folios ? 'Sí' : '—');
        const td = document.createElement('td');
        const etq = ETIQUETAS[r.estado] || [r.estado, 'bg-secondary'];
        const badge = document.createElement('span');
        badge.className = 'badge ' + etq[1];
        badge.textContent = etq[0];
        td.appendChild(badge);
        if (r.reemplazado) {
            const extra = document.createElement('span');
            extra.className = 'badge bg-info text-dark ms-1';
            extra.textContent = 'Reemplazó el anterior';
            td.appendChild(extra);
        }
        tr.appendChild(td);
        filas.appendChild(tr);
    }

    function alerta(clase, icono, partes) {
        const div = document.createElement('div');
        div.className = 'alert ' + clase;
        const i = document.createElement('i');
        i.className = 'fas ' + icono + ' me-1';
        div.appendChild(i);
        partes.forEach(function (p) {
            if (typeof p === 'string') {
                div.appendChild(document.createTextNode(p));
            } else {
                const b = document.createElement('strong');
                b.textContent = p.n;
                div.appendChild(b);
            }
        });
        return div;
    }

    function pintarResumen(t, detenido, noEnviados) {
        resumen.replaceChildren();
        resumen.appendChild(alerta('alert-info', 'fa-list-check', [
            {n: formatoNumero(t.marcados)}, ' archivo(s) con folio marcado, ',
            {n: formatoNumero(t.sin_coincidencia)}, ' sin coincidencia, ',
            {n: formatoNumero(t.invalidos)}, ' inválido(s), ',
            {n: formatoNumero(t.errores)}, ' error al guardar.'
        ]));
        if (t.reemplazados) {
            resumen.appendChild(alerta('alert-warning', 'fa-triangle-exclamation', [
                {n: formatoNumero(t.reemplazados)}, ' escaneo(s) existente(s) reemplazado(s).'
            ]));
        }
        if (detenido) {
            resumen.appendChild(alerta('alert-danger', 'fa-circle-exclamation', [
                'La subida se detuvo: ' + detenido + ' Quedaron ',
                {n: formatoNumero(noEnviados)},
                ' archivo(s) sin enviar (marcados «No enviado»); vuelva a seleccionarlos para subirlos.'
            ]));
        }
    }

    function alSalir(e) {
        if (enCurso) { e.preventDefault(); e.returnValue = ''; }
    }
    window.addEventListener('beforeunload', alSalir);

    function bloquear(on) {
        enCurso = on;
        Array.from(form.elements).forEach(function (el) {
            if (el.type !== 'hidden') el.disabled = on;
        });
        panel.hidden = !on;
    }

    async function subir(archivos) {
        const tandas = armarTandas(archivos);
        const bytesTotal = archivos.reduce(function (a, f) { return a + f.size; }, 0);
        const totales = {marcados: 0, sin_coincidencia: 0, invalidos: 0, errores: 0, reemplazados: 0};
        let subidos = 0;
        let bytesHechos = 0;
        let detenido = '';
        let noEnviados = 0;

        cancelado = false;
        if (reporteServidor) reporteServidor.hidden = true;
        resultado.hidden = true;
        filas.replaceChildren();
        bloquear(true);
        barra.classList.add('progress-bar-animated');
        pintarAvance(0, archivos.length, 0, bytesTotal);

        for (let i = 0; i < tandas.length; i++) {
            const tanda = tandas[i];
            const bytesTanda = tanda.reduce(function (a, f) { return a + f.size; }, 0);
            const alProgreso = function (frac) {
                pintarAvance(subidos, archivos.length, bytesHechos + bytesTanda * frac, bytesTotal);
            };
            let r = cancelado ? {ok: false, mensaje: 'Subida cancelada.', fatal: true}
                              : await enviarTanda(tanda, alProgreso);
            if (!r.ok && !r.fatal && !cancelado) r = await enviarTanda(tanda, alProgreso); // un reintento
            if (!r.ok) {
                detenido = r.mensaje;
                tandas.slice(i).forEach(function (t) {
                    t.forEach(function (f) {
                        pintarFila({nombre: f.name, numero: null, estado: 'no_enviado', folios: 0});
                        noEnviados += 1;
                    });
                });
                break;
            }
            Object.keys(totales).forEach(function (k) { totales[k] += r.datos[k] || 0; });
            r.datos.resultados.forEach(pintarFila);
            subidos += tanda.length;
            bytesHechos += bytesTanda;
            pintarAvance(subidos, archivos.length, bytesHechos, bytesTotal);
        }

        xhrActual = null;
        barra.classList.remove('progress-bar-animated');
        if (!detenido) textoAvance.textContent = 'Completado: ' + formatoNumero(subidos) + ' archivos enviados.';
        pintarResumen(totales, detenido, noEnviados);
        resultado.hidden = false;
        bloquear(false);
        panel.hidden = false;
        botonCancelar.hidden = true;
        aviso.hidden = true;
        entrada.value = '';
        resumen.focus();
    }

    form.addEventListener('submit', function (e) {
        mostrarError('');
        const archivos = Array.from(entrada.files || []);
        if (!archivos.length) return; // el servidor responde "Seleccione al menos un archivo."
        e.preventDefault();
        if (archivos.length > MAX_ARCHIVOS) {
            mostrarError('Seleccionó ' + formatoNumero(archivos.length) + ' archivos; el máximo es ' +
                         formatoNumero(MAX_ARCHIVOS) + ' por subida. Divídalos en dos o más tandas.');
            return;
        }
        if (enCurso) return;
        botonCancelar.hidden = false;
        aviso.hidden = false;
        subir(archivos);
    });

    botonCancelar.addEventListener('click', function () {
        cancelado = true;
        if (xhrActual) xhrActual.abort();
    });
})();
