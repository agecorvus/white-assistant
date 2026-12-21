// Modelos 3D de las piezas del catálogo ampliado (piezas_ampliadas.py).
//
// Mismo contrato que MODULOS en modelos3d.js: cada función recibe (modelo, grupo),
// añade las mallas y devuelve la altura a la que se engancha el cable. Los pines
// del catálogo no se mueven (los usa el simulador).
//
// Recibe de modelos3d.js las ayudas de los módulos (placa con cabecera,
// serigrafía, sensor pequeño...) para no importarlas en círculo.

import * as THREE from "../../vendor/three.module.min.js";
import {
  THICKNESS_PCB as G, M, STEP, box, boxRound, decal, chipDIP, chipSMD, cylinder, cylinderX,
  glass, electrolytic, male, mat, leg, pushButtonTouch, annotate, smd, texture,
} from "./util3d.js";

const METAL = () => mat(0xc3c9cf, { roughness: 0.32, metal: 0.95 });
const BLUE_TRIMMER = () => mat(0x1d5bbf, { roughness: 0.45 });
const TERMINAL_BLOCK = () => mat(0x2a7fd6, { roughness: 0.5 });

// Colores de las bandas de una resistencia (4 bandas: dos cifras, multiplicador y oro).
const BANDS = [0x111111, 0x6b3a1a, 0xcc2222, 0xff8c1a, 0xf2d21b, 0x2f9e44, 0x1c5fd6, 0x7a3fb8, 0x8a8a8a, 0xf2f2f2];
function ringsRes(ohmios) {
  return bands(ohmios).map((c, i) => [-0.2 + i * 0.12 + (i === 3 ? 0.08 : 0), c]);
}
function bands(ohmios) {
  const txt = String(Math.round(ohmios));
  const ceros = Math.max(0, txt.length - 2);
  return [BANDS[+txt[0]], BANDS[+(txt[1] ?? 0)], BANDS[ceros], 0xd4af37];
}

// Cuerpo axial (resistencia, diodo) montado de pie, como se pincha cuando los
// agujeros están a dos pasos: el cuerpo sobre el pin «a» y la pata de «b»
// subiendo por arriba y bajando en curva.
function axial(model, g, { color, rings, radio = 0.1, length = 0.62 }) {
  const [a, b] = model.pins;
  const xa = a.x, za = a.z || 0, xb = b.x, zb = b.z || 0;
  const base = 0.12;
  const yc = base + length / 2;
  const profile = [[0, -length / 2], [radio, -length / 2], [radio * 1.12, -length / 2 + 0.05], [radio * 0.96, 0],
    [radio * 1.12, length / 2 - 0.05], [radio, length / 2], [0, length / 2]].map(([r, h]) => new THREE.Vector2(r, h));
  const body = new THREE.Mesh(new THREE.LatheGeometry(profile, 24), mat(color, { roughness: 0.55 }));
  body.position.set(xa, yc, za);
  g.add(body);
  for (const [y, c, width = 0.05] of rings) {
    const gold = c === 0xd4af37;
    const band = new THREE.Mesh(new THREE.CylinderGeometry(radio * 1.06, radio * 1.06, width, 24),
      mat(c, { roughness: gold ? 0.3 : 0.5, metal: gold ? 0.7 : 0 }));
    band.position.set(xa, yc - y, za);  // y positiva = hacia abajo desde el centro
    g.add(band);
  }
  leg(g, xa, base, za, xa, 0, za);
  const up = base + length + 0.12;
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(xa, base + length, za), new THREE.Vector3(xa, up, za),
    new THREE.Vector3((xa + xb) / 2, up + 0.06, (za + zb) / 2), new THREE.Vector3(xb, up, zb),
    new THREE.Vector3(xb, 0, zb)]);
  g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 0.022, 6), M.tin()));
  return 0.03;
}

// Encapsulado TO-92 (transistor, LM35): media luna negra con rótulo en la cara plana.
function to92(model, g, caption) {
  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.48, 24, 1, false, Math.PI / 2, Math.PI),
    mat(0x1e1e20, { roughness: 0.6 }));
  body.position.y = 0.6;
  g.add(body);
  const tex = texture(`to92:${caption}`, 0.48, 0.48, (c, aX, aY, u) => {
    c.fillStyle = "#1e1e20"; c.fillRect(0, 0, 1000, 1000);
    annotate(c, caption, aX(0), aY(-0.06), u * 0.11, { color: "#cfcfcf", weight: 600 });
  }, 300);
  const face = new THREE.Mesh(new THREE.PlaneGeometry(0.48, 0.48), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.6 }));
  face.position.set(0, 0.6, 0.001);
  g.add(face);
  model.pins.forEach((p, i) => leg(g, (i - 1) * 0.1, 0.36, 0, p.x, 0, p.z || 0));
  return 0.03;
}

// Matriz de puntos o dígitos dibujada en una textura (pantallas LED).
function textLed(key, w, d, draw) {
  return texture(key, w, d, (c, aX, aY, u) => {
    c.fillStyle = "#08080a"; c.fillRect(0, 0, 4000, 4000);
    draw(c, aX, aY, u);
  }, 160);
}

// Un relé azul con su borna de tornillos, en la posición x.
function relayBlue(g, x, z) {
  g.add(box(1.5, 1.5, 1.85, mat(0x1d5bbf, { roughness: 0.4 }), x, G, z));
  const tex = texture("srd05v", 1.5, 1.85, (c, aX, aY, u) => {
    annotate(c, "SONGLE", aX(0), aY(-0.55), u * 0.19, { weight: 800 });
    annotate(c, "SRD-05VDC-SL-C", aX(0), aY(-0.2), u * 0.12, { weight: 600 });
    annotate(c, "10A 250VAC", aX(0), aY(0.15), u * 0.12);
    annotate(c, "10A 30VDC", aX(0), aY(0.4), u * 0.12);
  }, 160);
  g.add(decal(tex, 1.5, 1.85, G + 1.5, x, z));
}

function terminal_block(g, x, z, n, { turn = false } = {}) {
  // Borna de tornillos azul de n vías (a lo largo de x, o de z si `giro`).
  const length = n * 0.5;
  g.add(box(turn ? 0.8 : length, 0.95, turn ? length : 0.8, TERMINAL_BLOCK(), x, G, z));
  for (let k = 0; k < n; k++) {
    const o = (k - (n - 1) / 2) * 0.5;
    const [bx, bz] = turn ? [x, z + o] : [x + o, z];
    g.add(cylinder(0.15, 0.04, M.tin(), bx, G + 0.95, bz, 20));
    g.add(box(0.24, 0.045, 0.04, M.hole(), bx, G + 0.955, bz));
  }
}

// Malla metálica de los sensores de gas MQ sobre su base de baquelita.
function capsuleMQ(g, x, z) {
  g.add(cylinder(0.95, 0.18, mat(0x3b2a1e, { roughness: 0.7 }), x, G, z, 32));
  const mesh = texture("mesh_mq", 1.6, 1.6, (c, aX, aY, u) => {
    c.fillStyle = "#9aa1a8"; c.fillRect(0, 0, 4000, 4000);
    c.strokeStyle = "rgba(40,44,48,0.55)"; c.lineWidth = Math.max(1, u * 0.012);
    for (let k = -0.8; k <= 0.8; k += 0.045) {
      c.beginPath(); c.moveTo(aX(k), aY(-0.8)); c.lineTo(aX(k), aY(0.8)); c.stroke();
      c.beginPath(); c.moveTo(aX(-0.8), aY(k)); c.lineTo(aX(0.8), aY(k)); c.stroke();
    }
  }, 160);
  const side = new THREE.MeshStandardMaterial({ map: mesh, metalness: 0.8, roughness: 0.45 });
  const cil = new THREE.Mesh(new THREE.CylinderGeometry(0.85, 0.85, 1.0, 40, 1, true), side);
  cil.position.set(x, G + 0.68, z);
  g.add(cil);
  const lid = new THREE.Mesh(new THREE.CircleGeometry(0.85, 40), new THREE.MeshStandardMaterial({ map: mesh, metalness: 0.3, roughness: 0.6 }));
  lid.rotation.x = -Math.PI / 2;
  lid.position.set(x, G + 1.18, z);
  g.add(lid);
  g.add(cylinder(0.87, 0.06, METAL(), x, G + 1.15, z, 40));
}

