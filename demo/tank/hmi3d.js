// SPDX-License-Identifier: GPL-3.0-only
// Tank demo, 3D view of the plant (ADR 0049). Educational prototype, not for controlling real machinery.
// page.html stays the whole page and keeps its 2D drawing; this module only adds the 3D view and the 2D/3D
// switch, and only when WebGL works. It listens for page.html's "tank:render" event ({state, lang, unacked})
// and draws one frame per change; it keeps drawing only while something moves (pump impeller, an
// unacknowledged alarm blinking). Sizes, view angle and rates: tank.toml [hmi3d]. Text: teks.json view3d_*.
import * as THREE from "./vendor/three-hmi.min.js";
import { sceneState, animates, blinkOn, describe, clampAzimuth } from "./hmi3d-state.js";

const CONFIG = window.TANK_PAGE.config;
const C3 = CONFIG.hmi3d;
const vessel = document.querySelector(".vessel");
const box = document.getElementById("view3d");
const labelsBox = document.getElementById("view3d-labels");
const viewSwitch = document.getElementById("view-switch");
const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function makeRenderer() {
  try {
    const r = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    return r.getContext() ? r : null;
  } catch (_) {
    return null;
  }
}

const renderer = makeRenderer();
if (renderer) start(renderer);

function start(renderer) {
  const tone = {
    panel: new THREE.Color(css("--panel")), surface: new THREE.Color(css("--surface")), ink: new THREE.Color(css("--ink")),
    steel: new THREE.Color(css("--steel")), liquid: new THREE.Color(css("--liquid")), alarm: new THREE.Color(css("--alarm")),
    rule: new THREE.Color(css("--rule")),
  };
  renderer.setClearColor(tone.panel, 1);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, C3.max_pixel_ratio));
  const canvas = renderer.domElement;
  canvas.setAttribute("role", "img");
  canvas.tabIndex = 0;
  box.prepend(canvas);

  const R = C3.tank.radius, H = C3.tank.height, P = C3.pipe_radius;
  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight(0xffffff, tone.panel, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(-4, 7, 6);
  scene.add(sun);

  const mat = (color, extra) => new THREE.MeshStandardMaterial(Object.assign({ color, roughness: 0.7, metalness: 0.1 }, extra));
  const steel = mat(tone.steel, { metalness: 0.35, roughness: 0.5 });
  const plain = mat(tone.surface);
  const mesh = (geo, material, x, y, z) => { const m = new THREE.Mesh(geo, material); m.position.set(x, y, z); scene.add(m); return m; };

  // Slab: a plain plinth a shade darker than the page, so the plant stands on something without a horizon line.
  const slab = C3.slab;
  mesh(new THREE.BoxGeometry(slab[0], slab[1], slab[2]), mat(tone.rule, { roughness: 1 }), slab[3], -slab[1] / 2, slab[4]);

  // Tank: see-through shell, solid rims (they carry the alarm colour), liquid inside.
  const shell = mesh(new THREE.CylinderGeometry(R, R, H, 64, 1, true), mat(tone.surface,
    { transparent: true, opacity: 0.32, depthWrite: false, side: THREE.DoubleSide }), 0, H / 2, 0);
  shell.renderOrder = 2;
  const roof = mesh(new THREE.CircleGeometry(R, 64), mat(tone.surface, { transparent: true, opacity: 0.5, depthWrite: false }), 0, H, 0);
  roof.rotation.x = -Math.PI / 2;
  roof.renderOrder = 3;
  const rimMat = mat(tone.ink, { roughness: 0.4 });
  for (const y of [0.01, H]) {
    const rim = mesh(new THREE.TorusGeometry(R, P * 0.45, 8, 96), rimMat, 0, y, 0);
    rim.rotation.x = Math.PI / 2;
  }
  const liquidGeo = new THREE.CylinderGeometry(R * 0.965, R * 0.965, 1, 64);
  liquidGeo.translate(0, 0.5, 0);
  const liquid = mesh(liquidGeo, mat(tone.liquid, { roughness: 0.35 }), 0, 0.02, 0);
  liquid.renderOrder = 1;

  // Level marks: thin rings at the PLC's thresholds (program.json); the alarm mark in the alarm colour.
  const markAt = {};
  for (const m of sceneState({}, CONFIG).marks) {
    const ring = mesh(new THREE.TorusGeometry(R * 1.01, P * 0.22, 6, 96), m.key === "alarm" ? mat(tone.alarm) : steel, 0, m.at * H, 0);
    ring.rotation.x = Math.PI / 2;
    markAt[m.key] = new THREE.Vector3(R * 1.02, m.at * H, 0);
  }

  // Pipes: straight runs with round joints, so no bend geometry is needed.
  const pipe = (points) => {
    for (let i = 1; i < points.length; i++) {
      const a = new THREE.Vector3(...points[i - 1]), b = new THREE.Vector3(...points[i]);
      const len = a.distanceTo(b);
      const run = mesh(new THREE.CylinderGeometry(P, P, len, 20), steel, (a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
      run.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
    }
    for (const p of points.slice(1, -1)) mesh(new THREE.SphereGeometry(P * 1.18, 16, 12), steel, ...p);
  };
  const pz = C3.pump_z, px = -R - C3.pump_gap, py = 0.42;
  pipe([[px - 0.9, py, pz], [px - 0.35, py, pz]]);                                    // suction, from the left
  pipe([[px + 0.3, py, pz], [px + 0.62, py, pz], [px + 0.62, H + 0.32, pz],             // riser
    [px + 0.62, H + 0.32, 0], [-R * 0.45, H + 0.32, 0], [-R * 0.45, H - 0.05, 0]]);    // over the roof, into the tank
  pipe([[R * 0.98, 0.3, 0], [R + C3.outlet_length, 0.3, 0]]);                          // outlet with the valve

  // Pump: motor and casing turn dark while it runs (as the 2D drawing fills in), impeller visible in front.
  const pumpMat = mat(tone.surface, { roughness: 0.55 });
  mesh(new THREE.BoxGeometry(1.15, py - 0.18, 0.62), steel, px - 0.05, (py - 0.18) / 2, pz);
  const motor = mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.62, 28), pumpMat, px - 0.38, py, pz);
  motor.rotation.z = Math.PI / 2;
  const casing = mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.26, 32), pumpMat, px + 0.08, py, pz);
  casing.rotation.x = Math.PI / 2;
  const impeller = new THREE.Group();
  impeller.position.set(px + 0.08, py, pz + 0.14);
  for (let i = 0; i < 4; i++) {
    const blade = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.07, 0.03), mat(tone.ink));
    blade.rotation.z = (i * Math.PI) / 4;
    impeller.add(blade);
  }
  scene.add(impeller);

  // Outlet valve: two cones tip to tip (the valve symbol, in the round), a stem and a handwheel. Always open.
  const vx = R + C3.outlet_length * 0.55;
  for (const side of [-1, 1]) {
    const cone = mesh(new THREE.ConeGeometry(0.2, 0.3, 24), plain, vx + side * 0.15, 0.3, 0);
    cone.rotation.z = side * Math.PI / 2;
  }
  mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.42, 10), steel, vx, 0.51, 0);
  const wheel = mesh(new THREE.TorusGeometry(0.17, 0.028, 8, 32), mat(tone.ink), vx, 0.72, 0);
  wheel.rotation.x = Math.PI / 2;

  // Labels: page text over the canvas at projected points (crisp at any pixel ratio, and in the page's font).
  const anchors = [
    { key: "pump", at: new THREE.Vector3(px - 0.2, py + 0.38, pz), cls: "" },
    { key: "valve", at: new THREE.Vector3(vx, -0.35, 0.3), cls: "" },  // below the slab edge, clear of the marks
    ...Object.entries(markAt).map(([key, at]) => ({ key, at, cls: "mark mark-" + key,
      value: CONFIG.marks[key] })),
  ];
  for (const a of anchors) {
    a.el = document.createElement("span");
    a.el.className = "view3d-label " + a.cls;
    labelsBox.append(a.el);
  }

  const camera = new THREE.PerspectiveCamera(C3.fov_deg, 1, 0.1, 100);
  const target = new THREE.Vector3(C3.target[0], C3.target[1], C3.target[2]);
  let azimuth = clampAzimuth(C3.azimuth_deg, C3.azimuth_limit_deg);
  let current = sceneState({}, CONFIG), lang = CONFIG.default_lang, teks = (k) => k;
  let width = 0, height = 0, frameRequested = false, dragging = null;

  function placeCamera() {
    const aspect = width / height || 1;
    const dist = C3.distance * Math.max(1, C3.fit_aspect / aspect);
    const az = THREE.MathUtils.degToRad(azimuth), el = THREE.MathUtils.degToRad(C3.elevation_deg);
    camera.position.set(target.x + dist * Math.cos(el) * Math.sin(az), target.y + dist * Math.sin(el),
      target.z + dist * Math.cos(el) * Math.cos(az));
    camera.aspect = aspect;
    camera.updateProjectionMatrix();
    camera.lookAt(target);
  }

  function placeLabels() {
    const v = new THREE.Vector3();
    for (const a of anchors) {
      v.copy(a.at).project(camera);
      const behind = a.cls === "" ? false : v.z > 1;
      a.el.hidden = behind;
      // Kept inside the view: a label is never cut by the edge, whatever the angle or the language.
      const x = Math.max(a.left, Math.min(width - a.right, (v.x + 1) / 2 * width));
      a.el.style.transform = `translate(${x.toFixed(1)}px, ${((1 - v.y) / 2 * height).toFixed(1)}px)`;
    }
  }

  function frame(ms) {
    frameRequested = false;
    const on = blinkOn(ms, C3.blink_hz);
    const toneFor = (state, normal) => state === "alarm" || (state === "blink" && on) ? tone.alarm : normal;
    liquid.visible = current.fill !== null;
    liquid.scale.y = Math.max(0.001, (current.fill || 0) * (H - 0.04));
    rimMat.color.copy(toneFor(current.shell, tone.ink));
    pumpMat.color.copy(current.pumpTone !== "normal" ? toneFor(current.pumpTone, tone.surface)
      : current.pump === "on" ? tone.ink : tone.surface);
    if (current.spin && !reduced.matches) impeller.rotation.z = -(ms / 1000) * C3.pump_turns_per_s * Math.PI * 2;
    placeCamera();
    renderer.render(scene, camera);
    placeLabels();
    if (vessel.dataset.view === "3d" && (dragging || animates(current, reduced.matches))) requestFrame();
  }

  function requestFrame() {
    if (!frameRequested && vessel.dataset.view === "3d") { frameRequested = true; requestAnimationFrame(frame); }
  }

  function resize() {
    width = box.clientWidth; height = box.clientHeight;
    if (!width || !height) return;
    renderer.setSize(width, height, false);
    requestFrame();
  }

  function applyText() {
    for (const a of anchors) a.el.textContent = a.value !== undefined ? String(a.value) : teks("view3d_" + a.key);
    for (const a of anchors) {  // the label's own margins (page.html .view3d-label) decide how far it reaches
      const m = getComputedStyle(a.el);
      a.left = -parseFloat(m.marginLeft) + 2;
      a.right = a.el.offsetWidth + parseFloat(m.marginLeft) + 2;
    }
    canvas.setAttribute("aria-label", describe(current, teks, CONFIG.max_level));
  }

  function setView(view) {
    vessel.dataset.view = view;
    viewSwitch.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === view)));
    try { localStorage.setItem("tank-view", view); } catch (_) { /* private mode: the choice lasts this visit */ }
    if (view === "3d") resize();
  }

  document.addEventListener("tank:render", (e) => {
    const d = e.detail;
    current = sceneState(d.state, CONFIG, d.unacked);
    lang = d.lang;
    teks = (key, vars) => window.TANK_PAGE.t(key, vars, lang);
    applyText();
    requestFrame();
  });
  viewSwitch.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));

  // Turning the view: drag sideways (vertical drags still scroll the page on a phone) or the arrow keys.
  canvas.addEventListener("pointerdown", (e) => { dragging = { x: e.clientX, az: azimuth }; canvas.setPointerCapture(e.pointerId); requestFrame(); });
  canvas.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    azimuth = clampAzimuth(dragging.az - (e.clientX - dragging.x) * C3.drag_deg_per_px, C3.azimuth_limit_deg);
    requestFrame();
  });
  const endDrag = () => { dragging = null; };
  canvas.addEventListener("pointerup", endDrag);
  canvas.addEventListener("pointercancel", endDrag);
  canvas.addEventListener("keydown", (e) => {
    const step = { ArrowLeft: C3.key_step_deg, ArrowRight: -C3.key_step_deg }[e.key];
    if (step === undefined) return;
    e.preventDefault();
    azimuth = clampAzimuth(azimuth + step, C3.azimuth_limit_deg);
    requestFrame();
  });
  new ResizeObserver(resize).observe(box);
  reduced.addEventListener?.("change", requestFrame);

  let saved = null;
  try { saved = localStorage.getItem("tank-view"); } catch (_) { saved = null; }
  viewSwitch.hidden = false;
  setView(saved === "2d" || saved === "3d" ? saved : C3.default_view);
  window.TANK_PAGE.rerender();
}
