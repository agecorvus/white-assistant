# Changelog

## Unreleased

- Fixed: hand gestures and object vision did not start (a wrong MediaPipe name, and the security header blocked WebAssembly).
- The panel JavaScript is split by topic: `js/app/`, `js/orb/`, `js/workshop/bench/` and the 3D models in `js/workshop/models/` and `js/workshop/kit/`. The styles are in `panel/css/`.
- Fixed syntax errors and lost lines in the web panel (voice, orb and workshop bar) left by the translation; the panel loads again.
- Screenshots in the README. Fixed how a part's voltages and a single action are written.
- The web server is split by topic: `main.py` only builds the app, `startup.py` starts White and `routes/` has the API.
- The core, the fleet, the orchestrator, the validator, the parts catalogue and the workshop tools are split by topic.
- Guides for agents, voice, workshop, mobile, desktop, security, robustness and scripts.
- Web panel, desktop app, voice satellite and screen watcher translated to English.
- Fixed script paths shown in the brain's messages.
- 3D library: `library3d/` with a starter set of 39 models, a downloader for the complete library and its licences.
- The status agent is now a package split by topic, and all the server agents are in English.
- First public version of White Assistant: brain, web panel, workshop, agents, desktop app and scripts.
- All settings that depend on a particular home moved to `.env`.
- Maintenance scripts work on any Docker host; TrueNAS is optional.
