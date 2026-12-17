// JARVIS ring: concentric glowing blue rings drawn on a canvas.
// Ring.setState("idle" | "listening" | "thinking" | "speaking"), Ring.setLevel(0..1)
const Ring = (() => {
  const canvas = document.getElementById("ring");
  const ctx = canvas.getContext("2d");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let state = "idle";
  let level = 0;       // target audio level
  let shown = 0;       // smoothed level
  let spin = 0;

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const r = canvas.getBoundingClientRect();
    canvas.width = Math.round(r.width * dpr);
    canvas.height = Math.round(r.height * dpr);
  }

  function arc(cx, cy, r, a0, a1, width, alpha, blur) {
    ctx.beginPath();
    ctx.arc(cx, cy, r, a0, a1);
    ctx.lineWidth = width;
    ctx.strokeStyle = `rgba(143, 227, 255, ${alpha})`;
    ctx.shadowColor = "rgba(43, 182, 255, 0.9)";
    ctx.shadowBlur = blur;
    ctx.stroke();
  }

  function frame(t) {
    if (canvas.width !== Math.round(canvas.clientWidth * Math.min(devicePixelRatio || 1, 2))) resize();
    const w = canvas.width, h = canvas.height, cx = w / 2, cy = h / 2;
    const R = Math.min(w, h) * 0.36;
    const s = t / 1000;
    ctx.clearRect(0, 0, w, h);

    shown += (level - shown) * 0.25;
    const energy = {
      idle: 0.35 + 0.08 * Math.sin(s * 1.6),
      listening: 0.75 + shown * 0.5,
      thinking: 0.7,
      speaking: 0.6 + shown * 0.9,
    }[state];
    spin += reduced ? 0 : { idle: 0.002, listening: 0.006, thinking: 0.05, speaking: 0.01 }[state];

    const pulse = state === "speaking" || state === "listening" ? shown * R * 0.18 : 0;
    const lw = Math.max(2, R * 0.05);

    // outer faint halo
    arc(cx, cy, R * 1.22 + pulse * 0.5, 0, Math.PI * 2, lw * 0.3, 0.18 * energy, R * 0.1);

    // main ring
    arc(cx, cy, R + pulse, 0, Math.PI * 2, lw, Math.min(1, 0.55 * energy + 0.25), R * 0.35 * energy);

    // rotating segments
    const segs = 3;
    for (let i = 0; i < segs; i++) {
      const a = spin * (i % 2 ? -1 : 1) + (i * Math.PI * 2) / segs;
      const len = state === "thinking" ? 1.1 : 0.55;
      arc(cx, cy, R * 0.8 + pulse * 0.6, a, a + len, lw * 0.6, 0.8 * energy, R * 0.15);
    }

    // inner tick ring
    ctx.shadowBlur = 0;
    const ticks = 48;
    for (let i = 0; i < ticks; i++) {
      const a = (i / ticks) * Math.PI * 2 - spin * 0.5;
      const lit = state === "speaking" ? 0.25 + shown * 0.75 * Math.abs(Math.sin(i * 0.7 + s * 6)) : 0.25;
      const r1 = R * 0.62, r2 = R * (0.66 + (i % 4 === 0 ? 0.04 : 0));
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1);
      ctx.lineTo(cx + Math.cos(a) * r2, cy + Math.sin(a) * r2);
      ctx.lineWidth = Math.max(1, lw * 0.25);
      ctx.strokeStyle = `rgba(143, 227, 255, ${lit * energy})`;
      ctx.stroke();
    }

    // core glow
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.5);
    g.addColorStop(0, `rgba(143, 227, 255, ${0.35 * energy + shown * 0.3})`);
    g.addColorStop(1, "rgba(43, 182, 255, 0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cx, cy, R * 0.5, 0, Math.PI * 2);
    ctx.fill();

    requestAnimationFrame(frame);
  }

  window.addEventListener("resize", resize);
  resize();
  requestAnimationFrame(frame);

  return {
    setState(s) { state = s; if (s === "idle" || s === "thinking") level = 0; },
    setLevel(v) { level = Math.max(0, Math.min(1, v)); },
  };
})();
