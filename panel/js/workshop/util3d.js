// Piezas sueltas para construir los modelos 3D del taller: materiales,
// placas de circuito, conectores hembra y macho y serigrafía pintada en canvas.
//
// Unidades: 1 = 1 cm (los pines van a 0,254, como los reales de 2,54 mm).
// Ejes: x a la derecha, y hacia arriba, z hacia quien mira. Todo nace con el
// origen en el suelo, en el centro de la pieza.
// Nada de imágenes ni modelos de fuera (la CSP del panel solo deja 'self'):
// todo se genera por código.

import * as THREE from "../../vendor/three.module.min.js";

export const STEP = 0.254;
export const THICKNESS_PCB = 0.16;

// ---------- materiales (compartidos: uno por combinación) ----------

const materials = new Map();

export function mat(color, { roughness = 0.55, metal = 0, ...rest } = {}) {
  const key = JSON.stringify([color, roughness, metal, rest]);
  if (!materials.has(key)) {
    materials.set(key, new THREE.MeshStandardMaterial({ color, roughness: roughness, metalness: metal, ...rest }));
  }
  return materials.get(key);
}

export const M = {
  plasticBlack: () => mat(0x2a2a2e, { roughness: 0.7 }),
  hole: () => mat(0x020202, { roughness: 1 }),
  gold: () => mat(0xd9b65a, { roughness: 0.3, metal: 1 }),
  tin: () => mat(0xcfd4d9, { roughness: 0.28, metal: 1 }),
  aluminium: () => mat(0xb9c0c7, { roughness: 0.35, metal: 0.9 }),
  chip: () => mat(0x161618, { roughness: 0.6 }),
  white_color: () => mat(0xf2f2f0, { roughness: 0.6 }),
};

// ---------- primitivas (con la base en `y`) ----------

export function box(w, h, d, material, x = 0, y = 0, z = 0) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
  m.position.set(x, y + h / 2, z);
  return m;
}

export function cylinder(r, h, material, x = 0, y = 0, z = 0, sides = 24) {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, sides), material);
  m.position.set(x, y + h / 2, z);
  return m;
}

// Cilindro tumbado a lo largo de x (agujeros de conectores, motores...).
export function cylinderX(r, length, material, x = 0, y = 0, z = 0, sides = 24) {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, length, sides), material);
  m.rotation.z = Math.PI / 2;
  m.position.set(x, y, z);
  return m;
}

// Caja con los cantos redondeados (cuerpos de plástico, carcasas).
export function boxRound(w, h, d, radio, material, x = 0, y = 0, z = 0) {
  const r = Math.min(radio, w / 2 - 0.001, d / 2 - 0.001);
  const shape = rectangleRound(w, d, r);
  const geo = new THREE.ExtrudeGeometry(shape, { depth: h, bevelEnabled: false, curveSegments: 6 });
  geo.rotateX(-Math.PI / 2);
  const m = new THREE.Mesh(geo, material);
  m.position.set(x, y, z);
  return m;
}

function rectangleRound(w, d, r, cx = 0, cz = 0) {
  // En la forma, y = −z del mundo (luego se tumba con rotateX(−90°)).
  const s = new THREE.Shape();
  const x0 = cx - w / 2, x1 = cx + w / 2, y0 = -cz - d / 2, y1 = -cz + d / 2;
  s.moveTo(x0 + r, y0);
  s.lineTo(x1 - r, y0);
  s.quadraticCurveTo(x1, y0, x1, y0 + r);
  s.lineTo(x1, y1 - r);
  s.quadraticCurveTo(x1, y1, x1 - r, y1);
  s.lineTo(x0 + r, y1);
  s.quadraticCurveTo(x0, y1, x0, y1 - r);
  s.lineTo(x0, y0 + r);
  s.quadraticCurveTo(x0, y0, x0 + r, y0);
  return s;
}

// ---------- placa de circuito ----------

