// SPDX-License-Identifier: GPL-3.0-only
// Replay of readings recorded on the QNX target (slice L8, ADR 0059). Educational prototype, not for
// controlling real machinery.
//
// The hosted copy of the tank page (docs/demo/, written by scripts/demo-static.py) loads this file
// before the page script. It sets window.TANK_SOURCE, which the page reads in place of /api/tank: one
// recorded reading per step, numbered, no clock. Recordings and step come from tank.toml [replay],
// passed in the JSON element #replay-config; words from teks.json replay_*.
// Node tests load parse/toState/Player through module.exports (demo/tank/tests/replay.test.mjs).
(function (root) {
  "use strict";

  // One JSON Lines file -> {head, rows}. The first line is the header; blank lines are skipped.
  function parse(text) {
    const lines = text.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => JSON.parse(l));
    if (!lines.length || typeof lines[0].kind !== "string") throw new Error("no header line");
    const rows = lines.slice(1);
    rows.forEach((r, i) => { if (r.n !== i) throw new Error("reading " + i + " is numbered " + r.n); });
    return { head: lines[0], rows };
  }

  const bool = (v) => (v === true || v === 1 ? true : v === false || v === 0 ? false : null);

  // One recorded row -> the state the page draws (the /api/tank shape). Rows from the tank page carry
  // every field; rows from the hog observer (results/qnx/hog-record.jsonl) carry level, pump, alarm and
  // plc only, and the rest is left undefined: the page says "not in this recording" for those.
  function toState(row, total) {
    const s = {
      level: typeof row.level === "number" ? row.level : null,
      pump: bool(row.pump), alarm: bool(row.alarm),
      runtime: typeof row.runtime === "string" ? row.runtime : typeof row.plc === "string" ? row.plc : null,
      reading: { n: row.n + 1, total },
    };
    if ("stop" in row) s.stop = bool(row.stop);
    if ("watchdog" in row) s.watchdog = row.watchdog;
    if ("advisor" in row) s.advisor = row.advisor;
    return s;
  }

  // Steps through one recording, looping at the end. read() returns the next state, or null while paused.
  function Player(rec) {
    let i = 0, paused = false;
    return {
      head: rec.head,
      total: rec.rows.length,
      read() {
        if (paused || !rec.rows.length) return null;
        const s = toState(rec.rows[i], rec.rows.length);
        i = (i + 1) % rec.rows.length;
        return s;
      },
      get paused() { return paused; },
      set paused(v) { paused = Boolean(v); },
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { parse, toState, Player };
    return;
  }

  // In the browser: wire the replay bar (#replay in page.html) and expose the source.
  const doc = root.document;
  const conf = JSON.parse(doc.getElementById("replay-config").textContent);
  const bar = doc.getElementById("replay");
  const note = doc.getElementById("replay-note");
  const play = doc.getElementById("replay-play");
  const loaded = new Map();
  let player = null, chosen = conf.recordings[0].id, failed = false;

  const page = () => root.TANK_PAGE;
  const t = (key, vars) => (page() ? page().t(key, vars) : "");

  function drawBar() {
    bar.querySelectorAll("[data-recording]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.recording === chosen)));
    play.textContent = t(player && player.paused ? "replay_play" : "replay_pause");
    play.setAttribute("aria-pressed", String(Boolean(player && player.paused)));
    play.disabled = !player;
    const head = player ? player.head : {};
    note.textContent = failed ? t("replay_failed") : !player ? t("replay_loading")
      : t("replay_note_" + chosen, { readings: player.total, from: head.stop_from + 1, to: head.stop_to, hogs: head.hogs });
  }

  async function choose(id) {
    chosen = id;
    player = null; failed = false;
    if (page()) page().reset();
    drawBar();
    try {
      if (!loaded.has(id)) {
        const rec = conf.recordings.find((r) => r.id === id);
        const res = await fetch(rec.file, { cache: "no-cache" });
        if (!res.ok) throw new Error(String(res.status));
        loaded.set(id, parse(await res.text()));
      }
      if (chosen === id) player = Player(loaded.get(id));
    } catch (_) {
      failed = true;
    }
    drawBar();
  }

  bar.hidden = false;
  bar.querySelectorAll("[data-recording]").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.recording !== chosen || !player) choose(b.dataset.recording);
  }));
  play.addEventListener("click", () => {
    if (!player) return;
    player.paused = !player.paused;
    drawBar();
  });
  doc.addEventListener("tank:lang", drawBar);

  root.TANK_SOURCE = {
    every_ms: conf.step_ms,
    read: () => (player ? player.read() : null),
  };
  choose(chosen);
})(typeof window !== "undefined" ? window : globalThis);
