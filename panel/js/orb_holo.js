// White's living sphere: a network of glowing nodes and lines with light dust
// orbiting and pulses running along the edges (the "brain" from the
// films). Canvas 2D, no dependencies. All the colour comes from `col` (the
// panel's colour picker); there are no accents of its own.
//
// What the user sees:
//  - idle: slow drift, soft breathing and the odd loose pulse;
//  - listening: the network opens a little and speeds up;
//  - thinking: lots of agitation, sparks on the nodes and pulses everywhere;
//  - speaking: the pulses and the core beat with the amplitude of the voice.

export const HOLO = {
  idle:     { vel: 0.35, opens: 0,     agit: 0.2, pulses: 14, sparks: 0.4 },
  listening: { vel: 0.6,  opens: 0.14,  agit: 0.5, pulses: 26, sparks: 1.5 },
  thinking:   { vel: 1.3,  opens: -0.03, agit: 1.0, pulses: 70, sparks: 9 },
  speaking:   { vel: 1.0,  opens: 0.05,  agit: 0.7, pulses: 42, sparks: 3 },
};

const WHITE_COLOR = [255, 255, 255];
const MAX_PULSES = 160;

const random = (a, b) => a + Math.random() * (b - a);
const mix = (a, b, f) => [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
const clamp = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const rgba = (c, a) => `rgba(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])},${clamp(a).toFixed(3)})`;

// Fibonacci sphere: spreads n points with uniform density.
function createNodes(n) {
  const gold = Math.PI * (3 - Math.sqrt(5));
  const nodes = [];
  for (let i = 0; i < n; i++) {
    const y = 1 - (2 * (i + 0.5)) / n;
    const rad = Math.sqrt(1 - y * y);
    const a = gold * i;
    nodes.push({
      dx: Math.cos(a) * rad, dy: y, dz: Math.sin(a) * rad,
      phase: random(0, 6.283),
      // own drift: different frequencies and phases on each axis
      f: [random(0.3, 0.9), random(0.3, 0.9), random(0.3, 0.9)],
      p: [random(0, 6.283), random(0, 6.283), random(0, 6.283)],
      amp: random(0.05, 0.11),
      tam: random(0.7, 1.5),
      axis: [random(-1, 1), random(-1, 1), random(-1, 1)],
    });
  }
  return nodes;
}

// Each node joins its k nearest neighbours (by dot product).
function createNetwork(nodes, k = 3) {
  const n = nodes.length;
  const vec = Array.from({ length: n }, () => []);
  const seen = new Set();
  const edges = [];
  for (let i = 0; i < n; i++) {
    const cand = [];
    for (let j = 0; j < n; j++) {
      if (j === i) continue;
      const d = nodes[i].dx * nodes[j].dx + nodes[i].dy * nodes[j].dy + nodes[i].dz * nodes[j].dz;
      cand.push([d, j]);
    }
    cand.sort((p, q) => q[0] - p[0]);
    for (let m = 0; m < k; m++) {
      const j = cand[m][1];
      if (!vec[i].includes(j)) vec[i].push(j);
      if (!vec[j].includes(i)) vec[j].push(i);
      const a = Math.min(i, j), b = Math.max(i, j);
      const key = a * n + b;
      if (!seen.has(key)) { seen.add(key); edges.push(a, b); }
    }
  }
  return { vec, edges: Uint16Array.from(edges) };
}

// Light dust: particles circling the sphere in tilted orbits.
function createDust(n) {
  const p = [];
  for (let i = 0; i < n; i++) {
    p.push({
      r: random(1.08, 1.5),
      ang: random(0, 6.283),
      vel: random(0.08, 0.4) * (Math.random() < 0.5 ? -1 : 1),
      inc: random(0, 3.1416),
      node: random(0, 6.283),
      alt: random(-0.45, 0.45),
      tam: random(0.6, 1.4),
    });
  }
  return p;
}

export function createHolo() {
  const mobile = typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;
  const nodes = createNodes(mobile ? 260 : 420);
  const { vec, edges } = createNetwork(nodes, 3);
  const n = nodes.length;
  return {
    nodes, vec, edges,
    dust: createDust(mobile ? 600 : 1200),
    px: new Float32Array(n), py: new Float32Array(n), pz: new Float32Array(n), // 3D position of each node
    sx: new Float32Array(n), sy: new Float32Array(n), sz: new Float32Array(n), // position on screen
    flash: new Float32Array(n),
    pulses: [],
    clock: 0, vel: 0.35, turn: 0, opens: 0, agit: 0.2, goal: 14, sparks: 0.4,
  };
}

function freshPulse(h, since) {
  const i = since == null ? (Math.random() * h.nodes.length) | 0 : since;
  const vs = h.vec[i];
  return { i, j: vs[(Math.random() * vs.length) | 0], f: 0, v: random(0.8, 2.0), life: 3 + ((Math.random() * 6) | 0) };
}

export function updateHolo(h, status, dt, amp, reduced) {
  const o = HOLO[status] || HOLO.idle;
  const k = Math.min(1, dt * 3);
  h.vel += (o.vel - h.vel) * k;
  h.opens += (o.opens - h.opens) * k;
  h.agit += (o.agit - h.agit) * k;
  h.sparks += (o.sparks - h.sparks) * k;
  h.goal = o.pulses * (reduced ? 0.5 : 1);
  h.clock += dt * h.vel;
  h.turn += dt * h.vel;

  // pulses: they travel along the network and jump to a neighbour on arrival
  const pulses = h.pulses;
  for (let m = pulses.length - 1; m >= 0; m--) {
    const p = pulses[m];
    p.f += dt * p.v * (0.6 + h.vel * 0.6 + amp * 1.5);
    if (p.f >= 1) {
      p.life--;
      if (p.life <= 0) { pulses.splice(m, 1); continue; }
      const vs = h.vec[p.j];
      let sig = vs[(Math.random() * vs.length) | 0];
      if (sig === p.i && vs.length > 1) sig = vs[(Math.random() * vs.length) | 0];
      p.i = p.j; p.j = sig; p.f = 0;
    }
  }
  // refill up to the target (the voice adds more)
  const meta = Math.min(MAX_PULSES, h.goal + amp * 40);
  let missing_items = Math.min(6, Math.ceil(meta - pulses.length));
  while (missing_items-- > 0 && Math.random() < Math.min(1, dt * 12 + 0.1)) pulses.push(freshPulse(h));

  // sparks: nodes that light up for an instant
  const nSparks = h.sparks * dt * 20;
  let c = Math.floor(nSparks) + (Math.random() < nSparks % 1 ? 1 : 0);
  while (c-- > 0) h.flash[(Math.random() * h.nodes.length) | 0] = 1;
  const down = Math.exp(-dt * 4);
  for (let i = 0; i < h.flash.length; i++) h.flash[i] *= down;
}

export function burstHolo(h, force = 1) {
  const origin = (Math.random() * h.nodes.length) | 0;
  const n = Math.round(6 + force * 10);
  for (let m = 0; m < n && h.pulses.length < MAX_PULSES; m++) {
    const p = freshPulse(h, origin);
    p.v *= 1.4;
    h.pulses.push(p);
  }
}

export function drawHolo(ctx, h, { project, cx, cy, R, col, t, amp, liveliness: v, blink, breathes }) {
  const light_shade = mix(col, WHITE_COLOR, 0.7);
  const brightness = (0.9 + 0.1 * (v == null ? 1 : Math.min(1, v))) * (blink == null ? 1 : blink);
  const resp = Math.max(0.05, breathes == null ? 1 : breathes);
  const n = h.nodes.length;
  const rt = h.clock;
  const wave = 0.08 + amp * 0.12 + h.agit * 0.03; // amplitude of the radial flow
  const scale = 1 + h.opens;

  ctx.save();
  ctx.globalCompositeOperation = "lighter";

  // --- background glow ---
  const rh = R * 1.9 * resp;
  let g = radialSafe(ctx, cx, cy, 0, cx, cy, rh);
  g.addColorStop(0, rgba(col, 0.22 * brightness));
  g.addColorStop(0.45, rgba(col, 0.07 * brightness));
  g.addColorStop(1, rgba(col, 0));
  ctx.fillStyle = g;
  ctx.beginPath(); ctx.arc(cx, cy, rh, 0, 6.2832); ctx.fill();

  // --- position of each node: radial flow + own drift ---
  for (let i = 0; i < n; i++) {
    const d = h.nodes[i];
    const r = scale * (1 + wave * Math.sin(rt * 1.6 + d.phase + (d.dx * d.axis[0] + d.dy * d.axis[1] + d.dz * d.axis[2]) * 3));
    const x = d.dx * r + d.amp * Math.sin(rt * d.f[0] + d.p[0]);
    const y = d.dy * r + d.amp * Math.sin(rt * d.f[1] + d.p[1]);
    const z = d.dz * r + d.amp * Math.sin(rt * d.f[2] + d.p[2]);
    h.px[i] = x; h.py[i] = y; h.pz[i] = z;
    const q = project(x, y, z);
    h.sx[i] = q[0]; h.sy[i] = q[1]; h.sz[i] = q[2];
  }

  // --- edges: three depth buckets, one stroke per bucket ---
  const ar = h.edges;
  const cubes = [[], [], []];
  for (let e = 0; e < ar.length; e += 2) {
    const z = (h.sz[ar[e]] + h.sz[ar[e + 1]]) * 0.5;
    cubes[z < -0.33 ? 0 : z < 0.33 ? 1 : 2].push(e);
  }
  const alfaLine = [0.35, 0.65, 1];
  const width = Math.max(0.5, R * 0.006);
  for (let c = 0; c < 3; c++) {
    ctx.strokeStyle = rgba(c >= 1 ? light_shade : col, alfaLine[c] * brightness);
    ctx.lineWidth = width * (0.7 + c * 0.35);
    ctx.beginPath();
    for (const e of cubes[c]) {
      const a = ar[e], b = ar[e + 1];
      ctx.moveTo(h.sx[a], h.sy[a]);
      ctx.lineTo(h.sx[b], h.sy[b]);
    }
    ctx.stroke();
  }

  // --- nodes: points by depth bucket ---
  if (!(R > 1)) return; // canvas still has no size: nothing to draw
  const base = R * 0.018;
  const nCube = [[], [], []];
  for (let i = 0; i < n; i++) {
    const z = h.sz[i];
    nCube[z < -0.33 ? 0 : z < 0.33 ? 1 : 2].push(i);
  }
  const alfaNode = [0.7, 1, 1];
  for (let c = 0; c < 3; c++) {
    ctx.fillStyle = rgba(c === 0 ? col : light_shade, alfaNode[c] * brightness);
    ctx.beginPath();
    const k = base * (0.7 + c * 0.3);
    for (const i of nCube[c]) {
      const rr = k * h.nodes[i].tam;
      ctx.moveTo(h.sx[i] + rr, h.sy[i]);
      ctx.arc(h.sx[i], h.sy[i], rr, 0, 6.2832);
    }
    ctx.fill();
  }

  // --- sparks: nodes that light up with a halo ---
  for (let i = 0; i < n; i++) {
    const f = h.flash[i];
    if (f < 0.05) continue;
    const rr = base * (2 + f * 5);
    g = radialSafe(ctx, h.sx[i], h.sy[i], 0, h.sx[i], h.sy[i], rr);
    g.addColorStop(0, rgba(WHITE_COLOR, f * brightness));
    g.addColorStop(0.35, rgba(light_shade, f * 0.6 * brightness));
    g.addColorStop(1, rgba(col, 0));
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(h.sx[i], h.sy[i], rr, 0, 6.2832); ctx.fill();
  }

  // --- light pulses travelling along the edges ---
  if (h.pulses.length) {
    ctx.strokeStyle = rgba(light_shade, 0.75 * brightness);
    ctx.lineWidth = width * 1.8;
    ctx.lineCap = "round";
    ctx.beginPath();
    const cab = [];
    for (const p of h.pulses) {
      const f = p.f;
      const ax = h.sx[p.i], ay = h.sy[p.i], bx = h.sx[p.j], by = h.sy[p.j];
      const x = ax + (bx - ax) * f, y = ay + (by - ay) * f;
      const f0 = Math.max(0, f - 0.35);
      ctx.moveTo(ax + (bx - ax) * f0, ay + (by - ay) * f0);
      ctx.lineTo(x, y);
      cab.push(x, y);
    }
    ctx.stroke();
    ctx.fillStyle = rgba(WHITE_COLOR, 0.95 * brightness);
    ctx.beginPath();
    const rp = base * 1.5;
    for (let m = 0; m < cab.length; m += 2) {
      ctx.moveTo(cab[m] + rp, cab[m + 1]);
      ctx.arc(cab[m], cab[m + 1], rp, 0, 6.2832);
    }
    ctx.fill();
    ctx.fillStyle = rgba(col, 0.25 * brightness);
    ctx.beginPath();
    for (let m = 0; m < cab.length; m += 2) {
      ctx.moveTo(cab[m] + rp * 3, cab[m + 1]);
      ctx.arc(cab[m], cab[m + 1], rp * 3, 0, 6.2832);
    }
    ctx.fill();
  }

  // --- orbiting light dust ---
  const pol = h.dust;
  const dtp = h.clock;
  const batches = [[], []];
  for (let i = 0; i < pol.length; i++) {
    const p = pol[i];
    const a = p.ang + dtp * p.vel;
    let x = Math.cos(a) * p.r;
    let z = Math.sin(a) * p.r;
    let y = p.alt * Math.sin(a * 2 + p.node);
    // tilt the orbit around the X axis
    const ci = Math.cos(p.inc), yes = Math.sin(p.inc);
    const y2 = y * ci - z * yes;
    const z2 = y * yes + z * ci;
    const q = project(x * scale, y2 * scale, z2 * scale);
    batches[q[2] > 0 ? 1 : 0].push(q[0], q[1], p.tam);
  }
  const side = Math.max(1, R * 0.006);
  for (let c = 0; c < 2; c++) {
    ctx.fillStyle = rgba(c ? light_shade : col, (c ? 0.6 : 0.25) * brightness);
    const L = batches[c];
    for (let m = 0; m < L.length; m += 3) {
      const s = side * L[m + 2];
      ctx.fillRect(L[m] - s / 2, L[m + 1] - s / 2, s, s);
    }
  }

  // --- core: very bright white with a coloured glow ---
  const heartbeat = Math.max(0.1, 1 + amp * 0.5 + 0.05 * Math.sin(t * 2.2));
  const rn = R * 0.32 * heartbeat * resp;
  g = radialSafe(ctx, cx, cy, 0, cx, cy, rn * 2.6);
  g.addColorStop(0, rgba(WHITE_COLOR, 1 * brightness));
  g.addColorStop(0.18, rgba(WHITE_COLOR, 0.85 * brightness));
  g.addColorStop(0.4, rgba(light_shade, 0.4 * brightness));
  g.addColorStop(1, rgba(col, 0));
  ctx.fillStyle = g;
  ctx.beginPath(); ctx.arc(cx, cy, rn * 2.6, 0, 6.2832); ctx.fill();

  ctx.restore();
}

// Radial gradient that survives negative or non-finite radii (the canvas throws if r < 0).
function radialSafe(ctx, x0, y0, r0, x1, y1, r1) {
  const ok = (r) => (Number.isFinite(r) && r > 0 ? r : 0);
  return ctx.createRadialGradient(x0, y0, ok(r0), x1, y1, Math.max(ok(r1), 0.01));
}
