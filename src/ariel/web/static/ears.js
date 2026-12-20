// Ariel's ears in the browser: push-to-talk. Hold → the microphone records (and a live level feeds the
// particle ring); release → the recording goes to /api/hear (ElevenLabs Scribe, key on the server) and
// comes back as text. The microphone is released after every recording, so it is only on while held.
// Needs HTTPS (https://ariel.sol.lan): browsers refuse the microphone on plain http.
(function () {
  const MIN_MS = 350;         // shorter is an accidental tap
  const MAX_MS = 60_000;      // one minute per press
  const TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];

  class Ears {
    constructor() { this.stream = null; this.recorder = null; this.analyser = null; this.timer = 0; }
    get supported() { return Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder && isSecureContext); }
    get listening() { return Boolean(this.recorder); }

    async start(ctx) {
      if (this.recorder) return;
      if (!this.supported) throw new Error(isSecureContext ? "This browser can't record audio."
        : "The microphone needs https: open https://ariel.sol.lan.");
      this.stream = await navigator.mediaDevices.getUserMedia(
        { audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      if (ctx) {  // level for the ring; not connected to the speakers
        this.analyser = ctx.createAnalyser();
        this.analyser.fftSize = 256;
        this.analyser.smoothingTimeConstant = 0.6;
        ctx.createMediaStreamSource(this.stream).connect(this.analyser);
      }
      const mimeType = TYPES.find((t) => MediaRecorder.isTypeSupported(t)) || "";
      this.recorder = new MediaRecorder(this.stream, mimeType ? { mimeType } : undefined);
      this.chunks = [];
      this.recorder.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
      this.started = performance.now();
      this.recorder.start();
      this.timer = setTimeout(() => this.onlimit && this.onlimit(), MAX_MS);
    }

    // Stop recording; resolves to {text, language}, or null for a tap too short to be speech.
    async stop() {
      if (!this.recorder) return null;
      clearTimeout(this.timer);
      const rec = this.recorder, ms = performance.now() - this.started;
      const done = new Promise((r) => (rec.onstop = r));
      rec.stop();
      await done;
      this.release();
      if (ms < MIN_MS) return null;
      const blob = new Blob(this.chunks, { type: rec.mimeType || "audio/webm" });
      const r = await fetch("/api/hear", { method: "POST", headers: { "Content-Type": blob.type }, body: blob });
      if (r.status === 401) { location.href = "/"; return null; }
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "hearing HTTP " + r.status);
      return r.json();
    }

    cancel() { if (this.recorder) { clearTimeout(this.timer); try { this.recorder.stop(); } catch {} this.release(); } }

    release() {
      this.recorder = null;
      this.analyser = null;
      for (const t of this.stream?.getTracks() || []) t.stop();
      this.stream = null;
    }

    // 0..1 per band while recording, for the ring; null otherwise.
    levels(bands) {
      if (!this.analyser) return null;
      const data = new Uint8Array(this.analyser.frequencyBinCount);
      this.analyser.getByteFrequencyData(data);
      const useful = Math.floor(data.length * 0.6);
      return Array.from({ length: bands }, (_, i) => data[Math.floor((i / bands) * useful)] / 255);
    }
  }
  window.ArielEars = new Ears();
})();
