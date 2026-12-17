// JARVIS chat: type or say a technical question, pick Claude or Gemini; the reply streams in (formatted as
// Markdown) and can be spoken (voice.js).
const log = document.getElementById("log");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
const statusEl = document.getElementById("status");
const modelSel = document.getElementById("model");
const micBtn = document.getElementById("mic");
const voiceBtn = document.getElementById("voice");
const muteBtn = document.getElementById("mute");

const history = [];          // {role, content}
let busy = false;
let controller = null;       // aborts the current reply

const STATUS = { idle: "Ready", listening: "Listening…", muted: "Mic muted", thinking: "Thinking…", speaking: "Replying…", talking: "Speaking…" };
function setState(s) { Ring.setState(s === "talking" ? "speaking" : s); statusEl.textContent = STATUS[s]; }

// ---------- spoken replies (off unless you turn them on; a question asked by mic is always answered aloud) ----------
let speakOn = localStorage.getItem("jarvis.voice") === "on";
function showVoice() {
  voiceBtn.classList.toggle("on", speakOn);
  voiceBtn.setAttribute("aria-pressed", speakOn);
  voiceBtn.setAttribute("aria-label", speakOn ? "Spoken replies on" : "Spoken replies off");
}
voiceBtn.addEventListener("click", () => {
  speakOn = !speakOn;
  localStorage.setItem("jarvis.voice", speakOn ? "on" : "off");
  if (speakOn) Voice.ensureAudio(); else Voice.stop();
  showVoice();
});
showVoice();
let revealAll = () => {};          // shows the whole current reply (after a stop, or when speech ends)

// What to show when nothing is happening: in conversation mode JARVIS is listening (or muted).
function restState() { return Voice.live ? (Voice.muted ? "muted" : "listening") : "idle"; }
Voice.onIdle = () => {
  if (!busy) revealAll();
  if (!busy) { setState(restState()); sendBtn.textContent = "Send"; }
};

function addMsg(kind, text = "") {
  document.body.classList.remove("empty");
  const el = document.createElement("div");
  el.className = `msg ${kind}`;
  el.textContent = text;
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
  return el;
}

// ---------- model picker (choice remembered in this browser) ----------
async function loadModels() {
  try {
    const { default: def, models } = await (await fetch("/api/models")).json();
    modelSel.replaceChildren(...models.map((m) => {
      const o = new Option(m.available ? m.label : `${m.label} (not installed)`, m.id);
      o.disabled = !m.available;
      return o;
    }));
    const saved = localStorage.getItem("jarvis.model");
    const usable = (id) => models.some((m) => m.id === id && m.available);
    modelSel.value = usable(saved) ? saved : def;
  } catch (e) { /* server not reachable yet: send() will report it */ }
}
modelSel.addEventListener("change", () => localStorage.setItem("jarvis.model", modelSel.value));
loadModels();

async function send(text, { spoken = false } = {}) {
  text = text.trim();
  if (!text || busy) return;
  Voice.stop();                     // a new question interrupts the old answer
  revealAll();

  busy = true;
  controller = new AbortController();
  sendBtn.textContent = "Stop";
  addMsg("user", text);
  history.push({ role: "user", content: text });
  setState("thinking");

  const wrap = addMsg("jarvis");
  const tag = document.createElement("div");
  tag.className = "who";
  tag.textContent = modelSel.selectedOptions[0]?.textContent || "";
  const bubble = document.createElement("div");
  wrap.append(tag, bubble);
  let reply = "", shown = 0;
  // Spoken replies: each piece of text appears when its speech starts (text and voice together).
  // Not spoken: the text appears as it arrives.
  const render = (n) => {
    shown = Math.max(shown, n);
    Markdown.render(reply.slice(0, shown), bubble);
    log.scrollTop = log.scrollHeight;
  };
  const voice = speakOn || spoken ? Voice.speaker(render) : null;
  if (voice) Voice.ensureAudio();
  revealAll = () => { render(reply.length); revealAll = () => {}; };
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: history, model: modelSel.value || undefined, spoken }),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(await res.text());
    const picked = res.headers.get("X-Jarvis-Model");
    if (picked) tag.textContent = modelSel.value === "auto" ? `Auto → ${picked}` : picked;
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      reply += dec.decode(value, { stream: true });
      if (reply) setState("speaking");
      if (voice) voice.update(reply); else render(reply.length);
    }
    if (voice) { voice.finish(reply); if (!Voice.playing) revealAll(); } else render(reply.length);
    history.push({ role: "assistant", content: reply });
  } catch (e) {
    revealAll();
    if (e.name === "AbortError") {
      if (reply) history.push({ role: "assistant", content: reply });
      else { wrap.remove(); history.pop(); }
    } else {
      wrap.remove();
      history.pop();
      addMsg("error", e instanceof TypeError ? "Couldn't reach JARVIS. Is main.py running?" : e.message);
    }
  } finally {
    busy = false;
    controller = null;
    sendBtn.textContent = Voice.playing ? "Stop" : "Send";
    setState(Voice.playing ? "talking" : restState());
    input.focus();
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (busy || Voice.playing) {      // Send button acts as Stop (reply and voice)
    controller && controller.abort();
    Voice.stop();
    revealAll();
    sendBtn.textContent = "Send";
    return;
  }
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
input.focus();

// ---------- conversation mode: mic stays on; each pause sends what you said (like Gemini Live) ----------
// Whisper sometimes "hears" these in background noise; they are never real questions.
const NOISE_WORDS = /^(\[.*\]|\(.*\)|thank you\.?|thanks\.?|you\.?|bye\.?|okay\.?|\.+)$/i;
let phraseQueue = Promise.resolve();

function showLive() {
  const live = Voice.live;
  micBtn.classList.toggle("live", live);
  micBtn.setAttribute("aria-label", live ? "End conversation" : "Start conversation");
  micBtn.title = live ? "End conversation (mic off)" : "Start conversation: talk freely, JARVIS answers when you pause";
  muteBtn.hidden = !live;
  muteBtn.classList.toggle("on", Voice.muted);
  muteBtn.setAttribute("aria-pressed", Voice.muted);
  muteBtn.title = Voice.muted ? "Unmute mic" : "Mute mic";
  if (!busy && !Voice.playing) setState(restState());
}

function interrupt() {             // you started talking: JARVIS stops and listens
  Voice.stop();
  revealAll();
  if (controller) controller.abort();
}

async function heard(wav) {
  setState("thinking");
  try {
    const text = (await Voice.transcribe(wav)).trim();
    if (!text || NOISE_WORDS.test(text)) { if (!busy && !Voice.playing) setState(restState()); return; }
    for (let i = 0; busy && i < 40; i++) await new Promise((r) => setTimeout(r, 50));   // let a stopped reply finish
    await send(text, { spoken: true });
  } catch (e) {
    setState(restState());
    addMsg("error", "Speech recognition failed: " + (e.message || e));
  }
}

micBtn.addEventListener("click", async () => {
  if (Voice.live) { Voice.stopLive(); showLive(); return; }
  const ok = await Voice.startLive({
    onSpeech: interrupt,
    onPhrase: (wav) => { phraseQueue = phraseQueue.then(() => heard(wav)); },   // one at a time, in order
  });
  if (!ok) {
    addMsg("error", "Microphone blocked. Allow mic access (browser: the icon left of the address bar), or type your message.");
    return;
  }
  showLive();
});

muteBtn.addEventListener("click", () => {
  Voice.setMuted(!Voice.muted);
  showLive();
});
