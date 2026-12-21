# Third-party files

The panel has no build step, so the libraries it uses are stored here unmodified, except where noted.

| Files | Project | Licence |
|---|---|---|
| `three.module.min.js`, `addons/loaders`, `addons/utils` | [three.js](https://threejs.org) 0.170.0 | MIT (`three-LICENSE.txt`) |
| `addons/libs/chevrotain.module.min.js` | [Chevrotain](https://chevrotain.io) (used by VRMLLoader) | Apache-2.0 (`mediapipe/LICENSE`) |
| `mediapipe/` | [MediaPipe Tasks Vision](https://github.com/google-ai-edge/mediapipe) and its models `hand_landmarker` and `efficientdet_lite0`, by Google | Apache-2.0 (`mediapipe/LICENSE`) |

Only change: the three.js addons import `../../three.module.min.js` instead of `three`.
