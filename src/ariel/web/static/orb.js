// Ariel's particle ring (OrreryOS): a ring of fine points around a small Uranus, tilted like her icon.
// Motion follows the design rule "nothing loops unless it's data":
//   idle      still; drawn once
//   thinking  the particles drift along the orbit (orbit motion is allowed)
//   speaking  her real voice pushes them outward, band by band, in the accent colour
//   listening Boris's voice (the microphone, while push-to-talk is held) moves them, in the key colour
// prefers-reduced-motion: always the still ring; the state is written out by the page.
(function () {
  const N = 1100, TILT = -0.38;  // ring tilt in radians, as in icon.svg

  function cssVar(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function rgba(hex, a) {
    const h = hex.replace("#", "");
    const n = parseInt(h.length === 3 ? h.replace(/./g, "$&$&") : h, 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  }

  class Orb {
    constructor(canvas, levels) {
      this.canvas = canvas; this.levels = levels;  // levels(bands) → [0..1] | null
      this.state = "idle"; this.phase = 0; this.raf = 0;
      this.still = matchMedia("(prefers-reduced-motion: reduce)").matches;
      let seed = 7;  // fixed seed: the ring looks the same every time
      const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
      this.points = Array.from({ length: N }, () => ({
        a: rand() * Math.PI * 2, r: 0.86 + rand() * 0.28, s: 0.5 + rand() * 0.9, d: 0, o: 0.25 + rand() * 0.6,
      }));
      new ResizeObserver(() => this.resize()).observe(canvas);
      new MutationObserver(() => this.draw()).observe(document.documentElement,
        { attributes: true, attributeFilter: ["data-palette"] });
    }
    resize() {
      const dpr = devicePixelRatio || 1, { width, height } = this.canvas.getBoundingClientRect();
      this.canvas.width = Math.round(width * dpr); this.canvas.height = Math.round(height * dpr);
      this.draw();
    }
    set(state) {
      if (state === this.state) return;
      this.state = state;
      if (this.still || state === "idle") {
        cancelAnimationFrame(this.raf); this.raf = 0;
        for (const p of this.points) p.d = 0;
        this.draw();
      } else if (!this.raf) this.loop();
    }
    loop() {
      this.raf = requestAnimationFrame(() => {
        if (this.state === "thinking") this.phase += 0.0025;
        const lv = this.state === "speaking" || this.state === "listening" ? this.levels(48) : null;
        for (const p of this.points) {
          const band = lv ? lv[Math.floor((((p.a % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2)) / (Math.PI * 2) * lv.length) % lv.length] : 0;
          p.d += (band * band * 0.55 - p.d) * 0.25;  // ease toward the sound, back to rest when it stops
        }
        this.draw();
        this.raf = 0;
        if (this.state !== "idle") this.loop();
      });
    }
    draw() {
      const c = this.canvas, g = c.getContext("2d"), w = c.width, h = c.height;
      if (!w || !h) return;
      g.clearRect(0, 0, w, h);
      const R = Math.min(w, h) * 0.36, cx = w / 2, cy = h / 2;
      const orbit = cssVar("--o-orbit") || "#FFFFFF";
      const moved = this.state === "speaking" ? cssVar("--o-accent") || "#FFFFFF"
        : this.state === "listening" ? cssVar("--o-key") || "#AAAAAA" : orbit;
      const speaking = this.state === "speaking" || this.state === "listening";
      const dot = Math.max(1, (devicePixelRatio || 1) * 0.9);
      for (const p of this.points) {
        const a = p.a + this.phase * p.s, r = R * (p.r + p.d);
        // a flattened ellipse (the ring seen at an angle), then tilted
        const x = Math.cos(a) * r, y = Math.sin(a) * r * 0.34;
        const X = cx + x * Math.cos(TILT) - y * Math.sin(TILT), Y = cy + x * Math.sin(TILT) + y * Math.cos(TILT);
        g.fillStyle = rgba(speaking && p.d > 0.02 ? moved : orbit, Math.min(1, p.o + p.d * 2));
        g.fillRect(X, Y, dot, dot);
      }
      // Uranus: a hairline circle at the centre
      g.strokeStyle = rgba(orbit, 0.55); g.lineWidth = dot;
      g.beginPath(); g.arc(cx, cy, R * 0.22, 0, Math.PI * 2); g.stroke();
    }
  }
  window.ArielOrb = Orb;
})();
