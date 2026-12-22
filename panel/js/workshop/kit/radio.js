// Extended catalogue: communication and power.

import * as THREE from "../../../vendor/three.module.min.js";
import {
  THICKNESS_PCB as G, M, box, decal, chipSMD, cylinder, glass, electrolytic, mat, annotate, smd, texture,
} from "../util3d.js";
import {
  METAL, BLUE_TRIMMER, terminal_block,
} from "./shapes.js";

export function radio({ seal, small, baseModule, MODULES }) {
  return {
    // ---------- communication and power ----------
    esp01(model, g) {
      const height = baseModule(model, g, { color: "#111111", holes: [] });
      chipSMD(g, 0.5, 0.5, 0.2, -0.1, G, { caption: "ESP8266" });
      chipSMD(g, 0.35, 0.25, -0.5, -0.1, G, { legs: false });
      const tex = texture("esp01_antenna", 0.7, 1.1, (c, aX, aY, u) => {
        c.strokeStyle = "#d9b65a"; c.lineWidth = u * 0.05; c.beginPath();
        let z = -0.45; c.moveTo(aX(-0.25), aY(z));
        for (let k = 0; k < 4; k++) { c.lineTo(aX(0.25), aY(z)); z += 0.11; c.lineTo(aX(0.25), aY(z)); c.lineTo(aX(-0.25), aY(z)); z += 0.11; c.lineTo(aX(-0.25), aY(z)); }
        c.stroke();
      }, 200);
      g.add(decal(tex, 0.7, 1.1, G, model.size[0] / 2 - 0.45, -0.1));
      seal(model, g, "", "#111111");
      return height;
    },
    hc06: (model, g) => MODULES.hc05(model, g),
    rf433_tx: small("FS1000A", 0.3),
    rf433_rx(model, g) {
      const height = baseModule(model, g, { holes: [] });
      chipSMD(g, 0.5, 0.35, 0.6, -0.1, G, { caption: "LM358" });
      g.add(cylinder(0.18, 0.5, mat(0x2f6b3a), -0.5, G, -0.1, 18));
      g.add(box(0.3, 0.3, 0.3, BLUE_TRIMMER(), 0, G, -0.1));
      seal(model, g, "");
      return height;
    },
    lora_sx1278(model, g) {
      const height = baseModule(model, g, { holes: [] });
      g.add(box(1.1, 0.25, 1.0, METAL(), 0, G, -0.2));
      seal(model, g, "");
      return height;
    },
    sim800l(model, g) {
      const height = baseModule(model, g, { holes: [] });
      g.add(box(1.5, 0.25, 1.4, METAL(), -0.2, G, -0.2));
      const spring = new THREE.Mesh(new THREE.TorusKnotGeometry(0.12, 0.02, 64, 6, 1, 12), M.gold());
      spring.scale.set(1, 3, 1);
      spring.position.set(0.9, G + 0.4, -0.4);
      g.add(spring);
      seal(model, g, "");
      return height;
    },
    microsd(model, g) {
      const height = baseModule(model, g, { holes: [] });
      const [, , d] = model.size;
      g.add(box(1.5, 0.2, 1.6, METAL(), 0, G, -d / 2 + 1.0));
      chipSMD(g, 0.5, 0.35, 0, 0.6, G, { caption: "LVC125" });
      chipSMD(g, 0.4, 0.3, 0.7, 0.6, G, { height: 0.14, legs: false });
      seal(model, g, "");
      return height;
    },
    mcp2515(model, g) {
      const height = baseModule(model, g);
      chipSMD(g, 0.5, 0.5, -0.6, -0.2, G, { caption: "MCP2515" });
      chipSMD(g, 0.45, 0.35, 0.4, -0.2, G, { caption: "TJA1050" });
      glass(g, -1.4, -0.2, G, 0.55, Math.PI / 2);
      terminal_block(g, 1.4, -0.6, 2, { turn: true });
      seal(model, g, "");
      return height;
    },
    level_shifter: small("BSS138", 0.2),
    tp4056(model, g) {
      const height = baseModule(model, g, { holes: [] });
      const [w] = model.size;
      g.add(box(0.6, 0.28, 0.78, METAL(), -w / 2 + 0.25, G, -0.2));
      chipSMD(g, 0.4, 0.35, 0.1, -0.2, G, { caption: "TP4056" });
      chipSMD(g, 0.35, 0.25, 0.7, -0.2, G, { legs: false });
      smd(g, 0.1, 0.25, G, { kind: "led", color: 0xff3030 });
      smd(g, 0.4, 0.25, G, { kind: "led", color: 0x3a6aff });
      seal(model, g, "");
      return height;
    },
    lm2596(model, g) {
      const height = baseModule(model, g);
      g.add(cylinder(0.55, 0.65, mat(0x1d1d1f), -0.4, G, -0.25, 24));
      const tex = texture("bobina330", 1.0, 1.0, (c, aX, aY, u) => annotate(c, "330", aX(0), aY(0), u * 0.3, { color: "#cfcfcf", weight: 700 }), 150);
      g.add(decal(tex, 1.0, 1.0, G + 0.651, -0.4, -0.25));
      chipSMD(g, 0.8, 0.8, 0.8, -0.25, G, { height: 0.3, caption: "LM2596" });
      electrolytic(g, -1.6, -0.25, G, 0.3, 0.7);
      electrolytic(g, 1.75, -0.25, G, 0.3, 0.7);
      g.add(box(0.35, 0.8, 0.9, BLUE_TRIMMER(), 0.6, G, 0.45));
      g.add(cylinder(0.08, 0.06, mat(0xe8d48a, { metal: 0.6 }), 0.6, G + 0.8, 0.1, 12));
      seal(model, g, "");
      return height;
    },
    mt3608(model, g) {
      const height = baseModule(model, g, { holes: [] });
      g.add(box(0.45, 0.35, 0.45, mat(0x2a2a2e), -0.4, G, -0.1));
      chipSMD(g, 0.3, 0.2, 0.2, -0.1, G, { caption: "" });
      g.add(box(0.35, 0.4, 0.35, BLUE_TRIMMER(), 1.0, G, -0.1));
      seal(model, g, "");
      return height;
    },
    ams1117(model, g) {
      const height = baseModule(model, g, { holes: [] });
      chipSMD(g, 0.65, 0.36, 0, -0.15, G, { height: 0.16, legs: false, caption: "AMS1117" });
      g.add(box(0.65, 0.02, 0.2, M.tin(), 0, G, -0.4));
      seal(model, g, "");
      return height;
    },
  };
}
