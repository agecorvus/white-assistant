// Escena 3D del taller: cámara, luces, sombras, suelo y control de cámara.
// Cámara: botón derecho (o Alt + izquierdo) para girar, rueda para acercar,
// botón central (o Mayús + derecho) para desplazar, F o doble clic para centrar.

import * as THREE from "../../vendor/three.module.min.js";

// Entorno para los reflejos del metal (USB, cristales, condensadores): una sala
// con paneles de luz, generada por código (nada que descargar).
function environment(renderer) {
  const living_room = new THREE.Scene();
  const walls = new THREE.Mesh(new THREE.BoxGeometry(20, 10, 20),
    new THREE.MeshBasicMaterial({ color: 0x2c3036, side: THREE.BackSide }));  // gris: el metal se ve metal
  living_room.add(walls);
  const panel = (x, y, z, w, h, color, look) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide }));
    m.position.set(x, y, z);
    m.lookAt(...look);
    living_room.add(m);
  };
  panel(0, 4.9, 0, 12, 6, 0xffffff, [0, 0, 0]);
  panel(-9.9, 2, 0, 8, 4, 0xffffff, [0, 2, 0]);
  panel(9.9, 3, -3, 6, 3, 0xffe2c0, [0, 3, -3]);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const tex = pmrem.fromScene(living_room, 0.04).texture;
  pmrem.dispose();
  return tex;
}

