// Bola de White: núcleo luminoso de partículas con anillos (canvas 2D, sin dependencias).
//
// Estilo «white» (el predeterminado, en bola_holo.js): enjambre de arcos rotos,
// pistas de circuito, núcleo en espiral y rayos, con la red de neuronas dentro.
//
// Estilo «neuronas»: holograma de una red de neuronas en 3D
// dentro de una esfera de alambre. Por las conexiones viajan impulsos que, al
// llegar, encienden la neurona y disparan otros (cascadas): pocos en reposo,
// muchos al pensar, uno por palabra al hablar. Lleva líneas de barrido, un
// parpadeo leve y la base de un proyector, como un holograma.
//
// Estados: reposo, escuchando, pensando, hablando.
// Dos modos que se mezclan con una transición suave según la «viveza» (0 a 1):
//   - tranquila (reposo): casi quieta, solo respira;
//   - viva (hablando/pensando): gira, se deforma y lanza ondas.
// Amplitud: valor de 0 a 1. Ahora la simula hablarTexto() a partir del texto;
// en la fase 6 llegará del audio real del servicio de voz con amplitud().
// Color y estilo configurables con configurar(); se guardan en este navegador.

import { createHolo, updateHolo, burstHolo, drawHolo } from "./orb_holo.js";

const STATES = ["idle", "listening", "thinking", "speaking"];
// Estados que solo distingue el cerebro 3D; la bola los dibuja como el estado más parecido.
const EXTRA = { running: "thinking", error: "idle", success: "idle" };

export const COLORS = {
  cyan: "#00e5ff",
  orange: "#ff8c1a",
  green: "#2df5a0",
  purple: "#a678ff",
  red: "#ff4d6a",
  white_color: "#f2f5f8",
};

export const STYLES = {
  brain: { title: "Cerebro holográfico 3D", particles: 0, rings: 0, core: 0, brain: true },
  white: { title: "Núcleo White (holograma)", particles: 0, rings: 0, core: 0, neurons: 150, holo: true },
  neurons: { title: "Neuronas (holograma)", particles: 0, rings: 2, core: 0.5, neurons: 170 },
  full: { title: "Full", particles: 520, rings: 3, core: 1 },
  rings: { title: "Rings", particles: 240, rings: 5, core: 0.7 },
  light_weight: { title: "LightWeight", particles: 180, rings: 2, core: 0.85 },
};

// Cuánto se anima cada estado (0 = tranquila, 1 = viva).
const LIVELINESS = { idle: 0, listening: 0.45, thinking: 1, speaking: 1 };
const KEY = "white.orb";
const VERSION = 6; // con la 5 llega la esfera viva de partículas: los ajustes viejos pasan a «white»

// Red de neuronas: impulsos a la vez y probabilidad de que una neurona encendida
// dispare otro impulso, según el estado.
const NETWORK = {
  idle: { maximum: 14, are_born: 2.5, continues: 0.35, vel: 0.55 },
  listening: { maximum: 30, are_born: 6, continues: 0.5, vel: 0.8 },
  thinking: { maximum: 60, are_born: 12, continues: 0.75, vel: 1.1 },
  speaking: { maximum: 60, are_born: 8, continues: 0.6, vel: 1.1 },
};

