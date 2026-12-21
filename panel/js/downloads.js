// Ajustes → «Instalar en el PC»: baja el zip de la app de escritorio o del vigía (con el token)
// y lo guarda como fichero. El zip solo lleva código y ejemplos (brain/white/descargas.py).
import { token } from "./api.js";

for (const b of document.querySelectorAll("[data-download]")) {
  b.addEventListener("click", async () => {
    const name = b.dataset.download;
    const status = document.getElementById("download-status");
    status.textContent = "Preparando…";
    try {
      const r = await fetch(`/api/downloads/${encodeURIComponent(name)}.zip`,
        { headers: { Authorization: `Bearer ${token.read()}` } });
      if (!r.ok) throw new Error(r.status === 404 ? "no está montada en el cerebro" : `error ${r.status}`);
      const url = URL.createObjectURL(await r.blob());
      const a = Object.assign(document.createElement("a"), { href: url, download: `white-${name}.zip` });
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      status.textContent = "Descargado. Descomprímelo y ejecuta el instalador.";
    } catch (e) {
      status.textContent = `No he podido: ${e.message}.`;
    }
  });
}
