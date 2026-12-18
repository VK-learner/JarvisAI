// JARVIS voice: speaks replies (Kokoro, via /api/tts) and listens through the mic (Whisper, via /api/stt).
const Voice = (() => {
  let ctx, analyser;
  let playing = false;
  let current = null;           // the AudioBufferSourceNode playing now
  const items = [];             // {text, reveal} waiting to be spoken, in order (text null = show only)
  let cancel = new AbortController();   // aborts the speech request in flight when stop() is called
  let round = 0;                // bumped by stop(): speech made before a stop is never played
  let onIdle = () => {};        // called when the last sentence has finished

  function ensureAudio() {      // call from a click / key press: browsers only start audio after one
    if (!ctx) {
      ctx = new AudioContext();
      analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      analyser.connect(ctx.destination);
      const buf = new Uint8Array(analyser.fftSize);
      (function meter() {       // drives the ring's pulse while JARVIS speaks
        if (playing) Ring.setLevel(rms(analyser, buf) * 4);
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

  // Queue a piece of the reply. reveal() runs when it starts playing, so the text appears with the voice.
  function say(sentence, reveal) {
    const text = clean(sentence || "");
    const speakable = /[\p{L}\p{N}]/u.test(text);
    if (!speakable && !reveal) return;
    ensureAudio();
    items.push({ text: speakable ? text.slice(0, 900) : null, reveal });
    if (!playing) play();
  }

  function fetchSpeech(text) {
    const asked = round;
    return fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json" },
                               body: JSON.stringify({ text }), signal: cancel.signal })
      .then((r) => (r.ok ? r.arrayBuffer() : null))
      .then((data) => (asked === round ? data : null))
      .catch(() => null);
  }

  function prepare(item) {
    const data = item.text ? fetchSpeech(item.text) : Promise.resolve(null);
    return data.then((d) => ({ item, data: d }));
  }

  // Plays sentences in order. Only ONE sentence is made ahead (while the current one plays): the server makes
  // speech one sentence at a time, so asking for all of them at once would make new speech wait behind old
  // sentences after you interrupt JARVIS.
  async function play() {
    playing = true;
    let next = null;
    for (;;) {
      if (!next) {
        if (!items.length) break;
        next = prepare(items.shift());
      }
      const r0 = round;
      const { item, data } = await next;
      next = items.length ? prepare(items.shift()) : null;
      if (r0 !== round) continue;       // from before a stop
      if (!data) { item.reveal && item.reveal(); continue; }   // nothing to say (or it failed): just show it
      try {
        const buf = await ctx.decodeAudioData(data);
        if (r0 !== round) continue;     // stopped while decoding
        await new Promise((done) => {
          const src = ctx.createBufferSource();
          src.buffer = buf;
          src.connect(analyser);
          src.onended = done;
          current = src;
          item.reveal && item.reveal();
          src.start();
        });
      } catch (e) { item.reveal && item.reveal(); }
      current = null;
    }
    playing = false;
    onIdle();
  }

  function stop() {
    round++;
    cancel.abort();
    cancel = new AbortController();
    items.length = 0;
    if (current) { try { current.stop(); } catch (e) {} }
  }

  // Feed it the growing reply (Markdown). It says each finished sentence once, as soon as it is complete, and
  // calls show(n) when the speech for reply[0..n] starts, so the text appears together with the voice.
  // Code blocks are not read out: the first becomes "The code is on screen", and each is shown when reached.
  function speaker(show) {
    let pos = 0, spoke = false, codeNoted = false, lastWords = 6;
    const words = (t) => t.trim().split(/\s+/).filter(Boolean).length;
    // Kokoro makes speech at only ~1.6x real time on the Jetson's CPU, so a piece must be ready before the
    // one playing ends: each piece may be at most ~1.5x the previous one (6, 9, 14, 21... words).
    function limit(piece) {
      const max = Math.min(30, Math.round(lastWords * 1.5));
      if (words(piece) <= max) return piece;
      const head = piece.match(new RegExp("^\\s*(?:\\S+\\s+){" + max + "}"));
      if (!head) return piece;
      const comma = head[0].match(/^[\s\S]*,\s/);   // prefer to break at a comma
      return comma && words(comma[0]) >= max / 2 ? comma[0] : head[0];
    }
    const SENTENCE = /^[\s\S]*?(?:[.!?:](?=\s)|\n)/;
    const at = (n) => () => show(n);

    function take(reply, final) {
      for (;;) {
        const rest = reply.slice(pos);
        if (!rest) return;
        const lead = rest.match(/^\s*/)[0].length;
        if (rest.startsWith("```", lead)) {             // a code block
          const close = rest.indexOf("```", lead + 3);
          if (close === -1 && !final) return;           // still arriving
          let end = close === -1 ? rest.length : close + 3;
          if (rest[end] === "\n") end++;
          say(codeNoted ? "" : "The code is on screen.", at(pos + end));
          codeNoted = true;
          pos += end;
          continue;
        }
        const fence = rest.indexOf("```", lead);
        const segment = fence === -1 ? rest : rest.slice(0, fence);
        let piece = null, m;
        if (!spoke) {
          // Start talking as soon as possible: if the first sentence is long (or still arriving), say its
          // first ~6 words straight away (at a comma if there is one). Kokoro makes 6 words in ~1.2 s on the
          // Jetson's CPU, a long sentence in ~3 s; the rest is made while this piece plays.
          const s1 = segment.match(SENTENCE);
          const six = segment.match(/^\s*(?:\S+\s+){6}/);
          if (six && (!s1 || s1[0].trim().split(/\s+/).length > 8)) {
            const comma = segment.match(/^[^.!?:\n]{12,}?,(?=\s)/);
            piece = comma && comma[0].length <= six[0].length + 12 ? comma[0] : six[0];
          }
        }
        if (!piece && (m = segment.match(SENTENCE))) piece = m[0];
        if (!piece && (fence !== -1 || final)) piece = segment;   // text right before a code block, or the end
        if (!piece) return;
        if (spoke) piece = limit(piece);
        say(piece, at(pos + piece.length));
        if (/[\p{L}\p{N}]/u.test(piece)) { spoke = true; lastWords = Math.max(words(piece), 4); }
        pos += piece.length;
      }
    }
    return {
      update(reply) { take(reply, false); },
      finish(reply) { take(reply, true); },
    };
  }

  // ---------- listening: conversation mode (mic stays on, like Gemini Live) ----------
  // Raw sound is turned into a 16 kHz WAV here (the chat box's built-in recorder makes MP4 files the server
  // can't read). Each phrase ends after a short pause and is handed to onPhrase.
  const PAUSE_MS = 800,          // silence that ends a phrase
        START_MS = 200,          // this much speech starts a phrase (ignores clicks and coughs)
        PREROLL_MS = 300,        // kept from just before speech starts, so the first word isn't clipped
        MIN_PHRASE_MS = 450, MAX_PHRASE_MS = 30000, WAV_RATE = 16000;
  let live = null;               // the running mic session

  // Starts listening. Returns false if the mic is blocked.
  //   onPhrase(wavBlob)  a finished phrase
  //   onSpeech()         you started talking (used to interrupt JARVIS)
  async function startLive({ onPhrase, onSpeech }) {
    ensureAudio();
    if (live) return true;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (e) {
      return false;
    }
    const source = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(2048, 1, 1);
    const mute = ctx.createGain();
    mute.gain.value = 0;                              // keeps the processor running without playing the mic back
    const rate = ctx.sampleRate;
    const blockMs = (2048 / rate) * 1000;
    const pre = [];                                   // recent blocks before speech (pre-roll)
    let phrase = null, loudMs = 0, quietMs = 0, phraseMs = 0, noise = 0.01, skip = 300;

    proc.onaudioprocess = (e) => {
      if (!live || live.muted) { Ring.setLevel(0); return; }
      const data = new Float32Array(e.inputBuffer.getChannelData(0));
      if (skip > 0) { skip -= blockMs; return; }      // the first 0.3 s often has a click
      let sum = 0;
      for (const v of data) sum += v * v;
      const level = Math.sqrt(sum / data.length);
      if (!playing) Ring.setLevel(level * 5);
      // Speech = clearly above the room noise. Capped low: this headset mic is quiet (speech at 2-5% of full scale).
      const loud = level > Math.min(Math.max(0.012, noise * 2.5), 0.03);
      if (!phrase && !loud) noise = noise * 0.95 + level * 0.05;   // follow the room noise between phrases

      if (!phrase) {
        pre.push(data);
        while (pre.length * blockMs > PREROLL_MS + START_MS) pre.shift();
        loudMs = loud ? loudMs + blockMs : 0;
        if (loudMs >= START_MS) {                     // you started talking
          phrase = pre.splice(0);
          phraseMs = phrase.length * blockMs;
          quietMs = 0;
          onSpeech && onSpeech();
        }
        return;
      }
      phrase.push(data);
      phraseMs += blockMs;
      quietMs = loud ? 0 : quietMs + blockMs;
      if (quietMs >= PAUSE_MS || phraseMs >= MAX_PHRASE_MS) {
        const done = phrase;
        phrase = null; loudMs = 0;
        if (phraseMs - quietMs >= MIN_PHRASE_MS) onPhrase(toWav(done, rate));
      }
    };
    source.connect(proc);
    proc.connect(mute);
    mute.connect(ctx.destination);
    live = {
      muted: false,
      stop() {
        proc.onaudioprocess = null;
        source.disconnect(); proc.disconnect(); mute.disconnect();
        stream.getTracks().forEach((t) => t.stop());
      },
      setMuted(m) {
        this.muted = m;
        stream.getAudioTracks().forEach((t) => (t.enabled = !m));   // really off: the mic sends silence
        phrase = null; loudMs = 0;
      },
    };
    return true;
  }

  function stopLive() {
    if (live) { live.stop(); live = null; }
    Ring.setLevel(0);
  }

  function setMuted(m) { if (live) live.setMuted(m); }

  // ---------- voice message (+ > Voice message): record until Stop, then one WAV for the text box ----------
  // Returns null if the mic is blocked. onLevel(level, ms) runs as it records; onMax() when the time limit is hit.
  async function record({ onLevel, onMax, maxMs = 300000 } = {}) {
    ensureAudio();
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (e) {
      return null;
    }
    const source = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(2048, 1, 1);
    const mute = ctx.createGain();
    mute.gain.value = 0;
    const rate = ctx.sampleRate, chunks = [];
    let ms = 0;
    proc.onaudioprocess = (e) => {
      const data = new Float32Array(e.inputBuffer.getChannelData(0));
      chunks.push(data);
      ms += (data.length / rate) * 1000;
      let sum = 0;
      for (const v of data) sum += v * v;
      const level = Math.sqrt(sum / data.length);
      Ring.setLevel(level * 5);
      onLevel && onLevel(level, ms);
      if (ms >= maxMs && onMax) { const f = onMax; onMax = null; f(); }
    };
    source.connect(proc);
    proc.connect(mute);
    mute.connect(ctx.destination);
    const end = () => {
      proc.onaudioprocess = null;
      source.disconnect(); proc.disconnect(); mute.disconnect();
      stream.getTracks().forEach((t) => t.stop());
      Ring.setLevel(0);
    };
    return { stop() { end(); return toWav(chunks, rate); }, cancel: end };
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
    ensureAudio, speaker, stop, startLive, stopLive, setMuted, transcribe, toWav, record,
    get playing() { return playing; },
    get live() { return !!live; },
    get muted() { return !!live && live.muted; },
    set onIdle(fn) { onIdle = fn; },
  };
})();
