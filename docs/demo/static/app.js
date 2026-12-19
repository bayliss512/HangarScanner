import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import * as models from "./models.js";

const $ = (id) => document.getElementById(id);
const AGENT_COLORS = {};
const SENSOR_NAMES = { rtc360: "Leica RTC360", blk360: "Leica BLK360" };
const fmtT = (s) => { s = Math.max(0, s); const m = Math.floor(s / 60), r = Math.floor(s % 60); return `${m}:${String(r).padStart(2, "0")}`; };

// ------------------------------------------------------------------ scene
const host = $("canvas");
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.localClippingEnabled = true;
renderer.setClearColor(0x000000, 0);                    // the stage's CSS gradient shows through
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
host.appendChild(renderer.domElement);
const labelRenderer = new CSS2DRenderer();
labelRenderer.domElement.className = "labels";
host.appendChild(labelRenderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 2000);
camera.up.set(0, 0, 1);
camera.position.set(-70, -95, 60);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 0, 5);
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;   // reflections for metal parts
scene.environmentIntensity = 0.45;
scene.add(new THREE.HemisphereLight(0xdfe8ff, 0x3a3428, 1.3));
const sun = new THREE.DirectionalLight(0xfff3e0, 1.6); sun.position.set(-40, -60, 90); scene.add(sun);
const rim = new THREE.DirectionalLight(0x9ec5ff, 0.6); rim.position.set(50, 70, 30); scene.add(rim);

function resize() {
  const w = host.clientWidth, h = host.clientHeight;
  renderer.setSize(w, h); labelRenderer.setSize(w, h); camera.aspect = w / h;
  // portrait screens: widen the vertical FOV so the hangar's width still fits (capped to limit distortion)
  const hfov = 2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(22.5)) * 1.6);
  camera.fov = camera.aspect >= 1.6 ? 45 : Math.min(70, THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(hfov / 2) / camera.aspect)));
  camera.updateProjectionMatrix();
}
addEventListener("resize", resize); resize();
if (window.ResizeObserver) new ResizeObserver(resize).observe(host);   // stacked mobile layout resizes the stage, not the window

const clipFront = new THREE.Plane(new THREE.Vector3(0, 1, 0), 35.8);     // remove y < -35.8 (front wall)
const clipRoof = new THREE.Plane(new THREE.Vector3(0, 0, -1), 23.9);     // remove z > 23.9 (roof)
const hangarMat = new THREE.MeshStandardMaterial({ color: 0xb8bcc4, roughness: 0.85, metalness: 0.05, side: THREE.DoubleSide,
  clippingPlanes: [clipFront, clipRoof] });
const objMat = new THREE.MeshStandardMaterial({ color: 0xa9c4e0, roughness: 0.5, metalness: 0.2, transparent: true, opacity: 0.3, depthWrite: false });
const layers = { hangar: new THREE.Group(), object: new THREE.Group(), points: new THREE.Group(), paths: new THREE.Group(),
  fov: new THREE.Group(), fid: new THREE.Group(), robots: new THREE.Group(), coll: new THREE.Group(), labels: new THREE.Group() };
Object.values(layers).forEach((g) => scene.add(g));

const loader = new STLLoader();
async function loadSTL(url, mat, group) {
  const buf = await (await fetch(url)).arrayBuffer();
  const geo = loader.parse(buf); geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, mat); group.clear(); group.add(mesh); return mesh;
}
loadSTL("/api/hangar.stl", hangarMat, layers.hangar);

// ------------------------------------------------------------------ state
let run = null;            // {id, mode}
let data = { agents: {}, scans: [], events: [], collisions: [], live_edge_t: 0, done: false };
let robots = {};           // agent id -> {model, kind, kf, dist}
let t = 0, playing = true, followLive = true;
let lastFrame = performance.now();
let pointsMeta = { n: 0, cap: 0, times: new Float32Array(0) };
let pointsObj = null, pointsOffset = 0, finalLoaded = false;
let scanEnd = {};          // scan id -> t_end
let pollTimer = null;

