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

// ---------- attachments for the next message (+ menu): pictures, files, folders ----------
const pending = [];          // {kind: "image" | "file" | "folder", name, type, data (base64), url, path, nice}
const MAX_ITEMS = 6;         // pictures/files per message
const MEDIA_KEEP = 3;        // attachments are re-sent only from the last 3 messages that had them

function payload() {
  let keep = MEDIA_KEEP;
  const out = [];
  for (let i = history.length - 1; i >= 0; i--) {
    const m = history[i];
    const msg = { role: m.role, content: m.content };
    if (m.attachments && m.attachments.length && keep > 0) { msg.attachments = m.attachments; keep--; }
    out.unshift(msg);
  }
  return out;
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function statusLine({ ok, text, cancelled }) {
  const line = el("div", `act ${cancelled ? "cancelled" : ok ? "ok" : "bad"}`);
  line.append(el("span", "act-icon", cancelled ? "–" : ok ? "✓" : "✕"), el("span", null, text));
  return line;
}

// A change JARVIS wants to make: nothing happens until you press Yes.
function card(ev, entry) {
  const box = el("div", `card${ev.danger ? " danger" : ""}`);
  box.append(el("p", null, ev.text));
  if (ev.preview != null) box.append(el("pre", "card-preview", ev.preview));
  const row = el("div", "card-btns");
  const no = el("button", "chip-btn", "No");
  const yes = el("button", "chip-btn primary", ev.danger ? "Yes, do it" : "Yes");
  no.type = yes.type = "button";
  row.append(no, yes);
  box.append(row);
  const answer = async (approve) => {
    yes.disabled = no.disabled = true;
    let ok = false, text;
    try {
      const r = await fetch("/api/action", { method: "POST", headers: { "Content-Type": "application/json" },
                                             body: JSON.stringify({ token: ev.token, approve }) });
      ({ ok, text } = r.ok ? await r.json() : { ok: false, text: await r.text() });
    } catch (e) { text = "Couldn't reach JARVIS. Is main.py running?"; }
    row.replaceWith(statusLine({ ok, text, cancelled: ok && !approve }));
    entry.content += `\n[VK pressed ${approve ? "Yes" : "No"}: ${text}]`;
  };
  no.addEventListener("click", () => answer(false));
  yes.addEventListener("click", () => answer(true));
  return box;
}

async function send(text, { spoken = false } = {}) {
  text = text.trim();
  if (busy || (!text && !pending.length)) return;
  Voice.stop();                     // a new question interrupts the old answer
  revealAll();

  const items = pending.splice(0);
  renderChips();
  const folders = items.filter((i) => i.kind === "folder");
  const attached = items.filter((i) => i.kind !== "folder");
  const content = [text, ...folders.map((f) => `[Folder: ${f.path}]`)].filter(Boolean).join("\n");

  busy = true;
  controller = new AbortController();
  sendBtn.textContent = "Stop";
  const userEl = addMsg("user", text);
  if (items.length) userEl.append(chipRow(items, false));
  history.push({ role: "user", content, attachments: attached.map(({ name, type, data }) => ({ name, type, data })) });
  setState("thinking");

  const wrap = addMsg("jarvis");
  const tag = el("div", "who", modelSel.selectedOptions[0]?.textContent || "");
  const bubble = el("div");
  const acts = el("div", "acts");
  wrap.append(tag, bubble, acts);
  const entry = { role: "assistant", content: "" };
  const notes = [];
  let reply = "", shown = 0, buf = "";
  // Spoken replies: each piece of text appears when its speech starts (text and voice together).
  // Not spoken: the text appears as it arrives.
  const render = (n) => {
    shown = Math.max(shown, n);
    Markdown.render(reply.slice(0, shown), bubble);
    log.scrollTop = log.scrollHeight;
  };
  // Lines starting with \x1e are events from JARVIS's server: an action it ran, a Yes/No card, a note for history.
  const event = (ev) => {
    if (ev.type === "status") acts.append(statusLine(ev));
    else if (ev.type === "confirm") acts.append(card(ev, entry));
    else if (ev.type === "note") notes.push(ev.text);
    log.scrollTop = log.scrollHeight;
  };
  const take = (chunk) => {
    buf += chunk;
    for (;;) {
      const i = buf.indexOf("\x1e");
      if (i < 0) { reply += buf; buf = ""; return; }
      reply += buf.slice(0, i);
      const j = buf.indexOf("\n", i);
      if (j < 0) { buf = buf.slice(i); return; }
      try { event(JSON.parse(buf.slice(i + 1, j))); } catch (e) { /* ignore a damaged line */ }
      buf = buf.slice(j + 1);
    }
  };
  const save = () => { entry.content = [reply, ...notes].join("\n"); history.push(entry); };
  const voice = speakOn || spoken ? Voice.speaker(render) : null;
  if (voice) Voice.ensureAudio();
  revealAll = () => { render(reply.length); revealAll = () => {}; };
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: payload(), model: modelSel.value || undefined, spoken }),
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
      take(dec.decode(value, { stream: true }));
      if (reply) setState("speaking");
      if (voice) voice.update(reply); else render(reply.length);
    }
    if (voice) { voice.finish(reply); if (!Voice.playing) revealAll(); } else render(reply.length);
    save();
  } catch (e) {
    revealAll();
    if (e.name === "AbortError") {
      if (reply || notes.length) save();
      else { wrap.remove(); history.pop(); }
    } else {
      wrap.remove();
      history.pop();
      pending.unshift(...items);    // keep the attachments for another try
      renderChips();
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

// ---------- + menu ----------
const plusBtn = document.getElementById("plus");
const plusMenu = document.getElementById("plus-menu");
const chipsEl = document.getElementById("chips");
const pickImage = document.getElementById("pick-image");
const pickFile = document.getElementById("pick-file");

function showMenu(open) {
  plusMenu.hidden = !open;
  plusBtn.setAttribute("aria-expanded", open);
  plusBtn.classList.toggle("on", open);
  if (open) plusMenu.querySelector("button").focus();
}
plusBtn.addEventListener("click", () => showMenu(plusMenu.hidden));
document.addEventListener("click", (e) => {
  if (!plusMenu.hidden && !plusMenu.contains(e.target) && !plusBtn.contains(e.target)) showMenu(false);
});
plusMenu.addEventListener("keydown", (e) => {
  const items = [...plusMenu.querySelectorAll("button")];
  const i = items.indexOf(document.activeElement);
  if (e.key === "Escape") { showMenu(false); plusBtn.focus(); }
  else if (e.key === "ArrowDown") { e.preventDefault(); items[(i + 1) % items.length].focus(); }
  else if (e.key === "ArrowUp") { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
});
plusMenu.addEventListener("click", (e) => {
  const b = e.target.closest("[data-add]");
  if (!b) return;
  showMenu(false);
  ({ image: () => pickImage.click(), file: () => pickFile.click(), folder: openFolders, voice: startRecording })[b.dataset.add]();
});
pickImage.addEventListener("change", () => { addFiles([...pickImage.files]); pickImage.value = ""; });
pickFile.addEventListener("change", () => { addFiles([...pickFile.files]); pickFile.value = ""; });
input.addEventListener("paste", (e) => {             // paste a screenshot straight into the box
  const imgs = [...(e.clipboardData?.files || [])].filter((f) => f.type.startsWith("image/"));
  if (imgs.length) { e.preventDefault(); addFiles(imgs); }
});
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => {           // drop files onto the window
  e.preventDefault();
  if (e.dataTransfer?.files?.length) addFiles([...e.dataTransfer.files]);
});

function chipRow(items, removable) {
  const row = el("div", "chip-row");
  items.forEach((it) => {
    const c = el("span", "chip");
    if (it.url) { const img = el("img"); img.src = it.url; img.alt = ""; c.append(img); }
    else c.append(el("span", "chip-icon", it.kind === "folder" ? "📁" : "📄"));
    const name = it.kind === "folder" ? it.nice : it.name;
    c.append(el("span", "chip-name", name));
    c.title = it.kind === "folder" ? it.path : it.name;
    if (removable) {
      const x = el("button", "chip-x", "✕");
      x.type = "button";
      x.setAttribute("aria-label", `Remove ${name}`);
      x.addEventListener("click", () => { pending.splice(pending.indexOf(it), 1); renderChips(); input.focus(); });
      c.append(x);
    }
    row.append(c);
  });
  return row;
}

function renderChips() {
  chipsEl.replaceChildren(...(pending.length ? [chipRow(pending, true)] : []));
  chipsEl.hidden = !pending.length;
}

const IMAGE_OK = ["image/png", "image/jpeg", "image/gif", "image/webp"];
const IMAGE_MAX_SIDE = 1568;                         // bigger pictures are shrunk (faster, and what Claude uses anyway)

async function shrinkImage(f) {
  let bmp;
  try { bmp = await createImageBitmap(f); }
  catch (e) {
    if (IMAGE_OK.includes(f.type) && f.size <= 5e6) return f;
    throw new Error(`Couldn't open ${f.name} as a picture`);
  }
  const side = Math.max(bmp.width, bmp.height);
  if (IMAGE_OK.includes(f.type) && side <= IMAGE_MAX_SIDE && f.size <= 3.5e6) { bmp.close(); return f; }
  const k = Math.min(1, IMAGE_MAX_SIDE / side);
  const c = document.createElement("canvas");
  c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
  const g = c.getContext("2d");
  g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);   // transparent parts become white, not black
  g.drawImage(bmp, 0, 0, c.width, c.height);
  bmp.close();
  return new Promise((res, rej) => c.toBlob((b) => (b ? res(b) : rej(new Error(`Couldn't shrink ${f.name}`))), "image/jpeg", 0.85));
}

function toBase64(blob) {
  return new Promise((res, rej) => {
    const r = new FileReader();
    r.onload = () => res(String(r.result).split(",", 2)[1] || "");
    r.onerror = () => rej(new Error("Couldn't read the file"));
    r.readAsDataURL(blob);
  });
}

async function addFiles(list) {
  for (const f of list) {
    if (pending.filter((p) => p.kind !== "folder").length >= MAX_ITEMS) {
      addMsg("error", `Up to ${MAX_ITEMS} pictures or files per message.`);
      break;
    }
    try {
      const isImg = f.type.startsWith("image/");
      if (!isImg && f.size > 20 * 1024 * 1024) throw new Error(`${f.name} is too big (files up to 20 MB)`);
      const blob = isImg ? await shrinkImage(f) : f;
      pending.push({ kind: isImg ? "image" : "file", name: f.name, type: blob.type || f.type, data: await toBase64(blob),
                     url: isImg ? URL.createObjectURL(blob) : null });
    } catch (e) { addMsg("error", e.message || String(e)); }
  }
  renderChips();
  input.focus();
}

// ---------- 📁 Folder: choose folders on the Jetson that JARVIS may work in ----------
const dlg = document.getElementById("folders");
const folderList = document.getElementById("folder-list");
const browseList = document.getElementById("browse-list");
const browsePath = document.getElementById("browse-path");
const browseUp = document.getElementById("browse-up");
let browsing = null;

async function getJSON(url, body) {
  const r = await fetch(url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  if (!r.ok) {
    let msg = await r.text();
    try { msg = JSON.parse(msg).detail || msg; } catch (e) { /* plain text */ }
    throw new Error(msg);
  }
  return r.json();
}

function useFolder(f) {
  if (!pending.some((p) => p.kind === "folder" && p.path === f.path)) pending.push({ kind: "folder", path: f.path, nice: f.nice });
  renderChips();
}

async function refreshFolders() {
  const { folders } = await getJSON("/api/folders");
  folderList.replaceChildren(...(folders.length ? folders.map((f) => {
    const li = el("li");
    const use = el("button", "chip-btn", "Use in message");
    const rm = el("button", "chip-btn", "Remove");
    use.type = rm.type = "button";
    use.addEventListener("click", () => { useFolder(f); dlg.close(); input.focus(); });
    rm.addEventListener("click", async () => { await getJSON("/api/folders/remove", { path: f.path }); refreshFolders(); });
    rm.setAttribute("aria-label", `Remove ${f.nice}`);
    li.append(el("span", "folder-name", `📁 ${f.nice}`), use, rm);
    return li;
  }) : [el("li", "small", "None yet: pick one below.")]));
}

async function browseTo(path) {
  try {
    const b = await getJSON("/api/browse" + (path ? `?path=${encodeURIComponent(path)}` : ""));
    browsing = b;
    browsePath.textContent = b.nice;
    browseUp.disabled = !b.parent;
    browseList.replaceChildren(...(b.dirs.length ? b.dirs.map((d) => {
      const li = el("li");
      const go = el("button", "browse-item", `📁 ${d}`);
      go.type = "button";
      go.addEventListener("click", () => browseTo(`${b.path.replace(/\/$/, "")}/${d}`));
      li.append(go);
      return li;
    }) : [el("li", "small", "No folders inside.")]));
  } catch (e) { browsePath.textContent = e.message; }
}

async function openFolders() {
  try { await Promise.all([refreshFolders(), browseTo(browsing?.path || null)]); }
  catch (e) { addMsg("error", "Couldn't load folders: " + e.message); return; }
  dlg.showModal();
}
browseUp.addEventListener("click", () => browsing?.parent && browseTo(browsing.parent));
document.getElementById("folders-close").addEventListener("click", () => dlg.close());
document.getElementById("folder-add").addEventListener("click", async () => {
  if (!browsing) return;
  try {
    const f = await getJSON("/api/folders", { path: browsing.path });
    useFolder(f);
    dlg.close();
    input.focus();
  } catch (e) { browsePath.textContent = e.message; }
});

// ---------- 🎙 Voice message: record, it becomes text in the box, you check it and press Send ----------
const recBar = document.getElementById("rec");
const recTime = document.getElementById("rec-time");
let recorder = null;
const clock = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

async function startRecording() {
  if (recorder) return;
  if (Voice.live) { addMsg("error", "End the conversation first (mic button), then record a voice message."); return; }
  Voice.stop();
  recorder = await Voice.record({ onLevel: (_, ms) => { recTime.textContent = clock(ms); }, onMax: () => finishRecording(true) });
  if (!recorder) {
    addMsg("error", "Microphone blocked. Allow mic access (browser: the icon left of the address bar).");
    return;
  }
  recTime.textContent = "0:00";
  form.classList.add("recording");
  recBar.hidden = false;
  micBtn.disabled = plusBtn.disabled = true;
  document.getElementById("rec-stop").focus();
}

async function finishRecording(keep) {
  if (!recorder) return;
  const r = recorder;
  recorder = null;
  recBar.hidden = true;
  form.classList.remove("recording");
  micBtn.disabled = plusBtn.disabled = false;
  if (!keep) { r.cancel(); input.focus(); return; }
  const wav = r.stop();
  const hint = input.placeholder;
  input.placeholder = "Turning your voice message into text…";
  input.disabled = true;
  setState("thinking");
  try {
    const text = (await Voice.transcribe(wav)).trim();
    if (text && !NOISE_WORDS.test(text)) { input.value = (input.value.trim() ? input.value.trimEnd() + " " : "") + text; autoGrow(); }
    else addMsg("error", "Didn't catch any words. Try again a little closer to the mic.");
  } catch (e) {
    addMsg("error", "Couldn't turn the voice message into text: " + (e.message || e));
  } finally {
    input.placeholder = hint;
    input.disabled = false;
    if (!busy) setState(restState());
    input.focus();
  }
}
document.getElementById("rec-stop").addEventListener("click", () => finishRecording(true));
document.getElementById("rec-cancel").addEventListener("click", () => finishRecording(false));
