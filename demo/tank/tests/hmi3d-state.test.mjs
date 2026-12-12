// SPDX-License-Identifier: GPL-3.0-only
// The 3D view's data -> scene mapping (demo/tank/hmi3d-state.js), without a GPU: node --test demo/tank/tests/
import { test } from "node:test";
import assert from "node:assert/strict";
import { sceneState, animates, blinkOn, describe, clampAzimuth, fillFraction } from "../hmi3d-state.js";

// Fixture shaped like the page CONFIG; the values are this test's own, not tank.toml's.
const CONFIG = { max_level: 200, marks: { low: 50, high: 150, alarm: 190 } };
const normal = { level: 100, stop: false, pump: true, alarm: false, runtime: "RUNNING", watchdog: { state: "armed", safe: false } };

test("level becomes a fraction, clamped; no level is null", () => {
  assert.equal(fillFraction(100, 200), 0.5);
  assert.equal(fillFraction(250, 200), 1);
  assert.equal(fillFraction(-5, 200), 0);
  assert.equal(fillFraction(null, 200), null);
  assert.equal(fillFraction(Number.NaN, 200), null);
  assert.equal(sceneState({}, CONFIG).fill, null);
});

test("normal plant: grey everywhere, the pump spins", () => {
  const s = sceneState(normal, CONFIG);
  assert.deepEqual([s.fill, s.pump, s.spin, s.shell, s.pumpTone], [0.5, "on", true, "normal", "normal"]);
  assert.equal(animates(s, false), true);
  assert.equal(animates(s, true), false, "reduced motion: a running pump is drawn still");
  assert.equal(animates(sceneState({ ...normal, pump: false }, CONFIG), false), false);
});

test("marks come from the config, as fractions of the tank", () => {
  assert.deepEqual(sceneState(normal, CONFIG).marks.map((m) => [m.key, m.value, m.at]),
    [["low", 50, 0.25], ["high", 150, 0.75], ["alarm", 190, 0.95]]);
});

test("high level alarm: blinks until acknowledged, then steady alarm colour", () => {
  const on = { ...normal, level: 195, pump: false, alarm: true };
  assert.equal(sceneState(on, CONFIG, ["level_high"]).shell, "blink");
  assert.equal(sceneState(on, CONFIG, []).shell, "alarm");
  assert.equal(animates(sceneState(on, CONFIG, ["level_high"]), true), true, "an unacknowledged alarm blinks even with reduced motion");
});

test("watchdog trip: the pump takes the alarm colour", () => {
  const trip = { ...normal, pump: false, alarm: true, watchdog: { state: "tripped", safe: true } };
  assert.equal(sceneState(trip, CONFIG, ["watchdog_trip"]).pumpTone, "blink");
  assert.equal(sceneState(trip, CONFIG, []).pumpTone, "alarm");
  assert.equal(sceneState(normal, CONFIG, ["watchdog_trip"]).pumpTone, "normal");
});

test("no PLC outputs: pump unknown and still", () => {
  const s = sceneState({ level: 10, pump: null, alarm: null }, CONFIG);
  assert.deepEqual([s.pump, s.spin, s.shell], ["unknown", false, "normal"]);
});

test("blink phase and the orbit limit", () => {
  assert.equal(blinkOn(0, 1), true);
  assert.equal(blinkOn(600, 1), false);
  assert.equal(blinkOn(1100, 1), true);
  assert.equal(blinkOn(600, 0), true);
  assert.equal(clampAzimuth(95, 70), 70);
  assert.equal(clampAzimuth(-95, 70), -70);
  assert.equal(clampAzimuth(10, 70), 10);
});

test("text alternative names the level, the pump and each abnormal part", () => {
  const t = (key, vars) => key + (vars ? JSON.stringify(vars) : "");
  assert.equal(describe(sceneState(normal, CONFIG), t, 200), 'view3d_level{"level":100,"max":200} view3d_pump_on');
  const trip = sceneState({ ...normal, pump: false, alarm: true, watchdog: { safe: true } }, CONFIG, []);
  assert.equal(describe(trip, t, 200), 'view3d_level{"level":100,"max":200} view3d_pump_off view3d_alarm view3d_safe');
  assert.equal(describe(sceneState({}, CONFIG), t, 200), "view3d_no_level view3d_pump_unknown");
});