// ------------------------------------------------------------------ points
function ensurePoints(cap) {
  if (pointsObj && pointsMeta.cap >= cap) return;
  const newCap = Math.max(cap, 200000, pointsMeta.cap * 2);
  const pos = new Float32Array(newCap * 3), col = new Float32Array(newCap * 3), tim = new Float32Array(newCap);
  if (pointsObj) {
    pos.set(pointsObj.geometry.attributes.position.array.subarray(0, pointsMeta.n * 3));
    col.set(pointsObj.geometry.attributes.color.array.subarray(0, pointsMeta.n * 3));
    tim.set(pointsMeta.times.subarray(0, pointsMeta.n));
    layers.points.remove(pointsObj); pointsObj.geometry.dispose();
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setAttribute("color", new THREE.BufferAttribute(col, 3));
  g.setDrawRange(0, 0);
  pointsObj = new THREE.Points(g, new THREE.PointsMaterial({ size: 0.06, vertexColors: true, sizeAttenuation: true }));
  pointsObj.frustumCulled = false;
  layers.points.add(pointsObj);
  pointsMeta.cap = newCap; pointsMeta.times = tim;
}

function colourFor(scanId, z) {
  if ($("colour").value === "height") {
    const c = new THREE.Color(); c.setHSL(0.66 - Math.min(Math.max(z / 18, 0), 1) * 0.66, 0.75, 0.5); return c;
  }
  const s = data.scans[scanId]; const a = s ? s.agent : null;
  return new THREE.Color(AGENT_COLORS[a] ?? 0x888888);
}

function appendPoints(buf) {
  // records: x,y,z float32 + uint16 scan id (14 bytes); times must be non-decreasing
  const n = buf.byteLength / 14; if (!n) return;
  ensurePoints(pointsMeta.n + n);
  const dv = new DataView(buf);
  const pos = pointsObj.geometry.attributes.position.array, col = pointsObj.geometry.attributes.color.array;
  for (let i = 0; i < n; i++) {
    const o = i * 14, j = pointsMeta.n + i;
    const x = dv.getFloat32(o, true), y = dv.getFloat32(o + 4, true), z = dv.getFloat32(o + 8, true), s = dv.getUint16(o + 12, true);
    pos[j * 3] = x; pos[j * 3 + 1] = y; pos[j * 3 + 2] = z;
    const c = colourFor(s, z); col[j * 3] = c.r; col[j * 3 + 1] = c.g; col[j * 3 + 2] = c.b;
    pointsMeta.times[j] = scanEnd[s] ?? 0;
  }
  pointsMeta.n += n;
  pointsObj.geometry.attributes.position.needsUpdate = true;
  pointsObj.geometry.attributes.color.needsUpdate = true;
}

function loadFinalPreview(buf) {
  // final preview: sort by scan end time so a draw range reveals it in order
  const n = buf.byteLength / 14, dv = new DataView(buf);
  const idx = new Uint32Array(n), tt = new Float32Array(n);
  for (let i = 0; i < n; i++) { idx[i] = i; tt[i] = scanEnd[dv.getUint16(i * 14 + 12, true)] ?? 0; }
  idx.sort((a, b) => tt[a] - tt[b]);
  const out = new ArrayBuffer(n * 14), src = new Uint8Array(buf), dst = new Uint8Array(out);
  for (let i = 0; i < n; i++) dst.set(src.subarray(idx[i] * 14, idx[i] * 14 + 14), i * 14);
  pointsMeta.n = 0; ensurePoints(n); appendPoints(out);
}

function visibleCount(time) {
  let lo = 0, hi = pointsMeta.n;
  while (lo < hi) { const m = (lo + hi) >> 1; if (pointsMeta.times[m] <= time) lo = m + 1; else hi = m; }
  return lo;
}

// ------------------------------------------------------------------ robots
function clearLabels() { for (const l of [...layers.labels.children]) { l.element.remove(); layers.labels.remove(l); } }
function buildRobots() {
  layers.robots.clear(); layers.paths.clear(); clearLabels(); robots = {};
  let ci = 0;
  const shades = { fixed: [0x4c9aff, 0x7ab4ff, 0x2f7de0, 0x9cc7ff, 0x5c8fd6, 0x3b6fc2, 0x8fb8f0, 0x6aa6dc],
    crane: [0xffb020], ground: [0x2ee59d, 0xb17cff, 0xff5c6c, 0x2fd6e0, 0xf2d24b, 0xff7ac2] };
  const count = { fixed: 0, crane: 0, ground: 0 };
  for (const [id, a] of Object.entries(data.agents)) {
    const k0 = a.keyframes[0];
    let m;
    const col = AGENT_COLORS[id] = shades[a.kind][count[a.kind]++ % shades[a.kind].length];
    if (a.kind === "fixed") m = models.fixedScanner(k0.z, k0.z > 10 ? 12 : 6, a.sensor, col);
    else if (a.kind === "crane") m = models.crane(70, 20.9, a.sensor, col);
    else m = models.rangerMini(k0.z, a.sensor, col);
    layers.robots.add(m);
    const el = document.createElement("div"); el.className = "tag";
    el.innerHTML = `<i style="background:${hex(col)}"></i><b>${id}</b><span></span>`;
    el.onclick = () => follow(id);
    const label = new CSS2DObject(el); layers.labels.add(label);
    robots[id] = { model: m, kind: a.kind, kf: a.keyframes, label, el };
    if (a.kind !== "fixed") {
      const line = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: AGENT_COLORS[id] }));
      line.frustumCulled = false; layers.paths.add(line); robots[id].path = line;
    }
    ci++;
  }
  renderLegend();
}

