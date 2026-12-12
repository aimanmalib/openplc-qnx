// SPDX-License-Identifier: GPL-3.0-only
// The hosted replay's player (demo/tank/replay.js): recorded rows -> page states, with no browser.
// replay.js is a classic script (the page loads it before its own script), so it runs here in a vm
// context that gives it a module object. node --test demo/tank/tests/
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const src = readFileSync(new URL("../replay.js", import.meta.url), "utf8");
const mod = { exports: {} };
vm.runInNewContext(src, { module: mod });
const { parse, toState, Player } = mod.exports;

// Fixtures shaped like the two recordings; the values are this test's own.
const PAGE = [
  '{"kind": "normal", "readings": 2, "stop_from": 1, "stop_to": 2}',
  '{"n": 0, "level": 40, "stop": false, "pump": true, "alarm": false, "runtime": "RUNNING", "watchdog": {"state": "armed", "safe": false}, "advisor": null}',
  '{"n": 1, "level": 30, "stop": true, "pump": false, "alarm": false, "runtime": "RUNNING", "watchdog": {"state": "armed", "safe": false}, "advisor": null}',
  "",
].join("\n");
const HOG = '{"kind": "hog", "hogs": 3}\n{"n": 0, "level": 70, "pump": 0, "alarm": 1, "plc": "RUNNING"}\n';

test("parse keeps the header and the numbered readings, skipping blank lines", () => {
  const rec = parse(PAGE);
  assert.equal(rec.head.kind, "normal");
  assert.equal(rec.rows.length, 2);
});

test("parse refuses a file with no header or a gap in the numbering", () => {
  assert.throws(() => parse('{"n": 0, "level": 1}\n'), /header/);
  assert.throws(() => parse('{"kind": "x"}\n{"n": 1, "level": 1}\n'), /numbered/);
});

test("a tank page row keeps every field and gets its reading number", () => {
  const s = toState(parse(PAGE).rows[1], 2);
  assert.equal(s.reading.n, 2);
  assert.equal(s.reading.total, 2);
  assert.equal(s.stop, true);
  assert.equal(s.pump, false);
  assert.equal(s.runtime, "RUNNING");
  assert.equal(s.watchdog.state, "armed");
  assert.equal(s.advisor, null);
});

test("a hog row maps 0/1 to booleans, plc to runtime, and leaves unrecorded fields undefined", () => {
  const s = toState(parse(HOG).rows[0], 1);
  assert.equal(s.pump, false);
  assert.equal(s.alarm, true);
  assert.equal(s.runtime, "RUNNING");
  for (const k of ["stop", "watchdog", "advisor"]) assert.equal(s[k], undefined, k);
});

test("the player steps in order, loops at the end, and reads null while paused", () => {
  const p = Player(parse(PAGE));
  assert.equal(p.read().level, 40);
  assert.equal(p.read().level, 30);
  assert.equal(p.read().level, 40);
  p.paused = true;
  assert.equal(p.read(), null);
  p.paused = false;
  assert.equal(p.read().level, 30);
});

test("no recorded row carries a time", () => {
  for (const file of ["../../../docs/demo/data/normal.jsonl", "../../../docs/demo/data/hog.jsonl"]) {
    const rec = parse(readFileSync(new URL(file, import.meta.url), "utf8"));
    assert.ok(rec.rows.length > 0, file);
    for (const r of rec.rows) for (const k of ["at", "time", "age_s", "ms"]) assert.ok(!(k in r), `${file} ${k}`);
  }
});
