// SPDX-License-Identifier: GPL-3.0-only
// Tank demo, 3D view: what the scene shows for one /api/tank answer. No three.js and no GPU here, so
// demo/tank/tests/hmi3d-state.test.mjs runs it under node. hmi3d.js draws what this returns.
// ISA-101 manner (ADR 0042, ADR 0049): grey when normal; colour only for an abnormal state, and an alarm
// that nobody has acknowledged blinks (a shape turning on and off, never a blur).

/** Fraction 0..1 of the tank, or null when the plant gave no level. */
export function fillFraction(level, maxLevel) {
  if (typeof level !== "number" || !Number.isFinite(level) || !(maxLevel > 0)) return null;
  return Math.max(0, Math.min(1, level / maxLevel));
}

/**
 * state  = the /api/tank answer ({level, stop, pump, alarm, runtime, watchdog}); fields may be null.
 * config = the page CONFIG (max_level, marks).
 * unacked = alarm keys from tank.toml [hmi].alarms that are active or cleared and not acknowledged yet.
 */
export function sceneState(state, config, unacked = []) {
  const s = state || {};
  const pending = new Set(unacked);
  const fill = fillFraction(s.level, config.max_level);
  const outputs = typeof s.pump === "boolean";
  const safe = Boolean(s.watchdog && s.watchdog.safe);
  const high = s.alarm === true;
  return {
    fill,
    pump: !outputs ? "unknown" : s.pump ? "on" : "off",
    spin: outputs && s.pump === true,
    stop: s.stop === true,
    // Tank shell: alarm colour while the high level alarm is on; it blinks until acknowledged.
    shell: high ? (pending.has("level_high") ? "blink" : "alarm") : "normal",
    // Pump: alarm colour while the watchdog holds the outputs safe; blinks until acknowledged.
    pumpTone: safe ? (pending.has("watchdog_trip") ? "blink" : "alarm") : "normal",
    marks: ["low", "high", "alarm"].map((key) => ({ key, value: config.marks[key],
      at: fillFraction(config.marks[key], config.max_level) })),
  };
}

/** True when the scene changes over time (spinning pump or a blinking part) and needs more frames. */
export function animates(scene, reducedMotion) {
  if (scene.shell === "blink" || scene.pumpTone === "blink") return true;
  return scene.spin && !reducedMotion;
}

/** Blink phase: on for the first half of each period. */
export function blinkOn(ms, hz) {
  if (!(hz > 0)) return true;
  const period = 1000 / hz;
  return (ms % period) < period / 2;
}

/** The canvas's text alternative: level, pump and the abnormal parts, from the page text t(key, vars). */
export function describe(scene, t, maxLevel) {
  const parts = [scene.fill === null ? t("view3d_no_level")
    : t("view3d_level", { level: Math.round(scene.fill * maxLevel), max: maxLevel })];
  parts.push(t(scene.pump === "on" ? "view3d_pump_on" : scene.pump === "off" ? "view3d_pump_off" : "view3d_pump_unknown"));
  if (scene.shell !== "normal") parts.push(t("view3d_alarm"));
  if (scene.pumpTone !== "normal") parts.push(t("view3d_safe"));
  return parts.join(" ");
}

/** Camera orbit: azimuth in degrees, kept inside +-limit. */
export function clampAzimuth(deg, limit) {
  return Math.max(-limit, Math.min(limit, deg));
}
