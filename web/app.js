// JARVIS chat: type a technical question, pick Claude or Gemini; the reply streams in (formatted as Markdown).
const log = document.getElementById("log");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
const statusEl = document.getElementById("status");
const modelSel = document.getElementById("model");

const history = [];          // {role, content}
let busy = false;
let controller = null;       // aborts the current reply

const STATUS = { idle: "Ready", thinking: "Thinking…", speaking: "Replying…" };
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

async function send(text) {
  text = text.trim();
  if (!text || busy) return;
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
    }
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
    sendBtn.textContent = "Send";
    setState("idle");
    input.focus();
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (busy) { controller && controller.abort(); return; }   // Send button acts as Stop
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
