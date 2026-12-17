// JARVIS voice: speaks replies (Kokoro, via /api/tts) and listens through the mic (Whisper, via /api/stt).
const Voice = (() => {
  let ctx, analyser;
  let playing = false;
  let current = null;           // the AudioBufferSourceNode playing now
  const queue = [];             // Promise<ArrayBuffer|null> per sentence, in order
  let onIdle = () => {};        // called when the last queued sentence has finished

  function ensureAudio() {      // call from a click / key press: browsers only start audio after one
    if (!ctx) {
      ctx = new AudioContext();
      analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      analyser.connect(ctx.destination);
      const buf = new Uint8Array(analyser.fftSize);
      (function meter() {       // drives the ring's pulse while JARVIS speaks
        if (playing && !recording) Ring.setLevel(rms(analyser, buf) * 4);
        requestAnimationFrame(meter);
      })();
    }
    if (ctx.state === "suspended") ctx.resume();
  }

  function rms(node, buf) {
    node.getByteTimeDomainData(buf);
    let sum = 0;
    for (const v of buf) sum += ((v - 128) / 128) ** 2;
    return Math.sqrt(sum / buf.length);
  }

  // ---------- what gets spoken ----------
  // Code blocks are not read out: the first one becomes a short note, later ones are skipped.
  function speakable(md, final) {
    let notes = 0;
    let t = md.replace(/```[\s\S]*?```/g, () => (notes++ ? " " : " The code is on screen. "));
    const open = t.indexOf("```");                   // a code block still arriving
    if (open !== -1) t = t.slice(0, open) + (final && !notes ? " The code is on screen. " : "");
    return t;
  }

  function clean(s) {
    return s
      .replace(/`([^`]*)`/g, "$1")                    // inline code: keep the words
      .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")         // links: keep the text
      .replace(/https?:\/\/\S+/g, "the link")
      .replace(/^\s*#+\s*/gm, "")
      .replace(/^\s*([-*+]|\d+[.)])\s+/gm, "")
      .replace(/[*_#>|~]/g, "")
      .replace(/\p{Extended_Pictographic}|\u200D|\uFE0F/gu, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  function say(sentence) {
    const text = clean(sentence);
    if (!/[\p{L}\p{N}]/u.test(text)) return;          // nothing pronounceable
    ensureAudio();
    queue.push(
      fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: text.slice(0, 900) }) })
        .then((r) => (r.ok ? r.arrayBuffer() : null))
        .catch(() => null)
    );
    if (!playing) play();
  }

  async function play() {
    playing = true;
    while (queue.length) {
      const data = await queue.shift();
      if (!data) continue;
      try {
        const buf = await ctx.decodeAudioData(data);
        await new Promise((done) => {
          const src = ctx.createBufferSource();
          src.buffer = buf;
          src.connect(analyser);
          src.onended = done;
          current = src;
          src.start();
        });
      } catch (e) { /* skip a sentence that can't be played */ }
      current = null;
    }
    playing = false;
    onIdle();
  }

  function stop() {
    queue.length = 0;
    if (current) { try { current.stop(); } catch (e) {} }
  }

  // Feed it the growing reply; it says each finished sentence once, as soon as it is complete.
  function speaker() {
    let done = 0;
    return {
      update(reply) {
        const sp = speakable(reply, false);
        done = Math.min(done, sp.length);
        let rest = sp.slice(done), m;
        while ((m = rest.match(/^[\s\S]*?(?:[.!?:](?=\s)|\n)/))) {
          say(m[0]);
          done += m[0].length;
          rest = rest.slice(m[0].length);
        }
      },
      finish(reply) {
        const sp = speakable(reply, true);
        say(sp.slice(Math.min(done, sp.length)));
      },
    };
  }

  // ---------- listening ----------
  // Records raw sound and builds a 16 kHz WAV here, so it works the same in every browser
  // (the chat box's built-in recorder makes MP4 files the server can't read).
  const SILENCE_MS = 1200, NO_SPEECH_MS = 8000, MAX_RECORD_MS = 30000, WAV_RATE = 16000;
  let recording = false, finishRecording = null;

  // Records until you pause (or stopListening()); resolves with a WAV Blob, or null if the mic is blocked.
  async function listen() {
    ensureAudio();
    stop();                                           // don't let JARVIS hear itself
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (e) {
      return null;
    }
    const source = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    const mute = ctx.createGain();
    mute.gain.value = 0;                              // keeps the processor running without playing the mic back
    const chunks = [];
    const started = performance.now();
    let noise = 0, frames = 0, heard = false, quietSince = 0;

    const finished = new Promise((resolve) => {
      finishRecording = () => {
        if (!recording) return;
        recording = false;
        proc.onaudioprocess = null;
        source.disconnect(); proc.disconnect(); mute.disconnect();
        stream.getTracks().forEach((t) => t.stop());
        resolve(toWav(chunks, ctx.sampleRate));
      };
    });

    const skipUntil = started + 300;                  // the first 0.3 s often has a click from the button / mic
    proc.onaudioprocess = (e) => {
      if (!recording) return;
      const data = e.inputBuffer.getChannelData(0);
      if (performance.now() < skipUntil) return;
      chunks.push(new Float32Array(data));
      let sum = 0;
      for (const v of data) sum += v * v;
      const level = Math.sqrt(sum / data.length);
      Ring.setLevel(level * 5);
      const now = performance.now();
      if (frames < 3) { noise = (noise * frames + level) / (frames + 1); frames++; return; }   // ~0.25 s of room noise
      // Speech counts as anything clearly above the room noise. Capped low: this headset mic is quiet
      // (speech measured at 2-5% of full scale), and a high limit would treat speech as silence and cut you off.
      const loud = level > Math.min(Math.max(0.012, noise * 2.5), 0.03);
      if (loud) { heard = true; quietSince = 0; } else if (!quietSince) quietSince = now;
      const pause = quietSince ? now - quietSince : 0;
      if ((heard && pause > SILENCE_MS) || (!heard && now - started > NO_SPEECH_MS) || now - started > MAX_RECORD_MS) {
        finishRecording();
      }
    };
    source.connect(proc);
    proc.connect(mute);
    mute.connect(ctx.destination);
    recording = true;
    return finished;
  }

  function stopListening() {
    if (finishRecording) finishRecording();
  }

  // Float32 chunks at the sound card's rate -> mono 16-bit WAV at 16 kHz (what Whisper uses).
  function toWav(chunks, rate) {
    const total = chunks.reduce((n, c) => n + c.length, 0);
    const step = rate / WAV_RATE;
    const outLen = Math.floor(total / step);
    const all = new Float32Array(total);
    let off = 0;
    for (const c of chunks) { all.set(c, off); off += c.length; }
    const pcm = new Int16Array(outLen);
    for (let i = 0; i < outLen; i++) {                // average each block of input samples
      const a = Math.floor(i * step), b = Math.min(total, Math.floor((i + 1) * step));
      let sum = 0;
      for (let k = a; k < b; k++) sum += all[k];
      const v = Math.max(-1, Math.min(1, sum / Math.max(1, b - a)));
      pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
    }
    const buf = new ArrayBuffer(44 + pcm.length * 2);
    const dv = new DataView(buf);
    const str = (o, s) => [...s].forEach((ch, i) => dv.setUint8(o + i, ch.charCodeAt(0)));
    str(0, "RIFF"); dv.setUint32(4, 36 + pcm.length * 2, true); str(8, "WAVE");
    str(12, "fmt "); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
    dv.setUint32(24, WAV_RATE, true); dv.setUint32(28, WAV_RATE * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
    str(36, "data"); dv.setUint32(40, pcm.length * 2, true);
    new Int16Array(buf, 44).set(pcm);
    return new Blob([buf], { type: "audio/wav" });
  }

  async function transcribe(blob) {
    const form = new FormData();
    form.append("audio", blob, "speech.wav");
    const r = await fetch("/api/stt", { method: "POST", body: form });
    if (!r.ok) throw new Error(await r.text());
    return (await r.json()).text;
  }

  return {
    ensureAudio, speaker, stop, listen, stopListening, transcribe, toWav,
    get playing() { return playing; },
    get recording() { return recording; },
    set onIdle(fn) { onIdle = fn; },
  };
})();
