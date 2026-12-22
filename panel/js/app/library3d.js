// 3D model library and photo or floor plan to 3D.
import { api } from "../api.js";
import { $, element } from "./core.js";
import { safe } from "./access.js";
import { workshop, paintPaleta } from "./parts.js";
import { showView } from "./views.js";

// ---------- 3D model library ----------

const NAME_CAT_3D = { drones: "drones and planes", electronics: "electronics", mechanics: "mechanics", space: "space", electricity: "electricity",
  computers: "computers", robots: "robots", sensors: "sensors", hydraulics: "hydraulics" };

export function paintModels3d(listing) {
  const ul = $("models3d");
  ul.replaceChildren();
  $("models3d-status").textContent = listing.length ? `${listing.length} models. Click one to put it in the workshop.` : "Nothing matches those words.";
  for (const m of listing) {
    const b = element("button", "button button-sec model3d", m.name.replace(/_/g, " "));
    b.title = `${m.family || ""} · ${NAME_CAT_3D[m.category] || m.category} · ${m.format.toUpperCase()} · ${Math.round(m.bytes / 1024)} KB\nLicence: ${m.license}`;
    b.addEventListener("click", () => safe(async () => {
      $("models3d-status").textContent = `Loading ${m.name}…`;
      await showView("workshop");
      try {
        await workshop.addModel(m);
      } catch (e) {
        $("models3d-status").textContent = `I could not open ${m.name}: ${e.message || e}`;
        throw e;
      }
      $("models3d-status").textContent = `${m.name} is in the workshop (${m.license}).`;
    }));
    const li = element("li");
    li.append(b, element("span", "dim", ` ${NAME_CAT_3D[m.category] || m.category}`));
    ul.append(li);
  }
}

$("btn-photo3d").addEventListener("click", () => $("photo3d-file").click());
$("photo3d-file").addEventListener("change", () => safe(async () => {
  const f = $("photo3d-file").files[0];
  if (!f) return;
  $("photo3d-status").textContent = "Converting to 3D…";
  try {
    await workshop.addPhoto(f, $("photo3d-mode").value);
    $("photo3d-status").textContent = "Done: rotate it with a finger or the mouse, and zoom with the wheel or two fingers.";
  } catch (e) {
    $("photo3d-status").textContent = `I could not: ${e.message || e}`;
  }
  $("photo3d-file").value = "";
}));

$("form-models3d").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const q = $("search-model3d").value.trim();
  if (!q) return;
  safe(async () => {
    $("models3d-status").textContent = "Searching…";
    paintModels3d((await api(`/api/models3d?q=${encodeURIComponent(q)}&n=30`)).models);
  });
});

export async function proposeParts(alternatives) {
  await showView("workshop");
  $("search-part").value = "";
  paintPaleta(alternatives.map((a) => a.kind));
  $("track").textContent = "I have highlighted the parts that fit: click the one you want.";
}