// Placa con cantos redondeados y agujeros de montaje: [{x, z, r}].
// `forma` permite pasar un THREE.Shape propio (sonda de humedad, anillos...).
export function board(w, d, color, { holes = [], radio = 0.12, thickness = THICKNESS_PCB, shape = null } = {}) {
  const s = shape || rectangleRound(w, d, radio);
  for (const a of holes) {
    const h = new THREE.Path();
    h.absarc(a.x, -a.z, a.r || 0.16, 0, Math.PI * 2, true);
    s.holes.push(h);
  }
  const geo = new THREE.ExtrudeGeometry(s, { depth: thickness, bevelEnabled: false, curveSegments: 10 });
  geo.rotateX(-Math.PI / 2);
  const m = new THREE.Mesh(geo, mat(color, { roughness: 0.45 }));
  m.userData.body = true;
  return m;
}

export function shapeRectangleRound(w, d, r) {
  return rectangleRound(w, d, r);
}

// ---------- serigrafía ----------

// Lienzo con el tamaño de la pieza: dibujar(c, aX, aY, u) pinta en él con
// coordenadas del mundo (aX(x), aY(z)) y `u` píxeles por unidad. Se cachea
// por clave: todas las piezas del mismo tipo comparten la textura.
const textures = new Map();

export function texture(key, w, d, draw, pxByUnit = 110) {
  if (textures.has(key)) return textures.get(key);
  const u = Math.min(pxByUnit, 1400 / Math.max(w, d));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(32, Math.round(w * u));
  canvas.height = Math.max(32, Math.round(d * u));
  const c = canvas.getContext("2d");
  const aX = (x) => ((x + w / 2) / w) * canvas.width;
  const aY = (z) => ((z + d / 2) / d) * canvas.height;
  draw(c, aX, aY, u);
  const t = new THREE.CanvasTexture(canvas);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  textures.set(key, t);
  return t;
}

// Plano con la textura, tumbado justo encima de la cara de arriba (y).
export function decal(tex, w, d, y, x = 0, z = 0, { opaque = false, brightness = false } = {}) {
  const material = brightness
    ? new THREE.MeshStandardMaterial({ map: tex, transparent: !opaque, depthWrite: opaque, roughness: 0.25, metalness: 0.1 })
    : new THREE.MeshStandardMaterial({ map: tex, transparent: !opaque, depthWrite: opaque, roughness: 0.7 });
  material.polygonOffset = true;
  material.polygonOffsetFactor = -2;
  const flat = new THREE.Mesh(new THREE.PlaneGeometry(w, d), material);
  flat.rotation.x = -Math.PI / 2;
  flat.position.set(x, y + 0.002, z);
  return flat;
}

// Texto de serigrafía. `giro` en radianes (−π/2 = se lee de abajo arriba).
export function annotate(c, text, x, y, carving, { color = "#f4f7f8", weight = 600, turn = 0, align = "center",
  source = "system-ui, sans-serif", shadow = false } = {}) {
  c.save();
  c.translate(x, y);
  c.rotate(turn);
  c.font = `${weight} ${carving}px ${source}`;
  c.textAlign = align;
  c.textBaseline = "middle";
  if (shadow) {
    c.lineWidth = Math.max(2, carving * 0.18);
    c.strokeStyle = "rgba(0,0,0,0.65)";
    c.strokeText(text, 0, 0);
  }
  c.fillStyle = color;
  c.fillText(text, 0, 0);
  c.restore();
}