// Módulo con comparador LM393: trimmer azul, chip y dos LED (llama, lluvia, reed...).
function comparator(g, x, z) {
  g.add(box(0.6, 0.45, 0.6, BLUE_TRIMMER(), x, G, z));
  g.add(cylinder(0.15, 0.05, mat(0xe8d48a, { metal: 0.6, roughness: 0.3 }), x, G + 0.45, z, 16));
  chipSMD(g, 0.5, 0.38, x + 0.75, z, G, { caption: "LM393" });
  smd(g, x - 0.55, z + 0.4, G, { kind: "led", color: 0xff3030 });
  smd(g, x + 0.75, z + 0.45, G, { kind: "led", color: 0x4cff6a });
}

// Placa colectora del sensor de lluvia (YL-83, 5,4 × 4 cm): dos peines de pistas
// niqueladas entrelazados, dos pines y dos cables hasta el módulo, que va aparte.
// Se coloca detrás del módulo (los pines del módulo están en el borde delantero).
function boardRain(g, model) {
  const [, , d] = model.size;
  const w = 5.4, f = 4.0, zc = -d / 2 - 1.0 - f / 2;
  g.add(box(w, G, f, mat(0x1d4fa8, { roughness: 0.5 }), 0, 0, zc));
  const tex = texture("rain_peines", w, f, (c, aX, aY, u) => {
    c.fillStyle = "#cfd6dc";                       // níquel
    const teeth = 9, step = (w - 0.8) / (teeth * 2);
    c.fillRect(aX(-w / 2 + 0.3), aY(-f / 2 + 0.3), u * 0.18, u * (f - 0.6));        // lomo izquierdo
    c.fillRect(aX(w / 2 - 0.48), aY(-f / 2 + 0.3), u * 0.18, u * (f - 0.6));        // lomo derecho
    for (let k = 0; k < teeth; k++) {
      const andA = -f / 2 + 0.45 + k * 2 * step * (f - 0.9) / (w - 0.8);
      const andB = andA + step * (f - 0.9) / (w - 0.8);
      c.fillRect(aX(-w / 2 + 0.3), aY(andA), u * (w - 1.1), u * 0.09);
      c.fillRect(aX(-w / 2 + 0.8), aY(andB), u * (w - 1.1), u * 0.09);
    }
    annotate(c, "YL-83", aX(0), aY(f / 2 - 0.15), u * 0.16, { weight: 800 });
  }, 90);
  g.add(decal(tex, w, f, G, 0, zc, { brightness: true }));
  // Dos pines en la placa y dos en la parte trasera del módulo, unidos por cables.
  const zp = zc + f / 2 - 0.25, zm = -d / 2 + 0.2;
  male(g, [{ x: -STEP / 2, z: zp }, { x: STEP / 2, z: zp }]);
  male(g, [{ x: -STEP / 2 + 1.1, z: zm }, { x: STEP / 2 + 1.1, z: zm }]);
  const wire = (color, dx) => {
    const m = mat(color, { roughness: 0.6 });
    const y = G + 0.95;
    leg(g, dx, y, zp, dx, y + 0.35, zp + 0.3, 0.05, m);
    leg(g, dx, y + 0.35, zp + 0.3, dx + 1.1, y + 0.35, zm - 0.3, 0.05, m);
    leg(g, dx + 1.1, y + 0.35, zm - 0.3, dx + 1.1, y, zm, 0.05, m);
  };
  wire(0xd02020, -STEP / 2);
  wire(0x151515, STEP / 2);
}

// Pantalla TFT a color con una imagen de prueba.
function screenColor(g, w, d, x, z, key) {
  g.add(box(w, 0.12, d, mat(0x050608, { roughness: 0.15, metal: 0.2 }), x, G, z));
  const tex = texture(key, w * 0.92, d * 0.86, (c, aX, aY, u) => {
    const gr = c.createLinearGradient(aX(-w / 2), 0, aX(w / 2), 0);
    gr.addColorStop(0, "#0b2a5a"); gr.addColorStop(1, "#14727a");
    c.fillStyle = gr; c.fillRect(0, 0, 4000, 4000);
    annotate(c, "WHITE", aX(0), aY(-d * 0.15), u * Math.min(w, d) * 0.16, { color: "#7fe8ff", weight: 800 });
    const colors = ["#ff4d4d", "#ffb84d", "#4dff88", "#4db8ff"];
    colors.forEach((col, i) => { c.fillStyle = col; c.fillRect(aX(-w * 0.35 + i * w * 0.18), aY(d * 0.12), u * w * 0.14, u * d * 0.12); });
  }, 120);
  g.add(decal(tex, w * 0.92, d * 0.86, G + 0.12, x, z, { opaque: true, brightness: true }));
}

