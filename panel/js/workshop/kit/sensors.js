// Extended catalogue: sensors.

import * as THREE from "../../../vendor/three.module.min.js";
import {
  THICKNESS_PCB as G, M, box, decal, chipSMD, cylinder, cylinderX, glass, mat, leg, annotate, smd, texture,
} from "../util3d.js";
import {
  METAL, BLUE_TRIMMER, terminal_block, capsuleMQ, comparator, boardRain,
} from "./shapes.js";

export function sensors({ seal, small, baseModule }) {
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

  return {
    // ---------- sensors ----------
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
    // GY-GPS6MV2: blue board with the u-blox NEO-6M module (printed can on a green board with
    // castellated contacts), ML414 cell, 24C32 EEPROM, regulator, PPS LED, U.FL connector and the separate
    // 25 mm ceramic patch antenna, joined by coax cable. Each block is a "portion" of the exploded view.
    gps_neo6m(model, g) {
      const height = baseModule(model, g);
      const portion = (name, ...objs) => { const p = new THREE.Group(); p.name = name; p.userData.portion = true; p.add(...objs); g.add(p); return p; };
      // NEO-6M module
      const neo = new THREE.Group();
      neo.add(box(1.6, 0.08, 1.22, mat(0x1d6b3a, { roughness: 0.5 }), 0, 0, 0));
      for (let i = 0; i < 12; i++) {                 // castellated contacts of the long sides
        const x = -0.72 + i * 0.13;
        for (const z of [-0.6, 0.6]) neo.add(box(0.07, 0.085, 0.05, M.gold(), x, 0, z));
      }
      neo.add(box(1.5, 0.2, 1.12, mat(0xd2d6da, { metal: 0.95, roughness: 0.28 }), 0, 0.08, 0));
      const tex = texture("neo6m_lata", 1.5, 1.12, (c, aX, aY, u) => {
        annotate(c, "u-blox", aX(-0.32), aY(-0.36), u * 0.17, { color: "#3a3f45", weight: 800 });
        annotate(c, "NEO-6M-0-001", aX(-0.18), aY(-0.12), u * 0.11, { color: "#3a3f45", weight: 600 });
        annotate(c, "2546  1A  80412", aX(-0.2), aY(0.08), u * 0.08, { color: "#4a5056" });
        annotate(c, "CE  ⚠ ROHS", aX(-0.25), aY(0.3), u * 0.08, { color: "#4a5056" });
        // QR code (fixed drawing, not generated at random on each load)
        const side = 0.34, cell = side / 11, x0 = 0.3, y0 = -0.17;
        c.fillStyle = "#30353a";
        for (let i = 0; i < 11; i++) for (let j = 0; j < 11; j++) {
          const corner = (i < 3 && j < 3) || (i > 7 && j < 3) || (i < 3 && j > 7);
          if (corner ? !(i % 2 === 1 && j % 2 === 1 && i < 3 && j < 3) : ((i * 7 + j * 13 + i * j) % 3 === 0))
            c.fillRect(aX(x0 + i * cell), aY(y0 + j * cell), u * cell * 0.95, u * cell * 0.95);
        }
        c.beginPath(); c.arc(aX(0.62), aY(0.44), u * 0.04, 0, Math.PI * 2); c.fill();   // pin 1 mark
      }, 260);
      neo.add(decal(tex, 1.5, 1.12, 0.28, 0, 0, { brightness: true }));
      neo.position.set(0, G, -0.35);
      portion("NEO-6M u-blox module (GPS chip)", neo);
      // ML414 backup cell (keeps the satellites to start up in seconds)
      const battery_cell = new THREE.Group();
      battery_cell.add(cylinder(0.24, 0.14, mat(0xc9ced3, { metal: 0.9, roughness: 0.3 }), 0, 0.03, 0, 28));
      battery_cell.add(cylinder(0.17, 0.01, mat(0x9aa1a8, { metal: 0.9, roughness: 0.4 }), 0, 0.17, 0, 28));
      battery_cell.add(box(0.12, 0.03, 0.5, M.tin(), 0, 0, 0));
      battery_cell.position.set(0.78, G, 0.78);
      portion("ML414 battery", battery_cell);
      // EEPROM, regulator, PPS LED and small components
      const eeprom = chipSMD(g, 0.5, 0.38, -0.62, 0.78, G, { caption: "24C32", legs: false });   // SOIC-8
      for (let i = 0; i < 4; i++) for (const z of [-1, 1]) eeprom.add(box(0.05, 0.03, 0.12, M.tin(), -0.19 + i * 0.127, 0, z * 0.24));
      const reg = chipSMD(g, 0.3, 0.17, -0.05, 0.78, G, { caption: "", legs: false });           // SOT-23-5
      for (const [x, z] of [[-0.1, -1], [0, -1], [0.1, -1], [-0.1, 1], [0.1, 1]]) reg.add(box(0.04, 0.03, 0.08, M.tin(), x, 0, z * 0.12));
      smd(g, 0.25, 1.15, G, { kind: "led", color: 0xff2a2a });
      smd(g, -0.25, 1.15, G, { kind: "r" });
      smd(g, -0.05, 0.45 + 0.08, G, { kind: "c" }); smd(g, 0.45, 0.5, G, { kind: "c", turn: Math.PI / 2 });
      smd(g, -0.95, 0.3, G, { kind: "c", turn: Math.PI / 2 }); smd(g, 0.95, 0.3, G, { kind: "r", turn: Math.PI / 2 });
      // Gold U.FL (IPEX) connector
      const ufl = new THREE.Group();
      ufl.add(box(0.3, 0.06, 0.3, M.gold(), 0, 0, 0));
      ufl.add(cylinder(0.1, 0.1, M.gold(), 0, 0.06, 0, 20));
      ufl.add(cylinder(0.03, 0.12, M.tin(), 0, 0.06, 0, 8));
      ufl.position.set(0.35, G, -1.45);
      portion("U.FL antenna connector", ufl);
      // Ceramic patch antenna, off the board
      const ant = new THREE.Group();
      ant.add(box(2.5, 0.4, 2.5, mat(0xc9b48a, { roughness: 0.75 }), 0, 0, 0));
      const shape = new THREE.Shape();
      const a = 1.0, ch = 0.22;                      // square electrode with two chamfered corners
      shape.moveTo(-a + ch, -a); shape.lineTo(a, -a); shape.lineTo(a, a - ch); shape.lineTo(a - ch, a);
      shape.lineTo(-a, a); shape.lineTo(-a, -a + ch); shape.closePath();
      const electrode = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth: 0.02, bevelEnabled: false }),
        mat(0xdfe3e6, { metal: 0.95, roughness: 0.25 }));
      electrode.rotation.x = -Math.PI / 2;
      electrode.position.y = 0.4;
      ant.add(electrode);
      ant.add(cylinder(0.07, 0.05, M.tin(), 0.28, 0.42, 0.28, 14));      // feed point
      ant.add(box(2.45, 0.02, 2.45, mat(0xf2f2f2, { roughness: 0.9 }), 0, -0.02, 0));   // adhesive tape
      ant.position.set(-3.1, 0, -0.6);
      portion("ceramic patch antenna", ant);
      // 1.13 mm coax cable from the antenna to the U.FL
      const curve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(-3.1 + 0.28, 0.45, -0.6 + 0.28), new THREE.Vector3(-2.2, 0.9, -1.4),
        new THREE.Vector3(-0.4, 0.9, -2.3), new THREE.Vector3(0.35, G + 0.45, -1.75), new THREE.Vector3(0.35, G + 0.18, -1.45)]);
      const wire = new THREE.Mesh(new THREE.TubeGeometry(curve, 60, 0.035, 8), mat(0x2a2a2c, { roughness: 0.6 }));
      portion("coaxial antenna cable", wire);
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
  };
}
