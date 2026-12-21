// Cerebro holográfico 3D de White: miles de partículas con forma de cerebro, nodos luminosos unidos por
// conexiones neuronales y pulsos de energía que las recorren. Todo reacciona al estado REAL del asistente.
//
// Estados: reposo (IDLE), escuchando (LISTENING), pensando (THINKING), hablando (SPEAKING),
//          ejecutando (EXECUTING), error (ERROR), exito (SUCCESS).
// Mando: `controlar({...})` mueve, gira, acerca, expande o dispersa el cerebro. Lo usarán los gestos de la mano
// (módulo de gestos) y la voz; los valores se suavizan solos, así que se pueden llamar a cada fotograma.

import * as THREE from "../vendor/three.module.min.js";

export const STATES_BRAIN = ["idle", "listening", "thinking", "speaking", "running", "error", "success"];

// color: azul eléctrico, cian, violeta, verde y blanco, según el estado.
const SETTINGS = {
  idle:     { color: [0.15, 0.45, 1.0],  nodes: [0.5, 0.9, 1.0],  turn: 0.10, pulses: 3,  brightness: 0.55, restless: 0.15 },
  listening: { color: [0.0, 0.9, 1.0],    nodes: [0.8, 1.0, 1.0],  turn: 0.18, pulses: 8,  brightness: 0.8,  restless: 0.3 },
  thinking:   { color: [0.55, 0.3, 1.0],   nodes: [0.9, 0.7, 1.0],  turn: 0.55, pulses: 70, brightness: 1.0,  restless: 0.9 },
  speaking:   { color: [0.35, 0.85, 1.0],  nodes: [1.0, 1.0, 1.0],  turn: 0.22, pulses: 18, brightness: 0.9,  restless: 0.5 },
  running: { color: [0.1, 0.8, 0.75],   nodes: [0.6, 1.0, 0.85], turn: 0.7,  pulses: 45, brightness: 0.95, restless: 0.7 },
  error:      { color: [1.0, 0.15, 0.2],   nodes: [1.0, 0.5, 0.5],  turn: 0.04, pulses: 4,  brightness: 0.9,  restless: 1.2 },
  success:      { color: [0.15, 1.0, 0.45],  nodes: [0.8, 1.0, 0.85], turn: 0.25, pulses: 25, brightness: 1.0,  restless: 0.25 },
};

const N_POINTS = 5200;
const N_NODES = 190;
const NEIGHBORS = 3;
const MAX_PULSES = 140;

