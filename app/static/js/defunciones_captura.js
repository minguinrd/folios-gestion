// Captura rápida de datos de defunción: folio → Enter → edad / P14 / P22 → guardar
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
    const selP14 = document.getElementById('captura-p14');
    const selP22 = document.getElementById('captura-p22');
    const recientes = document.getElementById('captura-recientes');
    let urlActual = '';
    let guardando = false; // evita enviar dos veces el mismo folio
    let consulta = 0; // solo la última búsqueda puede cargar el folio
    const ESTADOS = {disponible: 'Disponible', reservado: 'Reservado', entregado: 'Entregado', devuelto: 'Devuelto', perdido: 'Perdido', devuelto_vacio: 'Devuelto vacío'};

    function toast(msg, tipo) {
        if (window.AppToast) window.AppToast.mostrar(msg, tipo);
    }

    function limpiar() {
        inputId.value = '';
        inputEdad.value = '';
        selP14.value = '';
        selP22.value = '';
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
                if (f.pregunta14 !== null) selP14.value = String(f.pregunta14);
                if (f.pregunta22 !== null) selP22.value = String(f.pregunta22);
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
    document.getElementById('captura-buscar').addEventListener('click', cargar);

    // Atajos numéricos: con el foco en la pregunta 22 eligen su opción (1–9);
    // en el resto del bloque (salvo la edad), la de la pregunta 14 (1–7).
    datos.addEventListener('keydown', function (e) {
        if (e.target === inputEdad || e.ctrlKey || e.metaKey || e.altKey) return;
        const sel = e.target === selP22 ? selP22 : selP14;
        if (/^[1-9]$/.test(e.key) && sel.querySelector('option[value="' + e.key + '"]')) {
            e.preventDefault();
            sel.value = e.key;
        }
    });

    // Rango permitido (atributos min/max del input; el servidor es el gate).
    // Vacío no se avisa aquí: lo cubre «Complete la edad…».
    function edadEnRango() {
        if (inputEdad.value === '') return true;
        const edad = Number(inputEdad.value);
        const min = Number(inputEdad.min), max = Number(inputEdad.max);
        if (Number.isInteger(edad) && edad >= min && edad <= max) return true;
        toast('La edad debe estar entre ' + min + ' y ' + max + ' años.', 'warning');
        inputEdad.focus();
        inputEdad.select();
        return false;
    }

    // Enter en la edad pasa a la pregunta 14 (completa, no guarda a medias).
    inputEdad.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && inputEdad.value !== '') {
            e.preventDefault();
            if (edadEnRango()) selP14.focus();
        }
    });

    // Enter sobre la pregunta 14 pasa a la 22; sobre la 22 guarda (el select
    // no envía el formulario solo).
    selP14.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            selP22.focus();
        }
    });
    selP22.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            form.requestSubmit();
        }
    });

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        // Sin folio cargado, enviar = buscar: la tecla «Ir» de los teclados
        // móviles envía el formulario sin disparar keydown Enter.
        if (!inputId.value) {
            if (inputFolio.value.trim()) cargar();
            else inputFolio.focus();
            return;
        }
        if (!edadEnRango()) return;
        const falta = [inputEdad, selP14, selP22].find(function (c) { return c.value === ''; });
        if (falta) {
            toast('Complete la edad, la pregunta 14 y la pregunta 22.', 'warning');
            falta.focus();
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
