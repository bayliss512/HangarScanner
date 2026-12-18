// Product models for the viewer, built to the manufacturers' published dimensions.
// Spot uses the official URDF meshes when they are present in /static/models/spot/
// (see models/README.md); otherwise an articulated model with Spot's real link lengths.
import * as THREE from "three";
import { OBJLoader } from "three/addons/loaders/OBJLoader.js";

const M = {
  yellow: new THREE.MeshStandardMaterial({ color: 0xf2c200, roughness: 0.55, metalness: 0.1 }),
  black: new THREE.MeshStandardMaterial({ color: 0x1b1b1b, roughness: 0.7 }),
  grey: new THREE.MeshStandardMaterial({ color: 0x8a8d91, roughness: 0.6, metalness: 0.3 }),
  dark: new THREE.MeshStandardMaterial({ color: 0x3a3d42, roughness: 0.5, metalness: 0.4 }),
  red: new THREE.MeshStandardMaterial({ color: 0xc8102e, roughness: 0.5 }),
  white: new THREE.MeshStandardMaterial({ color: 0xeeeeea, roughness: 0.6 }),
  glass: new THREE.MeshStandardMaterial({ color: 0x223344, roughness: 0.1, metalness: 0.8 }),
  craneYellow: new THREE.MeshStandardMaterial({ color: 0xe8a100, roughness: 0.6, metalness: 0.2 }),
};

function rounded(w, d, h, r, mat) {
  // rounded-rectangle extrusion (footprint w x d, height h), base at z = 0
  const s = new THREE.Shape();
  const x = -w / 2, y = -d / 2;
  s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r);
  s.lineTo(x + w, y + d - r); s.quadraticCurveTo(x + w, y + d, x + w - r, y + d);
  s.lineTo(x + r, y + d); s.quadraticCurveTo(x, y + d, x, y + d - r);
  s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y);
  const g = new THREE.ExtrudeGeometry(s, { depth: h, bevelEnabled: true, bevelSize: r * 0.3, bevelThickness: r * 0.3, bevelSegments: 2 });
  return new THREE.Mesh(g, mat);
}

function iBeam(len, depth, flange, mat) {
  const tf = Math.max(0.02, depth * 0.06), tw = Math.max(0.012, depth * 0.03);
  const s = new THREE.Shape();
  const h = depth / 2, f = flange / 2, w = tw / 2;
  s.moveTo(-f, -h); s.lineTo(f, -h); s.lineTo(f, -h + tf); s.lineTo(w, -h + tf); s.lineTo(w, h - tf);
  s.lineTo(f, h - tf); s.lineTo(f, h); s.lineTo(-f, h); s.lineTo(-f, h - tf); s.lineTo(-w, h - tf);
  s.lineTo(-w, -h + tf); s.lineTo(-f, -h + tf); s.lineTo(-f, -h);
  const g = new THREE.ExtrudeGeometry(s, { depth: len, bevelEnabled: false });
  g.translate(0, 0, -len / 2);
  return new THREE.Mesh(g, mat);
}

// Leica RTC360: base 120 x 240 mm, height 230 mm, carry handle, rotating mirror head.
export function rtc360() {
  const g = new THREE.Group();
  const base = rounded(0.24, 0.12, 0.045, 0.015, M.dark); g.add(base);
  const body = rounded(0.20, 0.12, 0.15, 0.02, M.white); body.position.z = 0.045; g.add(body);
  for (const sx of [-1, 1]) { // side posts carrying the handle
    const p = rounded(0.03, 0.10, 0.05, 0.01, M.red); p.position.set(sx * 0.085, 0, 0.195); g.add(p);
  }
  const handle = new THREE.Mesh(new THREE.TorusGeometry(0.085, 0.012, 8, 24, Math.PI), M.black);
  handle.rotation.x = Math.PI / 2; handle.position.z = 0.20; g.add(handle);
  const head = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.09, 24), M.black);
  head.rotation.z = Math.PI / 2; head.position.z = 0.115; head.position.y = 0.065; g.add(head);
  const mirror = new THREE.Mesh(new THREE.CircleGeometry(0.03, 20), M.glass);
  mirror.position.set(0, 0.071, 0.115); mirror.rotation.x = -Math.PI / 2; g.add(mirror);
  g.userData.head = head;
  return g;
}

