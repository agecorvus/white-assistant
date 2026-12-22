// Extended catalogue: lights and screens.

import * as THREE from "../../../vendor/three.module.min.js";
import {
  THICKNESS_PCB as G, M, box, decal, chipDIP, chipSMD, cylinder, mat, leg, annotate, smd, texture,
} from "../util3d.js";
import {
  BLUE_TRIMMER, textLed, screenColor,
} from "./shapes.js";

export function screens({ seal, baseModule, MODULES }) {
  function lcd2004(model, g) {
    const [w, , d] = model.size;
    const height = baseModule(model, g, { color: "#2a7a2a", holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * (w / 2 - 0.25), z: sz * (d / 2 - 0.25), r: 0.15 }))) });
    g.add(box(w - 0.6, 0.7, d - 1.6, mat(0x15161a, { roughness: 0.35, metal: 0.6 }), 0, G, -0.4));
    const lcd = texture("lcd20x4", w - 1.4, d - 2.4, (c, aX, aY, u) => {
      c.fillStyle = "#5fa8ff"; c.fillRect(0, 0, 4000, 4000);
      const lines = ["White               ", "Hello, boss         ", "TrueNAS: running    ", "23.5 C   48 %       "];
      const width = w - 1.4, height2 = d - 2.4, cell = width / 20.5;
      lines.forEach((t, row) => {
        for (let k = 0; k < 20; k++) {
          const x = -width / 2 + cell * (k + 0.75), z = -height2 / 2 + (row + 0.5) * height2 / 4;
          c.fillStyle = "rgba(255,255,255,0.08)"; c.fillRect(aX(x - cell * 0.42), aY(z - 0.3), u * cell * 0.84, u * 0.6);
          annotate(c, t[k], aX(x), aY(z), u * 0.45, { color: "#f2f8ff", weight: 600, source: "ui-monospace, monospace" });
        }
      });
    }, 70);
    g.add(decal(lcd, w - 1.4, d - 2.4, G + 0.7, 0, -0.4, { opaque: true, brightness: true }));
    g.add(box(2.0, 0.1, 0.65, mat(0x101012), 0, G + 0.02, d / 2 - 0.5));
    g.add(box(0.45, 0.4, 0.45, BLUE_TRIMMER(), -0.55, G + 0.12, d / 2 - 0.5));
    chipSMD(g, 0.5, 0.3, 0.4, d / 2 - 0.5, G + 0.12, { caption: "PCF8574" });
    seal(model, g, "", "#2a7a2a");
    return height;
  }

  return {
    // ---------- lights and screens ----------
    led_rgb_ky016(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      const diffuse = new THREE.MeshPhysicalMaterial({ color: 0xf4f6f8, roughness: 0.45, transmission: 0.2, transparent: true, opacity: 0.92 });
      g.add(cylinder(0.25, 0.4, diffuse, 0, G + 0.3, -0.25, 28));
      const dome = new THREE.Mesh(new THREE.SphereGeometry(0.25, 28, 12, 0, Math.PI * 2, 0, Math.PI / 2), diffuse);
      dome.position.set(0, G + 0.7, -0.25);
      g.add(dome);
      for (const x of [-0.12, -0.04, 0.04, 0.12]) leg(g, x, G + 0.3, -0.25, x, G, -0.25);
      seal(model, g, "", "#111111");
      return height;
    },
    traffic_light(model, g) {
      const height = baseModule(model, g, { color: "#111111", holes: [] });
      const [, , d] = model.size;
      [0xff2020, 0xffb020, 0x20e040].forEach((col, i) => {
        const z = -d / 2 + 0.8 + i * 1.1;
        const m = new THREE.MeshPhysicalMaterial({ color: col, emissive: col, emissiveIntensity: 0.25, roughness: 0.2, transparent: true, opacity: 0.9 });
        g.add(cylinder(0.33, 0.35, m, 0, G, z, 28));
        const dome = new THREE.Mesh(new THREE.SphereGeometry(0.33, 28, 12, 0, Math.PI * 2, 0, Math.PI / 2), m);
        dome.position.set(0, G + 0.35, z);
        g.add(dome);
      });
      seal(model, g, "", "#111111");
      return height;
    },
    tm1637(model, g) {
      const height = baseModule(model, g);
      const [w] = model.size;
      g.add(box(w - 0.3, 0.7, 1.45, mat(0x0c0c0e, { roughness: 0.3 }), 0, G + 0.1, -0.2));
      const tex = textLed("tm1637", w - 0.5, 1.25, (c, aX, aY, u) => {
        const dig = (x, n) => {
          const on = { 0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg", 5: "acdfg", 6: "acdefg", 7: "abc", 8: "abcdefg", 9: "abcdfg" }[n];
          const S = { a: [0, -0.45, 0.4, 0.07], g: [0, 0, 0.4, 0.07], d: [0, 0.45, 0.4, 0.07], f: [-0.22, -0.22, 0.07, 0.38], b: [0.22, -0.22, 0.07, 0.38], e: [-0.22, 0.22, 0.07, 0.38], c: [0.22, 0.22, 0.07, 0.38] };
          for (const [s, [sx, sz, sw, sd]] of Object.entries(S)) {
            c.fillStyle = on.includes(s) ? "#ff3a2a" : "rgba(255,58,42,0.08)";
            c.fillRect(aX(x + sx - sw / 2), aY(sz - sd / 2), u * sw, u * sd);
          }
        };
        [1, 2, 3, 4].forEach((n, i) => dig(-1.3 + i * 0.85 + (i > 1 ? 0.15 : 0), n));
        c.fillStyle = "#ff3a2a";
        c.fillRect(aX(0.05), aY(-0.2), u * 0.08, u * 0.08); c.fillRect(aX(0.05), aY(0.15), u * 0.08, u * 0.08);
      });
      g.add(decal(tex, w - 0.5, 1.25, G + 0.81, 0, -0.2, { opaque: true, brightness: true }));
      seal(model, g, "");
      return height;
    },
    max7219(model, g) {
      const height = baseModule(model, g);
      const [w, , d] = model.size;
      g.add(box(w, 0.9, w, mat(0x0c0c0e, { roughness: 0.35 }), 0, G + 0.25, -d / 2 + w / 2));
      const tex = textLed("matrix8x8", w, w, (c, aX, aY, u) => {
        const heart = ["01100110", "11111111", "11111111", "11111111", "01111110", "00111100", "00011000", "00000000"];
        for (let f = 0; f < 8; f++) for (let k = 0; k < 8; k++) {
          c.fillStyle = heart[f][k] === "1" ? "#ff3a2a" : "rgba(255,58,42,0.12)";
          c.beginPath(); c.arc(aX(-w / 2 + (k + 0.5) * w / 8), aY(-w / 2 + (f + 0.5) * w / 8), u * w / 22, 0, Math.PI * 2); c.fill();
        }
      });
      g.add(decal(tex, w, w, G + 1.151, 0, -d / 2 + w / 2, { opaque: true, brightness: true }));
      chipDIP(g, 24, 0, d / 2 - 0.85, G, { caption: "MAX7219", width: 0.6 });
      return height;
    },
    st7735(model, g) {
      const height = baseModule(model, g);
      const [w, , d] = model.size;
      screenColor(g, w - 0.4, d - 1.4, 0, -0.35, "st7735pant");
      seal(model, g, "");
      return height;
    },
    ili9341(model, g) {
      const height = baseModule(model, g);
      const [w, , d] = model.size;
      screenColor(g, w - 0.4, d - 1.6, 0, -0.4, "ili9341pant");
      seal(model, g, "");
      return height;
    },
    oled_sh1106: (model, g) => MODULES.oled_ssd1306(model, g),
    lcd_2004: (model, g) => lcd2004(model, g),
    led_strip_ws2812(model, g) {
      const [w, , d] = model.size;
      g.add(box(w, 0.06, d, mat(0xf2f2f0, { roughness: 0.6 }), 0, 0, 0));
      const tex = texture("ws2812chip", 0.5, 0.5, (c, aX, aY, u) => {
        c.fillStyle = "#f4f4f0"; c.fillRect(0, 0, 999, 999);
        c.fillStyle = "#e8e2c8"; c.beginPath(); c.arc(aX(0), aY(0), u * 0.2, 0, Math.PI * 2); c.fill();
      }, 200);
      for (let k = 0; k < 6; k++) {
        const x = -w / 2 + 0.9 + k * (w - 1.8) / 5;
        g.add(box(0.5, 0.16, 0.5, mat(0xf4f4f0, { roughness: 0.4 }), x, 0.06, -0.1));
        g.add(decal(tex, 0.5, 0.5, 0.22, x, -0.1));
        smd(g, x + 0.6, -0.1, 0.06, { kind: "c" });
      }
      for (const p of model.pins) g.add(box(0.18, 0.02, 0.18, M.gold(), p.x, 0.06, p.z));
      return 0.08;
    },
  };
}
