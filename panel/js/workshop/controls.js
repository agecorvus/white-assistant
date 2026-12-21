// Turns the mouse into abstract workshop events.
//
// The same events come from the hands (MediaPipe) through the server camera,
// so the workshop neither knows nor cares where they come from:
//   grab    {x, y}        left button pressed
//   move    {x, y}        dragging
//   drop    {x, y}        button released
//   rotate  {angle}       Shift + wheel, or the Q / E keys
//   scale_by {factor}     Ctrl + wheel, or the + / − keys
//   point_at {x, y}       the pointer hovers (not pressed)
// x and y are normalised from 0 to 1 over the canvas.

export class ControlsMouse extends EventTarget {
  constructor(canvas) {
    super();
    this.canvas = canvas;
    this.pressed = false;

    const norm = (e) => {
      const r = canvas.getBoundingClientRect();
      return { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height };
    };

    // Touch gestures: pinch (size of the chosen part, or zoom) and double tap.
    const fingers = new Map();
    let distance = 0, lastTap = 0, lastX = 0, lastY = 0;
    const separation = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
    canvas.style.touchAction = "none";
    canvas.addEventListener("pointerdown", (e) => {
      if (e.pointerType !== "touch") return;
      fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (fingers.size === 2) {
        if (this.pressed) { this.pressed = false; this.emit("drop", norm(e)); }
        distance = separation();
      } else if (fingers.size === 1) {
        const now = performance.now();
        if (now - lastTap < 320 && Math.hypot(e.clientX - lastX, e.clientY - lastY) < 30) this.emit("double", norm(e));
        lastTap = now; lastX = e.clientX; lastY = e.clientY;
      }
    }, true);
    canvas.addEventListener("pointermove", (e) => {
      if (!fingers.has(e.pointerId)) return;
      fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (fingers.size === 2) {
        const d = separation();
        if (distance > 0) this.emit("pinch", { factor: d / distance });
        distance = d;
      }
    }, true);
    const lift = (e) => { fingers.delete(e.pointerId); distance = 0; };
    canvas.addEventListener("pointerup", lift, true);
    canvas.addEventListener("pointercancel", lift, true);

    canvas.addEventListener("pointerdown", (e) => {
      if (fingers.size > 1) return;
      if (e.button !== 0 || e.altKey) return; // Alt/right = camera
      this.pressed = true;
      canvas.setPointerCapture(e.pointerId);
      this.emit("grab", norm(e));
    });
    canvas.addEventListener("pointermove", (e) => {
      if (fingers.size > 1) return;
      this.emit(this.pressed ? "move" : "point_at", norm(e));
    });
    canvas.addEventListener("pointerup", (e) => {
      if (!this.pressed) return;
      this.pressed = false;
      this.emit("drop", norm(e));
    });
    canvas.addEventListener("wheel", (e) => {
      if (e.shiftKey) { e.preventDefault(); this.emit("rotate", { angle: Math.sign(e.deltaY || e.deltaX) * 0.26 }); }
      else if (e.ctrlKey) { e.preventDefault(); this.emit("scale_by", { factor: e.deltaY < 0 ? 1.08 : 1 / 1.08 }); }
    }, { passive: false });

    window.addEventListener("keydown", (e) => {
      if (e.target instanceof HTMLInputElement) return;
      const keycaps = { q: ["rotate", { angle: -0.26 }], e: ["rotate", { angle: 0.26 }],
        "+": ["scale_by", { factor: 1.08 }], "-": ["scale_by", { factor: 1 / 1.08 }] };
      const t = keycaps[e.key.toLowerCase()];
      if (t && canvas.offsetParent) this.emit(...t);
    });
  }

  emit(event, data) {
    this.dispatchEvent(new CustomEvent("event", { detail: { event, ...data } }));
  }
}
