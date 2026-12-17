// JARVIS chat: text + voice in, streamed text + spoken voice out.
const log = document.getElementById("log");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
const micBtn = document.getElementById("mic");
const voiceBtn = document.getElementById("voice");
const statusEl = document.getElementById("status");

const history = [];          // {role, content}
let busy = false;
let controller = null;     // aborts the current reply
let speakOn = true;

const STATUS = { idle: "Ready", listening: "Listening…", thinking: "Thinking…", speaking: "Speaking" };
function setState(s) { Ring.setState(s); statusEl.textContent = STATUS[s]; }

function addMsg(kind, text = "") {
  document.body.classList.remove("empty");
  const el = document.createElement("div");
  el.className = `msg ${kind}`;
  el.textContent = text;
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
  return el;
}

// ---------- speech output ----------
let audioCtx, analyser;
const speechQueue = [];      // Promise<ArrayBuffer> in order
let playing = false;
let currentSrc = null;

function stopSpeech() {
  speechQueue.length = 0;
  if (currentSrc) { try { currentSrc.stop(); } catch (e) {} }
}

function ensureAudio() {
  if (!audioCtx) {
    audioCtx = new AudioContext();
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 512;
    analyser.connect(audioCtx.destination);
    meter();
  }
  if (audioCtx.state === "suspended") audioCtx.resume();
}

function meter() {
  const buf = new Uint8Array(analyser.fftSize);
  (function tick() {
    analyser.getByteTimeDomainData(buf);
    let sum = 0;
    for (const v of buf) sum += ((v - 128) / 128) ** 2;
    const rms = Math.sqrt(sum / buf.length);
    if (playing && !recording) Ring.setLevel(rms * 4);
    requestAnimationFrame(tick);
  })();
}

function cleanForSpeech(text) {
  return text.replace(/[*_#`>]/g, "").replace(/\s+/g, " ").trim();
}

function speak(sentence) {
  const text = cleanForSpeech(sentence);
  if (!speakOn || !text) return;
  speechQueue.push(
    fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) })
      .then((r) => (r.ok ? r.arrayBuffer() : null))
      .catch(() => null)
  );
  if (!playing) playQueue();
}

async function playQueue() {
  playing = true;
  while (speechQueue.length) {
    const data = await speechQueue.shift();
    if (!data || !speakOn) continue;
    try {
      const buf = await audioCtx.decodeAudioData(data);
      setState("speaking");
      await new Promise((done) => {
        const src = audioCtx.createBufferSource();
        src.buffer = buf;
        src.connect(analyser);
        src.onended = done;
        currentSrc = src;
        src.start();
      });
    } catch (e) { /* skip unplayable chunk */ }
    currentSrc = null;
    if (busy && !speechQueue.length) setState("thinking");
  }
  playing = false;
  if (!busy && !recording) setState("idle");
}

// ---------- chat ----------
async function send(text) {
  text = text.trim();
  if (!text || busy) return;
  ensureAudio();
  busy = true;
  controller = new AbortController();
  sendBtn.textContent = "Stop";
  addMsg("user", text);
  history.push({ role: "user", content: text });
  setState("thinking");

  const bubble = addMsg("jarvis");
  let reply = "";
  let pending = "";            // text not yet sent to speech
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: history }),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(await res.text());
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const chunk = dec.decode(value, { stream: true });
      reply += chunk;
      pending += chunk;
      bubble.textContent = reply;
      log.scrollTop = log.scrollHeight;
      // speak each finished sentence as soon as it arrives
      let m;
      while ((m = pending.match(/^([\s\S]*?[.!?])(\s+)/))) {
        speak(m[1]);
        pending = pending.slice(m[0].length);
      }
    }
    speak(pending);
    history.push({ role: "assistant", content: reply });
  } catch (e) {
    if (e.name === "AbortError") {
      if (reply) history.push({ role: "assistant", content: reply });
      else { bubble.remove(); history.pop(); }
    } else {
      bubble.remove();
      history.pop();
      addMsg("error", e instanceof TypeError ? "Couldn't reach JARVIS. Is main.py running?" : e.message);
    }
  } finally {
    busy = false;
    controller = null;
    sendBtn.textContent = "Send";
    if (!playing) setState("idle");
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (busy) { controller && controller.abort(); stopSpeech(); return; }   // Send button acts as Stop
  if (recording) return;  // finish talking first; typed text stays in the box
  const text = input.value;
  input.value = "";
  autoGrow();
  send(text);
});

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
});

function autoGrow() { input.style.height = "auto"; input.style.height = input.scrollHeight + "px"; }
input.addEventListener("input", autoGrow);

voiceBtn.addEventListener("click", () => {
  speakOn = !speakOn;
  voiceBtn.classList.toggle("on", speakOn);
  voiceBtn.setAttribute("aria-pressed", speakOn);
  voiceBtn.setAttribute("aria-label", speakOn ? "Spoken replies on" : "Spoken replies off");
});

// ---------- speech input ----------
let recorder, recording = false, micStream, micSource, micStarting = false;

micBtn.addEventListener("click", async () => {
  if (busy || micStarting) return;
  ensureAudio();
  if (recording) { recorder.stop(); return; }
  stopSpeech();           // don't let JARVIS hear itself
  micStarting = true;
  try {
    micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    addMsg("error", "Microphone blocked. Allow mic access in the browser, or type your message.");
    return;
  } finally {
    micStarting = false;
  }
  const chunks = [];
  recorder = new MediaRecorder(micStream);
  recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  recorder.onstop = async () => {
    recording = false;
    micBtn.classList.remove("recording");
    micSource && micSource.disconnect();
    micStream.getTracks().forEach((t) => t.stop());
    setState("thinking");
    const upload = new FormData();
    upload.append("audio", new Blob(chunks, { type: recorder.mimeType }), "speech.webm");
    try {
      const r = await fetch("/api/stt", { method: "POST", body: upload });
      if (!r.ok) throw new Error(await r.text());
      const { text } = await r.json();
      if (text) send(text);
      else { addMsg("error", "I didn't catch that. Try again a little closer to the mic."); setState("idle"); }
    } catch (e) {
      addMsg("error", "Speech recognition failed. Is main.py running?");
      setState("idle");
    }
  };
  // feed mic into the analyser for the ring, without playing it back
  micSource = audioCtx.createMediaStreamSource(micStream);
  const tap = audioCtx.createAnalyser();
  micSource.connect(tap);
  const buf = new Uint8Array(tap.fftSize);
  function micMeter() {
    if (!recording) return;
    tap.getByteTimeDomainData(buf);
    let sum = 0;
    for (const v of buf) sum += ((v - 128) / 128) ** 2;
    Ring.setLevel(Math.sqrt(sum / buf.length) * 5);
    requestAnimationFrame(micMeter);
  }
  recorder.start();
  recording = true;
  micBtn.classList.add("recording");
  setState("listening");
  micMeter();
});