// Pistas de cobre bajo la máscara: líneas algo más claras que la placa.
export function tracks(c, aX, aY, u, w, d, color, seed = 1) {
  let s = seed * 9301 + 49297;
  const random = () => ((s = (s * 9301 + 49297) % 233280) / 233280);
  c.strokeStyle = color;
  c.lineCap = "round";
  c.lineJoin = "round";
  for (let i = 0; i < Math.round(w * d * 1.4); i++) {
    c.lineWidth = Math.max(1.2, u * (0.02 + random() * 0.025));
    let x = (random() - 0.5) * w * 0.9, z = (random() - 0.5) * d * 0.9;
    c.beginPath();
    c.moveTo(aX(x), aY(z));
    for (let k = 0; k < 3; k++) {
      if (random() < 0.5) x += (random() - 0.5) * w * 0.4; else z += (random() - 0.5) * d * 0.4;
      const diag = random() < 0.3 ? (random() - 0.5) * 0.4 : 0;
      c.lineTo(aX(Math.max(-w / 2 + 0.1, Math.min(w / 2 - 0.1, x + diag))), aY(Math.max(-d / 2 + 0.1, Math.min(d / 2 - 0.1, z))));
    }
    c.stroke();
  }
}

// Agujero de montaje (anillo de estaño) dibujado en la serigrafía.
export function ring(c, x, y, r, u) {
  c.fillStyle = "#c9cfd4";
  c.beginPath(); c.arc(x, y, r * u * 1.45, 0, Math.PI * 2); c.fill();
}

// Pad de soldadura con su agujero (placas con pines hacia abajo).
export function pad(c, x, y, u, square = false) {
  c.fillStyle = "#d9b65a";
  const r = 0.085 * u;
  if (square) c.fillRect(x - r, y - r, r * 2, r * 2);
  else { c.beginPath(); c.arc(x, y, r, 0, Math.PI * 2); c.fill(); }
  c.fillStyle = "#c9cfd4";
  c.beginPath(); c.arc(x, y, r * 0.62, 0, Math.PI * 2); c.fill();
}

// ---------- conectores ----------

const geoHole = new THREE.BoxGeometry(0.12, 0.012, 0.12);
const geoContact = new THREE.BoxGeometry(0.045, 0.004, 0.045);
const geoPinMale = new THREE.BoxGeometry(0.064, 1, 0.064);

// Hembra (como las de los Arduino): cuerpo negro con un agujero por posición.
// `xs`: posiciones en x de cada agujero, en la fila `z`. Devuelve la altura de los agujeros.
export function female(group, xs, z, y = THICKNESS_PCB, height = 0.85, axis = "x") {
  const min = Math.min(...xs), max = Math.max(...xs);
  const length = max - min + STEP;
  const middle = (min + max) / 2;
  const body = axis === "x"
    ? box(length, height, STEP, M.plasticBlack(), middle, y, z)
    : box(STEP, height, length, M.plasticBlack(), z, y, middle);
  group.add(body);
  const holes = new THREE.InstancedMesh(geoHole, M.hole(), xs.length);
  const m4 = new THREE.Matrix4();
  xs.forEach((x, i) => {
    m4.makeTranslation(axis === "x" ? x : z, y + height + 0.001, axis === "x" ? z : x);
    holes.setMatrixAt(i, m4);
  });
  group.add(holes);
  // Contacto dorado al fondo de cada agujero: así se ve dónde va el cable.
  const contacts = new THREE.InstancedMesh(geoContact, M.gold(), xs.length);
  xs.forEach((x, i) => {
    m4.makeTranslation(axis === "x" ? x : z, y + height + 0.009, axis === "x" ? z : x);
    contacts.setMatrixAt(i, m4);
  });
  group.add(contacts);
  return y + height;
}

// Macho: separador negro y pines dorados hacia arriba. Devuelve la altura de las puntas.
export function male(group, points, y = THICKNESS_PCB, { height = 0.55, separator = 0.25, usingSeparator = true, material = null } = {}) {
  if (usingSeparator) {
    for (const p of points) group.add(box(STEP * 0.98, separator, STEP * 0.98, M.plasticBlack(), p.x, y, p.z));
  }
  const total = separator + height;
  const pins = new THREE.InstancedMesh(geoPinMale, material || M.gold(), points.length);
  const m4 = new THREE.Matrix4();
  points.forEach((p, i) => {
    m4.makeScale(1, total + 0.1, 1).setPosition(p.x, y - 0.1 + (total + 0.1) / 2, p.z);
    pins.setMatrixAt(i, m4);
  });
  group.add(pins);
  return y + total;
}