export function partsKit({ baseModule, silkscreenModule, sensorSmall, MODULES }) {
  const seal = (model, g, caption, color = model.color) => {
    const [w, , d] = model.size;
    g.add(decal(silkscreenModule(model, color, caption
      ? (c, aX, aY, u) => annotate(c, caption, aX(0), aY(-d / 2 + 0.22), Math.min(u * 0.16, (w * u * 0.9) / Math.max(5, caption.length * 0.62)), { weight: 800 })
      : null), w, d, G));
  };
  const small = (caption, side = 0.3) => (model, g) => sensorSmall(model, g, caption, side);

  const kit = {
    // ---------- componentes sueltos ----------
    resistor_10k: (m, g) => axial(m, g, { color: m.color || 0xd8c49a, rings: ringsRes(10000) }),
    resistor_1k: (m, g) => axial(m, g, { color: m.color || 0xd8c49a, rings: ringsRes(1000) }),
    resistor_4k7: (m, g) => axial(m, g, { color: m.color || 0xd8c49a, rings: ringsRes(4700) }),
    diode_1n4007: (m, g) => axial(m, g, { color: 0x151515, radio: 0.11, length: 0.55, rings: [[0.2, 0xb9bdc2, 0.07]] }),
    transistor_npn: (m, g) => to92(m, g, "2N2222"),
    lm35: (m, g) => to92(m, g, "LM35DZ"),
    capacitor_100uf(model, g) {
      const [a, b] = model.pins;
      electrolytic(g, 0, -0.05, 0.25, 0.28, 0.75);
      leg(g, -0.1, 0.25, -0.05, a.x, 0, a.z);
      leg(g, 0.1, 0.25, -0.05, b.x, 0, b.z);
      return 0.03;
    },
    capacitor_100nf(model, g) {
      const disk = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.09, 28), mat(0xd9a23a, { roughness: 0.45 }));
      disk.rotation.x = Math.PI / 2;
      disk.position.set(0, 0.5, 0);
      g.add(disk);
      const tex = texture("c104", 0.4, 0.4, (c, aX, aY, u) => annotate(c, "104", aX(0), aY(0), u * 0.16, { color: "#5a3a10", weight: 700 }), 300);
      const face = new THREE.Mesh(new THREE.PlaneGeometry(0.4, 0.4), new THREE.MeshStandardMaterial({ map: tex, transparent: true }));
      face.position.set(0, 0.5, 0.046);
      g.add(face);
      for (const p of model.pins) leg(g, p.x * 0.5, 0.3, 0, p.x, 0, p.z);
      return 0.03;
    },
    led_rgb(model, g) {
      const diffuse = new THREE.MeshPhysicalMaterial({ color: 0xf4f6f8, roughness: 0.5, transmission: 0.2, transparent: true, opacity: 0.9 });
      g.add(cylinder(0.29, 0.07, diffuse, 0, 0.32, 0, 32));
      g.add(cylinder(0.25, 0.38, diffuse, 0, 0.39, 0, 32));
      const dome = new THREE.Mesh(new THREE.SphereGeometry(0.25, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), diffuse);
      dome.position.y = 0.77;
      g.add(dome);
      model.pins.forEach((p, i) => leg(g, (i - 1.5) * 0.09, 0.32, 0, p.x, 0, p.z));
      return 0.03;
    },
    mosfet_irlz44n(model, g) {
      g.add(box(0.9, 0.85, 0.42, mat(0x1b1b1d, { roughness: 0.6 }), 0, 0.35, 0));
      g.add(box(0.9, 0.55, 0.12, M.aluminium(), 0, 1.2, -0.15));
      g.add(cylinderX(0.13, 0.13, M.hole(), 0, 1.5, -0.15));
      const tex = texture("irlz44n", 0.9, 0.85, (c, aX, aY, u) => {
        c.fillStyle = "#1b1b1d"; c.fillRect(0, 0, 1000, 1000);
        annotate(c, "IRLZ44N", aX(0), aY(-0.1), u * 0.15, { color: "#d0d0d0", weight: 700 });
      }, 250);
      const face = new THREE.Mesh(new THREE.PlaneGeometry(0.9, 0.85), new THREE.MeshStandardMaterial({ map: tex }));
      face.position.set(0, 0.775, 0.211);
      g.add(face);
      model.pins.forEach((p, i) => leg(g, (i - 1) * 0.25, 0.35, 0, p.x, 0, p.z, 0.03));
      return 0.03;
    },
    optocoupler(model, g) {
      chipDIP(g, 4, 0, 0, 0.12, { caption: "PC817", width: 0.65 });
      for (const p of model.pins) leg(g, p.x, 0.12, 0, p.x, 0, p.z);
      return 0.03;
    },
    toggle_switch(model, g) {
      g.add(box(0.86, 0.36, 0.38, M.plasticBlack(), 0, 0.12, 0));
      g.add(box(0.86, 0.02, 0.38, METAL(), 0, 0.48, 0));
      g.add(box(0.16, 0.3, 0.16, M.plasticBlack(), -0.12, 0.5, 0));
      for (const p of model.pins) leg(g, p.x * 0.8, 0.12, 0, p.x, 0, p.z);
      return 0.03;
    },
    speaker(model, g) {
      g.add(cylinder(1.4, 0.18, METAL(), 0, 0.02, -0.2, 48));
      const cono = new THREE.Mesh(new THREE.ConeGeometry(1.25, 0.35, 48, 1, true), mat(0x16171a, { roughness: 0.8, side: THREE.DoubleSide }));
      cono.rotation.x = Math.PI;
      cono.position.set(0, 0.36, -0.2);
      g.add(cono);
      g.add(cylinder(0.35, 0.08, mat(0x16171a, { roughness: 0.4 }), 0, 0.2, -0.2, 32));
      for (const p of model.pins) leg(g, p.x * 2, 0.1, 1.0, p.x, 0, p.z, 0.025);
      return 0.03;
    },
    water_pump(model, g) {
      g.add(cylinder(1.1, 2.2, mat(0x18181a, { roughness: 0.5 }), 0, 0, -0.3, 40));
      g.add(cylinderX(0.3, 0.9, mat(0x18181a, { roughness: 0.5 }), 1.3, 1.6, -0.3));
      g.add(cylinder(0.3, 0.4, mat(0x18181a), -0.3, 2.2, -0.3, 24));
      for (const p of model.pins) {
        const curve = new THREE.CatmullRomCurve3([new THREE.Vector3(p.x * 0.5, 1.0, 0.75), new THREE.Vector3(p.x, 0.4, p.z + 0.3), new THREE.Vector3(p.x, 0.05, p.z)]);
        g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 10, 0.035, 6), mat(p.name === "a" ? 0xd62828 : 0x222222)));
      }
      return 0.05;
    },
    battery_holder_4aa(model, g) {
      const [w, , d] = model.size;
      g.add(boxRound(w, 0.25, d, 0.06, M.plasticBlack(), 0, 0, 0));
      for (let k = 0; k < 4; k++) {
        const z = -d / 2 + 0.35 + k * ((d - 0.7) / 3);
        g.add(cylinderX(0.28, 5.0, mat(k % 2 ? 0x2f2f33 : 0xd4af37, { roughness: 0.35, metal: 0.6 }), 0, 0.55, z));
        g.add(cylinderX(0.1, 0.1, M.tin(), k % 2 ? -2.55 : 2.55, 0.55, z, 12));
      }
      return 0.05;
    },
    keypad_4x4(model, g) {
      // Membrana negra de 16 teclas detrás, con su cinta plana hasta los pines.
      g.add(box(6.9, 0.08, 7.6, M.plasticBlack(), 0, 0.02, -4.5));
      const tex = texture("keyboard4x4", 6.9, 7.6, (c, aX, aY, u) => {
        c.fillStyle = "#1a1a1d"; c.fillRect(0, 0, 4000, 4000);
        const keycaps = ["1", "2", "3", "A", "4", "5", "6", "B", "7", "8", "9", "C", "*", "0", "#", "D"];
        keycaps.forEach((t, i) => {
          const x = -2.4 + (i % 4) * 1.6, z = -2.6 + Math.floor(i / 4) * 1.7;
          c.fillStyle = i % 4 === 3 ? "#c0392b" : "#2b5fbf";
          c.fillRect(aX(x - 0.6), aY(z - 0.6), u * 1.2, u * 1.2);
          annotate(c, t, aX(x), aY(z), u * 0.6, { weight: 800 });
        });
      }, 60);
      g.add(decal(tex, 6.9, 7.6, 0.1, 0, -4.5));
      g.add(box(1.9, 0.02, 0.8, mat(0xd9d4c0, { roughness: 0.6 }), 0, 0.02, -0.4));
      g.add(box(2.2, 0.25, 0.3, M.plasticBlack(), 0, 0, 0));
      return 0.26;
    },

    // ---------- sensores ----------
    touch_ttp223(model, g) {
      const height = baseModule(model, g);
      const tex = texture("ttp223_pad", 0.9, 0.9, (c, aX, aY, u) => {
        c.strokeStyle = "#f4f7f8"; c.lineWidth = u * 0.05;
        c.beginPath(); c.arc(aX(0), aY(0), u * 0.36, 0, Math.PI * 2); c.stroke();
        c.fillStyle = "rgba(244,247,248,0.25)"; c.beginPath(); c.arc(aX(0), aY(0), u * 0.3, 0, Math.PI * 2); c.fill();
      }, 200);
      g.add(decal(tex, 0.9, 0.9, G + 0.001, 0, -0.1));
      seal(model, g, "");
      return height;
    },
    water_level(model, g) {
      const height = baseModule(model, g, { holes: [] });
      const [w, , d] = model.size;
      const tex = texture("level_water_tracks", w, d - 1.2, (c, aX, aY, u) => {
        c.fillStyle = "#d9d4c0";
        for (let k = 0; k < 10; k++) c.fillRect(aX(-w / 2 + 0.2 + k * (w - 0.4) / 10), aY(-(d - 1.2) / 2 + 0.1), u * 0.09, u * (d - 1.5));
      }, 60);
      g.add(decal(tex, w, d - 1.2, G + 0.001, 0, -0.6));
      smd(g, 0.4, d / 2 - 0.9, G, { kind: "led", color: 0xff3030 });
      chipSMD(g, 0.3, 0.2, -0.3, d / 2 - 0.9, G, { legs: false });
      return height;
    },
    bme280: small("BME280"),
    aht20: small("AHT20"),
    sht31: small("SHT31"),
    bh1750: small("GY-302"),
    adxl345: small("ADXL345", 0.35),
    hmc5883l: small("GY-271", 0.3),
    ina219: small("INA219", 0.35),
    max30102: small("MAX30102", 0.35),
    vl53l0x: small("VL53L0X", 0.25),
    am312(model, g) {
      const dome = new THREE.Mesh(new THREE.SphereGeometry(0.5, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2),
        mat(0xf2f2f2, { roughness: 0.5, flatShading: true }));
      dome.position.set(0, 0.9, -0.1);
      g.add(cylinder(0.5, 0.9, mat(0xf2f2f2, { roughness: 0.5 }), 0, 0, -0.1, 32));
      g.add(dome);
      for (const p of model.pins) leg(g, p.x * 0.5, 0.05, -0.1, p.x, 0, p.z);
      return 0.03;
    },
    rcwl0516(model, g) {
      const height = baseModule(model, g);
      chipSMD(g, 0.45, 0.35, 0.6, -0.1, G, { caption: "RCWL-9196" });
      const [w, , d] = model.size;
      const tex = texture("rcwl_antenna", 1.2, 1.2, (c, aX, aY, u) => {
        c.strokeStyle = "#d9b65a"; c.lineWidth = u * 0.06;
        c.beginPath(); c.arc(aX(0), aY(0), u * 0.45, 0, Math.PI * 2); c.stroke();
        c.beginPath(); c.arc(aX(0), aY(0), u * 0.25, 0, Math.PI * 1.6); c.stroke();
      }, 200);
      g.add(decal(tex, 1.2, 1.2, G, -w / 2 + 0.8, -0.1));
      seal(model, g, "RCWL-0516");
      return height;
    },
    mq2: mq("MQ-2"),
    mq135: mq("MQ-135"),
    mq7: mq("MQ-7"),
    sound_ky038(model, g) {
      const height = baseModule(model, g);
      const [w] = model.size;
      g.add(cylinderX(0.48, 0.5, mat(0x18181a, { roughness: 0.5 }), -w / 2 + 0.1, G + 0.5, -0.1));
      g.add(cylinderX(0.4, 0.02, mat(0x5a5f66, { roughness: 0.8 }), -w / 2 - 0.15, G + 0.5, -0.1));
      comparator(g, 0.3, -0.2);
      seal(model, g, "KY-038");
      return height;
    },
    flame(model, g) {
      const height = baseModule(model, g);
      const [w] = model.size;
      const black = new THREE.MeshPhysicalMaterial({ color: 0x111114, roughness: 0.15, transmission: 0.1 });
      g.add(cylinderX(0.25, 0.55, black, -w / 2 - 0.1, G + 0.35, -0.1));
      const tip = new THREE.Mesh(new THREE.SphereGeometry(0.25, 20, 12), black);
      tip.position.set(-w / 2 - 0.38, G + 0.35, -0.1);
      g.add(tip);
      comparator(g, 0.2, -0.2);
      seal(model, g, "FLAME");
      return height;
    },
    rain(model, g) {
      const height = comparatorOnly("RAIN")(model, g);
      boardRain(g, model);
      return height;
    },
    soil_moisture_res: comparatorOnly("YL-69"),
    reed(model, g) {
      const height = baseModule(model, g);
      const glass = new THREE.MeshPhysicalMaterial({ color: 0xeef6ff, roughness: 0.05, transmission: 0.8, transparent: true, opacity: 0.6 });
      g.add(cylinderX(0.12, 1.0, glass, -0.6, G + 0.2, -0.3));
      g.add(cylinderX(0.02, 0.8, M.gold(), -0.6, G + 0.2, -0.3, 8));
      comparator(g, 0.4, -0.1);
      seal(model, g, "REED");
      return height;
    },
    tcrt5000(model, g) {
      const height = baseModule(model, g);
      const [w] = model.size;
      g.add(box(0.6, 0.5, 1.0, M.plasticBlack(), -w / 2 + 0.45, G, -0.1));
      g.add(cylinder(0.14, 0.05, mat(0x3a3aff, { roughness: 0.2 }), -w / 2 + 0.45, G + 0.5, -0.35, 16));
      g.add(cylinder(0.14, 0.05, mat(0x111111, { roughness: 0.2 }), -w / 2 + 0.45, G + 0.5, 0.15, 16));
      comparator(g, 0.4, -0.15);
      seal(model, g, "TCRT5000");
      return height;
    },
    obstacle_ir(model, g) {
      const height = baseModule(model, g);
      const [w] = model.size;
      for (const [z, col] of [[-0.35, 0xf0f0ff], [0.15, 0x141418]]) {
        g.add(cylinderX(0.16, 0.5, mat(col, { roughness: 0.2 }), -w / 2 - 0.05, G + 0.3, z));
      }
      comparator(g, 0.4, -0.15);
      seal(model, g, "FC-51");
      return height;
    },
    receiver_ir(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(box(0.6, 0.7, 0.35, mat(0x18181b, { roughness: 0.3 }), 0, G + 0.15, -0.25));
      const dome = new THREE.Mesh(new THREE.SphereGeometry(0.2, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2), mat(0x18181b, { roughness: 0.2 }));
      dome.rotation.x = Math.PI / 2;
      dome.position.set(0, G + 0.5, -0.07);
      g.add(dome);
      for (const x of [-0.2, 0, 0.2]) leg(g, x, G + 0.15, -0.25, x, G, -0.25);
      seal(model, g, "", "#111111");
      return height;
    },
    hall(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(box(0.4, 0.3, 0.15, mat(0x18181b), 0, G + 0.2, -0.35));
      for (const x of [-0.12, 0, 0.12]) leg(g, x, G + 0.2, -0.35, x, G, -0.3);
      smd(g, 0.5, -0.1, G, { kind: "led", color: 0xff3030 });
      seal(model, g, "", "#111111");
      return height;
    },
    tilt(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(cylinder(0.17, 0.45, METAL(), 0, G + 0.1, -0.3, 20));
      leg(g, -0.06, G + 0.1, -0.3, -0.06, G, -0.3);
      leg(g, 0.06, G + 0.1, -0.3, 0.06, G, -0.3);
      seal(model, g, "", "#111111");
      return height;
    },
    joystick(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(box(2.2, 0.9, 2.2, mat(0x202024, { roughness: 0.6 }), 0, G, -0.15));
      for (const [x, z] of [[1.25, -0.15], [0, 1.0]]) g.add(box(x ? 0.3 : 0.9, 0.7, x ? 0.9 : 0.3, BLUE_TRIMMER(), x, G, z));
      const dome = new THREE.Mesh(new THREE.SphereGeometry(0.95, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2.6), mat(0xb9bec4, { roughness: 0.55, metal: 0.7 }));
      dome.position.set(0, G + 0.6, -0.15);
      g.add(dome);
      g.add(cylinder(0.17, 0.7, METAL(), 0, G + 1.2, -0.15, 16));
      const lid = new THREE.Mesh(new THREE.CylinderGeometry(0.85, 0.7, 0.5, 40), mat(0x1c1c1f, { roughness: 0.75 }));
      lid.position.set(0, G + 2.0, -0.15);
      g.add(lid);
      g.add(cylinder(0.62, 0.03, mat(0x111113, { roughness: 0.95 }), 0, G + 2.24, -0.15, 32));
      seal(model, g, "", "#111111");
      return height;
    },
    encoder(model, g) {
      const height = baseModule(model, g);
      g.add(box(1.25, 0.65, 1.35, METAL(), 0, G, -0.25));
      g.add(cylinder(0.35, 0.45, METAL(), 0, G + 0.65, -0.25, 24));
      const axis = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.9, 18), mat(0xd9dde2, { roughness: 0.25, metal: 1 }));
      axis.position.set(0, G + 1.55, -0.25);
      g.add(axis);
      g.add(box(0.32, 0.02, 0.06, M.hole(), 0, G + 2.0, -0.25));
      seal(model, g, "KY-040");
      return height;
    },
    acs712(model, g) {
      const height = baseModule(model, g);
      const [w] = model.size;
      terminal_block(g, -w / 2 + 0.5, -0.1, 2, { turn: true });
      chipSMD(g, 0.5, 0.4, 0.3, -0.2, G, { caption: "ACS712" });
      smd(g, 0.9, 0.2, G, { kind: "led", color: 0xff3030 });
      seal(model, g, "ACS712");
      return height;
    },
    hx711(model, g) {
      const height = baseModule(model, g);
      const [, , d] = model.size;
      chipSMD(g, 0.6, 0.4, 0, -0.2, G, { caption: "HX711" });
      for (const [k, t] of ["E+", "E-", "A-", "A+"].entries()) g.add(cylinder(0.07, 0.03, M.tin(), -0.4 + k * 0.27, G, -d / 2 + 0.3, 12));
      smd(g, -0.5, 0.4, G, { kind: "c" });
      smd(g, 0.5, 0.4, G, { kind: "r" });
      seal(model, g, "HX711");
      return height;
    },
    pulse(model, g) {
      const height = baseModule(model, g, { shape: (() => { const s = new THREE.Shape(); s.absarc(0, 0, 0.8, 0, Math.PI * 2, false); return s; })(), holes: [] });
      g.add(cylinder(0.22, 0.12, mat(0x2f9e44, { roughness: 0.2 }), 0, G, -0.1, 24));
      seal(model, g, "");
      return height;
    },
    ds3231(model, g) {
      const height = baseModule(model, g);
      const [w] = model.size;
      g.add(cylinder(1.0, 0.25, mat(0x101012), w / 2 - 1.1, G, -0.1, 40));
      g.add(cylinder(0.95, 0.32, METAL(), w / 2 - 1.1, G + 0.02, -0.1, 40));
      const tex = texture("cr2032", 1.9, 1.9, (c, aX, aY, u) => {
        annotate(c, "CR2032", aX(0), aY(-0.15), u * 0.3, { color: "#3a3f45", weight: 800 });
        annotate(c, "3V", aX(0), aY(0.25), u * 0.25, { color: "#3a3f45", weight: 700 });
      }, 150);
      g.add(decal(tex, 1.9, 1.9, G + 0.345, w / 2 - 1.1, -0.1));
      chipSMD(g, 0.8, 0.6, -0.6, -0.2, G, { caption: "DS3231" });
      chipSMD(g, 0.45, 0.35, -1.4, -0.2, G, { caption: "AT24C32" });
      seal(model, g, "");
      return height;
    },
    // GY-GPS6MV2: placa azul con el módulo u-blox NEO-6M (lata serigrafiada sobre placa verde con
    // contactos almenados), pila ML414, EEPROM 24C32, regulador, LED de PPS, conector U.FL y la antena
    // cerámica de parche de 25 mm aparte, unida por cable coaxial. Cada bloque es una «parte» del despiece.
    gps_neo6m(model, g) {
      const height = baseModule(model, g);
      const portion = (name, ...objs) => { const p = new THREE.Group(); p.name = name; p.userData.portion = true; p.add(...objs); g.add(p); return p; };
      // Módulo NEO-6M
      const neo = new THREE.Group();
      neo.add(box(1.6, 0.08, 1.22, mat(0x1d6b3a, { roughness: 0.5 }), 0, 0, 0));
      for (let i = 0; i < 12; i++) {                 // contactos almenados de los lados largos
        const x = -0.72 + i * 0.13;
        for (const z of [-0.6, 0.6]) neo.add(box(0.07, 0.085, 0.05, M.gold(), x, 0, z));
      }
      neo.add(box(1.5, 0.2, 1.12, mat(0xd2d6da, { metal: 0.95, roughness: 0.28 }), 0, 0.08, 0));
      const tex = texture("neo6m_lata", 1.5, 1.12, (c, aX, aY, u) => {
        annotate(c, "u-blox", aX(-0.32), aY(-0.36), u * 0.17, { color: "#3a3f45", weight: 800 });
        annotate(c, "NEO-6M-0-001", aX(-0.18), aY(-0.12), u * 0.11, { color: "#3a3f45", weight: 600 });
        annotate(c, "2546  1A  80412", aX(-0.2), aY(0.08), u * 0.08, { color: "#4a5056" });
        annotate(c, "CE  ⚠ ROHS", aX(-0.25), aY(0.3), u * 0.08, { color: "#4a5056" });
        // código QR (dibujo fijo, no se genera al azar en cada carga)
        const side = 0.34, cell = side / 11, x0 = 0.3, y0 = -0.17;
        c.fillStyle = "#30353a";
        for (let i = 0; i < 11; i++) for (let j = 0; j < 11; j++) {
          const corner = (i < 3 && j < 3) || (i > 7 && j < 3) || (i < 3 && j > 7);
          if (corner ? !(i % 2 === 1 && j % 2 === 1 && i < 3 && j < 3) : ((i * 7 + j * 13 + i * j) % 3 === 0))
            c.fillRect(aX(x0 + i * cell), aY(y0 + j * cell), u * cell * 0.95, u * cell * 0.95);
        }
        c.beginPath(); c.arc(aX(0.62), aY(0.44), u * 0.04, 0, Math.PI * 2); c.fill();   // marca del pin 1
      }, 260);
      neo.add(decal(tex, 1.5, 1.12, 0.28, 0, 0, { brightness: true }));
      neo.position.set(0, G, -0.35);
      portion("modulo NEO-6M u-blox (chip GPS)", neo);
      // Pila de reserva ML414 (guarda los satélites para arrancar en segundos)
      const battery_cell = new THREE.Group();
      battery_cell.add(cylinder(0.24, 0.14, mat(0xc9ced3, { metal: 0.9, roughness: 0.3 }), 0, 0.03, 0, 28));
      battery_cell.add(cylinder(0.17, 0.01, mat(0x9aa1a8, { metal: 0.9, roughness: 0.4 }), 0, 0.17, 0, 28));
      battery_cell.add(box(0.12, 0.03, 0.5, M.tin(), 0, 0, 0));
      battery_cell.position.set(0.78, G, 0.78);
      portion("bateria ML414 (battery)", battery_cell);
      // EEPROM, regulador, LED de PPS y componentes pequeños
      const eeprom = chipSMD(g, 0.5, 0.38, -0.62, 0.78, G, { caption: "24C32", legs: false });   // SOIC-8
      for (let i = 0; i < 4; i++) for (const z of [-1, 1]) eeprom.add(box(0.05, 0.03, 0.12, M.tin(), -0.19 + i * 0.127, 0, z * 0.24));
      const reg = chipSMD(g, 0.3, 0.17, -0.05, 0.78, G, { caption: "", legs: false });           // SOT-23-5
      for (const [x, z] of [[-0.1, -1], [0, -1], [0.1, -1], [-0.1, 1], [0.1, 1]]) reg.add(box(0.04, 0.03, 0.08, M.tin(), x, 0, z * 0.12));
      smd(g, 0.25, 1.15, G, { kind: "led", color: 0xff2a2a });
      smd(g, -0.25, 1.15, G, { kind: "r" });
      smd(g, -0.05, 0.45 + 0.08, G, { kind: "c" }); smd(g, 0.45, 0.5, G, { kind: "c", turn: Math.PI / 2 });
      smd(g, -0.95, 0.3, G, { kind: "c", turn: Math.PI / 2 }); smd(g, 0.95, 0.3, G, { kind: "r", turn: Math.PI / 2 });
      // Conector U.FL (IPEX) dorado
      const ufl = new THREE.Group();
      ufl.add(box(0.3, 0.06, 0.3, M.gold(), 0, 0, 0));
      ufl.add(cylinder(0.1, 0.1, M.gold(), 0, 0.06, 0, 20));
      ufl.add(cylinder(0.03, 0.12, M.tin(), 0, 0.06, 0, 8));
      ufl.position.set(0.35, G, -1.45);
      portion("conector U.FL (antenna connector)", ufl);
      // Antena cerámica de parche, fuera de la placa
      const ant = new THREE.Group();
      ant.add(box(2.5, 0.4, 2.5, mat(0xc9b48a, { roughness: 0.75 }), 0, 0, 0));
      const shape = new THREE.Shape();
      const a = 1.0, ch = 0.22;                      // electrodo cuadrado con dos esquinas achaflanadas
      shape.moveTo(-a + ch, -a); shape.lineTo(a, -a); shape.lineTo(a, a - ch); shape.lineTo(a - ch, a);
      shape.lineTo(-a, a); shape.lineTo(-a, -a + ch); shape.closePath();
      const electrode = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth: 0.02, bevelEnabled: false }),
        mat(0xdfe3e6, { metal: 0.95, roughness: 0.25 }));
      electrode.rotation.x = -Math.PI / 2;
      electrode.position.y = 0.4;
      ant.add(electrode);
      ant.add(cylinder(0.07, 0.05, M.tin(), 0.28, 0.42, 0.28, 14));      // punto de alimentación
      ant.add(box(2.45, 0.02, 2.45, mat(0xf2f2f2, { roughness: 0.9 }), 0, -0.02, 0));   // cinta adhesiva
      ant.position.set(-3.1, 0, -0.6);
      portion("antena ceramica de parche (patch antenna)", ant);
      // Cable coaxial de 1,13 mm desde la antena al U.FL
      const curve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(-3.1 + 0.28, 0.45, -0.6 + 0.28), new THREE.Vector3(-2.2, 0.9, -1.4),
        new THREE.Vector3(-0.4, 0.9, -2.3), new THREE.Vector3(0.35, G + 0.45, -1.75), new THREE.Vector3(0.35, G + 0.18, -1.45)]);
      const wire = new THREE.Mesh(new THREE.TubeGeometry(curve, 60, 0.035, 8), mat(0x2a2a2c, { roughness: 0.6 }));
      portion("cable coaxial (antenna cable)", wire);
      seal(model, g, "GY-GPS6MV2");
      return height;
    },
    max6675(model, g) {
      const height = baseModule(model, g);
      chipSMD(g, 0.5, 0.4, 0.1, -0.1, G, { caption: "MAX6675" });
      terminal_block(g, 0, -0.6, 2);
      seal(model, g, "");
      return height;
    },
    flowmeter(model, g) {
      g.add(cylinderX(0.9, 3.0, mat(0x141416, { roughness: 0.5 }), 0, 1.2, -0.4));
      for (const s of [-1, 1]) {
        g.add(cylinderX(0.65, 1.4, mat(0x141416, { roughness: 0.4 }), s * 2.2, 1.2, -0.4));
        g.add(cylinderX(0.68, 0.06, M.hole(), s * 2.9, 1.2, -0.4));
      }
      g.add(box(1.3, 0.5, 1.3, mat(0x141416), 0, 2.0, -0.4));
      for (const p of model.pins) {
        const curve = new THREE.CatmullRomCurve3([new THREE.Vector3(0.2, 2.3, 0.2), new THREE.Vector3(p.x * 2, 1.0, 1.0), new THREE.Vector3(p.x, 0.05, p.z)]);
        g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 12, 0.035, 6), mat({ vcc: 0xd62828, gnd: 0x222222, pulse: 0xf2d21b }[p.name] ?? 0x888888)));
      }
      return 0.05;
    },
    rc522(model, g) {
      const height = baseModule(model, g);
      const [w, , d] = model.size;
      chipSMD(g, 0.7, 0.7, 0.9, 0.6, G, { caption: "RC522" });
      glass(g, 1.9, 0.6, G, 0.6, Math.PI / 2);
      const tex = texture("rc522_antenna", w, d, (c, aX, aY, u) => {
        c.strokeStyle = "#d9b65a"; c.lineWidth = u * 0.07;
        for (let k = 0; k < 4; k++) {
          const m = 0.35 + k * 0.16;
          c.strokeRect(aX(-w / 2 + m), aY(-d / 2 + m), u * (w - 2 * m) * 0.55, u * (d - 2 * m) * 0.7);
        }
      }, 80);
      g.add(decal(tex, w, d, G + 0.002));
      seal(model, g, "RFID-RC522");
      return height;
    },

    // ---------- actuadores ----------
    servo_mg996r: (model, g) => servoBig(model, g),
    stepper_28byj48(model, g) {
      const height = baseModule(model, g, { color: "#1f8f3f" });
      chipDIP(g, 16, 0.1, -0.6, G, { caption: "ULN2003APG" });
      for (let k = 0; k < 4; k++) smd(g, -1.2 + k * 0.32, 0.4, G, { kind: "led", color: 0xff3030 });
      g.add(box(1.5, 0.6, 0.55, mat(0xf2f2f0), 1.0, G, 0.55));
      seal(model, g, "ULN2003", "#1f8f3f");
      // El motor, al lado (va unido por su cable de cinco hilos).
      g.add(cylinder(1.4, 1.9, METAL(), -3.3, 0, -0.4, 48));
      g.add(cylinder(0.45, 0.3, METAL(), -3.3, 1.9, -0.8, 24));
      g.add(cylinder(0.15, 0.5, mat(0xd9b65a, { metal: 0.9, roughness: 0.3 }), -3.3, 2.2, -0.8, 12));
      g.add(box(3.6, 0.15, 0.9, METAL(), -3.3, 1.75, -0.4));
      g.add(box(1.2, 0.6, 0.6, mat(0x1d5bbf), -3.3, 0.2, 1.1));
      return height;
    },
    l298n(model, g) {
      const height = baseModule(model, g, { holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * (model.size[0] / 2 - 0.3), z: sz * (model.size[2] / 2 - 0.3), r: 0.15 }))) });
      const [w, , d] = model.size;
      // Disipador negro con aletas.
      g.add(box(2.3, 0.3, 1.6, mat(0x151517, { roughness: 0.5, metal: 0.4 }), 0, G, -0.7));
      for (let k = 0; k < 9; k++) g.add(box(0.12, 2.0, 1.6, mat(0x151517, { roughness: 0.5, metal: 0.4 }), -1.08 + k * 0.27, G + 0.3, -0.7));
      g.add(box(1.6, 1.1, 0.25, mat(0x111111), 0, G + 0.2, 0.2));
      terminal_block(g, -w / 2 + 0.5, -0.6, 2, { turn: true });
      terminal_block(g, w / 2 - 0.5, -0.6, 2, { turn: true });
      terminal_block(g, -0.6, d / 2 - 1.1, 3);
      electrolytic(g, 1.3, 0.6, G, 0.35, 0.8);
      electrolytic(g, -1.3, 0.6, G, 0.35, 0.8);
      chipSMD(g, 0.55, 0.35, 1.25, 1.3, G, { height: 0.16, legs: false, caption: "78M05" });
      seal(model, g, "");
      return height;
    },
    tb6612: small("TB6612FNG", 0.45),
    a4988(model, g) {
      const height = baseModule(model, g, { holes: [] });
      chipSMD(g, 0.5, 0.5, 0, -0.1, G, { caption: "A4988" });
      g.add(box(0.9, 0.55, 0.9, mat(0x9aa2aa, { metal: 0.8, roughness: 0.4 }), 0, G + 0.08, -0.1));
      for (let k = 0; k < 6; k++) g.add(box(0.08, 0.35, 0.9, mat(0x9aa2aa, { metal: 0.8, roughness: 0.4 }), -0.4 + k * 0.16, G + 0.63, -0.1));
      g.add(cylinder(0.14, 0.12, mat(0xd9dde2, { metal: 0.8, roughness: 0.3 }), 0.55, G, 0.45, 14));
      seal(model, g, "");
      return height;
    },
    mosfet_irf520(model, g) {
      const height = baseModule(model, g);
      const [w] = model.size;
      g.add(box(0.9, 0.85, 0.4, mat(0x1b1b1d), 0.6, G, -0.4));
      g.add(box(0.9, 0.55, 0.1, M.aluminium(), 0.6, G + 0.85, -0.55));
      terminal_block(g, -w / 2 + 0.55, -0.2, 2, { turn: true });
      terminal_block(g, w / 2 - 0.3, -0.2, 2, { turn: true });
      seal(model, g, "IRF520");
      return height;
    },
    relay_2: (model, g) => several_relays(model, g, 2),
    relay_4: (model, g) => several_relays(model, g, 4),
    vibrator(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(cylinder(0.5, 0.28, METAL(), 0, G, -0.15, 32));
      seal(model, g, "", "#111111");
      return height;
    },
    laser_ky008(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(cylinderX(0.3, 1.0, mat(0xd4af37, { metal: 0.9, roughness: 0.3 }), -0.2, G + 0.35, -0.2));
      g.add(cylinderX(0.08, 0.02, mat(0xff2020, { emissive: 0xff2020, emissiveIntensity: 0.6 }), -0.71, G + 0.35, -0.2));
      seal(model, g, "", "#111111");
      return height;
    },
    buzzer_passive(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(cylinder(0.5, 0.6, mat(0x141416, { roughness: 0.5 }), 0, G, -0.15, 36));
      g.add(cylinder(0.08, 0.02, M.hole(), 0, G + 0.6, -0.15, 14));
      seal(model, g, "", "#111111");
      return height;
    },

    // ---------- luces y pantallas ----------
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

    // ---------- sonido ----------
    dfplayer(model, g) {
      const height = baseModule(model, g, { color: "#111111", holes: [] });
      g.add(box(1.5, 0.18, 1.3, METAL(), 0, G, -0.15));
      g.add(box(1.1, 0.04, 0.05, M.hole(), 0, G + 0.1, -0.81));
      chipSMD(g, 0.4, 0.4, -0.6, 0.6, G, { legs: true });
      seal(model, g, "", "#111111");
      return height;
    },
    max4466(model, g) {
      const height = baseModule(model, g);
      g.add(cylinder(0.48, 0.5, mat(0x18181a, { roughness: 0.5 }), 0, G, -0.35, 32));
      g.add(cylinder(0.4, 0.02, mat(0x5a5f66, { roughness: 0.8 }), 0, G + 0.5, -0.35, 32));
      g.add(box(0.35, 0.3, 0.35, BLUE_TRIMMER(), 0.45, G, 0.3));
      seal(model, g, "");
      return height;
    },
    inmp441(model, g) {
      const height = baseModule(model, g, { shape: (() => { const s = new THREE.Shape(); s.absarc(0, 0, 0.7, 0, Math.PI * 2, false); return s; })(), holes: [] });
      g.add(box(0.4, 0.1, 0.3, METAL(), 0, G, -0.15));
      seal(model, g, "");
      return height;
    },
    pam8403(model, g) {
      const height = baseModule(model, g, { holes: [] });
      chipSMD(g, 0.4, 0.3, 0, -0.2, G, { caption: "PAM8403" });
      electrolytic(g, -0.6, -0.4, G, 0.2, 0.4);
      seal(model, g, "");
      return height;
    },

    // ---------- comunicación y alimentación ----------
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

    // ---------- drones, aviones y helicópteros ----------
    // Cada parte va en su propio subgrupo con nombre (para el despiece).
    motor_brushless_2207: (m, g) => motorBrushless(g, 1.5, 1.6),
    motor_brushless_1103: (m, g) => motorBrushless(g, 0.8, 0.9),
    propeller_5045(m, g) {
      const black = mat(0xe04a1f, { roughness: 0.4 });
      const hel = new THREE.Group(); hel.name = "palas";
      for (let k = 0; k < 3; k++) {
        const blade = box(2.0, 0.06, 0.55, black, 1.1, 0.12, 0);
        blade.rotation.x = 0.35; // paso
        const arm = new THREE.Group(); arm.add(blade); arm.rotation.y = (k * Math.PI * 2) / 3; hel.add(arm);
      }
      g.add(hel);
      g.add(cylinder(0.35, 0.3, METAL(), 0, 0, 0, 24));
      return 0.4;
    },
    propeller_plane(m, g) {
      const black = mat(0x222222, { roughness: 0.5 });
      for (const s of [-1, 1]) { const p = box(2.6, 0.05, 0.5, black, s * 1.45, 0.1, 0); p.rotation.x = 0.3 * s; g.add(p); }
      g.add(cylinder(0.35, 0.3, METAL(), 0, 0, 0, 24));
      return 0.3;
    },
    esc_4in1_45a(m, g) {
      const height = baseModule(m, g, { color: "#2f4f4f", holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * 1.52, z: sz * 1.52, r: 0.16 }))) });
      for (const [x, z] of [[-0.8, -0.8], [0.8, -0.8], [-0.8, 0.8], [0.8, 0.8]]) chipSMD(g, 0.7, 0.7, x, z, G, { height: 0.12, legs: false });
      electrolytic(g, 0, 1.5, G, 0.3, 0.7);
      seal(m, g, "4-IN-1 ESC 45A");
      return height;
    },
    esc_30a(m, g) {
      g.add(box(3.0, 0.5, 1.4, mat(0x2f4f4f, { roughness: 0.5 }), 0, 0, 0));
      g.add(box(2.7, 0.35, 1.1, mat(0x1b1b1b), 0, 0.5, 0)); // termorretráctil
      seal(m, g, "ESC 30A");
      return 0.9;
    },
    flight_controller_f4(m, g) {
      const height = baseModule(m, g, { color: "#1c3a5e", holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * 1.52, z: sz * 1.52, r: 0.16 }))) });
      chipSMD(g, 0.9, 0.9, 0, 0, G, { height: 0.12, legs: true, caption: "STM32F405" });
      chipSMD(g, 0.4, 0.4, 0.9, -0.9, G, { height: 0.1, legs: false, caption: "ICM" });
      g.add(box(0.8, 0.3, 0.6, METAL(), -1.2, G, 1.3)); // USB-C
      seal(m, g, "F4 FLIGHT");
      return height;
    },
    receiver_elrs(m, g) {
      const height = baseModule(m, g, { color: "#333333" });
      chipSMD(g, 0.5, 0.5, 0, 0, G, { height: 0.1, legs: false, caption: "ELRS" });
      g.add(cylinder(0.04, 1.3, mat(0xddd), 0.4, G, 0.6, 8)); // antena
      seal(m, g, "ELRS");
      return height;
    },
    gps_m8n(m, g) {
      g.add(box(2.6, 0.2, 2.6, mat(0x1f1f1f), 0, 0, 0));
      g.add(box(2.2, 0.45, 2.2, mat(0xd9d2c0, { roughness: 0.7 }), 0, 0.2, 0)); // antena cerámica
      seal(m, g, "GPS M8N");
      return 0.65;
    },
    camera_fpv(m, g) {
      g.add(box(1.9, 1.9, 1.5, mat(0x111111, { roughness: 0.5 }), 0, 0, 0));
      g.add(cylinder(0.55, 0.5, mat(0x0a0a0a, { roughness: 0.2, metal: 0.4 }), 0, 1.9, 0, 32));
      g.add(cylinder(0.3, 0.1, mat(0x203a60, { roughness: 0.05, metal: 0.8 }), 0, 2.4, 0, 24)); // lente
      return 1.0;
    },
    vtx_5g8(m, g) {
      const height = baseModule(m, g, { color: "#6b4c9a" });
      g.add(box(1.6, 0.5, 1.6, METAL(), 0, G, 0)); // blindaje
      seal(m, g, "VTX 5.8G");
      return height;
    },
    pdb_bec(m, g) {
      const height = baseModule(m, g, { color: "#b03a2e" });
      for (const [x, z] of [[-1.4, -1.4], [1.4, -1.4], [-1.4, 1.4], [1.4, 1.4]]) g.add(cylinder(0.2, 0.1, M.tin(), x, G, z, 16));
      seal(m, g, "PDB 5V/12V");
      return height;
    },
    battery_lipo_4s(m, g) {
      g.add(boxRound(5.2, 2.8, 2.0, 0.15, mat(0xc0392b, { roughness: 0.55 }), 0, 0, 0));
      g.add(box(4.6, 0.04, 1.6, mat(0xf2f2f2), 0, 2.8, 0)); // etiqueta
      g.add(box(0.7, 0.5, 0.9, mat(0xe8c020), 2.9, 0.9, 0.5)); // XT60
      g.add(box(0.5, 0.15, 0.3, mat(0xeeeeee), 2.6, 1.9, -0.6)); // balance
      return 2.8;
    },
    balance_charger(m, g) {
      g.add(boxRound(4.0, 1.6, 3.0, 0.1, mat(0x222222, { roughness: 0.6 }), 0, 0, 0));
      g.add(box(1.6, 0.04, 0.8, mat(0x2fae3f), -0.9, 1.6, -0.6)); // pantalla
      return 1.6;
    },
    chassis_quad_5(m, g) {
      const carbon = mat(0x101010, { roughness: 0.35, metal: 0.3 });
      const frame = new THREE.Group(); frame.name = "chassis";
      frame.add(box(3.2, 0.2, 3.6, carbon, 0, 0, 0));
      for (const s of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) {
        const arm = box(3.9, 0.2, 0.9, carbon, 0, 0, 0);
        arm.position.set(s[0] * 3.0, 0.1, s[1] * 3.0); arm.rotation.y = -s[0] * s[1] * Math.PI / 4; frame.add(arm);
        frame.add(cylinder(0.5, 0.08, METAL(), s[0] * 4.2, 0.2, s[1] * 4.2, 24)); // base motor
      }
      g.add(frame);
      g.add(box(3.0, 0.5, 2.4, mat(0x1b1b1b), 0, 0.2, 0)); // pila de electrónica
      return 0.8;
    },
    plane_fixed_wing(m, g) {
      const white_color = mat(0xf2f2f2, { roughness: 0.8 });
      const fus = new THREE.Group(); fus.name = "fuselage";
      fus.add(box(7.0, 0.9, 0.9, white_color, 0, 0.4, 0));
      fus.add(cylinder(0.4, 0.5, mat(0x222222), 3.6, 0.4, 0, 16)); fus.children.at(-1).rotation.z = Math.PI / 2;
      g.add(fus);
      const ala = new THREE.Group(); ala.name = "ala";
      ala.add(box(1.6, 0.1, 9.0, white_color, 0.4, 0.95, 0));
      for (const s of [-1, 1]) ala.add(box(0.35, 0.1, 1.7, mat(0xe04a1f), -0.6, 0.95, s * 3.1)); // alerones
      g.add(ala);
      const queue = new THREE.Group(); queue.name = "queue";
      queue.add(box(1.0, 0.08, 3.2, white_color, -3.2, 0.95, 0));
      queue.add(box(0.9, 1.1, 0.08, white_color, -3.2, 1.0, 0));
      g.add(queue);
      return 1.0;
    },
    helicopter_rc(m, g) {
      const blue = mat(0x1f77b4, { roughness: 0.4 });
      const cab = new THREE.Group(); cab.name = "fuselage";
      cab.add(boxRound(3.6, 1.8, 1.6, 0.4, blue, 0, 0.3, 0));
      cab.add(box(5.2, 0.35, 0.35, mat(0x111111), -4.2, 1.1, 0)); // botalón de cola
      g.add(cab);
      const rotor = new THREE.Group(); rotor.name = "rotor";
      rotor.add(cylinder(0.15, 0.9, METAL(), 0, 2.1, 0, 16));
      rotor.add(box(9.0, 0.06, 0.4, mat(0x111111), 0, 3.0, 0));
      g.add(rotor);
      const queue = new THREE.Group(); queue.name = "rotor de cola";
      queue.add(box(0.08, 1.4, 0.2, mat(0x111111), -6.8, 0.5, 0.3));
      g.add(queue);
      for (const x of [-1.2, 1.2]) g.add(box(0.08, 0.5, 1.6, METAL(), x, 0, 0)); // patines
      return 1.0;
    },
  };

  function mq(caption) {
    return (model, g) => {
      const height = baseModule(model, g);
      capsuleMQ(g, -0.55, -0.15);
      comparator(g, 0.75, 0.0);
      seal(model, g, caption);
      return height;
    };
  }

  function comparatorOnly(caption) {
    return (model, g) => {
      const height = baseModule(model, g);
      comparator(g, -0.2, -0.15);
      seal(model, g, caption);
      return height;
    };
  }

  function several_relays(model, g, n) {
    const height = baseModule(model, g);
    const [w, , d] = model.size;
    const step = (w - 0.6) / n;
    for (let k = 0; k < n; k++) {
      const x = -w / 2 + 0.3 + step * (k + 0.5);
      relayBlue(g, x, -0.35);
      terminal_block(g, x, -d / 2 + 0.45, 3);
      smd(g, x, d / 2 - 0.75, G, { kind: "led", color: 0xff3030 });
      chipSMD(g, 0.35, 0.25, x + 0.45, d / 2 - 0.75, G, { legs: false });
    }
    seal(model, g, "");
    return height;
  }

  function motorBrushless(g, r, h) {
    const black = mat(0x2a2a2e, { roughness: 0.4, metal: 0.6 });
    g.add(cylinder(r, h, black, 0, 0, 0, 40));
    g.add(cylinder(r * 0.35, 0.5, METAL(), 0, h, 0, 24)); // eje
    g.add(cylinder(r * 1.02, 0.08, mat(0xc0392b, { roughness: 0.3, metal: 0.7 }), 0, h * 0.7, 0, 40)); // anillo rojo
    for (let k = 0; k < 3; k++) g.add(cylinder(0.05, 0.9, mat([0xd62828, 0x2a7fd6, 0xe8c020][k]), -0.3 + k * 0.3, -0.9, r * 0.6, 8));
    return h;
  }

  function servoBig(model, g) {
    // Como el SG90 pero negro y más grande (MG996R).
    const black = mat(0x18181b, { roughness: 0.45 });
    g.add(boxRound(4.0, 2.6, 2.0, 0.1, black, 0, 0, -0.8));
    g.add(boxRound(5.4, 0.3, 2.0, 0.15, black, 0, 2.6, -0.8));
    for (const x of [-2.35, 2.35]) for (const z of [-1.3, -0.3]) g.add(cylinder(0.15, 0.32, M.hole(), x, 2.595, z, 12));
    g.add(boxRound(4.0, 0.8, 2.0, 0.1, black, 0, 2.9, -0.8));
    g.add(cylinder(0.9, 0.35, black, 1.0, 3.7, -0.8, 32));
    g.add(cylinder(0.3, 0.3, METAL(), 1.0, 4.05, -0.8, 24));
    const arm = new THREE.Group();
    arm.add(cylinder(0.5, 0.18, METAL(), 0, 0, 0, 24));
    arm.add(box(3.0, 0.18, 0.45, METAL(), 1.3, 0, 0));
    arm.position.set(1.0, 4.35, -0.8);
    arm.rotation.y = 0.4;
    g.add(arm);
    const tex = texture("mg996r", 4.0, 2.6, (c, aX, aY, u) => {
      c.fillStyle = "#e8ecef"; c.fillRect(aX(-1.6), aY(-0.55), u * 3.2, u * 1.1);
      annotate(c, "TowerPro", aX(0), aY(-0.25), u * 0.3, { color: "#1b4fa8", weight: 800 });
      annotate(c, "MG996R  Metal Gear", aX(0), aY(0.25), u * 0.26, { color: "#222", weight: 700 });
    }, 120);
    const side = new THREE.Mesh(new THREE.PlaneGeometry(4.0, 2.6), new THREE.MeshStandardMaterial({ map: tex, transparent: true }));
    side.position.set(0, 1.3, 0.201);
    g.add(side);
    const colors = { signal: 0xff8c1a, vcc: 0xd62828, gnd: 0x6b3a1a };
    for (const p of model.pins) {
      const curve = new THREE.CatmullRomCurve3([new THREE.Vector3(-1.6 + p.x * 0.3, 0.4, 0.2),
        new THREE.Vector3(-1.0 + p.x, 0.15, 0.6), new THREE.Vector3(p.x, 0.15, p.z - 0.2)]);
      g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 12, 0.04, 6), mat(colors[p.name] ?? 0x888888, { roughness: 0.6 })));
    }
    const xs = model.pins.map((p) => p.x);
    g.add(box(Math.max(...xs) - Math.min(...xs) + STEP * 1.1, 0.28, 0.3, M.plasticBlack(), (Math.max(...xs) + Math.min(...xs)) / 2, 0, model.pins[0].z));
    return 0.29;
  }

  function lcd2004(model, g) {
    const [w, , d] = model.size;
    const height = baseModule(model, g, { color: "#2a7a2a", holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * (w / 2 - 0.25), z: sz * (d / 2 - 0.25), r: 0.15 }))) });
    g.add(box(w - 0.6, 0.7, d - 1.6, mat(0x15161a, { roughness: 0.35, metal: 0.6 }), 0, G, -0.4));
    const lcd = texture("lcd20x4", w - 1.4, d - 2.4, (c, aX, aY, u) => {
      c.fillStyle = "#5fa8ff"; c.fillRect(0, 0, 4000, 4000);
      const lines = ["White         ", "Hola, Maestro       ", "TrueNAS: en marcha  ", "23.5 C   48 %       "];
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

  return kit;
}
