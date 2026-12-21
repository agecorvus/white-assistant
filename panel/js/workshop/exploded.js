// Despiece de una pieza del taller: ver lo que hay dentro, quitar partes, aislarlas
// (por ejemplo «enfócame los chips») y la vista explotada.
//
// Una «parte» es el grupo marcado con userData.parte (chips, LED, condensadores de
// las piezas propias del taller) o, si no hay, cada malla del modelo (los GLB de la
// biblioteca: un satélite trae sus paneles, antenas, láminas… como mallas aparte).
// Nada se borra: quitar = ocultar, y «vuelve a montarlo» lo deja como estaba.

import * as THREE from "../../vendor/three.module.min.js";

// Español → palabras que suelen salir en los nombres de las mallas (inglés casi siempre).
const SYNONYMS = {
  chip: ["chip", "ic", "atmega", "mcu", "cpu", "processor", "soc", "lm393", "ch340", "esp", "qfn", "soic", "tqfp", "dip"],
  panel: ["panel", "solar", "array", "wing"],
  solar: ["solar", "array", "panel"],
  antenna: ["antenna", "ant", "dish", "hga", "lga", "antenna"],
  dish: ["dish", "reflector"],
  wheel: ["wheel", "tire", "wheel"],
  camera: ["cam", "camera", "lens", "navcam", "hazcam", "mastcam"],
  motor: ["motor", "engine", "thruster", "nozzle"],
  thruster: ["thruster", "engine", "nozzle", "booster"],
  tank: ["tank"],
  tank: ["tank"],
  arm: ["arm", "robotic"],
  leg: ["leg", "pin"],
  wire: ["wire", "wire", "harness"],
  screw: ["screw", "bolt"],
  casing: ["cover", "shell", "case", "housing", "body", "hull", "enclosure", "casing"],
  body: ["body", "bus", "hull", "core", "base"],
  mirror: ["mirror"],
  shield: ["shield", "sunshield", "heatshield"],
  battery: ["battery", "cell"],
  connector: ["connector", "usb", "header", "jack", "socket", "connector"],
  capacitor: ["capacitor", "cap", "capacitor"],
  resistor: ["resistor", "resistor"],
  led: ["led"],
  gold: ["gold", "foil", "mli"],
  sheet_metal: ["foil", "mli", "blanket"],
  module: ["module", "node", "lab"],
  wheel_toothed: ["gear"],
  gearwheel: ["gear"],
  head: ["head", "mast"],
  mast: ["mast", "pole", "boom"],
  sensor: ["sensor", "probe", "detector", "instrument"],
};

