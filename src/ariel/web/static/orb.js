// Ariel's Uranus (OrreryOS): the planet and its rings in real 3D perspective, drawn like the OrreryOS Engine
// (hidden-line: the far side of the planet's grid is not drawn, the planet hides the ring behind it, the ring
// crosses in front of it). Plain canvas, no libraries.
//   the planet  a sphere with latitude and longitude lines around its pole, which is the rings' axis
//   the rings   Uranus's ten narrow main rings (6, 5, 4, α, β, η, γ, δ, λ, ε) at their real radii relative to the
//               planet (1.64–2.00 planet radii): hairlines at rest, ε the brightest, with fine dust on them that
//               turns while she thinks and that the voice blows outward
//   Ariel       a small moon on her orbit (brought in closer than her real 7.5 radii so she fits)
// Motion follows the design rule "nothing loops unless it's data":
//   idle      still; drawn once
//   thinking  the rings turn (inner ones faster, as orbits do), the planet spins, Ariel moves along her orbit
//   speaking  her real voice pushes the ring points outward, band by band, in the accent colour
//   listening Boris's voice (the microphone) moves them, in the key colour
// The levels move smoothly: each frame eases toward the sound and back to rest. prefers-reduced-motion: the still
// planet; the page writes the state out.
(function () {
  // ring radius (planet radii) and how many points it gets (ε is the widest and brightest)
  const RINGS = [[1.637, 60, 0.18], [1.652, 60, 0.18], [1.666, 70, 0.2], [1.750, 110, 0.28], [1.786, 120, 0.3],
                 [1.834, 80, 0.2], [1.863, 120, 0.3], [1.900, 140, 0.34], [1.958, 80, 0.2], [2.000, 420, 0.7]];
  const MOON = { r: 2.45, size: 0.07, a: 5.6 };   // a: where she sits at rest (lower right of the rings)
  const D = 11;                         // camera distance (planet radii)

  function cssVar(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function rgba(hex, a) {
    const h = (hex || "#FFFFFF").replace("#", "");
    const n = parseInt(h.length === 3 ? h.replace(/./g, "$&$&") : h, 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${Math.max(0, Math.min(1, a))})`;
  }
  const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
  const scale = (a, k) => [a[0] * k, a[1] * k, a[2] * k];

  class Orb {
    constructor(canvas, levels) {
      this.canvas = canvas; this.levels = levels;  // levels(bands) → [0..1] | null
      this.state = "idle"; this.raf = 0;
      this.t = 0;                                  // thinking time: ring and planet rotation
      this.energy = 0;                             // eased overall loudness, for the planet's glow
      this.still = matchMedia("(prefers-reduced-motion: reduce)").matches;
      let seed = 7;                                // fixed seed: the rings look the same every time
      const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
      this.points = [];
      for (const [r, n] of RINGS) {
        const eps = r === 2.0;
        for (let i = 0; i < n; i++) {
          this.points.push({
            a: rand() * Math.PI * 2,
            r: r + (rand() - 0.5) * (eps ? 0.012 : 0.004),   // the rings are thin: ε ~100 km on a 25,559 km planet
            o: (eps ? 0.35 : 0.18) + rand() * 0.3,
            k: rand() * Math.PI * 2,                          // phase of the out-of-plane lift
            d: 0,                                             // eased displacement from the voice
          });
        }
      }
      new ResizeObserver(() => this.resize()).observe(canvas);
      new MutationObserver(() => this.draw()).observe(document.documentElement,
        { attributes: true, attributeFilter: ["data-palette", "data-mode"] });
      matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => this.draw());   // light mode
    }

    resize() {
      const dpr = devicePixelRatio || 1, { width, height } = this.canvas.getBoundingClientRect();
      this.canvas.width = Math.round(width * dpr); this.canvas.height = Math.round(height * dpr);
      this.draw();
    }

    set(state) {
      if (state === this.state) return;
      this.state = state;
      if (this.still) { for (const p of this.points) p.d = 0; this.energy = 0; this.draw(); return; }
      if (!this.raf) this.loop();   // at idle the loop eases everything back to rest, then stops
    }

    loop() {
      this.raf = requestAnimationFrame(() => {
        this.raf = 0;
        if (this.state === "thinking") this.t += 1 / 60;
        const loud = this.state === "speaking" || this.state === "listening";
        const lv = loud ? this.levels(64) : null;
        let moving = false, sum = 0;
        for (const p of this.points) {
          const a = ((p.a % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2);
          const band = lv ? lv[Math.floor(a / (Math.PI * 2) * lv.length) % lv.length] : 0;
          p.d += (band * band * 0.42 - p.d) * 0.22;   // ease toward the sound, back to rest when it stops
          if (p.d > 0.002) moving = true;
          sum += band;
        }
        this.energy += ((lv ? sum / this.points.length : 0) - this.energy) * 0.12;
        this.draw();
        if (this.state !== "idle" || moving || this.energy > 0.003) this.loop();
      });
    }

    // the ring plane: seen at an angle and tilted on screen (steeper on a tall screen, like the icon)
    frame(w, h) {
      const tall = h > w * 1.15;
      const incl = 1.2, tilt = tall ? -1.08 : -0.42;   // radians: 69° from face-on; -62° or -24° on screen
      const ci = Math.cos(incl), si = Math.sin(incl), ct = Math.cos(tilt), st = Math.sin(tilt);
      const rot = (v) => {                              // about X (inclination), then about the view axis (tilt)
        const y = v[1] * ci - v[2] * si, z = v[1] * si + v[2] * ci;
        return [v[0] * ct - y * st, v[0] * st + y * ct, z];
      };
      return { u: rot([1, 0, 0]), v: rot([0, 1, 0]), n: rot([0, 0, 1]) };
    }

    draw() {
      const c = this.canvas, g = c.getContext("2d"), w = c.width, h = c.height;
      if (!w || !h) return;
      g.clearRect(0, 0, w, h);
      const dpr = devicePixelRatio || 1;
      const tall = h > w * 1.15;
      // pixels per planet radius: by the width (so it keeps its size when captions take space), within the height
      const S = tall ? Math.min(w * 1.1 / 4.8, h * 0.26) : Math.min(w, h * 1.75) / 4.8;
      const cx = w / 2, cy = h / 2, f = S * D;
      const P = (p) => { const k = f / (D - p[2]); return [cx + p[0] * k, cy - p[1] * k, k]; };
      const { u, v, n } = this.frame(w, h);
      const bg = cssVar("--o-bg") || "#0A0A0A", orbit = cssVar("--o-orbit") || "#FFFFFF";
      const voiceCol = this.state === "speaking" ? cssVar("--o-accent") : this.state === "listening" ? cssVar("--o-key") : orbit;
      const limb = f / Math.sqrt(D * D - 1);           // the sphere's outline seen from the camera

      // ring points, split into behind the planet and in front of it
      const back = [], front = [], spin = this.t;
      for (const p of this.points) {
        const a = p.a + spin * 0.9 * Math.pow(p.r / 1.637, -1.5);   // Kepler: inner rings turn faster
        const rr = p.r + p.d;
        const lift = p.d * 0.18 * Math.sin(p.k + a * 3);            // the voice lifts points off the plane a little
        const q = add(add(scale(u, Math.cos(a) * rr), v, Math.sin(a) * rr), n, lift);
        (q[2] < 0 ? back : front).push([P(q), p, q[2]]);
      }
      const dot = (list) => {
        for (const [[x, y, k], p, z] of list) {
          if (z < 0 && Math.hypot(x - cx, y - cy) < limb) continue;  // hidden by the planet
          const depth = 0.72 + 0.28 * (z + 2.2) / 4.4;               // farther is dimmer
          g.fillStyle = rgba(p.d > 0.015 ? voiceCol : orbit, (p.o + p.d * 2.2) * depth);
          const sz = Math.max(1, dpr * (0.7 + p.d * 2.4) * k / f * D);
          g.fillRect(x - sz / 2, y - sz / 2, sz, sz);
        }
      };
      // the rings themselves: hairlines, split where the planet hides them
      const ringLine = (wantFront) => {
        for (const [r, , alpha] of RINGS) {
          g.strokeStyle = rgba(orbit, alpha * (wantFront ? 1 : 0.8));
          g.lineWidth = Math.max(1, dpr * (r === 2.0 ? 1.1 : 0.6));
          g.beginPath();
          let open = false;
          for (let i = 0; i <= 240; i++) {
            const a = i / 240 * Math.PI * 2;
            const q = add(scale(u, Math.cos(a) * r), v, Math.sin(a) * r);
            const [x, y] = P(q);
            const hidden = q[2] < 0 && Math.hypot(x - cx, y - cy) < limb;
            if ((q[2] >= 0) !== wantFront || hidden) { open = false; continue; }
            if (open) g.lineTo(x, y); else { g.moveTo(x, y); open = true; }
          }
          g.stroke();
        }
      };
      ringLine(false);
      dot(back);

      // the planet: the ground colour first (it hides what's behind), then the grid's near side, then the limb
      g.fillStyle = bg; g.beginPath(); g.arc(cx, cy, limb, 0, Math.PI * 2); g.fill();
      const glow = Math.min(1, this.energy * 6);
      g.lineWidth = Math.max(1, dpr * 0.8);
      const line = (pts) => {
        let open = false;
        g.beginPath();
        for (const q of pts) {
          if (q[2] <= 0.02) { open = false; continue; }               // far side: hidden line
          const [x, y] = P(q);
          if (open) g.lineTo(x, y); else { g.moveTo(x, y); open = true; }
        }
        g.stroke();
      };
      const sphere = (lat, lon) => add(add(scale(u, Math.cos(lat) * Math.cos(lon)), v, Math.cos(lat) * Math.sin(lon)), n, Math.sin(lat));
      g.strokeStyle = rgba(orbit, 0.16 + glow * 0.2);
      for (let la = -60; la <= 60; la += 30) {                         // latitudes (the equator is the rings' plane)
        const lat = la * Math.PI / 180;
        line(Array.from({ length: 97 }, (_, i) => sphere(lat, i / 96 * Math.PI * 2)));
      }
      for (let m = 0; m < 12; m++) {                                    // meridians, turning with the planet
        const lon = m / 12 * Math.PI * 2 + spin * 0.35;
        line(Array.from({ length: 49 }, (_, i) => sphere(-Math.PI / 2 + i / 48 * Math.PI, lon)));
      }
      g.strokeStyle = rgba(orbit, 0.6 + glow * 0.35);
      g.beginPath(); g.arc(cx, cy, limb, 0, Math.PI * 2); g.stroke();
      // the pole the rings turn around (Uranus lies on its side)
      const pole = sphere(Math.PI / 2, 0);
      if (pole[2] > 0) { const [x, y] = P(pole); g.fillStyle = rgba(orbit, 0.7); g.fillRect(x - dpr, y - dpr, 2 * dpr, 2 * dpr); }

      ringLine(true);
      dot(front);

      // Ariel on her orbit, in the rings' plane, in the accent: she is the one talking
      const ma = MOON.a + spin * 0.18;
      const m = scale(add(scale(u, Math.cos(ma)), v, Math.sin(ma)), MOON.r);
      const [mx, my, mk] = P(m);
      if (!(m[2] < 0 && Math.hypot(mx - cx, my - cy) < limb)) {
        g.strokeStyle = rgba(cssVar("--o-accent") || orbit, 0.9);
        g.lineWidth = Math.max(1, dpr);
        g.beginPath(); g.arc(mx, my, Math.max(2 * dpr, MOON.size * mk), 0, Math.PI * 2); g.stroke();
      }
    }
  }
  window.ArielOrb = Orb;
})();