// Patas finas de componentes de inserción (LED, resistencias...).
export function leg(group, x0, y0, z0, x1, y1, z1, r = 0.022, material = M.tin()) {
  const a = new THREE.Vector3(x0, y0, z0), b = new THREE.Vector3(x1, y1, z1);
  const length = a.distanceTo(b);
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, length, 8), material);
  m.position.copy(a.clone().lerp(b, 0.5));
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
  group.add(m);
  return m;
}

// Chip DIP (de patas): cuerpo, muesca, patas a los lados y su rótulo.
export function chipDIP(group, n, x, z, y, { caption = "", width = 0.75, turn = 0 } = {}) {
  const g = new THREE.Group();
  g.name = `chip ${caption}`.trim();   // para el despiece («enfócame los chips»)
  g.userData.portion = true;
  const bySide = n / 2;
  const length = bySide * STEP + 0.05;
  g.add(box(length, 0.32, width, M.chip(), 0, 0.12, 0));
  const notch = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.02, 16, 1, false, 0, Math.PI), M.hole());
  notch.position.set(-length / 2 + 0.001, 0.445, 0);
  notch.rotation.y = Math.PI / 2;
  g.add(notch);
  const geoLeg = new THREE.BoxGeometry(0.05, 0.34, 0.03);
  const legs = new THREE.InstancedMesh(geoLeg, M.tin(), n);
  const m4 = new THREE.Matrix4();
  for (let i = 0; i < n; i++) {
    const side = i < bySide ? 1 : -1;
    const k = i % bySide;
    m4.makeTranslation(-length / 2 + 0.15 + k * STEP, 0.17, side * (width / 2 + 0.02));
    legs.setMatrixAt(i, m4);
  }
  g.add(legs);
  if (caption) {
    const tex = texture(`dip:${caption}:${n}`, length, width, (c, aX, aY, u) => {
      annotate(c, caption, aX(0), aY(-0.08), u * 0.17, { color: "#c8c8c8", weight: 500, source: "ui-monospace, monospace" });
      annotate(c, "2547  e3", aX(0), aY(0.16), u * 0.11, { color: "#9a9a9a", weight: 400 });
      c.fillStyle = "#3a3a3a";
      c.beginPath(); c.arc(aX(-length / 2 + 0.28), aY(0.2), u * 0.06, 0, Math.PI * 2); c.fill();
    }, 160);
    g.add(decal(tex, length, width, 0.44));
  }
  g.position.set(x, y, z);
  g.rotation.y = turn;
  group.add(g);
  return g;
}

// Chip de montaje superficial (cuadrado o rectangular) con patitas en sus lados.
export function chipSMD(group, w, d, x, z, y, { turn = 0, height = 0.09, legs = true, caption = "" } = {}) {
  const g = new THREE.Group();
  g.name = `chip ${caption}`.trim();
  g.userData.portion = true;
  g.add(box(w, height, d, M.chip(), 0, 0, 0));
  if (legs) {
    const n = Math.max(3, Math.round(w / 0.065));
    const geo = new THREE.BoxGeometry(0.025, 0.03, 0.07);
    const total = n * 4;
    const inst = new THREE.InstancedMesh(geo, M.tin(), total);
    const m4 = new THREE.Matrix4();
    let i = 0;
    for (let k = 0; k < n; k++) {
      const t = -w / 2 + (k + 0.5) * (w / n);
      for (const [px, pz, rot] of [[t, d / 2 + 0.03, 0], [t, -d / 2 - 0.03, 0], [w / 2 + 0.03, t * (d / w), 1], [-w / 2 - 0.03, t * (d / w), 1]]) {
        m4.makeRotationY(rot ? Math.PI / 2 : 0).setPosition(px, 0.015, pz);
        inst.setMatrixAt(i++, m4);
      }
    }
    g.add(inst);
  }
  if (caption) {
    const tex = texture(`smd:${caption}:${w}:${d}`, w, d, (c, aX, aY, u) => {
      annotate(c, caption, aX(0), aY(0), Math.min(u * 0.14, (w * u) / (caption.length * 0.62)), { color: "#b8b8b8", weight: 500, source: "ui-monospace, monospace" });
      c.fillStyle = "#444"; c.beginPath(); c.arc(aX(-w / 2 + 0.08), aY(-d / 2 + 0.08), u * 0.03, 0, Math.PI * 2); c.fill();
    }, 220);
    g.add(decal(tex, w, d, height));
  }
  g.position.set(x, y, z);
  g.rotation.y = turn;
  group.add(g);
  return g;
}

