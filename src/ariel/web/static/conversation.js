// Conversation mode: hands-free. The microphone streams to ElevenLabs Scribe realtime (scribe_v3_live) as
// 16 kHz PCM; Scribe decides when Boris has finished a turn (turn prediction) and sends the text. The
// browser connects with a single-use token from /api/hear/live, so the API key never leaves Uranus.
// All streamed audio is billed: the mode switches itself off after QUIET_MS without a turn.
(function () {
  const RATE = 16000, CHUNK = 1600;          // 100 ms per message
  const QUIET_MS = 3 * 60_000;
  const TAP = `class Tap extends AudioWorkletProcessor {
    process(inputs) { const ch = inputs[0] && inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; }
  } registerProcessor("ariel-tap", Tap);`;

  function pcm16(floats) {
    const out = new Int16Array(floats.length);
    for (let i = 0; i < floats.length; i++) out[i] = Math.max(-1, Math.min(1, floats[i])) * 0x7fff;
    return out;
  }
  function base64(int16) {
    const bytes = new Uint8Array(int16.buffer);
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }

  class Conversation {
    constructor() {
      this.active = false; this.ws = null; this.stream = null; this.analyser = null;
      this.pending = []; this.carry = 0; this.quietTimer = 0;
      this.onpartial = () => {}; this.onturn = () => {}; this.onstatus = () => {}; this.onerror = () => {};
    }
    get supported() { return Boolean(navigator.mediaDevices?.getUserMedia && window.AudioWorkletNode && isSecureContext); }

    async start(ctx) {
      if (this.active) return;
      if (!this.supported) throw new Error(isSecureContext ? "This browser can't stream audio."
        : "Conversation mode needs https: open https://ariel.sol.lan/voice.");
      this.ctx = ctx; this.active = true;
      try {
        this.stream = await navigator.mediaDevices.getUserMedia(
          { audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
        if (!ctx.arielTap) {  // a processor name can be registered only once per audio context
          await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([TAP], { type: "application/javascript" })));
          ctx.arielTap = true;
        }
        const src = ctx.createMediaStreamSource(this.stream);
        this.analyser = ctx.createAnalyser(); this.analyser.fftSize = 256; this.analyser.smoothingTimeConstant = 0.6;
        this.tap = new AudioWorkletNode(ctx, "ariel-tap");
        const mute = ctx.createGain(); mute.gain.value = 0;  // keeps the tap running; nothing reaches the speakers
        src.connect(this.analyser); src.connect(this.tap); this.tap.connect(mute); mute.connect(ctx.destination);
        this.tap.port.onmessage = (e) => this.capture(e.data);
        await this.connect();
        this.quiet();
      } catch (e) { this.stop(); throw e; }
    }

    async connect() {
      const r = await fetch("/api/hear/live", { method: "POST" });
      if (r.status === 401) { location.href = "/"; return; }
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "live HTTP " + r.status);
      const { url } = await r.json();
      const ws = new WebSocket(url);
      this.ws = ws;
      ws.onopen = () => this.onstatus("open");
      ws.onmessage = (e) => {
        const m = JSON.parse(e.data);
        if (m.message_type === "partial_transcript" && m.text) this.onpartial(m.text);
        else if (m.message_type === "committed_transcript" && m.text && m.text.trim()) { this.quiet(); this.onturn(m.text.trim()); }
        else if (m.message_type && /error|exceeded|throttled|limited|overflow|exhausted/.test(m.message_type))
          this.onerror(m.message_type + (m.error ? ": " + m.error : ""));
      };
      ws.onclose = () => {
        if (this.ws !== ws) return;
        this.ws = null;
        if (this.active) this.connect().catch((e) => { this.onerror(e.message); this.stop(); });  // session ended: renew
      };
    }

    // Mic frames (at the context rate) → 16 kHz PCM, sent every 100 ms.
    capture(frame) {
      if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
      const ratio = this.ctx.sampleRate / RATE;
      let pos = this.carry;  // where the next output sample falls in this frame
      for (; pos < frame.length; pos += ratio) {
        const i = Math.floor(pos), f = pos - i;
        this.pending.push(frame[i] * (1 - f) + frame[Math.min(i + 1, frame.length - 1)] * f);
      }
      this.carry = pos - frame.length;
      while (this.pending.length >= CHUNK) {
        const chunk = this.pending.splice(0, CHUNK);
        this.ws.send(JSON.stringify({ message_type: "input_audio_chunk", audio_base_64: base64(pcm16(chunk)),
                                      commit: false, sample_rate: RATE }));
      }
    }

    quiet() {
      clearTimeout(this.quietTimer);
      this.quietTimer = setTimeout(() => { this.onstatus("quiet"); this.stop(); }, QUIET_MS);
    }

    stop() {
      this.active = false;
      clearTimeout(this.quietTimer);
      const ws = this.ws; this.ws = null;
      if (ws) try { ws.close(); } catch {}
      if (this.tap) { this.tap.port.onmessage = null; try { this.tap.disconnect(); } catch {} this.tap = null; }
      for (const t of this.stream?.getTracks() || []) t.stop();
      this.stream = null; this.analyser = null; this.pending = []; this.carry = 0;
      this.onstatus("closed");
    }

    levels(bands) {
      if (!this.analyser) return null;
      const data = new Uint8Array(this.analyser.frequencyBinCount);
      this.analyser.getByteFrequencyData(data);
      const useful = Math.floor(data.length * 0.6);
      return Array.from({ length: bands }, (_, i) => data[Math.floor((i / bands) * useful)] / 255);
    }
  }
  window.ArielConversation = new Conversation();
})();
