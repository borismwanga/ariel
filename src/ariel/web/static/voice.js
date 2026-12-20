// Ariel's voice in the browser: sentences go to /api/speak (her ElevenLabs voice, key on the server) as
// she writes, are fetched ahead while the previous one plays, and play in order through Web Audio. An
// analyser exposes the live level for the particle ring (orb.js). On/off is per browser (/voice, /silence).
(function () {
  const KEY = "ariel.voice";
  const stored = () => { try { return localStorage.getItem(KEY) === "on"; } catch { return false; } };

  class Voice {
    constructor() {
      this.enabled = stored();
      this.ctx = null; this.analyser = null;
      this.queue = [];          // promises of decoded AudioBuffers, in order
      this.source = null; this.playing = false;
      this.previous = "";       // the sentence before, sent along so intonation flows
      this.generation = 0;      // bumps on stop(): late fetches from a stopped reply are dropped
      this.split = ArielSpeech.splitter();
      this.onstate = () => {};  // "speaking" | "idle"
      this.onerror = () => {};
      this.onsentence = () => {};  // (text, seconds) as each sentence starts playing: captions follow her voice
    }
    setEnabled(on) {
      this.enabled = on;
      try { localStorage.setItem(KEY, on ? "on" : "off"); } catch {}
      if (!on) this.stop();
    }
    // Call from a click or key press: browsers only allow audio to start after a user gesture.
    unlock() {
      if (!this.ctx) {
        this.ctx = new (window.AudioContext || window.webkitAudioContext)();
        this.analyser = this.ctx.createAnalyser();
        this.analyser.fftSize = 256;
        this.analyser.smoothingTimeConstant = 0.7;
        this.analyser.connect(this.ctx.destination);
      }
      if (this.ctx.state === "suspended") this.ctx.resume();
    }
    begin() { this.split = ArielSpeech.splitter(); this.previous = ""; }
    feed(delta) { if (this.enabled) for (const s of this.split.feed(delta)) this.say(s); }
    end() { if (this.enabled) for (const s of this.split.flush()) this.say(s); }

    say(sentence) {
      if (!this.ctx) this.unlock();
      const gen = this.generation, previous = this.previous;
      this.previous = sentence;
      const audio = fetch("/api/speak", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: sentence, previous }),
      }).then(async (r) => {
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "voice HTTP " + r.status);
        return this.ctx.decodeAudioData(await r.arrayBuffer());
      });
      this.queue.push({ gen, audio, text: sentence });
      if (!this.playing) this.next();
    }
    async next() {
      const item = this.queue.shift();
      if (!item) { this.playing = false; this.onstate("idle"); return; }
      this.playing = true;
      let buffer;
      try { buffer = await item.audio; } catch (e) {
        if (item.gen === this.generation) { this.onerror(e.message); this.stop(); }
        return;
      }
      if (item.gen !== this.generation) return;  // stopped meanwhile: the new reply runs its own loop
      this.onstate("speaking");
      const src = this.ctx.createBufferSource();
      src.buffer = buffer;
      src.connect(this.analyser);
      src.onended = () => { if (this.source === src) { this.source = null; this.next(); } };
      this.source = src;
      src.start();
      this.onsentence(item.text, buffer.duration);
    }
    stop() {
      this.generation++;
      this.queue = [];
      if (this.source) { const s = this.source; this.source = null; try { s.stop(); } catch {} }
      this.playing = false;
      this.onstate("idle");
    }
    // 0..1 loudness per band, for the particles; null when silent.
    levels(bands) {
      if (!this.analyser || !this.source) return null;
      const data = new Uint8Array(this.analyser.frequencyBinCount);
      this.analyser.getByteFrequencyData(data);
      const useful = Math.floor(data.length * 0.6);  // speech lives in the lower bins
      return Array.from({ length: bands }, (_, i) => data[Math.floor((i / bands) * useful)] / 255);
    }
  }
  window.ArielVoice = new Voice();
})();
