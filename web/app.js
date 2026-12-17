// JARVIS chat: type a technical question, Claude's reply streams in (formatted as Markdown).
const log = document.getElementById("log");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
const statusEl = document.getElementById("status");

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

async function send(text) {
  text = text.trim();
  if (!text || busy) return;
  busy = true;
  controller = new AbortController();
  sendBtn.textContent = "Stop";
  addMsg("user", text);
  history.push({ role: "user", content: text });
  setState("thinking");

  const bubble = addMsg("jarvis");
  let reply = "";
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
      reply += dec.decode(value, { stream: true });
      if (reply) setState("speaking");
      Markdown.render(reply, bubble);
      log.scrollTop = log.scrollHeight;
    }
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
