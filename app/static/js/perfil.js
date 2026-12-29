// Foto de perfil: recorta al centro y reduce a 256×256 JPEG antes de subir
// (una foto de celular pesa varios MB). De paso descarta los metadatos (GPS).
// Si el navegador no puede leerla, se envía tal cual y decide el servidor.
(function() {
    const LADO = 256;
    const campo = document.getElementById('foto');
    const previa = document.getElementById('foto-previa');
    if (!campo || !previa || !window.createImageBitmap) return;
    const guardar = campo.form.querySelector('[type="submit"]');

    campo.addEventListener('change', async function() {
        const original = campo.files[0];
        if (!original) return;
        guardar.disabled = true;
        try {
            const img = await createImageBitmap(original);
            const corte = Math.min(img.width, img.height);
            const lienzo = document.createElement('canvas');
            lienzo.width = lienzo.height = LADO;
            const ctx = lienzo.getContext('2d');
            ctx.fillStyle = '#fff';  // JPEG no tiene transparencia
            ctx.fillRect(0, 0, LADO, LADO);
            ctx.drawImage(img, (img.width - corte) / 2, (img.height - corte) / 2,
                corte, corte, 0, 0, LADO, LADO);
            const blob = await new Promise(function(ok) { lienzo.toBlob(ok, 'image/jpeg', 0.85); });

            const lista = new DataTransfer();
            lista.items.add(new File([blob], 'foto.jpg', { type: 'image/jpeg' }));
            campo.files = lista.files;

            const vista = document.createElement('img');
            vista.src = URL.createObjectURL(blob);
            vista.alt = 'Vista previa de la foto nueva';
            vista.width = vista.height = 80;
            vista.className = 'rounded-circle object-fit-cover';
            previa.replaceChildren(vista);
        } catch (e) {
            console.warn('No se pudo reducir la foto; se envía el original.', e);
        } finally {
            guardar.disabled = false;
        }
    });
})();
