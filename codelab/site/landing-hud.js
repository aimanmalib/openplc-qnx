// SPDX-License-Identifier: GPL-3.0-only
// Landing page replay (scripts/landing.py inlines this file; ADR 0063). Plays the hog recording that
// docs/demo/ also plays (results/qnx/hog-record.jsonl, copied by scripts/demo-static.py): one reading per
// step, numbered, no clock. Words come from #hud-config (codelab/site/landing.json), the step and the tank's
// full scale from demo/tank/tank.toml, colours from the CSS custom properties of codelab/site/landing.css.
(function (root) {
  "use strict";

  // Text of a .jsonl recording -> { head, rows }. The first line is the header ({"kind": ...}).
  function parse(text) {
    const lines = text.split("\n").filter((l) => l.trim());
    const head = JSON.parse(lines[0]);
    return { head, rows: lines.slice(1).map((l) => JSON.parse(l)) };
  }

  function fill(template, vars) {
    return template.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m));
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { parse, fill };
    return;
  }

  const doc = root.document;
  const conf = JSON.parse(doc.getElementById("hud-config").textContent);
  const words = conf.words;
  const canvas = doc.getElementById("hud-canvas");
  const ctx = canvas.getContext("2d", { alpha: false });
  const btn = doc.getElementById("hud-play");
  const step = doc.getElementById("hud-step");
  const out = {
    level: doc.getElementById("hud-level"), pump: doc.getElementById("hud-pump"),
    plc: doc.getElementById("hud-plc"), web: doc.getElementById("hud-web"),
  };
  const still = root.matchMedia && root.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let rec = null, i = 0, frac = 0, paused = still, last = 0, seen = true, raf = 0;

  function colours() {
    const cs = root.getComputedStyle(doc.documentElement);
    const get = (n) => cs.getPropertyValue(n).trim();
    return { face: get("--face"), rule: get("--rule"), strong: get("--rule-strong"), text: get("--text"),
      quiet: get("--quiet"), liquid: get("--liquid"), deep: get("--liquid-deep"), mono: get("--mono") };
  }
  let c = colours();

  function size() {
    const ratio = Math.min(root.devicePixelRatio || 1, conf.max_pixel_ratio);
    const w = canvas.clientWidth, h = canvas.clientHeight;
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    draw();
  }

  function setRead(el, text, state) {
    if (el.textContent !== text) el.textContent = text;
    if (state) el.dataset.state = state; else delete el.dataset.state;
  }

  function readouts(row) {
    setRead(out.level, String(row.level));
    setRead(out.pump, row.pump ? words.on : words.off, row.pump ? "on" : "");
    setRead(out.plc, row.plc);
    const rest = rec.head.rest;
    setRead(out.web, rest === "no answer" ? words.no_answer : String(rest || "-"), rest === "no answer" ? "fail" : "");
    step.textContent = fill(words.reading, { n: i + 1, total: rec.rows.length });
  }

  function draw() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    ctx.fillStyle = c.face;
    ctx.fillRect(0, 0, w, h);
    if (!rec) return;
    const rows = rec.rows, max = conf.max_level, pad = 16, tankW = Math.max(36, Math.min(64, w * 0.09));
    const top = pad + 6, bottom = h - pad - 14, plotH = bottom - top;
    const x0 = pad + tankW + 24, x1 = w - pad, plotW = x1 - x0;
    const y = (v) => bottom - (v / max) * plotH;
    const x = (k) => x0 + (k / (rows.length - 1)) * plotW;
    const now = Math.min(i + frac, rows.length - 1);
    const lo = Math.floor(now), t = now - lo;
    const level = lo + 1 < rows.length ? rows[lo].level + (rows[lo + 1].level - rows[lo].level) * t : rows[lo].level;

    // Grid: quarters of full scale.
    ctx.lineWidth = 1;
    ctx.strokeStyle = c.rule;
    ctx.beginPath();
    for (let q = 0; q <= 4; q++) {
      const yy = Math.round(y((max * q) / 4)) + 0.5;
      ctx.moveTo(x0, yy); ctx.lineTo(x1, yy);
    }
    ctx.stroke();

    // The program's switch points (from the recording header), dashed, with their words.
    ctx.font = "500 11px " + c.mono;
    ctx.textBaseline = "bottom";
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = c.strong;
    [["high", words.pump_off_above], ["low", words.pump_on_below]].forEach(([k, label]) => {
      const v = rec.head[k];
      if (typeof v !== "number") return;
      const yy = Math.round(y(v)) + 0.5;
      ctx.beginPath(); ctx.moveTo(x0, yy); ctx.lineTo(x1, yy); ctx.stroke();
      ctx.fillStyle = c.quiet;
      ctx.fillText(fill(label, { [k]: v }), x0 + 6, yy - 4);
    });
    ctx.setLineDash([]);

    // Pump strip under the plot: a mark for every reading with the pump on.
    for (let k = 0; k <= lo; k++) {
      if (!rows[k].pump || k + 1 >= rows.length) continue;
      ctx.fillStyle = c.deep;
      ctx.fillRect(x(k), bottom + 6, Math.max(1, x(Math.min(k + 1, now)) - x(k)), 6);
    }

    // The trace so far.
    ctx.strokeStyle = c.liquid;
    ctx.lineWidth = 2;
    ctx.lineJoin = "round";
    ctx.beginPath();
    ctx.moveTo(x(0), y(rows[0].level));
    for (let k = 1; k <= lo; k++) ctx.lineTo(x(k), y(rows[k].level));
    ctx.lineTo(x(now), y(level));
    ctx.stroke();
    ctx.fillStyle = c.text;
    ctx.beginPath(); ctx.arc(x(now), y(level), 4, 0, Math.PI * 2); ctx.fill();

    // The tank: outline and liquid at the current level.
    const tx = pad, ty = top, th = plotH;
    ctx.fillStyle = c.deep;
    ctx.fillRect(tx, y(level), tankW, bottom - y(level));
    ctx.fillStyle = c.liquid;
    ctx.fillRect(tx, y(level), tankW, 2);
    ctx.strokeStyle = c.strong;
    ctx.lineWidth = 1;
    ctx.strokeRect(tx + 0.5, ty + 0.5, tankW - 1, th - 1);
  }

  function frame(ts) {
    raf = 0;
    if (!rec || paused || !seen) return;
    if (!last) last = ts;
    frac += (ts - last) / conf.step_ms;
    last = ts;
    while (frac >= 1) {
      frac -= 1;
      i = (i + 1) % rec.rows.length;
      if (i === 0) frac = 0;
      readouts(rec.rows[i]);
    }
    draw();
    raf = root.requestAnimationFrame(frame);
  }

  function run() {
    last = 0;
    if (!raf && !paused && seen && rec) raf = root.requestAnimationFrame(frame);
  }

  function drawButton() {
    btn.disabled = !rec;
    btn.setAttribute("aria-pressed", String(paused));
    btn.lastChild.textContent = paused ? words.play : words.pause;
    btn.firstChild.innerHTML = paused ? '<path d="M2 1l9 5-9 5z"/>' : '<path d="M2 1h3v10H2zM7 1h3v10H7z"/>';
  }

  btn.addEventListener("click", () => {
    if (!rec) return;
    paused = !paused;
    drawButton();
    run();
  });
  if ("IntersectionObserver" in root) {
    new root.IntersectionObserver((es) => { seen = es[0].isIntersecting; run(); }).observe(canvas);
  }
  doc.addEventListener("visibilitychange", () => { seen = !doc.hidden; run(); });
  if ("ResizeObserver" in root) new root.ResizeObserver(size).observe(canvas);
  else root.addEventListener("resize", size);

  step.textContent = words.loading;
  drawButton();
  size();
  fetch(conf.recording, { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.text(); })
    .then((text) => {
      rec = parse(text);
      if (!rec.rows.length) throw new Error("empty");
      // Reduced motion: show the whole run at once, paused at its last reading.
      if (still) i = rec.rows.length - 1;
      readouts(rec.rows[i]);
      drawButton();
      if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(() => { c = colours(); draw(); });
      draw();
      run();
    })
    .catch(() => { step.textContent = words.failed; });
})(typeof window !== "undefined" ? window : globalThis);