export function createScene(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.95;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x07080a, 34, 80);
  scene.environment = environment(renderer);
  scene.environmentIntensity = 0.75;   // reflejos del metal (USB, cristal, pines) más vivos

  const camera = new THREE.PerspectiveCamera(40, 1, 0.05, 200);
  const orbit = { radio: 20, theta: Math.PI / 5, phi: 0.9, goal: new THREE.Vector3(0, 0, 2) };
  let target = null; // animación suave al centrar

  function placeCamera() {
    const { radio, theta, phi, goal } = orbit;
    camera.position.set(
      goal.x + radio * Math.sin(phi) * Math.sin(theta),
      goal.y + radio * Math.cos(phi),
      goal.z + radio * Math.sin(phi) * Math.cos(theta),
    );
    camera.lookAt(goal);
  }
  placeCamera();

  // Luces: cielo frío, luz principal con sombras suaves y un contraluz cian.
  scene.add(new THREE.HemisphereLight(0xe6e9ee, 0x0a0b0d, 0.6));
  const sol = new THREE.DirectionalLight(0xffffff, 2.2);
  sol.position.set(9, 22, 12);
  sol.castShadow = true;
  sol.shadow.mapSize.set(2048, 2048);
  sol.shadow.camera.left = -22; sol.shadow.camera.right = 22;
  sol.shadow.camera.top = 22; sol.shadow.camera.bottom = -22;
  sol.shadow.camera.near = 1; sol.shadow.camera.far = 60;
  sol.shadow.bias = -0.0004;
  sol.shadow.radius = 4;
  scene.add(sol);
  const contra = new THREE.DirectionalLight(0xffffff, 0.6);
  contra.position.set(-12, 8, -14);
  scene.add(contra);

  // Suelo: tapete oscuro que recibe sombras y rejilla cian tipo holograma.
  const mat = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.ShadowMaterial({ opacity: 0.45 }));
  mat.rotation.x = -Math.PI / 2;
  mat.receiveShadow = true;
  scene.add(mat);
  const grid = new THREE.GridHelper(60, 120, 0x8a9099, 0x2a2d33);
  grid.material.transparent = true;
  grid.material.opacity = 0.22;
  grid.position.y = 0.001;
  scene.add(grid);
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(60, 60),
    new THREE.MeshBasicMaterial({ visible: false }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.name = "ground";
  scene.add(ground);

  function adjust() {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  new ResizeObserver(adjust).observe(canvas);
  adjust();

  // Control de cámara.
  let dragging = null; // {modo: "girar"|"desplazar", x, y}
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  canvas.addEventListener("pointerdown", (e) => {
    let mode = null;
    if (e.button === 1 || (e.button === 2 && e.shiftKey)) mode = "desplazar";
    else if (e.button === 2 || (e.button === 0 && e.altKey)) mode = "rotate";
    if (!mode) return;
    e.preventDefault();
    target = null;
    dragging = { mode, x: e.clientX, y: e.clientY };
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const dx = e.clientX - dragging.x, dy = e.clientY - dragging.y;
    if (dragging.mode === "rotate") {
      orbit.theta -= dx * 0.006;
      orbit.phi = Math.min(1.45, Math.max(0.12, orbit.phi - dy * 0.006));
    } else {
      // Desplaza el punto de mira por el suelo, en el sentido de la pantalla.
      const k = orbit.radio * 0.0016;
      const right = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 0).setY(0).normalize();
      const background = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 2).setY(0).normalize();
      orbit.goal.addScaledVector(right, -dx * k).addScaledVector(background, -dy * k);
    }
    dragging.x = e.clientX; dragging.y = e.clientY;
    placeCamera();
  });
  canvas.addEventListener("pointerup", () => { dragging = null; });

  // Táctil: dos dedos arrastrando = girar la vista; tres dedos = desplazarla (el pellizco sigue siendo zoom/tamaño).
  const taps = new Map();
  let middle = null;
  const middleTaps = () => {
    const v = [...taps.values()];
    return { x: v.reduce((a, t) => a + t.x, 0) / v.length, y: v.reduce((a, t) => a + t.y, 0) / v.length, n: v.length };
  };
  canvas.addEventListener("pointerdown", (e) => {
    if (e.pointerType !== "touch") return;
    taps.set(e.pointerId, { x: e.clientX, y: e.clientY });
    middle = taps.size >= 2 ? middleTaps() : null;
  }, true);
  canvas.addEventListener("pointermove", (e) => {
    if (!taps.has(e.pointerId)) return;
    taps.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (taps.size < 2 || !middle) return;
    const c = middleTaps();
    const dx = c.x - middle.x, dy = c.y - middle.y;
    middle = c;
    target = null;
    if (c.n >= 3) {
      const k = orbit.radio * 0.0016;
      const right = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 0).setY(0).normalize();
      const background = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 2).setY(0).normalize();
      orbit.goal.addScaledVector(right, -dx * k).addScaledVector(background, -dy * k);
    } else {
      orbit.theta -= dx * 0.006;
      orbit.phi = Math.min(1.45, Math.max(0.12, orbit.phi - dy * 0.006));
    }
    placeCamera();
  }, true);
  const dropTap = (e) => { taps.delete(e.pointerId); middle = taps.size >= 2 ? middleTaps() : null; };
  canvas.addEventListener("pointerup", dropTap, true);
  canvas.addEventListener("pointercancel", dropTap, true);
  canvas.addEventListener("wheel", (e) => {
    if (e.ctrlKey || e.shiftKey) return; // reservado para girar y escalar piezas
    e.preventDefault();
    target = null;
    orbit.radio = Math.min(60, Math.max(2.5, orbit.radio * (1 + Math.sign(e.deltaY) * 0.1)));
    placeCamera();
  }, { passive: false });

  // Centrar la cámara en un objeto (o en todo), con una transición corta.
  // Con enAltura se mira al medio del objeto, no al suelo: una casa es alta y se cortaba.
  function center(object, { inElevation = false } = {}) {
    const box = new THREE.Box3().setFromObject(object);
    if (box.isEmpty()) return;
    const middle = box.getCenter(new THREE.Vector3());
    const tam = box.getSize(new THREE.Vector3()).length();
    if (!inElevation) middle.setY(0);
    target = { goal: middle, radio: Math.min(60, Math.max(4, tam * (inElevation ? 1.5 : 1.25))) };
  }

  // Vistas fijas como en un programa de CAD: la cámara gira hasta ponerse en el ángulo pedido.
  const VIEWS = { iso: [Math.PI / 5, 0.9], up: [0, 0.12], front: [0, 1.45], right: [Math.PI / 2, 1.45] };
  function view(name, object) {
    const [theta, phi] = VIEWS[name] || VIEWS.iso;
    const box = object ? new THREE.Box3().setFromObject(object) : null;
    const has = box && !box.isEmpty();
    const tam = has ? box.getSize(new THREE.Vector3()).length() : 0;
    target = {
      goal: has ? box.getCenter(new THREE.Vector3()).setY(0) : orbit.goal.clone(),
      radio: has ? Math.min(60, Math.max(4, tam * 1.25)) : orbit.radio,
      // Por el camino corto: sin dar la vuelta entera.
      theta: orbit.theta + Math.atan2(Math.sin(theta - orbit.theta), Math.cos(theta - orbit.theta)), phi,
    };
  }

  const tasks = new Set();
  renderer.setAnimationLoop((ms) => {
    if (target) {
      orbit.goal.lerp(target.goal, 0.15);
      orbit.radio += (target.radio - orbit.radio) * 0.15;
      if (target.theta !== undefined) {
        orbit.theta += (target.theta - orbit.theta) * 0.15;
        orbit.phi += (target.phi - orbit.phi) * 0.15;
      }
      const angles = target.theta === undefined
        || (Math.abs(target.theta - orbit.theta) < 0.003 && Math.abs(target.phi - orbit.phi) < 0.003);
      if (angles && orbit.goal.distanceTo(target.goal) < 0.01 && Math.abs(orbit.radio - target.radio) < 0.02) target = null;
      placeCamera();
    }
    for (const t of tasks) t(ms);
    renderer.render(scene, camera);
  });

  function zoom(factor) {
    target = null;
    orbit.radio = Math.min(60, Math.max(2.5, orbit.radio / factor));
    placeCamera();
  }

  return { THREE, renderer, scene, camera, ground, center, zoom, view, eachFrame: (f) => tasks.add(f), removeTask: (f) => tasks.delete(f) };
}