const flat = (t) => (t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

// ¿Se ve de verdad? (oculta ella o algún padre: no cuenta)
export function visible(o) {
  for (; o; o = o.parent) if (!o.visible) return false;
  return true;
}

export class Exploded {
  constructor(workshop) {
    this.t = workshop;
    this.part = null;        // pieza en modo despiece
    this.chosen = null;      // parte iluminada
    this.exploded_view = false;
  }

  // Partes de una pieza (sin pines ni ayudas).
  portions(part) {
    const listing = [];
    const traverse = (o) => {
      if (o.userData.isPin) return;
      if (o !== part && o.userData.portion) { listing.push(o); return; }
      if ((o.isMesh || o.isInstancedMesh) && o !== part) { listing.push(o); return; }
      for (const h of o.children) traverse(h);
    };
    traverse(part);
    return listing;
  }

  // Parte a la que pertenece una malla tocada con el ratón.
  portionOf(object) {
    let portion = object;
    for (let o = object; o && o !== this.part; o = o.parent) if (o.userData.portion) portion = o;
    return portion;
  }

  name(portion) {
    const chunks = [];
    for (let o = portion; o && o !== this.part && chunks.length < 3; o = o.parent) {
      if (o.name && !/^(scene|root|<3dsroot>|pivot|layer_\d+)/i.test(o.name)) chunks.push(o.name);
    }
    const mat = Array.isArray(portion.material) ? portion.material[0] : portion.material;
    if (!chunks.length && mat?.name) chunks.push(mat.name);
    return chunks.join(" · ").replace(/_/g, " ").replace(/\.\d+$/g, "") || "parte sin nombre";
  }

  activate(part) {
    if (this.part && this.part !== part) this.deactivate();
    this.part = part;
    const n = this.portions(part).length;
    this.t.toTrack(n > 1
      ? `Despiece de ${part.name}: ${n} partes. Clic elige · Supr la quita · I la aísla · O abre (explotada) · A lo monta · Esc sale`
      : `${part.name} viene de una sola pieza: no se puede desmontar más.`);
    return n;
  }

  deactivate() {
    this.light_up(null);
    this.part = null;
  }

  // Ilumina una parte (los materiales se copian para no iluminar otras que los compartan).
  light_up(portion) {
    const mark = (p, on) => p.traverse((o) => {
      if (!o.isMesh || o.userData.isPin) return;
      if (on && !o.userData.materialOwn) {
        o.material = Array.isArray(o.material) ? o.material.map((m) => m.clone()) : o.material.clone();
        o.userData.materialOwn = true;
      }
      for (const m of [].concat(o.material)) {
        if (!m.emissive) continue;
        if (on) {
          m.userData.emissive ??= m.emissive.getHex();
          m.userData.intensity ??= m.emissiveIntensity;
          m.emissive.setHex(0x00b8d4); m.emissiveIntensity = 0.6;
        } else if (m.userData.emissive !== undefined) {
          m.emissive.setHex(m.userData.emissive); m.emissiveIntensity = m.userData.intensity;
        }
      }
    });
    if (this.chosen) mark(this.chosen, false);
    this.chosen = portion;
    if (portion) mark(portion, true);
  }

  choose(object) {
    const portion = this.portionOf(object);
    this.light_up(portion);
    this.t.toTrack(`${this.name(portion)} — Supr la quita · I la deja sola · A lo monta todo`);
    return portion;
  }

  // Partes cuyo nombre (o material) encaja con lo pedido, en español o en inglés.
  search(part, what) {
    const words = flat(what).split(/\s+/).filter((p) => p.length > 1 && !["el", "la", "los", "las", "de", "del", "what", "has"].includes(p));
    if (!words.length) return [];
    const groups = words.map((p) => {
      const root = p.replace(/(es|s)$/, "");
      return [p, root, ...(SYNONYMS[p] || SYNONYMS[root] || [])];
    });
    return this.portions(part).filter((portion) => {
      let text = "";
      for (let o = portion; o && o !== part; o = o.parent) text += " " + flat(o.name);
      portion.traverse((o) => { if (o.isMesh) for (const m of [].concat(o.material)) text += " " + flat(m?.name); });
      return groups.some((g) => g.some((t) => text.includes(t)));
    });
  }

  remove(portions) {
    for (const p of portions) p.visible = false;
    if (portions.includes(this.chosen)) this.light_up(null);
    this.t.frame.setFromObject(this.part || this.t.selection || new THREE.Object3D());
    return portions.length;
  }

  isolate(part, portions) {
    for (const p of this.portions(part)) p.visible = portions.includes(p);
    this.centerIn(portions);
    return portions.length;
  }

  // Quitar la carcasa: las partes grandes que tapan el centro del modelo.
  launch(part) {
    const total = new THREE.Box3().setFromObject(part);
    const middle = total.getCenter(new THREE.Vector3());
    const volTotal = Math.max(1e-9, vol(total));
    const cover_up = this.portions(part).filter((p) => {
      if (!visible(p)) return false;
      const c = new THREE.Box3().setFromObject(p);
      return c.containsPoint(middle) && vol(c) > volTotal * 0.15;
    });
    const remaining = this.portions(part).filter((p) => visible(p) && !cover_up.includes(p));
    if (!remaining.length) return 0;       // sin nada dentro: no se deja la pieza vacía
    return this.remove(cover_up);
  }

  mount(part) {
    if (this.exploded_view) this.explode(part, false);
    for (const p of this.portions(part)) p.visible = true;
    this.light_up(null);
    this.t.e.center(part);
  }

  // Vista explotada: cada parte se aleja del centro en su dirección. Se anima.
  explode(part, launch = !this.exploded_view) {
    const portions = this.portions(part);
    const middle = new THREE.Box3().setFromObject(part).getCenter(new THREE.Vector3());
    const tam = new THREE.Box3().setFromObject(part).getSize(new THREE.Vector3()).length();
    const targets = portions.map((p) => {
      p.userData.posMounted ??= p.position.clone();
      if (!launch) return p.userData.posMounted.clone();
      const c = new THREE.Box3().setFromObject(p).getCenter(new THREE.Vector3());
      let dir = c.clone().sub(middle);
      if (dir.lengthSq() < 1e-8) dir.set(0, 1, 0);
      const world = p.getWorldPosition(new THREE.Vector3()).add(dir.multiplyScalar(0.9).clampLength(tam * 0.08, tam * 0.9));
      return p.parent.worldToLocal(world);
    });
    const starts_list = portions.map((p) => p.position.clone());
    this.exploded_view = launch;
    return this.t.animate(700, (t) => {
      const k = t * t * (3 - 2 * t);
      portions.forEach((p, i) => p.position.lerpVectors(starts_list[i], targets[i], k));
      this.t.frame.setFromObject(part);
    }).then(() => this.t.e.center(part));
  }

  centerIn(portions) {
    const box = new THREE.Box3();
    for (const p of portions) box.expandByObject(p);
    if (box.isEmpty()) return;
    const m = new THREE.Mesh(new THREE.BoxGeometry(...box.getSize(new THREE.Vector3()).toArray()));
    m.position.copy(box.getCenter(new THREE.Vector3()));
    this.t.e.center(m);
  }
}

function vol(box) {
  const s = box.getSize(new THREE.Vector3());
  return s.x * s.y * s.z;
}