const hex = (c) => "#" + c.toString(16).padStart(6, "0");
const PLATFORM = { fixed: "Catwalk", crane: "Crane", ground: "Ranger Mini" };
function renderLegend() {
  $("legend").innerHTML = `<div class="legend-h">Fleet <span class="muted">· click to follow</span></div>` +
    Object.entries(data.agents).map(([id, a]) =>
    `<button class="lg" data-id="${id}" title="${PLATFORM[a.kind]} with ${SENSOR_NAMES[a.sensor] || a.sensor}"><i style="background:${hex(AGENT_COLORS[id])}"></i><b>${id}</b><span>${PLATFORM[a.kind]}</span><em data-st="${id}"></em></button>`).join("");
  $("legend").querySelectorAll(".lg").forEach((b) => (b.onclick = () => follow(b.dataset.id)));
}

// camera follow: click a robot's tag or legend entry; click again (or drag far) to release
let following = null;
const followOff = new THREE.Vector3();
function follow(id) {
  following = following === id ? null : id;
  document.querySelectorAll(".lg, .tag").forEach((e) => e.classList.remove("on"));
  if (!following) { $("follow-chip").classList.add("hidden"); return; }
  const r = robots[id]; const p = robotPos(r, t);
  const dist = r.kind === "ground" ? 4 : r.kind === "crane" ? 14 : 6;
  followOff.copy(camera.position).sub(controls.target).setLength(dist);
  controls.target.copy(p); camera.position.copy(p).add(followOff);
  r.el.classList.add("on"); $("legend").querySelector(`[data-id="${id}"]`)?.classList.add("on");
  $("follow-chip").classList.remove("hidden"); $("follow-name").textContent = id;
}
function robotPos(r, time) {
  const [a, b, u] = kfAt(r.kf, time);
  return new THREE.Vector3(lerp(a.x, b.x, u), lerp(a.y, b.y, u), r.kind === "ground" ? 0.8 : lerp(a.z, b.z, u));
}

function kfAt(kf, time) {
  if (time <= kf[0].t) return [kf[0], kf[0], 0];
  if (time >= kf[kf.length - 1].t) return [kf[kf.length - 1], kf[kf.length - 1], 0];
  let lo = 0, hi = kf.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (kf[m].t <= time) lo = m; else hi = m; }
  const a = kf[lo], b = kf[hi]; const u = (time - a.t) / Math.max(b.t - a.t, 1e-6);
  return [a, b, u];
}
const lerp = (a, b, u) => a + (b - a) * u;
const lerpAng = (a, b, u) => { let d = ((b - a + Math.PI) % (2 * Math.PI)) - Math.PI; if (d < -Math.PI) d += 2 * Math.PI; return a + d * u; };

