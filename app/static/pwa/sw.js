/*
 * Service worker de la app instalable (servido en /sw.js, alcance "/").
 *
 * Política deliberadamente conservadora: los datos son sensibles y cambian
 * todo el tiempo, así que NUNCA se guardan páginas HTML ni respuestas de API
 * (llevan datos del usuario y tokens CSRF). Solo:
 *   - /static/*: cache-first. Los propios llevan ?v=<hash del contenido> y
 *     vendor/ versiona en la ruta, así que una URL nunca cambia de contenido.
 *   - navegaciones sin red: página "sin conexión" precacheada.
 * Todo lo demás va directo a la red, como sin service worker.
 *
 * Subir VERSION si cambia la lista de PRECACHE o la política.
 */
const VERSION = 'v1';
const CACHE = 'folios-static-' + VERSION;
const OFFLINE = '/static/pwa/offline.html';
const PRECACHE = [OFFLINE, '/static/pwa/icon-192.png'];

self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(CACHE)
            .then((cache) => cache.addAll(PRECACHE))
            .then(() => self.skipWaiting())
    );
});

self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys()
            .then((nombres) => Promise.all(nombres
                .filter((n) => n.startsWith('folios-static-') && n !== CACHE)
                .map((n) => caches.delete(n))))
            .then(() => self.clients.claim())
    );
});

// Guarda la respuesta y descarta versiones anteriores del mismo archivo
// (mismo path, otro ?v=): sin esto la caché crece con cada despliegue.
async function guardar(request, respuesta) {
    const cache = await caches.open(CACHE);
    const url = new URL(request.url);
    const previas = await cache.keys();
    await Promise.all(previas
        .filter((r) => {
            const u = new URL(r.url);
            return u.pathname === url.pathname && u.search !== url.search;
        })
        .map((r) => cache.delete(r)));
    await cache.put(request, respuesta);
}

async function estatico(request) {
    const enCache = await caches.match(request);
    if (enCache) return enCache;
    const respuesta = await fetch(request);
    if (respuesta.ok && respuesta.type === 'basic') {
        guardar(request, respuesta.clone()).catch(() => {});
    }
    return respuesta;
}

async function navegacion(request) {
    try {
        return await fetch(request);
    } catch (e) {
        const offline = await caches.match(OFFLINE);
        return offline || Response.error();
    }
}

self.addEventListener('fetch', (event) => {
    const request = event.request;
    if (request.method !== 'GET') return;
    const url = new URL(request.url);
    if (url.origin !== self.location.origin) return;

    if (request.mode === 'navigate') {
        event.respondWith(navegacion(request));
    } else if (url.pathname.startsWith('/static/')) {
        event.respondWith(estatico(request));
    }
});
