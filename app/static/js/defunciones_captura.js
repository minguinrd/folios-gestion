// Captura rápida de datos de defunción: folio → Enter → edad / P14 → guardar
// y siguiente. El servidor es el único gate (nulo, tipo, rangos); este JS
// solo guía el teclado. Todo el texto dinámico se arma con textContent.
(function () {
    'use strict';

    const form = document.getElementById('form-captura');
    if (!form) return;

    const api = form.dataset.api;
    const inputFolio = document.getElementById('captura-folio');
    const inputId = document.getElementById('captura-folio-id');
    const selAnio = document.getElementById('captura-anio');
    const selTipo = document.getElementById('captura-tipo');
    const panel = document.getElementById('captura-panel');
    const bloqueo = document.getElementById('captura-bloqueo');
    const datos = document.getElementById('captura-datos');
    const inputEdad = document.getElementById('captura-edad');
    const p14Si = document.getElementById('captura-p14-si');
    const p14No = document.getElementById('captura-p14-no');
    const recientes = document.getElementById('captura-recientes');
    let urlActual = '';
    let guardando = false; // evita enviar dos veces el mismo folio
    let consulta = 0; // solo la última búsqueda puede cargar el folio
    const ESTADOS = {disponible: 'Disponible', entregado: 'Entregado', devuelto: 'Devuelto', perdido: 'Perdido'};

    function toast(msg, tipo) {
        if (window.AppToast) window.AppToast.mostrar(msg, tipo);
    }

    function limpiar() {
        inputId.value = '';
        inputEdad.value = '';
        p14Si.checked = false;
        p14No.checked = false;
        datos.disabled = true;
        panel.classList.add('d-none');
        bloqueo.classList.add('d-none');
    }

    function mostrarPanel(f) {
        panel.textContent = '';
        const partes = [
            ['Folio', String(f.folio)], ['Año', String(f.anio)], ['Tipo', f.tipo],
            ['Centro', f.centro || '—'], ['Estado', f.nulo ? 'Nulo' : (ESTADOS[f.estado] || f.estado)],
        ];
        partes.forEach(function (par, i) {
            if (i) panel.appendChild(document.createTextNode(' · '));
            const b = document.createElement('strong');
            b.textContent = par[0] + ': ';
            panel.appendChild(b);
            panel.appendChild(document.createTextNode(par[1]));
        });
        if (f.edad !== null) {
            panel.appendChild(document.createTextNode(' — ya capturado, se sobrescribirá al guardar.'));
        }
        panel.classList.remove('d-none');
    }

    function cargar() {
        limpiar();
        const esta = ++consulta;
        const numero = inputFolio.value.trim();
        if (!/^\d+$/.test(numero)) {
            toast('Escriba un número de folio válido.', 'warning');
            return;
        }
        const params = new URLSearchParams({numero: numero, anio: selAnio.value, tipo: selTipo.value});
        panel.textContent = 'Buscando folio…';
        panel.classList.remove('d-none');
        fetch(api + '?' + params.toString(), {headers: {'Accept': 'application/json'}})
            .then(function (r) { return r.json().then(function (d) { return {ok: r.ok, d: d}; }); })
            .then(function (res) {
                if (esta !== consulta) return;
                if (!res.ok) {
                    panel.classList.add('d-none');
                    bloqueo.textContent = 'Folio ' + numero + ': ' + res.d.error;
                    bloqueo.classList.remove('d-none');
                    inputFolio.select();
                    return;
                }
                const f = res.d;
                mostrarPanel(f);
                if (f.bloqueado) {
                    bloqueo.textContent = f.bloqueado;
                    bloqueo.classList.remove('d-none');
                    inputFolio.select();
                    return;
                }
                inputId.value = f.id;
                urlActual = f.url;
                if (f.edad !== null) inputEdad.value = f.edad;
                if (f.pregunta14 !== null) (f.pregunta14 ? p14Si : p14No).checked = true;
                datos.disabled = false;
                inputEdad.focus();
                inputEdad.select();
            })
            .catch(function () {
                if (esta !== consulta) return;
                panel.classList.add('d-none');
                bloqueo.textContent = 'Error de conexión. Intente de nuevo.';
                bloqueo.classList.remove('d-none');
            });
    }

    function agregarReciente(numero, url) {
        const vacio = recientes.querySelector('[data-vacio]');
        if (vacio) vacio.remove();
        const li = document.createElement('li');
        li.className = 'list-inline-item';
        const a = document.createElement('a');
        a.href = url;
        a.className = 'fw-bold text-decoration-none';
        a.textContent = String(numero);
        li.appendChild(a);
        recientes.prepend(li);
        while (recientes.children.length > 10) recientes.lastElementChild.remove();
    }

    // Otro número, año o tipo suelta el folio cargado: guardar nunca debe ir
    // a un folio distinto del que se ve escrito.
    function soltar() {
        consulta++;
        limpiar();
    }
    inputFolio.addEventListener('input', soltar);
    selAnio.addEventListener('change', soltar);
    selTipo.addEventListener('change', soltar);

    inputFolio.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            cargar();
        }
    });

    // Atajos S / N para la pregunta 14 mientras el foco está en los datos.
    datos.addEventListener('keydown', function (e) {
        const tecla = e.key.toLowerCase();
        if (tecla === 's' || tecla === 'n') {
            e.preventDefault();
            (tecla === 's' ? p14Si : p14No).checked = true;
        }
    });

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        if (!inputId.value) {
            inputFolio.focus();
            return;
        }
        if (inputEdad.value === '' || !(p14Si.checked || p14No.checked)) {
            toast('Complete la edad y la pregunta 14.', 'warning');
            (inputEdad.value === '' ? inputEdad : p14Si).focus();
            return;
        }
        if (guardando) return; // doble Enter / doble clic: un solo envío
        guardando = true;
        const btnGuardar = document.getElementById('captura-guardar');
        btnGuardar.disabled = true;
        const url = urlActual;
        fetch(form.action, {method: 'POST', body: new FormData(form), headers: {'Accept': 'application/json'}})
            .then(function (r) { return r.json().then(function (d) { return {ok: r.ok, d: d}; }); })
            .then(function (res) {
                if (!res.ok) {
                    toast(res.d.error || 'No se pudo guardar.', 'danger');
                    return;
                }
                toast('Folio ' + res.d.folio + ' guardado.', 'success');
                agregarReciente(res.d.folio, url);
                limpiar();
                inputFolio.value = '';
                inputFolio.focus();
            })
            .catch(function () { toast('Error de conexión.', 'danger'); })
            .finally(function () {
                guardando = false;
                btnGuardar.disabled = false;
            });
    });
})();
