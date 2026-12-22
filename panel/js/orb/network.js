// Orb: particles and the neuron network.
import { createHolo } from "../orb_holo.js";
import { STYLES, NETWORK } from "./shared.js";

export const networkMethods = {
  _createParticles() {
    const { particles, rings } = STYLES[this.style];
    // Points spread evenly over the sphere (Fibonacci spiral).
    const gold = Math.PI * (3 - Math.sqrt(5));
    this.points = Array.from({ length: particles }, (_, i) => {
      const y = 1 - (2 * (i + 0.5)) / particles;
      const r = Math.sqrt(1 - y * y);
      const a = i * gold;
      return { x: Math.cos(a) * r, y, z: Math.sin(a) * r, phase: Math.random() * Math.PI * 2, tam: 0.6 + Math.random() * 0.8 };
    });
    this._createNeurons(STYLES[this.style].neurons || 0);
    this.holo = STYLES[this.style].holo ? createHolo() : null;
    // Orbital rings with different tilts.
    this.rings = Array.from({ length: rings }, (_, k) => ({
      // In the hologram, stuck to the wireframe sphere.
      radio: STYLES[this.style].neurons ? 1.2 + k * 0.1 : 1.28 + k * (0.36 / Math.max(1, rings - 1)),
      incl: 0.35 + k * 0.55,
      node: k * 1.9,
      vel: (k % 2 ? -1 : 1) * (0.25 + k * 0.08),
    }));
  },

  // Neurons spread through the volume of the sphere (more towards the outside), each
  // joined to its nearest neighbours.
  _createNeurons(n) {
    this.neurons = [];
    this.synapses = [];
    this.impulses = [];
    this.neighbors = [];
    if (!n) return;
    for (let i = 0; i < n; i++) {
      // Random direction and radius between 0.3 and 1 (cube root: uniform spread in volume).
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
  },

  // An impulse leaves neuron `from` (or a random one) along one of its connections.
  _fire(since = -1) {
    if (!this.neurons.length) return;
    const i = since >= 0 ? since : (Math.random() * this.neurons.length) | 0;
    const outputs = this.neighbors[i];
    if (!outputs.length) return;
    const [e, j] = outputs[(Math.random() * outputs.length) | 0];
    this.impulses.push({ e, de: i, a: j, pos: 0, vel: 0.8 + Math.random() * 0.8 });
    this.neurons[i].loading = Math.max(this.neurons[i].loading, 0.6);
  },

  _network(dt) {
    if (!this.neurons.length) return;
    const cfg = NETWORK[this.statusCurrent] || NETWORK.idle;
    const slow = this.reduced ? 0.15 : 1;
    // New spontaneous impulses (more with the voice).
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
      // The lit neuron continues the cascade (sometimes along two paths).
      if (this.impulses.length < cfg.maximum && Math.random() < cfg.continues) this._fire(im.a);
      if (this.impulses.length < cfg.maximum && Math.random() < cfg.continues * 0.3) this._fire(im.a);
    }
    const turns_off = Math.exp(-dt * 2.5);
    for (const p of this.neurons) p.loading *= turns_off;
  },
};