const STATE_TXT = { scanning: "scanning", driving: "driving", moving: "moving", idle: "idle" };
function updateRobots(time, wallDt, simDt, wall, scanning) {
  for (const [id, r] of Object.entries(robots)) {
    const [a, b, u] = kfAt(r.kf, time);
    const x = lerp(a.x, b.x, u), y = lerp(a.y, b.y, u), z = lerp(a.z, b.z, u), yaw = lerpAng(a.yaw, b.yaw, u);
    const sc = scanning[id];
    const state = sc ? "scanning" : (u > 0 && u < 1 ? a.state : "idle") || "idle";
    const anim = { dt: wallDt, simDt, wall, state, phase: sc ? sc.phase : 0, yaw, vx: 0, vy: 0, yawRate: 0 };
    if (u > 0 && u < 1 && b.t > a.t) {
      const T = b.t - a.t; anim.vx = (b.x - a.x) / T; anim.vy = (b.y - a.y) / T; anim.yawRate = (lerpAng(a.yaw, b.yaw, 1) - a.yaw) / T;
    }
    if (r.kind === "fixed") {
      r.model.position.set(x - 0.6 * Math.cos(yaw), y - 0.6 * Math.sin(yaw), 0); r.model.rotation.z = yaw;
      models.animateFixed(r.model, anim);
      r.label.position.set(x, y, z + 1.4);
    } else if (r.kind === "crane") {
      models.setCrane(r.model, lerp(a.bx ?? x, b.bx ?? x, u), lerp(a.ty ?? y, b.ty ?? y, u), z);
      models.animateCrane(r.model, anim);
      r.label.position.set(x, y, z + 3.2);
    } else {
      r.model.position.set(x, y, 0); r.model.rotation.z = yaw;
      models.animateRanger(r.model, anim);
      r.label.position.set(x, y, z + 0.9);
    }
    const bat = a.battery != null ? ` · ${Math.round(lerp(a.battery, b.battery ?? a.battery, u) * 100)}%` : "";
    const txt = (STATE_TXT[state] || state) + bat;
    if (r.txt !== txt) {
      r.txt = txt; r.el.lastChild.textContent = txt; r.el.dataset.state = state;
      const lg = $("legend").querySelector(`[data-st="${id}"]`); if (lg) { lg.textContent = STATE_TXT[state] || state; lg.dataset.state = state; }
    }
    if (r.path && $("L-paths").checked) {
      const geo = r.path.geometry, zOf = (k) => (r.kind === "ground" ? 0.05 : k + 0.3);
      if (!geo.attributes.position || geo.attributes.position.count < r.kf.length + 1)   // sized once for the whole route
        geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array((r.kf.length + 1) * 6), 3));
      const arr = geo.attributes.position.array; let n = 0;
      for (const k of r.kf) { if (k.t > time) break; arr[n * 3] = k.x; arr[n * 3 + 1] = k.y; arr[n * 3 + 2] = zOf(k.z); n++; }
      arr[n * 3] = x; arr[n * 3 + 1] = y; arr[n * 3 + 2] = zOf(z); n++;
      geo.attributes.position.needsUpdate = true; geo.setDrawRange(0, n);
    }
  }
}

