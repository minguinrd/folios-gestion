/*
 * App instalable: registra el service worker y maneja el botón "Instalar app".
 *
 * - Android/Chrome/Edge: el navegador dispara `beforeinstallprompt` solo si la
 *   página cumple los requisitos (HTTPS, manifest, SW). Se guarda el evento y
 *   el botón [data-pwa-instalar] abre el diálogo nativo.
 * - iOS/iPadOS: Safari no tiene diálogo programable; el botón explica el paso
 *   manual (Compartir → Agregar a pantalla de inicio).
 * - Ya instalada (modo standalone): el botón no se muestra.
 *
 * Sin conexión segura (HTTP fuera de localhost) no hay service worker: el
 * registro se omite en silencio y el botón de Android nunca aparece.
 */
(function () {
    'use strict';

    var script = document.currentScript;
    var urlSw = (script && script.dataset.sw) || '/sw.js';

    if ('serviceWorker' in navigator && window.isSecureContext) {
        window.addEventListener('load', function () {
            navigator.serviceWorker.register(urlSw, { scope: '/' }).catch(function () {
                /* sin SW la app funciona igual, solo no es instalable */
            });
        });
    }

    var instalada = window.matchMedia('(display-mode: standalone)').matches
        || window.navigator.standalone === true;
    // iPadOS se presenta como Mac: se distingue por la pantalla táctil.
    var esIOS = /iphone|ipad|ipod/i.test(navigator.userAgent)
        || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    var eventoInstalacion = null;

    function botones() {
        return document.querySelectorAll('[data-pwa-instalar]');
    }

    function mostrar(visible) {
        botones().forEach(function (b) { b.classList.toggle('d-none', !visible); });
    }

    function instruccionesIOS() {
        var html = '<ol class="text-start mb-0">'
            + '<li class="mb-2">Toque el botón <strong>Compartir</strong> '
            + '<i class="fas fa-arrow-up-from-bracket" aria-hidden="true"></i> '
            + 'en la barra de Safari.</li>'
            + '<li class="mb-2">Elija <strong>Agregar a pantalla de inicio</strong> '
            + '<i class="far fa-square-plus" aria-hidden="true"></i>.</li>'
            + '<li>Confirme con <strong>Agregar</strong>.</li></ol>';
        if (window.Swal) {
            Swal.fire({
                title: 'Instalar en iPhone / iPad',
                html: html,
                icon: 'info',
                confirmButtonText: 'Entendido',
            });
        } else {
            alert('Toque Compartir y luego "Agregar a pantalla de inicio".');
        }
    }

    function alHacerClic(e) {
        e.preventDefault();
        if (eventoInstalacion) {
            var evento = eventoInstalacion;
            eventoInstalacion = null;
            evento.prompt();
            evento.userChoice.finally(function () { mostrar(false); });
        } else if (esIOS) {
            instruccionesIOS();
        }
    }

    window.addEventListener('beforeinstallprompt', function (e) {
        e.preventDefault();  // el diálogo se abre desde nuestro botón
        eventoInstalacion = e;
        if (!instalada) mostrar(true);
    });

    window.addEventListener('appinstalled', function () {
        eventoInstalacion = null;
        mostrar(false);
    });

    document.addEventListener('DOMContentLoaded', function () {
        botones().forEach(function (b) { b.addEventListener('click', alHacerClic); });
        if (esIOS && !instalada) mostrar(true);
    });
})();
