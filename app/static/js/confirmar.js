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
    // data-confirm-lista="<id de un select múltiple>": el diálogo lista las
    // opciones elegidas. Sin selección no se pregunta (el servidor avisa).
    let contenido;
    const idLista = form.getAttribute('data-confirm-lista');
    if (idLista) {
        const lista = document.getElementById(idLista);
        const elegidas = lista ? Array.from(lista.selectedOptions) : [];
        if (!elegidas.length) return;
        // data-confirm-centro="<id del select de centro>": se nombra arriba.
        const centro = document.getElementById(form.getAttribute('data-confirm-centro'));
        const nombreCentro = centro && centro.value
            ? centro.selectedOptions[0].textContent.trim() : '';
        contenido = armarLista(elegidas, form.getAttribute('data-text'), nombreCentro);
    }
    evento.preventDefault();
    const icono = form.getAttribute('data-icon') || 'warning';
    const destructiva = icono === 'danger' ||
        form.getAttribute('data-confirm-style') === 'danger';
    Swal.fire({
        title: form.getAttribute('data-title') || '¿Está seguro?',
        text: contenido ? undefined : (form.getAttribute('data-text') || undefined),
        html: contenido,
        icon: icono,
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

// Cuerpo del diálogo con las opciones elegidas, ordenadas por número de
// folio. Solo textContent: los textos traen nombres de la DB.
function armarLista(opciones, texto, centro) {
    const numero = function (o) {
        const m = o.textContent.match(/(\d+)/);
        return m ? Number(m[1]) : 0;
    };
    const cuerpo = document.createElement('div');
    if (texto) {
        const p = document.createElement('p');
        p.textContent = texto;
        cuerpo.appendChild(p);
    }
    if (centro) {
        const p = document.createElement('p');
        p.className = 'mb-2';
        const etiqueta = document.createElement('span');
        etiqueta.className = 'text-muted';
        etiqueta.textContent = 'Centro de Salud: ';
        const nombre = document.createElement('strong');
        nombre.textContent = centro;
        p.append(etiqueta, nombre);
        cuerpo.appendChild(p);
    }
    const cabecera = document.createElement('p');
    cabecera.className = 'fw-semibold mb-1';
    cabecera.textContent = opciones.length === 1
        ? '1 folio afectado:' : opciones.length + ' folios afectados:';
    const ul = document.createElement('ul');
    ul.className = 'list-unstyled text-start small border rounded p-2 mb-0 overflow-auto';
    ul.style.maxHeight = '40vh';
    opciones.slice().sort(function (a, b) { return numero(a) - numero(b); })
        .forEach(function (o) {
            const li = document.createElement('li');
            li.textContent = o.textContent;
            ul.appendChild(li);
        });
    cuerpo.append(cabecera, ul);
    return cuerpo;
}
