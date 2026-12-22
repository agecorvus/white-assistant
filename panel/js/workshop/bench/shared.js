// Constants and helpers of the workshop, used by several of its parts.
import * as THREE from "../../../vendor/three.module.min.js";

export const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// Wire colours as in real life: red to power, black to GND and
// the rest, a different one each time to tell the signals apart.
export const COLORS_SIGNAL = ["#ffd23f", "#3ddc84", "#2f8bff", "#ff8c1a", "#b06bff", "#ffffff", "#f2f2f2"];
export const HEIGHT_TIP = 0.55; // dupont connector at each end of the wire
export const geoTip = new THREE.BoxGeometry(0.24, HEIGHT_TIP, 0.24);
export const matTip = new THREE.MeshStandardMaterial({ color: 0x18181a, roughness: 0.6 });
