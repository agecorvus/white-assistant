// Photo or floor plan → 3D model you can rotate, move and stretch in the workshop (all in the browser).
//
//  - "relief": the brightness of each point is its height (photos of cities, terrain, faces, objects): a
//    mesh with the colours of the photo. Also good for maps and photos of cars seen from the side or above.
//  - "flat": floor plans of houses or villages (dark lines on a light background): the lines rise as
//    walls and the paper stays underneath with the drawing.
// The image does not leave the browser.

import * as THREE from "../../vendor/three.module.min.js";

const SIDE_CM = 14;  // longest side of the model, in workshop cm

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

// Smooths a height field (3×3 average, `times` passes).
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
  // Base: a thin slab under the relief so it does not float.
  const slab = new THREE.Mesh(new THREE.BoxGeometry(w * k, 0.3, h * k), new THREE.MeshStandardMaterial({ color: 0x20262e, roughness: 0.9 }));
  slab.position.y = -0.15;
  g.add(slab);
  return g;
}

function flat({ w, h, data, canvas }) {
  // Threshold: halfway between the paper (light) and the ink (dark).
  let sum = 0;
  for (let i = 0; i < w * h; i++) sum += light(data, i * 4);
  const medium = sum / (w * h);
  const isLightBackground = medium > 0.5;
  const threshold = isLightBackground ? Math.min(0.45, medium * 0.6) : Math.max(0.55, 1 - (1 - medium) * 0.6);
  const ink = (x, y) => { const l = light(data, (y * w + x) * 4); return isLightBackground ? l < threshold : l > threshold; };
  const k = SIDE_CM / Math.max(w, h), height = SIDE_CM * 0.09;
  // Horizontal runs of ink → one box each (fast and with no gaps).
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

// Returns a group ready for the workshop (cm, resting on y = 0, centred).
export async function modelSinceImage(file, mode = "relief") {
  const img = await read(file, mode === "flat" ? 360 : 200);
  const g = mode === "flat" ? flat(img) : relief(img);
  g.name = `photo3d_${mode}`;
  return g;
}