function hexARgb(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
  if (!m) return null;
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

// Mezcla un color con blanco (f = 0 → el color, f = 1 → blanco).
function lighten([r, g, b], f) {
  return [r + (255 - r) * f, g + (255 - g) * f, b + (255 - b) * f];
}

function rgba([r, g, b], a) {
  return `rgba(${r | 0}, ${g | 0}, ${b | 0}, ${Math.max(0, Math.min(1, a)).toFixed(3)})`;
}

export class Orb {
  constructor(canvas, label) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.label = label;
    this.statusCurrent = "idle";
    this.amp = 0;          // amplitud suavizada que se dibuja
    this.ampGoal = 0;  // amplitud que llega de fuera (texto simulado o audio real)
    this.liveliness = 0;       // transición suave entre los dos modos
    this.focuses = 0;    // «pensando»: las partículas se juntan hacia el núcleo
    this.turn = 0;         // ángulo de giro acumulado
    this.t = 0;
    this.last = 0;
    this.pulses = [];      // ondas que se expanden (cada palabra, escucha)
    this.lastPulse = 0;
    this.reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this._speaks = null;
    this.corona = false;   // modo voz: anillo de rayas que se mueve con la voz
    this.bars = Array.from({ length: 120 }, () => 0);

    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { /* da igual */ }
    // Valores por defecto primero: así un valor guardado raro no rompe nada.
    this.color = [242, 245, 248];
    this.nameColor = "white_color";
    this.style = "white";
    this._createParticles();
    const styleSaved = saved.v === VERSION ? saved.style : undefined;
    this.configure({ color: saved.color, style: styleSaved }, false);
    this.colorCurrent = [...this.color];

    new ResizeObserver(() => this._adjust()).observe(canvas);
    this._adjust();
    requestAnimationFrame((ms) => this._frame(ms));
  }

  // ---------- API pública ----------

  status(fresh) {
    if (!STATES.includes(fresh) && !EXTRA[fresh]) return;
    if (fresh === this.statusReal) return;     // repetir el mismo estado no debe reiniciar nada
    this.statusReal = fresh;
    this.statusCurrent = EXTRA[fresh] || fresh;
    if (this.label) this.label.textContent = fresh;
    if (fresh !== "speaking") this.ampGoal = 0;
    this.toChange?.("status", fresh);
  }

  amplitude(value) {
    this.ampGoal = Math.max(0, Math.min(1, Number(value) || 0));
    this.toChange?.("amplitude", this.ampGoal);
  }

  // color: nombre de COLORES o «#rrggbb». estilo: clave de ESTILOS.
  configure({ color, style } = {}, save = true) {
    if (color !== undefined) {
      const rgb = hexARgb(COLORS[color] || color);
      if (rgb) { this.nameColor = color; this.color = rgb; }
    }
    if (style !== undefined && STYLES[style]) {
      this.style = style;
      this._createParticles();
      this.toChange?.("style", style);
    }
    if (save) {
      try {
        localStorage.setItem(KEY, JSON.stringify({ v: VERSION, color: this.nameColor, style: this.style }));
      } catch { /* almacenamiento lleno o bloqueado: no pasa nada */ }
    }
    return { color: this.nameColor, style: this.style };
  }

  // Corta la voz simulada (cuando habla de verdad el navegador, o al callar).
  hush() {
    if (this._speaks) clearInterval(this._speaks);
    this._speaks = null;
  }

  // Simula la voz: recorre el texto a ritmo de habla y da más amplitud a las vocales.
  speakText(text) {
    if (this._speaks) clearInterval(this._speaks);
    const letters = [...(text || "")];
    if (!letters.length) return;
    this.status("speaking");
    let i = 0;
    this._speaks = setInterval(() => {
      const c = (letters[i] || "").toLowerCase();
      if ("aeiouáéíóú".includes(c)) this.amplitude(0.55 + Math.random() * 0.2);
      else if (/[a-zñ0-9]/.test(c)) this.amplitude(0.25 + Math.random() * 0.15);
      else if (/[.,;:?!]/.test(c)) this.amplitude(0);
      else this.amplitude(0.08);
      i++;
      if (i >= letters.length) {
        clearInterval(this._speaks);
        this._speaks = null;
        this.status("idle");
      }
    }, 70);
  }

  // ---------- interno ----------

  _createParticles() {
    const { particles, rings } = STYLES[this.style];
    // Puntos repartidos por igual sobre la esfera (espiral de Fibonacci).
    const gold = Math.PI * (3 - Math.sqrt(5));
    this.points = Array.from({ length: particles }, (_, i) => {
      const y = 1 - (2 * (i + 0.5)) / particles;
      const r = Math.sqrt(1 - y * y);
      const a = i * gold;
      return { x: Math.cos(a) * r, y, z: Math.sin(a) * r, phase: Math.random() * Math.PI * 2, tam: 0.6 + Math.random() * 0.8 };
    });
    this._createNeurons(STYLES[this.style].neurons || 0);
    this.holo = STYLES[this.style].holo ? createHolo() : null;
    // Anillos orbitales con inclinaciones distintas.
    this.rings = Array.from({ length: rings }, (_, k) => ({
      // En el holograma, pegados a la esfera de alambre.
      radio: STYLES[this.style].neurons ? 1.2 + k * 0.1 : 1.28 + k * (0.36 / Math.max(1, rings - 1)),
      incl: 0.35 + k * 0.55,
      node: k * 1.9,
      vel: (k % 2 ? -1 : 1) * (0.25 + k * 0.08),
    }));
  }

  // Neuronas repartidas por el volumen de la esfera (más hacia fuera), cada una
  // unida a sus vecinas más cercanas.
  _createNeurons(n) {
    this.neurons = [];
    this.synapses = [];
    this.impulses = [];
    this.neighbors = [];
    if (!n) return;
    for (let i = 0; i < n; i++) {
      // Dirección al azar y radio entre 0,3 y 1 (raíz cúbica: reparto uniforme en volumen).
      const u = Math.random() * 2 - 1, a = Math.random() * Math.PI * 2, s = Math.sqrt(1 - u * u);
      const r = 0.3 + 0.7 * Math.cbrt(Math.random());
      this.neurons.push({ x: Math.cos(a) * s * r, y: u * r, z: Math.sin(a) * s * r,
        phase: Math.random() * Math.PI * 2, tam: 0.8 + Math.random() * 1.4, loading: 0 });
    }
    const ya = new Set();
    this.neighbors = this.neurons.map(() => []);
    this.neurons.forEach((p, i) => {
      const near = this.neurons
        .map((q, j) => [j, (p.x - q.x) ** 2 + (p.y - q.y) ** 2 + (p.z - q.z) ** 2])
        .filter(([j, d]) => j !== i && d < 0.3)
        .sort((x, y) => x[1] - y[1])
        .slice(0, 3);
      for (const [j] of near) {
        const key = i < j ? `${i}-${j}` : `${j}-${i}`;
        if (ya.has(key)) continue;
        ya.add(key);
        const e = this.synapses.length;
        this.synapses.push([i, j]);
        this.neighbors[i].push([e, j]);
        this.neighbors[j].push([e, i]);
      }
    });
  }

  // Un impulso sale de la neurona `desde` (o de una al azar) por una de sus conexiones.
  _fire(since = -1) {
    if (!this.neurons.length) return;
    const i = since >= 0 ? since : (Math.random() * this.neurons.length) | 0;
    const outputs = this.neighbors[i];
    if (!outputs.length) return;
    const [e, j] = outputs[(Math.random() * outputs.length) | 0];
    this.impulses.push({ e, de: i, a: j, pos: 0, vel: 0.8 + Math.random() * 0.8 });
    this.neurons[i].loading = Math.max(this.neurons[i].loading, 0.6);
  }

  _network(dt) {
    if (!this.neurons.length) return;
    const cfg = NETWORK[this.statusCurrent] || NETWORK.idle;
    const slow = this.reduced ? 0.15 : 1;
    // Impulsos nuevos espontáneos (más con la voz).
    let are_born = cfg.are_born * dt * slow * (1 + this.amp * 3);
    while (are_born > 0 && this.impulses.length < cfg.maximum) {
      if (are_born >= 1 || Math.random() < are_born) this._fire();
      are_born -= 1;
    }
    const arrive = [];
    for (const im of this.impulses) {
      im.pos += dt * slow * im.vel * cfg.vel * 1.6;
      if (im.pos >= 1) arrive.push(im);
    }
    this.impulses = this.impulses.filter((im) => im.pos < 1);
    for (const im of arrive) {
      this.neurons[im.a].loading = 1;
      // La neurona encendida sigue la cascada (a veces por dos caminos).
      if (this.impulses.length < cfg.maximum && Math.random() < cfg.continues) this._fire(im.a);
      if (this.impulses.length < cfg.maximum && Math.random() < cfg.continues * 0.3) this._fire(im.a);
    }
    const turns_off = Math.exp(-dt * 2.5);
    for (const p of this.neurons) p.loading *= turns_off;
  }

  _adjust() {
    const dpr = window.devicePixelRatio || 1;
    const r = this.canvas.getBoundingClientRect();
    this.canvas.width = Math.max(1, r.width * dpr);
    this.canvas.height = Math.max(1, r.height * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.width = r.width;
    this.height = r.height;
  }

  _frame(ms) {
    requestAnimationFrame((m) => this._frame(m));
    const dt = Math.min(0.05, (ms - (this.last || ms)) / 1000);
    this.last = ms;
    if (!this.width || !this.height) return; // vista oculta (taller): no gasta nada
    if (STYLES[this.style].brain) {      // lo dibuja el cerebro 3D, en su propio lienzo
      if (!this._clean) { this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height); this._clean = true; }
      return;
    }
    this._clean = false;

    const slow = this.reduced ? 0.1 : 1;
    this.t += dt * slow;
    const e = this.statusCurrent;

    // Transiciones suaves (independientes de los fotogramas por segundo).
    const k = (v) => 1 - Math.exp(-dt * v);
    // Al escuchar, la amplitud es una respiración lenta y fija: nada de saltos con cada palabra reconocida.
    if (e === "listening") this.ampGoal = 0.2 + 0.07 * Math.sin(this.t * 2);
    const ampBefore = this.amp;
    this.amp += (this.ampGoal - this.amp) * k(this.ampGoal > this.amp ? 14 : 5);
    this.liveliness += (LIVELINESS[e] - this.liveliness) * k(2.2);
    this.focuses += ((e === "thinking" ? 1 : 0) - this.focuses) * k(3);
    this.colorCurrent = this.colorCurrent.map((c, i) => c + (this.color[i] - c) * k(4));
    const holo = STYLES[this.style].neurons ? 1 : 0; // el holograma gira algo más para que se note
    this.turn += dt * slow * (0.12 + holo * 0.16 + this.liveliness * 0.5 + this.focuses * (0.8 - holo * 0.45));

    // Ondas: una por cada subida brusca de amplitud (≈ cada palabra) y, al escuchar, un latido.
    if (!this.reduced) {
      const upload = e === "speaking" && this.ampGoal - ampBefore > 0.3;
      if (upload && this.t - this.lastPulse > 0.22) this._pulse(0.35 + this.ampGoal * 0.4);
      if (e === "listening" && this.t - this.lastPulse > 1.3) this._pulse(0.3);
    }
    this.pulses = this.pulses.filter((p) => this.t - p.is_born < 1.4);
    this._network(dt);
    if (this.holo) updateHolo(this.holo, e, dt, this.amp, this.reduced);

    this._draw();
  }

  _pulse(force) {
    this.pulses.push({ is_born: this.t, force });
    this.lastPulse = this.t;
    // Cada palabra enciende unas cuantas neuronas a la vez.
    for (let i = 0; i < 2 + force * 6; i++) this._fire();
    if (this.holo) burstHolo(this.holo, force);
  }

  _draw() {
    const { ctx, width: w, height: h, t, amp, liveliness: v, focuses: c } = this;
    const col = this.colorCurrent;
    const light_shade = lighten(col, 0.75);
    const cx = w / 2, cy = h / 2;
    const R = Math.min(w, h) * (this.corona ? 0.16 : this.holo ? 0.36 : 0.24);
    const style = STYLES[this.style];
    const breathes = Math.sin(t * 1.3) * 0.03 * (1 - v * 0.5);

    ctx.clearRect(0, 0, w, h);
    ctx.globalCompositeOperation = "lighter";

    // Halo.
    const halo = radialSafe(ctx, cx, cy, R * 0.2, cx, cy, R * 2.2);
    halo.addColorStop(0, rgba(col, 0.16 + v * 0.1 + amp * 0.18));
    halo.addColorStop(1, rgba(col, 0));
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, w, h);

    // Núcleo: crece con la voz y brilla más al pensar.
    if (style.core) {
    const rn = R * (0.42 + amp * 0.16 + c * 0.08 + breathes) * style.core;
    const core = radialSafe(ctx, cx, cy, 0, cx, cy, rn);
    core.addColorStop(0, rgba(lighten(col, 0.9), 0.95));
    core.addColorStop(0.3, rgba(light_shade, 0.55 + c * 0.25));
    core.addColorStop(1, rgba(col, 0));
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(cx, cy, rn, 0, Math.PI * 2);
    ctx.fill();
    }

    // Rotación común: giro en Y y una inclinación que se balancea despacio.
    const ay = this.turn, ax = 0.35 + Math.sin(t * 0.3) * 0.12;
    const cyR = Math.cos(ay), syR = Math.sin(ay), cxR = Math.cos(ax), sxR = Math.sin(ax);
    const project = (x, y, z) => {
      const x1 = x * cyR + z * syR, z1 = -x * syR + z * cyR;
      const y1 = y * cxR - z1 * sxR, z2 = y * sxR + z1 * cxR;
      const p = 1 / (1.6 - z2 * 0.4); // perspectiva suave
      return [cx + x1 * R * p * 1.6, cy + y1 * R * p * 1.6, z2];
    };

    // Anillos orbitales: la mitad de atrás más tenue.
    for (const an of this.rings) {
      const turnAn = t * an.vel * (0.3 + v);
      const ci = Math.cos(an.incl), yes = Math.sin(an.incl), cn = Math.cos(an.node), sn = Math.sin(an.node);
      const back = new Path2D(), front = new Path2D();
      const N = 96;
      let previous = null;
      for (let i = 0; i <= N; i++) {
        const a = (i / N) * Math.PI * 2 + turnAn;
        const rr = an.radio * (1 + breathes + Math.sin(a * 5 + t * 9) * 0.06 * amp * v);
        let x = Math.cos(a) * rr, y = 0, z = Math.sin(a) * rr;
        [y, z] = [y * ci - z * yes, y * yes + z * ci];
        [x, y] = [x * cn - y * sn, x * sn + y * cn];
        const q = project(x, y, z);
        if (previous) {
          const way = (q[2] + previous[2]) / 2 >= 0 ? front : back;
          way.moveTo(previous[0], previous[1]);
          way.lineTo(q[0], q[1]);
        }
        previous = q;
      }
      ctx.lineWidth = 1;
      ctx.strokeStyle = rgba(col, 0.12 + v * 0.1);
      ctx.stroke(back);
      ctx.lineWidth = 1.4;
      ctx.strokeStyle = rgba(light_shade, 0.3 + v * 0.25 + amp * 0.2);
      ctx.stroke(front);

      // Un destello que recorre el anillo.
      const a = turnAn * 2.2 + an.node;
      let x = Math.cos(a) * an.radio, y = 0, z = Math.sin(a) * an.radio;
      [y, z] = [y * ci - z * yes, y * yes + z * ci];
      [x, y] = [x * cn - y * sn, x * sn + y * cn];
      const q = project(x, y, z);
      ctx.fillStyle = rgba(light_shade, q[2] >= 0 ? 0.9 : 0.35);
      ctx.beginPath();
      ctx.arc(q[0], q[1], 2.2, 0, Math.PI * 2);
      ctx.fill();
    }

    if (style.neurons) this._hologram(project, cx, cy, R, col, light_shade, breathes, !!this.holo);
    if (this.holo) {
      const blink = this.reduced ? 1 : 0.92 + 0.08 * Math.sin(t * 31) * Math.sin(t * 7.3);
      drawHolo(ctx, this.holo, { project, cx, cy, R, col, t, amp, liveliness: v, blink, breathes });
    }

    // Partículas de la esfera: respiran, se deforman con la voz y se concentran al pensar.
    const radioBase = 1 - c * 0.35;
    for (const p of this.points) {
      const wave = Math.sin(p.x * 4 + t * 8) * Math.cos(p.y * 3 - t * 6);
      const tremor = Math.sin(t * 2 + p.phase) * 0.03 * v;
      const d = radioBase * (1 + breathes + tremor + wave * 0.2 * amp);
      const [sx, sy, z] = project(p.x * d, p.y * d, p.z * d);
      const prof = (z + 1) / 2; // 0 detrás, 1 delante
      ctx.fillStyle = rgba(prof > 0.6 ? light_shade : col, 0.15 + prof * (0.55 + v * 0.3));
      const s = p.tam * (0.7 + prof * 1.1) * (1 + amp * 0.4);
      ctx.fillRect(sx - s / 2, sy - s / 2, s, s);
    }

    // Ondas que se expanden.
    for (const pu of this.holo ? [] : this.pulses) {
      const age = (t - pu.is_born) / 1.4;
      ctx.lineWidth = 1.2 + pu.force * 1.5;
      ctx.strokeStyle = rgba(light_shade, (1 - age) * pu.force);
      ctx.beginPath();
      ctx.arc(cx, cy, R * (1.05 + age * 1.1), 0, Math.PI * 2);
      ctx.stroke();
    }

    if (this.corona) this._corona(cx, cy, R, col, light_shade);
    if (style.neurons) this._scan(cx, cy, R, light_shade);

    ctx.globalCompositeOperation = "source-over";
  }

  // Esfera de alambre, base del proyector, conexiones, neuronas e impulsos.
  _hologram(project, cx, cy, R, col, light_shade, breathes, withoutHull = false) {
    const { ctx, t, amp, liveliness: v, focuses: c } = this;
    // Parpadeo leve de holograma.
    const blink = this.reduced ? 1 : 0.9 + 0.1 * Math.sin(t * 31) * Math.sin(t * 7.3);

    // Esfera de alambre: paralelos y meridianos que giran con la red.
    const rg = 1.12 * (1 + breathes);
    const back = new Path2D(), front = new Path2D();
    if (!withoutHull) {
    const stroke = (point) => {
      let previous = null;
      for (let i = 0; i <= 64; i++) {
        const q = project(...point((i / 64) * Math.PI * 2));
        if (previous) {
          const cam = (q[2] + previous[2]) / 2 >= 0 ? front : back;
          cam.moveTo(previous[0], previous[1]);
          cam.lineTo(q[0], q[1]);
        }
        previous = q;
      }
    };
    for (const lat of [-0.6, -0.3, 0, 0.3, 0.6]) {
      const rr = Math.cos(Math.asin(lat)) * rg;
      stroke((a) => [Math.cos(a) * rr, lat * rg, Math.sin(a) * rr]);
    }
    for (let k = 0; k < 6; k++) {
      const m = (k / 6) * Math.PI;
      stroke((a) => [Math.cos(a) * Math.cos(m) * rg, Math.sin(a) * rg, Math.cos(a) * Math.sin(m) * rg]);
    }
    ctx.lineWidth = 0.7;
    ctx.strokeStyle = rgba(col, 0.07 * blink);
    ctx.stroke(back);
    ctx.strokeStyle = rgba(col, (0.16 + v * 0.06) * blink);
    ctx.stroke(front);
    }

    // Base del proyector y cono de luz (no en modo voz: ahí manda la corona).
    if (!this.corona && !withoutHull) {
      const by = cy + R * 1.75, bw = R * 1.05, bh = R * 0.2;
      const cono = ctx.createLinearGradient(0, by, 0, cy - R * 0.4);
      cono.addColorStop(0, rgba(col, 0.13 * blink));
      cono.addColorStop(1, rgba(col, 0));
      ctx.fillStyle = cono;
      ctx.beginPath();
      ctx.moveTo(cx - bw * 0.55, by);
      ctx.lineTo(cx - R * 1.15, cy - R * 0.4);
      ctx.lineTo(cx + R * 1.15, cy - R * 0.4);
      ctx.lineTo(cx + bw * 0.55, by);
      ctx.closePath();
      ctx.fill();
      for (const [f, a] of [[1, 0.5], [0.72, 0.3], [0.45, 0.55]]) {
        ctx.lineWidth = f === 1 ? 1.6 : 1;
        ctx.strokeStyle = rgba(f === 0.45 ? light_shade : col, a * blink);
        ctx.beginPath();
        ctx.ellipse(cx, by, bw * f, bh * f, 0, 0, Math.PI * 2);
        ctx.stroke();
      }
      // Marcas que giran sobre la base.
      ctx.lineWidth = 2;
      ctx.strokeStyle = rgba(light_shade, 0.45 * blink);
      for (let i = 0; i < 3; i++) {
        const a0 = t * 0.8 + (i * Math.PI * 2) / 3;
        ctx.beginPath();
        ctx.ellipse(cx, by, bw * 0.86, bh * 0.86, 0, a0, a0 + 0.6);
        ctx.stroke();
      }
    }

    // Con la esfera viva (bola_holo.js) la red antigua de neuronas sobra: no se duplica.
    if (withoutHull) return;
    // Posición de cada neurona: respira, se junta al pensar y se ondula con la voz.
    const pr = this.neurons.map((p) => {
      const wave = Math.sin(p.x * 4 + t * 7) * Math.cos(p.y * 3 - t * 5);
      const d = (1 - c * 0.12) * (1 + breathes + Math.sin(t * 1.4 + p.phase) * 0.035 + wave * 0.14 * amp);
      return project(p.x * d, p.y * d, p.z * d);
    });

    // Conexiones: tenues; las de neuronas encendidas, más vivas.
    const far = new Path2D(), near = new Path2D();
    const alive = [];
    for (const [i, j] of this.synapses) {
      const a = pr[i], b = pr[j];
      const cam = (a[2] + b[2]) / 2 >= 0 ? near : far;
      cam.moveTo(a[0], a[1]);
      cam.lineTo(b[0], b[1]);
      const loading = Math.max(this.neurons[i].loading, this.neurons[j].loading);
      if (loading > 0.25) alive.push([a, b, loading]);
    }
    ctx.lineWidth = 0.6;
    ctx.strokeStyle = rgba(col, (0.13 + v * 0.05) * blink);
    ctx.stroke(far);
    ctx.lineWidth = 0.9;
    ctx.strokeStyle = rgba(col, (0.3 + v * 0.1) * blink);
    ctx.stroke(near);
    ctx.lineWidth = 1.2;
    for (const [a, b, loading] of alive) {
      ctx.strokeStyle = rgba(light_shade, loading * 0.45 * blink);
      ctx.beginPath();
      ctx.moveTo(a[0], a[1]);
      ctx.lineTo(b[0], b[1]);
      ctx.stroke();
    }

    // Neuronas: un punto; las encendidas, con brillo alrededor.
    this.neurons.forEach((p, i) => {
      const [sx, sy, z] = pr[i];
      const prof = (z + 1) / 2;
      const s = p.tam * (0.6 + prof * 0.9);
      ctx.fillStyle = rgba(prof > 0.55 ? light_shade : col, (0.25 + prof * 0.5 + p.loading * 0.4) * blink);
      ctx.fillRect(sx - s / 2, sy - s / 2, s, s);
      if (p.loading > 0.2) {
        const rr = s * (2 + p.loading * 4);
        const g = radialSafe(ctx, sx, sy, 0, sx, sy, rr);
        g.addColorStop(0, rgba(lighten(col, 0.9), p.loading * 0.8));
        g.addColorStop(1, rgba(col, 0));
        ctx.fillStyle = g;
        ctx.fillRect(sx - rr, sy - rr, rr * 2, rr * 2);
      }
    });

    // Impulsos viajando: punto brillante con estela.
    ctx.lineCap = "round";
    for (const im of this.impulses) {
      const a = pr[im.de], b = pr[im.a];
      const x = a[0] + (b[0] - a[0]) * im.pos, y = a[1] + (b[1] - a[1]) * im.pos;
      const p0 = Math.max(0, im.pos - 0.35);
      const x0 = a[0] + (b[0] - a[0]) * p0, y0 = a[1] + (b[1] - a[1]) * p0;
      const prof = ((a[2] + b[2]) / 2 + 1) / 2;
      ctx.lineWidth = 1.6;
      ctx.strokeStyle = rgba(light_shade, (0.35 + prof * 0.5) * blink);
      ctx.beginPath();
      ctx.moveTo(x0, y0);
      ctx.lineTo(x, y);
      ctx.stroke();
      ctx.fillStyle = rgba(lighten(col, 0.95), 0.6 + prof * 0.4);
      ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
    }
  }

  // Líneas de barrido del holograma y una franja de luz que baja.
  _scan(cx, cy, R, light_shade) {
    if (this.reduced) return;
    const { ctx, t } = this;
    const x0 = cx - R * 2.3, width = R * 4.6, y0 = cy - R * 2.3, height = R * 4.6;
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R * 2.25, 0, Math.PI * 2);
    ctx.clip(); // solo dentro del holograma, sin bordes rectos
    const yb = y0 + ((t * 0.35) % 1) * height;
    const g = ctx.createLinearGradient(0, yb - R * 0.25, 0, yb + R * 0.25);
    g.addColorStop(0, rgba(light_shade, 0));
    g.addColorStop(0.5, rgba(light_shade, 0.07));
    g.addColorStop(1, rgba(light_shade, 0));
    ctx.fillStyle = g;
    ctx.fillRect(x0, yb - R * 0.25, width, R * 0.5);
    // Rayas: se «borra» una línea fina de cada tres píxeles.
    ctx.globalCompositeOperation = "destination-out";
    ctx.fillStyle = "rgba(0, 0, 0, 0.28)";
    const phase_shift = (t * 12) % 3;
    for (let y = y0 + phase_shift; y < y0 + height; y += 3) ctx.fillRect(x0, y, width, 1);
    ctx.restore(); // vuelve también a «lighter»
  }

  // Anillo de rayas alrededor de la esfera (modo voz): cada raya sigue la voz con
  // su propio ruido, así parece un espectro aunque solo llegue una amplitud.
  _corona(cx, cy, R, col, light_shade) {
    const { ctx, t, amp, liveliness: v } = this;
    const n = this.bars.length;
    const r0 = R * 2.05;
    const turn = t * 0.05;
    ctx.lineCap = "round";
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + turn;
      const noise = 0.5 + 0.5 * Math.sin(i * 1.7 + t * 7) * Math.cos(i * 0.6 - t * 4.3);
      const goal = 0.08 + v * 0.12 + amp * noise * 0.9;
      this.bars[i] += (goal - this.bars[i]) * 0.25;
      const length = R * (0.06 + this.bars[i] * 0.55);
      const cA = Math.cos(a), sA = Math.sin(a);
      ctx.lineWidth = 2.2;
      ctx.strokeStyle = rgba(i % 2 ? col : light_shade, 0.25 + this.bars[i] * 0.9);
      ctx.beginPath();
      ctx.moveTo(cx + cA * r0, cy + sA * r0);
      ctx.lineTo(cx + cA * (r0 + length), cy + sA * (r0 + length));
      ctx.stroke();
    }
    // Marcas finas por dentro, como un dial.
    ctx.lineWidth = 1;
    ctx.strokeStyle = rgba(col, 0.25);
    for (let i = 0; i < 180; i++) {
      const a = (i / 180) * Math.PI * 2 - turn * 2;
      const l = i % 15 === 0 ? 9 : 3;
      const r1 = R * 1.88;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1);
      ctx.lineTo(cx + Math.cos(a) * (r1 - l), cy + Math.sin(a) * (r1 - l));
      ctx.stroke();
    }
  }
}

// Degradado radial a prueba de radios negativos o no finitos (el lienzo lanza error si r < 0).
function radialSafe(ctx, x0, y0, r0, x1, y1, r1) {
  const ok = (r) => (Number.isFinite(r) && r > 0 ? r : 0);
  return ctx.createRadialGradient(x0, y0, ok(r0), x1, y1, Math.max(ok(r1), 0.01));
}
