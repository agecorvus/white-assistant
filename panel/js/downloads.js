// Settings → "Install on the PC": downloads the zip of the desktop app or of the screen watcher (with the token)
// and saves it as a file. The zip only carries code and examples (brain/white/downloads.py).
import { token } from "./api.js";

for (const b of document.querySelectorAll("[data-download]")) {
  b.addEventListener("click", async () => {
    const name = b.dataset.download;
    const status = document.getElementById("download-status");
    status.textContent = "Preparando…";
    try {
      const r = await fetch(`/api/downloads/${encodeURIComponent(name)}.zip`,
        { headers: { Authorization: `Bearer ${token.read()}` } });
      if (!r.ok) throw new Error(r.status === 404 ? "it is not mounted in the brain" : `error ${r.status}`);
      const url = URL.createObjectURL(await r.blob());
      const a = Object.assign(document.createElement("a"), { href: url, download: `white-${name}.zip` });
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      status.textContent = "Downloaded. Unzip it and run the installer.";
    } catch (e) {
      status.textContent = `No he podido: ${e.message}.`;
    }
  });
}
