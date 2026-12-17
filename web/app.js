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

const history = [];          // {role, content}
let busy = false;
let controller = null;       // aborts the current reply

const STATUS = { idle: "Ready", listening: "Listening…", thinking: "Thinking…", speaking: "Replying…", talking: "Speaking…" };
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
Voice.onIdle = () => {
  if (!busy && !Voice.recording) { setState("idle"); sendBtn.textContent = "Send"; }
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
  const voice = speakOn || spoken ? Voice.speaker() : null;
  if (voice) Voice.ensureAudio();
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
  let reply = "";
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: history, model: modelSel.value || undefined }),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(await res.text());
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      reply += dec.decode(value, { stream: true });
      if (reply) setState("speaking");
      Markdown.render(reply, bubble);
      log.scrollTop = log.scrollHeight;
      voice?.update(reply);
    }
    voice?.finish(reply);
    history.push({ role: "assistant", content: reply });
  } catch (e) {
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
    setState(Voice.playing ? "talking" : "idle");
    input.focus();
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (busy || Voice.playing) {      // Send button acts as Stop (reply and voice)
    controller && controller.abort();
    Voice.stop();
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

// ---------- mic: press, talk, pause; it sends what you said ----------
micBtn.addEventListener("click", async () => {
  if (busy) return;
  if (Voice.recording) { Voice.stopListening(); return; }   // second press = done talking
  micBtn.classList.add("recording");
  setState("listening");
  const audio = await Voice.listen();
  micBtn.classList.remove("recording");
  if (!audio) {
    setState("idle");
    addMsg("error", "Microphone blocked. Allow mic access (browser: the icon left of the address bar), or type your message.");
    return;
  }
  setState("thinking");
  try {
    const text = await Voice.transcribe(audio);
    if (text) send(text, { spoken: true });
    else { setState("idle"); addMsg("error", "I didn't catch that. Try again, a little closer to the mic."); }
  } catch (e) {
    setState("idle");
    addMsg("error", "Speech recognition failed: " + (e.message || e));
  }
});
