// Extended catalogue: sound.

import * as THREE from "../../../vendor/three.module.min.js";
import {
  THICKNESS_PCB as G, M, box, chipSMD, cylinder, electrolytic, mat,
} from "../util3d.js";
import {
  METAL, BLUE_TRIMMER,
} from "./shapes.js";

export function sound({ seal, baseModule }) {
  return {
    // ---------- sound ----------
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
  };
}
