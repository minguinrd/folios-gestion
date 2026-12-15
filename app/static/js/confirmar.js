// Confirmación de acciones destructivas con SweetAlert2.
//
// Uso en plantillas:
//   <form method="POST" action="…" data-confirm data-title="¿…" data-icon="danger">
// `data-icon` es opcional (default 'warning'); el texto original vive en
// `data-title`. `data-text` (opcional) añade una descripción de la acción
// bajo el título. `data-confirm-style="danger"` pinta el botón de confirmar
// de rojo (se infiere también de data-icon="danger"). Al confirmar se envía
// el form con submit() nativo, que no vuelve a disparar este listener.
document.addEventListener('submit', function (evento) {
    const form = evento.target;
    if (!(form instanceof HTMLFormElement) || !form.hasAttribute('data-confirm')) {
        return;
    }
    // SweetAlert2 vino por CDN: si no cargó, no bloquear el envío — el form
    // se envía nativamente sin diálogo (mejor que dejar el botón muerto).
    if (typeof Swal === 'undefined') return;
    // Resumen de folios afectados (ver armarResumen). Sin folios válidos no
    // se pregunta: el form se envía y el servidor muestra su error.
    let contenido;
    if (form.hasAttribute('data-confirm-lista') || form.hasAttribute('data-confirm-rango')
        || form.hasAttribute('data-confirm-factura')) {
        contenido = armarResumen(form);
        if (!contenido) return;
    }
    evento.preventDefault();
    const icono = form.getAttribute('data-icon') || 'warning';
    const destructiva = icono === 'danger' ||
        form.getAttribute('data-confirm-style') === 'danger';
    Swal.fire({
        title: form.getAttribute('data-title') || '¿Está seguro?',
        text: contenido ? undefined : (form.getAttribute('data-text') || undefined),
        html: contenido,
        // 'danger' no es ícono de SweetAlert2 (avisa en consola): solo tiñe el botón.
        icon: icono === 'danger' ? 'warning' : icono,
        showCancelButton: true,
        confirmButtonText: 'Confirmar',
        cancelButtonText: 'Cancelar',
        reverseButtons: true,
        focusCancel: true,
        customClass: {
            confirmButton: destructiva ? 'swal-confirm-danger' : '',
        },
    }).then(function (resultado) {
        if (!resultado.isConfirmed) return;
        // Feedback anti doble submit también en forms sin data-loading: el
        // submit nativo no vuelve a disparar listeners de 'submit'.
        const btn = form.querySelector('[type="submit"]');
        if (btn && !btn.disabled) {
            const spin = document.createElement('span');
            spin.className = 'spinner-border spinner-border-sm me-1 spinner-envio';
            spin.setAttribute('role', 'status');
            spin.setAttribute('aria-hidden', 'true');
            if (btn.tagName === 'INPUT') {
                btn.dataset.originalValue = btn.value;
                btn.value = 'Enviando…';
                btn.disabled = true;
                btn.parentNode.insertBefore(spin, btn);
            } else {
                btn.dataset.originalHtml = btn.innerHTML;
                btn.disabled = true;
                btn.insertBefore(spin, btn.firstChild);
            }
            // Back tras el POST (bfcache): devolver el botón a su estado.
            window.addEventListener('pageshow', function restaurar(ev) {
                if (!ev.persisted) return;
                window.removeEventListener('pageshow', restaurar);
                btn.disabled = false;
                if (btn.tagName === 'INPUT' && btn.dataset.originalValue !== undefined) {
                    btn.value = btn.dataset.originalValue;
                } else if (btn.dataset.originalHtml !== undefined) {
                    btn.innerHTML = btn.dataset.originalHtml;
                }
                const viejo = form.querySelector('.spinner-envio');
                if (viejo) viejo.remove();
            });
        }
        HTMLFormElement.prototype.submit.call(form);
    });
});

