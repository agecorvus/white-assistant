// 3D models of the parts of the extended catalogue (extended_parts.py).
//
// Same contract as MODULES in models3d.js: each function receives (model, group),
// adds the meshes and returns the height where the wire hooks on. The catalogue
// pins are not moved (the simulator uses them).
//
// Receives the module helpers from models3d.js (board with header,
// silkscreen, small sensor...) so as not to import them in a circle.

import { components } from "./kit/components.js";
import { sensors } from "./kit/sensors.js";
import { actuators } from "./kit/actuators.js";
import { screens } from "./kit/screens.js";
import { sound } from "./kit/sound.js";
import { radio } from "./kit/radio.js";
import { flight } from "./kit/flight.js";
import { THICKNESS_PCB as G, decal, annotate } from "./util3d.js";

export function partsKit({ baseModule, silkscreenModule, sensorSmall, MODULES }) {
  const seal = (model, g, caption, color = model.color) => {
    const [w, , d] = model.size;
    g.add(decal(silkscreenModule(model, color, caption
      ? (c, aX, aY, u) => annotate(c, caption, aX(0), aY(-d / 2 + 0.22), Math.min(u * 0.16, (w * u * 0.9) / Math.max(5, caption.length * 0.62)), { weight: 800 })
      : null), w, d, G));
  };
  const small = (caption, side = 0.3) => (model, g) => sensorSmall(model, g, caption, side);

  const ctx = { seal, small, sensorSmall, baseModule, silkscreenModule, MODULES };
  return Object.assign({}, components(ctx), sensors(ctx), actuators(ctx), screens(ctx), sound(ctx), radio(ctx), flight(ctx));
}