// Leica BLK360 (2nd gen): cylinder 100 mm diameter, 165 mm tall, mirror window near the top.
export function blk360() {
  const g = new THREE.Group();
  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.13, 32), M.white);
  body.rotation.x = Math.PI / 2; body.position.z = 0.065; g.add(body);
  const head = new THREE.Mesh(new THREE.CylinderGeometry(0.048, 0.05, 0.035, 32), M.dark);
  head.rotation.x = Math.PI / 2; head.position.z = 0.1475; g.add(head);
  const win = new THREE.Mesh(new THREE.CylinderGeometry(0.0485, 0.0485, 0.02, 32, 1, true, 0, Math.PI / 2), M.glass);
  win.rotation.x = Math.PI / 2; win.position.z = 0.148; g.add(win);
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.008, 32), M.black);
  base.rotation.x = Math.PI / 2; base.position.z = 0.004; g.add(base);
  return g;
}

// Rail-clamp cantilever bracket (custom fabricated; listed in the BOM as a structure).
export function bracket(h) {
  const g = new THREE.Group();
  const post = iBeam(h, 0.1, 0.1, M.grey); post.rotation.x = Math.PI / 2; post.position.z = h / 2; g.add(post);
  const arm = iBeam(0.7, 0.08, 0.08, M.grey); arm.rotation.y = Math.PI / 2; arm.position.set(0.3, 0, h - 0.05); g.add(arm);
  return g;
}

// Boston Dynamics Spot: body 1100 x 500 mm; hip spacing 0.596 m x 0.22 m; upper leg 0.32 m;
// lower leg 0.37 m (URDF link lengths). Legs are articulated (hip roll/pitch, knee).
const SPOT_URDF_MESHES = ["body", "front_left_hip", "front_left_upper_leg", "front_left_lower_leg"];

export function spotProcedural() {
  const g = new THREE.Group();
  const body = new THREE.Group(); body.position.z = 0.52; g.add(body);
  const shell = rounded(0.86, 0.22, 0.17, 0.06, M.yellow); shell.rotation.z = 0; shell.position.z = -0.085;
  body.add(shell);
  const belly = rounded(0.80, 0.18, 0.05, 0.03, M.black); belly.position.z = -0.12; body.add(belly);
  for (const sx of [-1, 1]) { // front/rear stereo camera pods
    const cam = rounded(0.06, 0.16, 0.08, 0.02, M.black); cam.position.set(sx * 0.45, 0, -0.06); body.add(cam);
  }
  const rail = rounded(0.5, 0.06, 0.02, 0.008, M.dark); rail.position.z = 0.09; body.add(rail);
  const legs = [];
  for (const [fx, fy] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) {
    const hip = new THREE.Group(); hip.position.set(fx * 0.298, fy * 0.11, -0.05); body.add(hip);
    const hipMesh = new THREE.Mesh(new THREE.SphereGeometry(0.06, 16, 12), M.black); hip.add(hipMesh);
    const upper = new THREE.Group(); upper.position.y = fy * 0.06; hip.add(upper);
    const ul = new THREE.Mesh(new THREE.CapsuleGeometry(0.045, 0.24, 6, 12), M.yellow);
    ul.position.z = -0.16; upper.add(ul);
    const knee = new THREE.Group(); knee.position.z = -0.32; upper.add(knee);
    const ll = new THREE.Mesh(new THREE.CapsuleGeometry(0.025, 0.32, 6, 12), M.black);
    ll.position.z = -0.185; knee.add(ll);
    const foot = new THREE.Mesh(new THREE.SphereGeometry(0.035, 12, 10), M.black); foot.position.z = -0.37; knee.add(foot);
    legs.push({ hip, upper, knee, phase: (fx * fy > 0 ? 0 : Math.PI) });
  }
  const scanner = rtc360(); scanner.position.z = 0.62; scanner.scale.setScalar(1.0); g.add(scanner);
  g.userData = { legs, body, scanner, kind: "spot" };
  return g;
}

