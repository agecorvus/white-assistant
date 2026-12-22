// Workshop: the animated guide and the shopping list.
import { highlightPin } from "../parts.js";
import { wait } from "./shared.js";

export const guideMethods = {
  // ---------- animated guide ----------

  async teach(name) {
    if (this.animating) return;
    const g = await this.api(`/api/circuits/guides/${encodeURIComponent(name)}`);
    this.drain();
    this.animating = true;
    this.toMessage(`Let me show you: ${g.title}.`);
    try {
      for (const p of g.parts) {
        const part = this.addPart(p.kind, p.id, [p.pos[0], 6, p.pos[2]]);
        await this.animate(450, (t) => { part.position.y = 6 * (1 - t) * (1 - t); this.updateWires(); });
      }
      for (const [i, step] of g.steps.entries()) {
        const [a, b] = step.wire;
        const ea = this.sphere(a), eb = this.sphere(b);
        highlightPin(ea, true); highlightPin(eb, true);
        this.toMessage(`Step ${i + 1}: ${step.text}`);
        const wire = this.addWire(a, b, step.color);
        const total = wire.mesh.geometry.index.count;
        await this.animate(900, (t) => wire.mesh.geometry.setDrawRange(0, Math.floor(total * t)));
        wire.mesh.geometry.setDrawRange(0, Infinity);
        await wait(1300);
        highlightPin(ea, false); highlightPin(eb, false);
      }
      if (g.code) this.toMessage(`Done, boss. I leave the example code in the chat.\n${g.code}`);
    } finally {
      this.animating = false;
    }
    return this.validate();
  },

  animate(ms, step) {
    return new Promise((end) => {
      const ini = performance.now();
      const task = (now) => {
        const t = Math.min(1, (now - ini) / ms);
        step(t);
        if (t >= 1) { this.e.removeTask(task); end(); }
      };
      this.e.eachFrame(task);
    });
  },

  // ---------- shopping list ----------

  listingPurchase() {
    const account = {};
    for (const g of this.parts.values()) {
      const name = g.userData.model.name;
      account[name] = (account[name] || 0) + 1;
    }
    if (this.wires.length) account["Male-to-male dupont wires"] = this.wires.length;
    return Object.entries(account).map(([name, n]) => ({
      name, n,
      link: `https://www.google.com/search?tbm=shop&q=${encodeURIComponent(name)}`,
    }));
  },
};