// Componentes pequeños de montaje superficial (resistencias, condensadores, LED 0603).
export function smd(group, x, z, y, { kind = "r", turn = 0, color = null } = {}) {
  const body = kind === "c" ? 0xb08a5a : kind === "led" ? (color ?? 0xffe066) : 0x141414;
  const g = new THREE.Group();
  g.name = { r: "resistencia smd", c: "condensador smd", led: "led" }[kind] || "componente smd";
  g.userData.portion = true;
  g.add(box(0.16, 0.05, 0.08, mat(body, { roughness: kind === "led" ? 0.2 : 0.5,
    emissive: kind === "led" ? body : 0x000000, emissiveIntensity: kind === "led" ? 0.25 : 0 }), 0, 0, 0));
  g.add(box(0.035, 0.055, 0.085, M.tin(), -0.08, 0, 0), box(0.035, 0.055, 0.085, M.tin(), 0.08, 0, 0));
  g.position.set(x, y, z);
  g.rotation.y = turn;
  group.add(g);
  return g;
}

// Pulsador táctil de 6×6 (reset, BOOT...).
export function pushButtonTouch(group, x, z, y, side = 0.6, color = 0x1c1c1e) {
  group.add(box(side, 0.12, side, M.plasticBlack(), x, y, z));
  group.add(box(side * 0.96, 0.03, side * 0.96, M.tin(), x, y + 0.12, z));
  group.add(cylinder(side * 0.28, 0.12, mat(color, { roughness: 0.6 }), x, y + 0.15, z, 20));
}

// Cristal de cuarzo HC-49 (óvalo metálico).
export function glass(group, x, z, y, length = 1.1, turn = 0) {
  const g = new THREE.Group();
  const geo = new THREE.CapsuleGeometry(0.17, length - 0.34, 6, 16);
  const m = new THREE.Mesh(geo, M.aluminium());
  m.rotation.z = Math.PI / 2;
  m.scale.set(1, 1, 0.55);
  m.position.y = 0.11;
  g.add(m);
  g.add(box(length - 0.15, 0.03, 0.2, M.aluminium(), 0, 0, 0));
  g.position.set(x, y, z);
  g.rotation.y = turn;
  group.add(g);
}

// Condensador electrolítico vertical (bote de aluminio con franja y cruz arriba).
export function electrolytic(group, x, z, y, r = 0.3, h = 0.55) {
  group.add(cylinder(r * 1.02, 0.06, M.plasticBlack(), x, y, z));
  const can = cylinder(r, h, mat(0xc5ccd3, { roughness: 0.35, metal: 0.85 }), x, y + 0.06, z, 28);
  group.add(can);
  const band = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.005, r * 1.005, h * 0.98, 28, 1, true, 0, Math.PI / 3),
    mat(0x1c1c1e, { roughness: 0.5, side: THREE.DoubleSide }));
  band.position.set(x, y + 0.06 + h / 2, z);
  group.add(band);
  const lid = cylinder(r * 0.92, 0.012, mat(0xaeb5bc, { roughness: 0.3, metal: 0.9 }), x, y + 0.06 + h, z, 28);
  group.add(lid);
  group.add(box(r * 1.2, 0.014, 0.025, M.hole(), x, y + 0.06 + h, z), box(0.025, 0.014, r * 1.2, M.hole(), x, y + 0.06 + h, z));
}