// scanner field of view: a translucent dome plus the rotating laser fan while scanning
const fovPool = [];
function fovMesh(i) {
  if (!fovPool[i]) {
    const g = new THREE.Group();
    const dome = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 16, 0, Math.PI * 2, 0, Math.PI * (150 / 180)),
      new THREE.MeshBasicMaterial({ color: 0x35d0ff, transparent: true, opacity: 0.07, depthWrite: false, side: THREE.DoubleSide }));
    dome.rotation.x = Math.PI / 2; dome.rotation.x = 0; g.add(dome);
    const fan = new THREE.Mesh(new THREE.CircleGeometry(1, 32, -Math.PI / 3, Math.PI * (150 / 180)),
      new THREE.MeshBasicMaterial({ color: 0x35d0ff, transparent: true, opacity: 0.28, depthWrite: false, side: THREE.DoubleSide }));
    fan.rotation.x = Math.PI / 2; const fanHolder = new THREE.Group(); fanHolder.add(fan); g.add(fanHolder);
    g.userData = { dome, fanHolder }; layers.fov.add(g); fovPool[i] = g;
  }
  return fovPool[i];
}
function updateFOV(time) {
  let i = 0; const active = []; const byAgent = {};
  for (const s of data.scans) if (s.t_start <= time && time < s.t_end)
    byAgent[s.agent] = { phase: (time - s.t_start) / Math.max(s.t_end - s.t_start, 1e-6), scan: s };
  if ($("L-fov").checked) for (const s of data.scans) {
    if (s.t_start <= time && time < s.t_end) {
      const r = robots[s.agent]; if (!r) continue;
      const [a, b, u] = kfAt(r.kf, time);
      const g = fovMesh(i++); g.visible = true;
      const R = s.search ? 12 : 7;
      g.position.set(lerp(a.x, b.x, u), lerp(a.y, b.y, u), lerp(a.z, b.z, u)); g.scale.setScalar(R);
      g.userData.dome.rotation.set(-Math.PI / 2, 0, 0); g.userData.dome.rotation.x = Math.PI / 2 * 0 - Math.PI / 2 + Math.PI;
      g.userData.fanHolder.rotation.z = ((time - s.t_start) / (s.t_end - s.t_start)) * Math.PI * 2;
      active.push(`<span class="dotc" style="background:${hex(AGENT_COLORS[s.agent] || 0xffffff)}"></span>${s.agent} · ${s.search ? "search" : s.setting}`);
    }
  }
  for (; i < fovPool.length; i++) fovPool[i].visible = false;
  $("hud-active").innerHTML = active.length ? active.join("") : "";
  return byAgent;
}

function buildFiducials() {
  layers.fid.clear();
  const f = data.fiducials || []; if (!f.length) return;
  const geo = new THREE.CircleGeometry(0.12, 16);
  const mat = new THREE.MeshBasicMaterial({ color: 0x111111, side: THREE.DoubleSide });
  const inst = new THREE.InstancedMesh(geo, mat, f.length);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion();
  f.forEach((p, i) => {
    let n;
    if (p[2] > 20) n = new THREE.Vector3(0, 0, -1);
    else if (Math.abs(Math.abs(p[0]) - 40) < 2) n = new THREE.Vector3(-Math.sign(p[0]), 0, 0);
    else n = new THREE.Vector3(0, -Math.sign(p[1]), 0);
    q.setFromUnitVectors(new THREE.Vector3(0, 0, 1), n);
    m.compose(new THREE.Vector3(p[0], p[1], p[2]), q, new THREE.Vector3(1, 1, 1)); inst.setMatrixAt(i, m);
  });
  layers.fid.add(inst);
}

function updateCollisions(time) {
  layers.coll.clear();
  const hits = (data.collisions || []).filter((c) => c.t <= time);
  for (const c of hits) {
    if (c.x === undefined) continue;
    const s = new THREE.Mesh(new THREE.SphereGeometry(0.6, 16, 12), new THREE.MeshBasicMaterial({ color: 0xc8102e, transparent: true, opacity: 0.6 }));
    s.position.set(c.x, c.y, c.z); layers.coll.add(s);
  }
  const recent = hits.filter((c) => time - c.t < 10);
  $("collision-banner").classList.toggle("hidden", !recent.length);
  if (recent.length) $("collision-banner").textContent = `Collision: ${recent[0].agent} with ${recent[0].with}`;
}