// Números al azar repetibles: el cerebro sale igual cada vez.
function randomSeed(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

// Punto de la superficie de un hemisferio con pliegues (circunvoluciones).
function pointHemisphere(r, side) {
  const u = r() * 2 - 1, a = r() * Math.PI * 2, s = Math.sqrt(1 - u * u);
  let x = Math.cos(a) * s, y = u, z = Math.sin(a) * s;
  const fold = 1 + 0.07 * Math.sin(x * 9 + z * 5) * Math.cos(y * 8 - z * 6) + 0.04 * Math.sin(z * 17 + y * 11);
  x = x * 0.55 * fold;
  y = (y * 0.72 + 0.06) * fold;
  z = z * 1.0 * fold;
  if (y < -0.35) y = -0.35 + (y + 0.35) * 0.4;         // base más plana
  // La cara interna de cada hemisferio se aplana contra la fisura central.
  const inside = x * side < 0;
  x = side * (0.07 + (inside ? Math.abs(x) * 0.12 : Math.abs(x)));
  return [x, y, z];
}

function createShape() {
  const r = randomSeed(7);
  const pts = [];
  for (let i = 0; i < N_POINTS; i++) {
    const t = r();
    if (t < 0.9) pts.push(pointHemisphere(r, r() < 0.5 ? -1 : 1));
    else if (t < 0.97) {                                  // cerebelo
      const u = r() * 2 - 1, a = r() * Math.PI * 2, s = Math.sqrt(1 - u * u);
      pts.push([Math.cos(a) * s * 0.42, -0.42 + u * 0.2 + Math.sin(a * 14) * 0.012, -0.62 + Math.sin(a) * s * 0.3]);
    } else {                                              // tronco
      const a = r() * Math.PI * 2, h = r();
      pts.push([Math.cos(a) * 0.09, -0.4 - h * 0.45, -0.28 + Math.sin(a) * 0.09 - h * 0.1]);
    }
  }
  return pts;
}

export class Brain {
  constructor(canvas) {
    this.canvas = canvas;
    this.statusCurrent = "idle";
    this.amp = 0;
    this.ampGoal = 0;
    this.t = 0;
    this.flash = 0;         // pulso de energía al entrar en un estado
    this.remote = { x: 0, y: 0, scale: 1, turnX: 0, turnY: 0, expand: 0, scatter: 0 };
    this.remoteSoft = { ...this.remote };
    this.turnAuto = 0;
    this.color = new THREE.Color(...SETTINGS.idle.color);
    this.colorNodes = new THREE.Color(...SETTINGS.idle.nodes);
    this.brightness = SETTINGS.idle.brightness;
    this.restless = SETTINGS.idle.restless;
    this.reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.alive = true;
    this.fps = 60;
    this._last = 0;
    this._accumulated = 0;

    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
    this.renderer.setClearColor(0x000000, 0);
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(40, 1, 0.1, 50);
    this.camera.position.set(0, 0.05, 3.0);
    this.group = new THREE.Group();
    this.scene.add(this.group);

    this._build();
    this._observe();
    requestAnimationFrame((ms) => this._frame(ms));
  }

  // ---------- API ----------

  status(fresh) {
    if (!SETTINGS[fresh] || fresh === this.statusCurrent) return;
    this.statusCurrent = fresh;
    this.flash = fresh === "success" || fresh === "error" ? 1 : 0.4;
    if (fresh === "error") this._tremor = 1;
    clearTimeout(this._back);
    // Éxito y error son avisos breves: después vuelve a reposo solo.
    if (fresh === "success" || fresh === "error") this._back = setTimeout(() => this.status("idle"), fresh === "error" ? 2600 : 1800);
  }

  amplitude(v) { this.ampGoal = Math.max(0, Math.min(1, Number(v) || 0)); }

  // Mando externo (manos, voz, ratón). Cualquier campo que falte se queda como estaba.
  //   x, y: posición (−1…1) · escala: 0,4…2,5 · giroX, giroY: radianes · expandir: 0…1 · dispersar: 0…1
  drive(c = {}) { Object.assign(this.remote, c); }
  restartRemote() { Object.assign(this.remote, { x: 0, y: 0, scale: 1, turnX: 0, turnY: 0, expand: 0, scatter: 0 }); }

  destroy() {
    this.alive = false;
    clearTimeout(this._back);
    this._ro?.disconnect();
    for (const o of [this.points, this.lines, this.pulsesObj, this.nodesObj]) { o.geometry.dispose(); o.material.dispose(); }
    this.renderer.dispose();
  }

  // ---------- construcción ----------

  _build() {
    const shape = createShape();
    const r = randomSeed(99);
    const n = shape.length;
    const pos = new Float32Array(n * 3), phase = new Float32Array(n), dir = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      pos.set(shape[i], i * 3);
      phase[i] = r() * Math.PI * 2;
      const d = new THREE.Vector3(shape[i][0], shape[i][1], shape[i][2]).normalize();
      dir.set([d.x + (r() - 0.5) * 0.5, d.y + (r() - 0.5) * 0.5, d.z + (r() - 0.5) * 0.5], i * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("phase", new THREE.BufferAttribute(phase, 1));
    g.setAttribute("dir", new THREE.BufferAttribute(dir, 3));
    this.uniforms = {
      uT: { value: 0 }, uColor: { value: this.color }, uBrightness: { value: 0.5 }, uRestless: { value: 0.2 },
      uExpand: { value: 0 }, uScatter: { value: 0 }, uAmp: { value: 0 }, uPx: { value: 1 }, uFlash: { value: 0 },
    };
    this.points = new THREE.Points(g, new THREE.ShaderMaterial({
      uniforms: this.uniforms, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: `
        attribute float fase; attribute vec3 dir;
        uniform float uT, uInquieto, uExpandir, uDispersar, uAmp, uPx, uDestello;
        varying float vLuz;
        void main() {
          float onda = sin(uT * 1.3 + fase * 3.0);
          vec3 p = position * (1.0 + uExpandir * 0.6 + uAmp * 0.07 * onda + uDestello * 0.05);
          p += dir * (0.012 + 0.02 * uInquieto) * sin(uT * (0.8 + uInquieto) + fase);   // movimiento orgánico
          p += dir * uDispersar * (0.6 + 0.8 * fract(fase * 7.0));                        // partículas sueltas
          vec4 mv = modelViewMatrix * vec4(p, 1.0);
          gl_Position = projectionMatrix * mv;
          // Los puntos del frente brillan más (profundidad y volumen).
          vLuz = 0.4 + 0.6 * smoothstep(-4.2, -2.0, mv.z);
          vLuz *= 0.55 + 0.45 * sin(uT * 2.0 + fase * 5.0);
          gl_PointSize = uPx * (2.0 + 2.2 * fract(fase * 3.7)) * (3.0 / -mv.z);
        }`,
      fragmentShader: `
        uniform vec3 uColor; uniform float uBrillo;
        varying float vLuz;
        void main() {
          float d = length(gl_PointCoord - 0.5);
          if (d > 0.5) discard;
          float a = smoothstep(0.5, 0.0, d);
          gl_FragColor = vec4(uColor * (0.5 + vLuz), a * uBrillo * (0.35 + 0.65 * vLuz));
        }`,
    }));
    this.group.add(this.points);

    // Nodos luminosos (se eligen entre los puntos) y sus conexiones a los vecinos más próximos.
    const idx = [];
    const step = Math.floor(n / N_NODES);
    for (let i = 0; i < N_NODES; i++) idx.push(i * step);
    this.nodes = idx.map((i) => new THREE.Vector3(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]));
    const edges = new Map();
    this.neighbors = this.nodes.map(() => []);
    this.nodes.forEach((a, i) => {
      const near = this.nodes.map((b, j) => [j, a.distanceToSquared(b)]).filter(([j]) => j !== i)
        .sort((p, q) => p[1] - q[1]).slice(0, NEIGHBORS);
      for (const [j] of near) {
        edges.set(i < j ? `${i}-${j}` : `${j}-${i}`, [i, j]);
        this.neighbors[i].push(j);
        this.neighbors[j].push(i);
      }
    });
    this.edges = [...edges.values()];
    const lp = new Float32Array(this.edges.length * 6);
    this.edges.forEach(([i, j], k) => {
      lp.set([this.nodes[i].x, this.nodes[i].y, this.nodes[i].z, this.nodes[j].x, this.nodes[j].y, this.nodes[j].z], k * 6);
    });
    const lg = new THREE.BufferGeometry();
    lg.setAttribute("position", new THREE.BufferAttribute(lp, 3));
    this.lines = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({
      color: this.color, transparent: true, opacity: 0.22, blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    this.group.add(this.lines);

    const ng = new THREE.BufferGeometry();
    ng.setAttribute("position", new THREE.BufferAttribute(new Float32Array(this.nodes.flatMap((v) => v.toArray())), 3));
    this.nodesObj = new THREE.Points(ng, new THREE.PointsMaterial({
      color: this.colorNodes, size: 0.045, transparent: true, opacity: 0.95, blending: THREE.AdditiveBlending,
      depthWrite: false, sizeAttenuation: true,
    }));
    this.group.add(this.nodesObj);

    // Pulsos: puntos que viajan por las conexiones.
    this.pulses = [];
    const pg = new THREE.BufferGeometry();
    pg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(MAX_PULSES * 3), 3));
    pg.setDrawRange(0, 0);
    this.pulsesObj = new THREE.Points(pg, new THREE.PointsMaterial({
      color: 0xffffff, size: 0.075, transparent: true, opacity: 1, blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    this.group.add(this.pulsesObj);
  }

  _launchPulse() {
    if (this.pulses.length >= MAX_PULSES) return;
    const de = Math.floor(Math.random() * this.nodes.length);
    const a = this.neighbors[de];
    if (!a.length) return;
    this.pulses.push({ de, a: a[Math.floor(Math.random() * a.length)], p: 0, v: 0.9 + Math.random() * 1.3, jumps_list: 2 + Math.floor(Math.random() * 5) });
  }

  _observe() {
    const adjust = () => {
      const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
      if (!w || !h) return;
      const dpr = Math.min(devicePixelRatio || 1, 2);
      this.renderer.setPixelRatio(dpr);
      this.renderer.setSize(w, h, false);
      this.camera.aspect = w / h;
      // En pantallas estrechas se aleja para que el cerebro entre entero.
      this.camera.position.z = this.camera.aspect < 1 ? 3.0 / Math.max(0.55, this.camera.aspect) * 0.95 : 3.0;
      this.camera.updateProjectionMatrix();
      this.uniforms.uPx.value = Math.max(1, h / 260) * dpr;
      this.visible = true;
    };
    this._ro = new ResizeObserver(adjust);
    this._ro.observe(this.canvas);
    adjust();
  }

  // ---------- animación ----------

  _frame(ms) {
    if (!this.alive) return;
    requestAnimationFrame((m) => this._frame(m));
    if (!this.canvas.offsetParent || !this.canvas.clientWidth) return;   // oculto (taller, otra pestaña): no gasta nada
    // Control de FPS: si el equipo va justo, baja a 30 y vuelve a 60 cuando hay holgura.
    const raw = (ms - (this._last || ms)) / 1000;
    this._last = ms;
    this._measurement = (this._measurement ?? 0.016) * 0.95 + Math.min(raw, 0.1) * 0.05;
    if (this._measurement > 0.028) this.fps = 30; else if (this._measurement < 0.019) this.fps = 60;
    this._accumulated += raw;
    if (this.fps === 30 && this._accumulated < 1 / 31) return;
    const dt = Math.min(0.05, this._accumulated);
    this._accumulated = 0;

    const slow = this.reduced ? 0.15 : 1;
    this.t += dt * slow;
    const aj = SETTINGS[this.statusCurrent];
    const k = (v) => 1 - Math.exp(-dt * v);

    // Todo se acerca despacio al valor del estado: nada salta.
    const col = new THREE.Color(...aj.color);
    this.color.lerp(col, k(3));
    this.colorNodes.lerp(new THREE.Color(...aj.nodes), k(3));
    this.brightness += (aj.brightness - this.brightness) * k(3);
    this.restless += (aj.restless - this.restless) * k(2);
    if (this.statusCurrent === "listening") this.ampGoal = 0.35 + 0.15 * Math.sin(this.t * 3);   // escucha: respira
    if (this.statusCurrent === "running") this.ampGoal = 0.3 + 0.25 * Math.abs(Math.sin(this.t * 6));
    this.amp += (this.ampGoal - this.amp) * k(this.ampGoal > this.amp ? 14 : 5);
    this.flash *= Math.exp(-dt * 3);

    for (const c of Object.keys(this.remote)) this.remoteSoft[c] += (this.remote[c] - this.remoteSoft[c]) * k(7);
    const m = this.remoteSoft;
    this.turnAuto += dt * slow * aj.turn;
    this.group.rotation.y = this.turnAuto + m.turnY;
    this.group.rotation.x = 0.12 + m.turnX + Math.sin(this.t * 0.4) * 0.04;
    this.group.position.set(m.x * 1.4, m.y * 0.9, 0);
    let esc = Math.max(0.3, Math.min(2.6, m.scale)) * (1 + this.amp * 0.03);
    if (this._tremor > 0) {                                  // error: sacudida corta
      this._tremor = Math.max(0, this._tremor - dt * 1.6);
      this.group.position.x += Math.sin(this.t * 60) * 0.05 * this._tremor;
    }
    this.group.scale.setScalar(esc);

    const u = this.uniforms;
    u.uT.value = this.t; u.uBrightness.value = this.brightness + this.flash * 0.6;
    u.uRestless.value = this.restless; u.uExpand.value = m.expand; u.uScatter.value = m.scatter;
    u.uAmp.value = this.amp; u.uFlash.value = this.flash;
    this.lines.material.color.copy(this.color);
    this.lines.material.opacity = 0.14 + 0.18 * this.brightness + this.flash * 0.3 + this.amp * 0.15;
    this.nodesObj.material.color.copy(this.colorNodes);
    this.nodesObj.material.size = 0.04 + this.amp * 0.03 + this.flash * 0.03;

    // Pulsos de energía: más y más rápidos cuanto más activo está el estado (al hablar siguen la voz).
    const rate = aj.pulses + (this.statusCurrent === "speaking" ? this.amp * 60 : 0);
    this._queue = (this._queue || 0) + rate * dt;
    while (this._queue >= 1) { this._queue -= 1; this._launchPulse(); }
    const arr = this.pulsesObj.geometry.attributes.position.array;
    let n = 0;
    for (let i = this.pulses.length - 1; i >= 0; i--) {
      const p = this.pulses[i];
      p.p += dt * p.v * (0.8 + this.restless);
      if (p.p >= 1) {
        if (--p.jumps_list <= 0) { this.pulses.splice(i, 1); continue; }   // el pulso salta al nodo siguiente
        const cand = this.neighbors[p.a].filter((j) => j !== p.de);
        p.de = p.a; p.a = cand.length ? cand[Math.floor(Math.random() * cand.length)] : this.neighbors[p.a][0]; p.p = 0;
      }
      const A = this.nodes[p.de], B = this.nodes[p.a];
      arr[n * 3] = A.x + (B.x - A.x) * p.p; arr[n * 3 + 1] = A.y + (B.y - A.y) * p.p; arr[n * 3 + 2] = A.z + (B.z - A.z) * p.p;
      n++;
    }
    this.pulsesObj.geometry.setDrawRange(0, n);
    this.pulsesObj.geometry.attributes.position.needsUpdate = true;
    this.pulsesObj.material.color.copy(this.colorNodes).lerp(new THREE.Color(1, 1, 1), 0.5);

    this.renderer.render(this.scene, this.camera);
  }
}