// trot gait: hip pitch and knee driven by a phase that advances with distance walked
export function animateSpot(g, walking, dist) {
  const ph = dist / 0.55 * Math.PI;
  for (const L of g.userData.legs) {
    const a = walking ? Math.sin(ph + L.phase) : 0;
    const lift = walking ? Math.max(0, Math.cos(ph + L.phase)) : 0;
    L.upper.rotation.y = 0.75 + 0.35 * a;
    L.knee.rotation.y = -1.45 - 0.35 * lift;
  }
  g.userData.body.position.z = 0.52 + (walking ? 0.01 * Math.sin(2 * ph) : 0);
}

// Hangar overhead crane: double-girder bridge spanning y, end trucks, trolley, hoist, cradle.
export function crane(spanY = 70, runwayZ = 20.9) {
  const g = new THREE.Group();
  const bridge = new THREE.Group(); g.add(bridge);
  for (const dx of [-0.8, 0.8]) {
    const gird = iBeam(spanY, 1.2, 0.5, M.craneYellow); gird.rotation.x = Math.PI / 2;
    gird.position.set(dx, 0, runwayZ + 0.7); bridge.add(gird);
  }
  for (const sy of [-1, 1]) {
    const truck = rounded(4.0, 0.6, 0.8, 0.08, M.craneYellow); truck.position.set(0, sy * (spanY / 2), runwayZ); bridge.add(truck);
  }
  const trolley = new THREE.Group(); bridge.add(trolley);
  const tb = rounded(2.4, 2.0, 0.8, 0.1, M.dark); tb.position.z = runwayZ + 1.3; trolley.add(tb);
  const drum = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.35, 1.6, 20), M.grey);
  drum.position.z = runwayZ + 1.5; trolley.add(drum);
  const rope = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 1, 8), M.black);
  rope.rotation.x = Math.PI / 2; trolley.add(rope);
  const hook = new THREE.Group(); trolley.add(hook);
  const block = rounded(0.6, 0.4, 0.8, 0.08, M.craneYellow); hook.add(block);
  const cradle = new THREE.Group(); hook.add(cradle);
  for (const a of [0, 1, 2, 3]) {
    const strut = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.75, 6), M.grey);
    strut.position.set(0.12 * Math.cos(a * Math.PI / 2), 0.12 * Math.sin(a * Math.PI / 2), -0.37);
    strut.rotation.x = Math.PI / 2; cradle.add(strut);
  }
  const plate = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.03, 24), M.grey);
  plate.rotation.x = Math.PI / 2; plate.position.z = -0.75; cradle.add(plate);
  const sc = rtc360(); sc.rotation.x = Math.PI; sc.position.z = -0.77; cradle.add(sc);
  g.userData = { bridge, trolley, hook, rope, runwayZ, scanner: sc, kind: "crane" };
  return g;
}

export function setCrane(g, bx, ty, scannerZ, dropM = 0.9) {
  const u = g.userData;
  u.bridge.position.x = bx;
  u.trolley.position.y = ty;
  const hz = scannerZ + dropM;               // bottom of the hook block
  u.hook.position.z = hz;
  const top = u.runwayZ + 1.2;
  u.rope.scale.y = Math.max(0.1, top - (hz + 0.8));
  u.rope.position.z = (top + hz + 0.8) / 2;
}

export function fixedScanner(z, deck, sensor = "rtc360") {
  const g = new THREE.Group();
  const b = bracket(z - deck - 0.25); b.position.z = deck; g.add(b);
  const s = sensor === "blk360" ? blk360() : rtc360();
  s.position.set(0.6, 0, z - (sensor === "blk360" ? 0.08 : 0.12)); g.add(s);
  g.userData = { scanner: s, kind: "fixed" };
  return g;
}

export async function trySpotURDF() {
  // official meshes are optional; the procedural model above is used when they are absent
  try {
    const r = await fetch("/static/models/spot/body.obj", { method: "HEAD" });
    if (!r.ok) return null;
    return new OBJLoader();
  } catch { return null; }
}
