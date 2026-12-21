// Foto o plano → modelo 3D que se puede girar, mover y estirar en el taller (todo en el navegador).
//
//  - "relieve": la luz de cada punto es su altura (fotos de ciudades, terreno, caras, objetos): una
//    malla con los colores de la foto. Sirve también para mapas y fotos de coches vistas de lado/arriba.
//  - "plano": planos de casas o pueblos (líneas oscuras sobre fondo claro): las líneas suben como
//    paredes y el papel queda debajo con el dibujo.
// La imagen no sale del navegador.

import * as THREE from "../../vendor/three.module.min.js";

const SIDE_CM = 14;  // lado mayor del modelo, en cm del taller

async function read(file, maxSide) {
  const bmp = await createImageBitmap(file);
  const k = Math.min(1, maxSide / Math.max(bmp.width, bmp.height));
  const w = Math.max(2, Math.round(bmp.width * k)), h = Math.max(2, Math.round(bmp.height * k));
  const c = Object.assign(document.createElement("canvas"), { width: w, height: h });
  const cx = c.getContext("2d", { willReadFrequently: true });
  cx.drawImage(bmp, 0, 0, w, h);
  return { w, h, data: cx.getImageData(0, 0, w, h).data, canvas: c };
}

const light = (d, i) => (0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2]) / 255;

// Suaviza un campo de alturas (media 3×3, `veces` pasadas).
function smooth(alt, w, h, times) {
  let a = alt;
  for (let v = 0; v < times; v++) {
    const b = new Float32Array(a.length);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      let s = 0, n = 0;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
        const xx = x + dx, yy = y + dy;
        if (xx >= 0 && yy >= 0 && xx < w && yy < h) { s += a[yy * w + xx]; n++; }
      }
      b[y * w + x] = s / n;
    }
    a = b;
  }
  return a;
}

function relief({ w, h, data, canvas }) {
  const alt = new Float32Array(w * h);
  for (let i = 0; i < w * h; i++) alt[i] = light(data, i * 4);
  const lis = smooth(alt, w, h, 1);
  const k = SIDE_CM / Math.max(w, h), height = SIDE_CM * 0.22;
  const pos = new Float32Array(w * h * 3), col = new Float32Array(w * h * 3);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const i = y * w + x;
    pos.set([(x - w / 2) * k, lis[i] * height, (y - h / 2) * k], i * 3);
    col.set([data[i * 4] / 255, data[i * 4 + 1] / 255, data[i * 4 + 2] / 255], i * 3);
  }
  const idx = [];
  for (let y = 0; y < h - 1; y++) for (let x = 0; x < w - 1; x++) {
    const a = y * w + x, b = a + 1, c = a + w, d = c + 1;
    idx.push(a, c, b, b, c, d);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  const g = new THREE.Group();
  g.add(new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.8, metalness: 0, side: THREE.DoubleSide })));
  // Peana: una losa fina bajo el relieve para que no flote.
  const slab = new THREE.Mesh(new THREE.BoxGeometry(w * k, 0.3, h * k), new THREE.MeshStandardMaterial({ color: 0x20262e, roughness: 0.9 }));
  slab.position.y = -0.15;
  g.add(slab);
  return g;
}

function flat({ w, h, data, canvas }) {
  // Umbral: la mitad entre el papel (claro) y la tinta (oscura).
  let sum = 0;
  for (let i = 0; i < w * h; i++) sum += light(data, i * 4);
  const medium = sum / (w * h);
  const isLightBackground = medium > 0.5;
  const threshold = isLightBackground ? Math.min(0.45, medium * 0.6) : Math.max(0.55, 1 - (1 - medium) * 0.6);
  const ink = (x, y) => { const l = light(data, (y * w + x) * 4); return isLightBackground ? l < threshold : l > threshold; };
  const k = SIDE_CM / Math.max(w, h), height = SIDE_CM * 0.09;
  // Tramos horizontales de tinta → una caja cada uno (rápido y sin huecos).
  const boxes = [];
  for (let y = 0; y < h; y++) {
    let x = 0;
    while (x < w) {
      if (!ink(x, y)) { x++; continue; }
      let x2 = x;
      while (x2 < w && ink(x2, y)) x2++;
      boxes.push([x, x2, y]);
      x = x2;
      if (boxes.length > 90000) break;
    }
    if (boxes.length > 90000) break;
  }
  const g = new THREE.Group();
  const walls = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color: 0xe8eef5, roughness: 0.65 }), Math.max(1, boxes.length));
  const m4 = new THREE.Matrix4();
  boxes.forEach(([x, x2, y], i) => {
    m4.compose(new THREE.Vector3(((x + x2) / 2 - w / 2) * k, height / 2, (y + 0.5 - h / 2) * k), new THREE.Quaternion(), new THREE.Vector3((x2 - x) * k, height, k));
    walls.setMatrixAt(i, m4);
  });
  g.add(walls);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  const ground = new THREE.Mesh(new THREE.BoxGeometry(w * k, 0.3, h * k),
    [0x20262e, 0x20262e, 0x20262e, 0x20262e, 0x20262e, 0x20262e].map((c, i) => i === 2 ? new THREE.MeshStandardMaterial({ map: tex, roughness: 0.95 }) : new THREE.MeshStandardMaterial({ color: c })));
  ground.position.y = -0.15;
  g.add(ground);
  return g;
}

// Devuelve un grupo listo para el taller (cm, apoyado en y = 0, centrado).
export async function modelSinceImage(file, mode = "relief") {
  const img = await read(file, mode === "flat" ? 360 : 200);
  const g = mode === "flat" ? flat(img) : relief(img);
  g.name = `photo3d_${mode}`;
  return g;
}