// ------------------------------------------------------------------ playback
function maxT() { return Math.max(data.live_edge_t || 0, ...(data.scans || []).map((s) => s.t_end), 1); }
function frame(now) {
  const dt = Math.min((now - lastFrame) / 1000, 0.1); lastFrame = now;
  const t0 = t;
  if (playing && run) {
    t += dt * Number($("speed").value);
    const edge = data.done ? maxT() : (data.live_edge_t || 0);
    if (t > edge) { t = edge; }
  }
  if (run) {
    const scanning = updateFOV(t);
    updateRobots(t, dt, t - t0, now / 1000, scanning); updateCollisions(t);
    if (following && robots[following]) {                       // keep the camera's offset, move with the robot
      const p = robotPos(robots[following], t), d = p.clone().sub(controls.target);
      controls.target.add(d); camera.position.add(d);
    }
    if (pointsObj) pointsObj.geometry.setDrawRange(0, visibleCount(t));
    $("scrub").value = String(Math.round((t / maxT()) * 1000));
    $("hud-time").textContent = `t = ${fmtT(t)}  ·  ${data.done ? "complete" : "live edge " + fmtT(data.live_edge_t || 0)}`;
    $("k-time").textContent = fmtT(data.done ? maxT() : data.live_edge_t || 0);
  }
  for (const [k, g] of Object.entries({ hangar: "L-hangar", object: "L-object", points: "L-points", paths: "L-paths", fov: "L-fov", fid: "L-fid", labels: "L-labels" }))
    layers[k].visible = $(g).checked;
  $("stage").classList.toggle("no-labels", !$("L-labels").checked);
  hangarMat.clippingPlanes = $("L-roof").checked ? [clipFront] : [clipFront, clipRoof];
  controls.update(); renderer.render(scene, camera); labelRenderer.render(scene, camera);
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
window.__viewer = { camera, controls, scene, layers };   // for inspection and screenshots

$("play").onclick = () => { playing = !playing; $("play").textContent = playing ? "❚❚" : "▶"; };
$("play").textContent = "❚❚";
$("live").onclick = () => { t = data.done ? maxT() : data.live_edge_t || 0; playing = true; };
$("scrub").oninput = () => { t = (Number($("scrub").value) / 1000) * maxT(); };
$("colour").onchange = () => { if (run && finalLoaded) fetchFinal(); };

// ------------------------------------------------------------------ server
async function poll() {
  if (!run) return;
  const st = await (await fetch(`/api/runs/${run.id}`)).json();
  const pill = $("state-pill"); pill.textContent = st.state + (st.queue_position ? ` (#${st.queue_position} in queue)` : "");
  pill.className = "pill " + st.state;
  $("log").textContent = (st.log || []).join("\n"); $("log").scrollTop = 1e9;
  const showViewer = run.mode === "live" || st.state === "done";
  if (showViewer && (st.state === "running" || st.state === "done")) {
    const p = await (await fetch(`/api/runs/${run.id}/partial`)).json();
    const firstAgents = !Object.keys(robots).length && Object.keys(p.agents || {}).length;
    data = p; scanEnd = {}; (p.scans || []).forEach((s) => (scanEnd[s.id] = s.t_end));
    if (firstAgents) { buildRobots(); buildFiducials(); }
    for (const [id, r] of Object.entries(robots)) if (p.agents?.[id]) r.kf = p.agents[id].keyframes;   // live runs grow
    if (!finalLoaded) {
      const buf = await (await fetch(`/api/runs/${run.id}/points?offset=${pointsOffset}`)).arrayBuffer();
      appendPoints(buf); pointsOffset += buf.byteLength / 14;
    }
    if (!layers.object.children.length) loadSTL(`/api/runs/${run.id}/file/object.stl`, objMat, layers.object).catch(() => {});
    $("k-scans").textContent = (p.scans || []).length;
    $("k-points").textContent = (p.scans || []).reduce((a, s) => a + s.n_object, 0).toLocaleString();
    $("k-coll").textContent = (p.collisions || []).length;
  }
  if (st.state === "done") {
    $("downloads").classList.remove("hidden");
    $("dl-ply").href = `/api/runs/${run.id}/file/scan.ply`;
    $("dl-report").href = `/api/runs/${run.id}/file/report.html`;
    $("dl-log").href = `/api/runs/${run.id}/file/replay.json`;
    showFinal(st.summary || {});
    if (!finalLoaded) await fetchFinal();
    clearInterval(pollTimer); pollTimer = null;
    if (run.mode === "background" && t === 0) t = maxT();
  } else if (st.state === "error") {
    clearInterval(pollTimer); pollTimer = null;
  }
}

async function fetchFinal() {
  const buf = await (await fetch(`/api/runs/${run.id}/file/preview.bin`)).arrayBuffer();
  finalLoaded = true; loadFinalPreview(buf);
}

function showFinal(s) {
  const sc = s.score || {}; const reg = s.registration_error_vs_truth || {};
  $("final").classList.remove("hidden");
  $("final").innerHTML = `<h3>Result</h3><table>
    <tr><td>Time to full scan</td><td><b>${((s.time_to_full_scan_s || 0) / 60).toFixed(1)} min</b></td></tr>
    <tr><td>Coverage within 3 mm</td><td><b>${((sc.coverage_3mm || 0) * 100).toFixed(1)} %</b></td></tr>
    <tr><td>Coverage within 100 mm</td><td><b>${((sc.coverage_100mm || 0) * 100).toFixed(1)} %</b></td></tr>
    <tr><td>RMS point error</td><td><b>${(sc.rms_mm ?? 0).toFixed(2)} mm</b></td></tr>
    <tr><td>Points in PLY</td><td>${(s.n_points || 0).toLocaleString()}</td></tr>
    <tr><td>Scan pose error (RMS, audit)</td><td>${(reg.rms_mm ?? 0).toFixed(2)} mm</td></tr>
    <tr><td>Collisions</td><td>${(s.collisions || []).length}</td></tr></table>
    <p class="muted small">Coverage and RMS are a simulator-side check against the uploaded STL after the run.</p>`;
}

function openRun(id, mode) {
  run = { id, mode }; t = 0; followLive = true; finalLoaded = false; pointsOffset = 0;
  pointsMeta.n = 0; if (pointsObj) pointsObj.geometry.setDrawRange(0, 0);
  data = { agents: {}, scans: [], events: [], collisions: [], live_edge_t: 0, done: false };
  robots = {}; layers.robots.clear(); layers.paths.clear(); layers.object.clear(); clearLabels();
  following = null; $("follow-chip").classList.add("hidden"); $("empty").classList.add("hidden");
  $("status-card").classList.remove("hidden"); $("runs-card").classList.add("hidden");
  $("downloads").classList.add("hidden"); $("final").classList.add("hidden");
  $("run-id").textContent = id; $("status-title").textContent = mode === "live" ? "Live run" : "Background run";
  location.hash = `run=${id}&mode=${mode}`;
  clearInterval(pollTimer); pollTimer = setInterval(poll, 1500); poll();
  showStage();
}

// ------------------------------------------------------------------ small screens
const isNarrow = () => matchMedia("(max-width: 820px)").matches;
function toggler(btn, target, cls = "open") {
  $(btn).onclick = () => { const on = $(target).classList.toggle(cls); $(btn).setAttribute("aria-expanded", on); };
}
toggler("legend-btn", "legend");
toggler("layers-btn", "controls");
$("follow-chip").onclick = () => following && follow(following);
const showStage = () => { if (isNarrow()) window.scrollTo({ top: 0, behavior: "smooth" }); };
const showCard = (id) => { if (isNarrow()) $(id).scrollIntoView({ behavior: "smooth", block: "start" }); };

$("stl").onchange = () => { $("stl-name").textContent = $("stl").files[0]?.name || "Choose STL file"; };
$("upload-form").onsubmit = async (e) => {
  e.preventDefault();
  const f = $("stl").files[0]; if (!f) return;
  const mode = document.querySelector("input[name=mode]:checked").value;
  const fd = new FormData(); fd.append("file", f); fd.append("mode", mode);
  $("start").disabled = true; $("upload-msg").textContent = "Uploading…";
  const r = await fetch("/api/runs", { method: "POST", body: fd });
  $("start").disabled = false;
  if (!r.ok) { $("upload-msg").textContent = "Upload failed: " + (await r.text()); return; }
  const j = await r.json(); $("upload-msg").textContent = "";
  openRun(j.id, mode);
};
$("nav-new").onclick = (e) => { e.preventDefault(); $("status-card").classList.add("hidden"); $("runs-card").classList.add("hidden"); showCard("upload-card"); };
$("nav-runs").onclick = async (e) => {
  e.preventDefault();
  const list = await (await fetch("/api/runs")).json();
  $("runs-list").innerHTML = list.map((r) => `<li><a href="#run=${r.id}&mode=live">${r.filename || r.id}</a> <span class="pill ${r.state}">${r.state}</span><br><span class="mono small muted">${r.id}</span></li>`).join("") || "<li class='muted'>No runs yet.</li>";
  $("runs-card").classList.remove("hidden");
  showCard("runs-card");
};
function fromHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get("run") && (!run || run.id !== h.get("run"))) openRun(h.get("run"), h.get("mode") || "live");
}
addEventListener("hashchange", fromHash); fromHash();
