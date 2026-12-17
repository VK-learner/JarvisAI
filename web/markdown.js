// Small, safe Markdown renderer for JARVIS replies.
// Builds DOM nodes with textContent (never innerHTML), so nothing in a reply can inject HTML or scripts.
// Handles: ```code blocks``` (with Copy button), `inline code`, **bold**, # headings, - / 1. lists, ---.
const Markdown = (() => {
  function inline(text, parent) {
    const re = /(`[^`\n]+`|\*\*[^*\n]+\*\*)/g;
    let last = 0, m;
    while ((m = re.exec(text))) {
      if (m.index > last) parent.append(text.slice(last, m.index));
      const tok = m[0];
      const isCode = tok[0] === "`";
      const el = document.createElement(isCode ? "code" : "strong");
      el.textContent = isCode ? tok.slice(1, -1) : tok.slice(2, -2);
      parent.append(el);
      last = m.index + tok.length;
    }
    if (last < text.length) parent.append(text.slice(last));
  }

  function codeBlock(lang, code) {
    const wrap = document.createElement("div");
    wrap.className = "code";
    const bar = document.createElement("div");
    bar.className = "code-bar";
    const label = document.createElement("span");
    label.textContent = lang || "code";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = "Copy";
    btn.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(code); btn.textContent = "Copied"; }
      catch (e) { btn.textContent = "Copy failed"; }
      setTimeout(() => (btn.textContent = "Copy"), 1500);
    });
    bar.append(label, btn);
    const pre = document.createElement("pre");
    const c = document.createElement("code");
    c.textContent = code;
    pre.append(c);
    wrap.append(bar, pre);
    return wrap;
  }

  function render(md, target) {
    const out = document.createDocumentFragment();
    const lines = md.replace(/\r/g, "").split("\n");
    let para = [];
    let list = null;

    const flushPara = () => {
      if (!para.length) return;
      const p = document.createElement("p");
      inline(para.join("\n"), p);
      out.append(p);
      para = [];
    };
    const flushList = () => { if (list) { out.append(list); list = null; } };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const fence = line.match(/^\s*```\s*([\w+#.-]*)\s*$/);
      if (fence) {
        flushPara(); flushList();
        const code = [];
        i++;
        while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) code.push(lines[i++]);
        out.append(codeBlock(fence[1], code.join("\n")));   // an unclosed fence (still streaming) shows what's there
        continue;
      }
      const heading = line.match(/^(#{1,4})\s+(.*)$/);
      if (heading) {
        flushPara(); flushList();
        const h = document.createElement(heading[1].length <= 2 ? "h3" : "h4");
        inline(heading[2], h);
        out.append(h);
        continue;
      }
      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { flushPara(); flushList(); out.append(document.createElement("hr")); continue; }
      const item = line.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
      if (item) {
        flushPara();
        const tag = /\d/.test(item[1]) ? "OL" : "UL";
        if (!list || list.tagName !== tag) {
          flushList();
          list = document.createElement(tag);
          if (tag === "OL") list.start = parseInt(item[1], 10) || 1;
        }
        const li = document.createElement("li");
        inline(item[2], li);
        list.append(li);
        continue;
      }
      if (!line.trim()) { flushPara(); flushList(); continue; }
      if (list && /^\s{2,}\S/.test(line)) {           // continuation of the last list item
        list.lastChild.append(document.createElement("br"));
        inline(line.trim(), list.lastChild);
        continue;
      }
      flushList();
      para.push(line);
    }
    flushPara(); flushList();
    target.replaceChildren(out);
  }

  return { render };
})();