// Cuerpo del diálogo con los folios afectados. Solo textContent: los textos
// traen nombres de la DB.
//   data-confirm-campos="id,id"  → «Etiqueta: valor» de cada campo (select:
//                                   texto de la opción; vacíos se omiten)
//   data-confirm-lista="id"      → folios elegidos en un select múltiple, en
//                                   rangos consecutivos por tipo y año (data-folio/
//                                   data-anio/data-tipo de cada opción, FacturaItems.llenarSelect)
//   data-confirm-rango="ini,fin" → «N folios afectados: del X al Y»
//   data-confirm-factura         → renglones de la tabla de ítems (form.facturaResumen,
//                                   static/js/factura_items.js): «K rangos, N folios» + una línea por rango
// Devuelve null si no hay folios válidos.
function armarResumen(form) {
    const parrafo = function (clase, texto) {
        const p = document.createElement('p');
        p.className = clase;
        p.textContent = texto;
        return p;
    };
    const cuerpo = document.createElement('div');
    const texto = form.getAttribute('data-text');
    if (texto) cuerpo.appendChild(parrafo('', texto));

    (form.getAttribute('data-confirm-campos') || '').split(',').filter(Boolean)
        .forEach(function (id) {
            const campo = document.getElementById(id.trim());
            if (!campo || !campo.value) return;
            const valor = campo.tagName === 'SELECT'
                ? campo.selectedOptions[0].textContent : campo.value;
            const etiqueta = form.querySelector('label[for="' + campo.id + '"]');
            const p = parrafo('mb-1', '');
            const nombre = document.createElement('span');
            nombre.className = 'text-muted';
            nombre.textContent = (etiqueta ? etiqueta.textContent.trim() : campo.id) + ': ';
            const dato = document.createElement('strong');
            dato.textContent = valor.trim();
            p.append(nombre, dato);
            cuerpo.appendChild(p);
        });

    const idLista = form.getAttribute('data-confirm-lista');
    if (idLista) {
        const lista = document.getElementById(idLista);
        const opciones = lista ? Array.from(lista.selectedOptions) : [];
        if (!opciones.length) return null;
        cuerpo.appendChild(parrafo('fw-semibold mb-1 mt-2', opciones.length === 1
            ? '1 folio afectado:' : opciones.length + ' folios afectados:'));
        const ul = document.createElement('ul');
        ul.className = 'list-unstyled text-start small border rounded p-2 mb-0 overflow-auto';
        ul.style.maxHeight = '40vh';
        const folios = opciones.map(function (o) {
            return {tipo: o.dataset.tipo, anio: Number(o.dataset.anio), folio: Number(o.dataset.folio)};
        }).sort(function (a, b) {
            return a.tipo.localeCompare(b.tipo) || a.anio - b.anio || a.folio - b.folio;
        });
        const rangos = [];
        folios.forEach(function (f) {
            const r = rangos[rangos.length - 1];
            if (r && r.tipo === f.tipo && r.anio === f.anio && f.folio === r.hasta + 1) {
                r.hasta = f.folio; r.n++;
            } else {
                rangos.push({tipo: f.tipo, anio: f.anio, desde: f.folio, hasta: f.folio, n: 1});
            }
        });
        rangos.forEach(function (r) {
            const li = document.createElement('li');
            li.textContent = r.tipo + ' ' + r.anio + ': ' + r.desde
                + (r.hasta > r.desde ? '–' + r.hasta : '')
                + ' (' + (r.n === 1 ? '1 folio' : r.n + ' folios') + ')';
            ul.appendChild(li);
        });
        cuerpo.appendChild(ul);
    }

    if (form.hasAttribute('data-confirm-factura')) {
        const r = typeof form.facturaResumen === 'function' ? form.facturaResumen() : null;
        if (!r || !r.lineas.length) return null;
        const k = r.lineas.length;
        cuerpo.appendChild(parrafo('fw-semibold mb-1 mt-2', (k === 1 ? '1 rango' : k + ' rangos')
            + ', ' + (r.total === 1 ? '1 folio' : r.total + ' folios') + ':'));
        const ul = document.createElement('ul');
        ul.className = 'list-unstyled text-start small border rounded p-2 mb-0 overflow-auto';
        ul.style.maxHeight = '40vh';
        r.lineas.forEach(function (linea) {
            const li = document.createElement('li');
            li.textContent = linea;
            ul.appendChild(li);
        });
        cuerpo.appendChild(ul);
    }

    const rango = form.getAttribute('data-confirm-rango');
    if (rango) {
        const ids = rango.split(',');
        const desde = parseInt((document.getElementById(ids[0].trim()) || {}).value, 10);
        const hasta = parseInt((document.getElementById((ids[1] || '').trim()) || {}).value, 10);
        if (!(desde >= 1 && hasta >= desde)) return null;
        const total = hasta - desde + 1;
        cuerpo.appendChild(parrafo('fw-semibold mb-0 mt-2', (total === 1
            ? '1 folio afectado' : total + ' folios afectados') + ': del ' + desde + ' al ' + hasta));
    }
    return cuerpo;
}
