// Product models for the viewer, built to the manufacturers' published dimensions, with
// animation hooks: swerve steering and rolling wheels, spinning lidar and scanner heads,
// status lights, crane wheels, hoist drum and warning beacon.
import * as THREE from "three";

const std = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.55, metalness: 0.1, ...o });
const M = {
  body: std(0x2a2e35, { roughness: 0.42, metalness: 0.35 }),
  shell: std(0x3a4049, { roughness: 0.38, metalness: 0.3 }),
  black: std(0x15171a, { roughness: 0.75 }),
  rubber: std(0x0e0f11, { roughness: 0.95, side: THREE.DoubleSide }),
  alu: std(0xc3c8cf, { roughness: 0.3, metalness: 0.85 }),
  steel: std(0x6f757d, { roughness: 0.45, metalness: 0.65 }),
  grey: std(0x8a8f96, { roughness: 0.5, metalness: 0.4 }),
  white: std(0xf1f1ec, { roughness: 0.35, metalness: 0.05 }),
  glass: std(0x07131f, { roughness: 0.05, metalness: 0.9 }),
  red: std(0xd0142c, { roughness: 0.4 }),
  yellow: std(0xf5c400, { roughness: 0.45 }),
  craneYellow: std(0xf0a400, { roughness: 0.45, metalness: 0.3 }),
  hazard: std(0x1a1a1a, { roughness: 0.6 }),
};
const glow = (color, intensity = 1.5) =>
  new THREE.MeshStandardMaterial({ color: 0x0a0a0a, emissive: color, emissiveIntensity: intensity, roughness: 0.3 });

// ------------------------------------------------------------------ primitives
function rounded(w, d, h, r, mat) {
  // rounded-rectangle extrusion (footprint w x d, height h), base at z = 0
  const s = new THREE.Shape();
  const x = -w / 2, y = -d / 2;
  s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r);
  s.lineTo(x + w, y + d - r); s.quadraticCurveTo(x + w, y + d, x + w - r, y + d);
  s.lineTo(x + r, y + d); s.quadraticCurveTo(x, y + d, x, y + d - r);
  s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y);
  const b = Math.min(r * 0.3, h * 0.3);
  const g = new THREE.ExtrudeGeometry(s, { depth: Math.max(h - 2 * b, 1e-3), bevelEnabled: true, bevelSize: b, bevelThickness: b, bevelSegments: 3, curveSegments: 6 });
  g.translate(0, 0, b);
  return new THREE.Mesh(g, mat);
}
function box(w, d, h, mat, x = 0, y = 0, z = 0) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), mat); m.position.set(x, y, z); return m;
}
function cylZ(r1, r2, h, mat, seg = 24) {           // cylinder along z, centred
  const g = new THREE.CylinderGeometry(r1, r2, h, seg); g.rotateX(Math.PI / 2); return new THREE.Mesh(g, mat);
}
function cylY(r, h, mat, seg = 24) { return new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, seg), mat); }
function cylX(r, h, mat, seg = 24) {
  const g = new THREE.CylinderGeometry(r, r, h, seg); g.rotateZ(Math.PI / 2); return new THREE.Mesh(g, mat);
}
// a strut between two points
function strut(a, b, r, mat) {
  const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b);
  const m = cylY(r, A.distanceTo(B), mat, 8);
  m.position.copy(A).add(B).multiplyScalar(0.5);
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), B.clone().sub(A).normalize());
  return m;
}
const at = (m, x, y, z) => { m.position.set(x, y, z); return m; };

// soft contact shadow, shared texture
let shadowTex = null;
function contactShadow(w, d, opacity = 0.55) {
  if (!shadowTex) {
    const c = document.createElement("canvas"); c.width = c.height = 128;
    const x = c.getContext("2d"), gr = x.createRadialGradient(64, 64, 8, 64, 64, 64);
    gr.addColorStop(0, "rgba(0,0,0,1)"); gr.addColorStop(0.55, "rgba(0,0,0,.55)"); gr.addColorStop(1, "rgba(0,0,0,0)");
    x.fillStyle = gr; x.fillRect(0, 0, 128, 128);
    shadowTex = new THREE.CanvasTexture(c);
  }
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d),
    new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, opacity, depthWrite: false }));
  m.position.z = 0.004; m.renderOrder = -1;
  return m;
}

// ------------------------------------------------------------------ scanners
// Leica BLK360 (2nd gen): cylinder 100 mm diameter, 165 mm tall. The upper half turns about
// the vertical axis during a scan; a status light ring sits at the seam.
export function blk360() {
  const g = new THREE.Group();
  g.add(at(cylZ(0.046, 0.046, 0.008, M.black, 32), 0, 0, 0.004));
  g.add(at(cylZ(0.05, 0.05, 0.07, M.white, 40), 0, 0, 0.043));
  const ringMat = glow(0xffffff, 0.6);
  g.add(at(cylZ(0.0505, 0.0505, 0.006, ringMat, 40), 0, 0, 0.081));
  const head = new THREE.Group(); head.position.z = 0.084; g.add(head);
  head.add(at(cylZ(0.05, 0.048, 0.066, M.white, 40), 0, 0, 0.033));
  for (const s of [1, -1]) head.add(box(0.034, 0.012, 0.05, M.glass, 0, s * 0.045, 0.034));   // window slots
  head.add(at(cylZ(0.048, 0.044, 0.012, M.black, 40), 0, 0, 0.072));
  for (let i = 0; i < 4; i++) {                                    // camera ring on the cap edge
    const a = i * Math.PI / 2 + Math.PI / 4;
    const c = at(cylX(0.006, 0.006, M.glass, 10), 0.046 * Math.cos(a), 0.046 * Math.sin(a), 0.06);
    c.rotation.z = a; head.add(c);
  }
  g.userData = { type: "blk360", head, ringMat };
  return g;
}

// Leica RTC360: 120 x 240 mm base, 230 mm tall, carry handle, rotating mirror head.
export function rtc360() {
  const g = new THREE.Group();
  const yoke = new THREE.Group(); g.add(yoke);
  yoke.add(rounded(0.24, 0.12, 0.045, 0.015, M.black));
  yoke.add(at(rounded(0.20, 0.12, 0.15, 0.02, M.white), 0, 0, 0.045));
  for (const sx of [-1, 1]) yoke.add(at(rounded(0.03, 0.10, 0.05, 0.01, M.red), sx * 0.085, 0, 0.19));
  const handle = new THREE.Mesh(new THREE.TorusGeometry(0.085, 0.012, 8, 24, Math.PI), M.black);
  handle.rotation.x = Math.PI / 2; handle.position.z = 0.205; yoke.add(handle);
  const mirror = new THREE.Group(); mirror.position.set(0, 0, 0.12); yoke.add(mirror);
  mirror.add(cylX(0.04, 0.1, M.black));
  mirror.add(box(0.06, 0.005, 0.05, M.glass, 0, 0.04, 0));
  const ringMat = glow(0xffffff, 0.5);
  yoke.add(box(0.05, 0.004, 0.006, ringMat, 0, 0.061, 0.03));
  g.userData = { type: "rtc360", head: yoke, mirror, ringMat };
  return g;
}

const SCAN_COL = new THREE.Color(0x35d0ff), IDLE_COL = new THREE.Color(0xffffff);
// scanning: head turns once per scan; light ring pulses cyan
export function animateScanner(sc, s) {
  const u = sc.userData; if (!u || !u.head) return;
  if (s.scanning) {
    u.head.rotation.z = s.phase * Math.PI * 2;
    if (u.mirror) u.mirror.rotation.x += s.dt * 25;
    u.ringMat.emissive.copy(SCAN_COL); u.ringMat.emissiveIntensity = 1.4 + 0.9 * Math.sin(s.wall * 8);
  } else {
    u.ringMat.emissive.copy(IDLE_COL); u.ringMat.emissiveIntensity = 0.35;
  }
}

// ------------------------------------------------------------------ fixed scanner bracket
// Rail-clamp cantilever bracket (custom fabricated; listed in the BOM as a structure).
export function bracket(h) {
  const g = new THREE.Group();
  g.add(box(0.30, 0.22, 0.02, M.steel, 0, 0, 0.01));                         // clamp plate on the catwalk rail
  for (const s of [-1, 1]) g.add(box(0.30, 0.02, 0.07, M.steel, 0, s * 0.1, -0.025));   // clamp jaws
  for (const [x, y] of [[-0.11, -0.08], [0.11, -0.08], [-0.11, 0.08], [0.11, 0.08]])
    g.add(at(cylZ(0.012, 0.012, 0.03, M.alu, 8), x, y, 0.03));
  g.add(box(0.08, 0.08, h, M.craneYellow, 0, 0, h / 2 + 0.02));               // post
  g.add(box(0.68, 0.06, 0.06, M.craneYellow, 0.32, 0, h - 0.01));             // arm
  g.add(strut([0, 0, h - 0.45], [0.42, 0, h - 0.04], 0.015, M.steel));        // diagonal brace
  g.add(box(0.12, 0.12, 0.012, M.alu, 0.6, 0, h + 0.025));                    // end plate
  g.add(strut([0.05, 0.045, 0.05], [0.05, 0.045, h - 0.02], 0.008, M.black)); // cable conduit
  g.add(at(rounded(0.1, 0.06, 0.12, 0.01, M.shell), 0, 0.07, h * 0.45));      // junction box
  return g;
}

export function fixedScanner(z, deck, sensor = "rtc360", color = 0x4c9aff) {
  const g = new THREE.Group();
  const h = z - deck - 0.25;
  const b = bracket(h); b.position.z = deck; g.add(b);
  g.add(box(0.082, 0.082, 0.04, glow(color, 0.9), 0, 0, deck + h * 0.8));    // agent-coloured band
  const base = z - (sensor === "blk360" ? 0.08 : 0.12);
  g.add(strut([0.6, 0, deck + h + 0.03], [0.6, 0, base - 0.02], 0.022, M.alu));  // riser
  g.add(at(cylZ(0.05, 0.055, 0.03, M.black, 24), 0.6, 0, base - 0.015));         // tribrach
  const s = sensor === "blk360" ? blk360() : rtc360();
  s.position.set(0.6, 0, base); g.add(s);
  g.userData = { scanner: s, kind: "fixed" };
  return g;
}

// ------------------------------------------------------------------ Ranger Mini
const WHEEL_R = 0.115;
function wheel() {
  const w = new THREE.Group();
  const R = WHEEL_R, W = 0.085, r0 = R * 0.6, c = 0.02;
  const prof = [[r0, -W / 2], [R - c, -W / 2], [R - c * 0.25, -W / 2 + c * 0.35], [R, -W / 2 + c], [R, W / 2 - c],
    [R - c * 0.25, W / 2 - c * 0.35], [R - c, W / 2], [r0, W / 2]].map(([x, y]) => new THREE.Vector2(x, y));
  w.add(new THREE.Mesh(new THREE.LatheGeometry(prof, 36), M.rubber));
  const tread = new THREE.InstancedMesh(new THREE.BoxGeometry(0.012, W * 0.86, 0.008), M.black, 18);
  const mm = new THREE.Matrix4();
  for (let i = 0; i < 18; i++) {
    const a = (i / 18) * Math.PI * 2;
    mm.makeRotationY(a).setPosition(Math.sin(a) * (R + 0.001), 0, Math.cos(a) * (R + 0.001));
    tread.setMatrixAt(i, mm);
  }
  w.add(tread);
  w.add(cylY(r0 + 0.002, W * 0.92, M.alu, 28));                     // rim / hub motor
  for (const s of [1, -1]) {
    w.add(at(cylY(0.028, 0.008, M.black, 16), 0, s * W * 0.47, 0));
    for (let i = 0; i < 5; i++) {                                    // spokes make the rolling visible
      const a = (i / 5) * Math.PI * 2;
      const sp = box(0.014, 0.006, r0 - 0.03, M.steel, Math.sin(a) * (r0 / 2 + 0.008), s * W * 0.47, Math.cos(a) * (r0 / 2 + 0.008));
      sp.rotation.y = a; w.add(sp);
    }
  }
  return w;
}

// AgileX Ranger Mini 3.0: 720 x 500 x 345 mm incl. wheels, four independently steered hub-motor
// wheels (wheelbase 494 mm, track 364 mm). A 40 x 40 mm aluminium mast carries the laser
// scanner; a SLAMTEC RPLIDAR S3 on the front deck is the obstacle sensor.
export function rangerMini(scannerZ = 1.2, sensor = "blk360", color = 0x2ecc71) {
  const g = new THREE.Group();
  g.add(contactShadow(1.05, 0.85));
  const body = new THREE.Group(); g.add(body);

  // chassis core between the wheels, nose blocks, upper shell over the wheels, aluminium top plate
  body.add(at(rounded(0.38, 0.25, 0.15, 0.03, M.body), 0, 0, 0.085));
  for (const s of [-1, 1]) body.add(at(rounded(0.12, 0.27, 0.13, 0.03, M.body), s * 0.29, 0, 0.1));
  body.add(at(rounded(0.70, 0.48, 0.075, 0.06, M.shell), 0, 0, 0.238));
  body.add(at(rounded(0.64, 0.42, 0.012, 0.04, M.alu), 0, 0, 0.313));
  for (const s of [-1, 1]) body.add(box(0.58, 0.02, 0.02, M.black, 0, s * 0.16, 0.335));   // payload rails

  // bumpers with light bars: white at the front, red at the rear
  const headMat = glow(0xfff4d6, 1.2), tailMat = glow(0xff2a2a, 0.9);
  for (const s of [-1, 1]) {
    body.add(at(rounded(0.05, 0.46, 0.07, 0.02, M.black), s * 0.355, 0, 0.14));
    body.add(box(0.006, 0.30, 0.014, s > 0 ? headMat : tailMat, s * 0.381, 0, 0.178));
    for (const t of [-1, 1]) body.add(box(0.006, 0.05, 0.03, s > 0 ? headMat : tailMat, s * 0.378, t * 0.195, 0.268));
  }
  // agent-coloured side stripes match the path colour
  const accent = glow(color, 0.8);
  for (const s of [-1, 1]) body.add(box(0.50, 0.004, 0.02, accent, 0, s * 0.242, 0.275));

  // wheels on steering modules
  const wheels = [];
  for (const [fx, fy] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) {
    const x = fx * 0.247, y = fy * 0.182;
    const steer = new THREE.Group(); steer.position.set(x, y, WHEEL_R); g.add(steer);
    steer.add(at(cylZ(0.032, 0.032, 0.05, M.black, 16), 0, 0, 0.125));      // steering motor
    steer.add(box(0.03, 0.014, 0.12, M.steel, 0, -fy * 0.052, 0.06));        // fork
    const spin = wheel(); steer.add(spin);
    wheels.push({ steer, spin, x, y, angle: 0, target: 0, speed: 0 });
  }

  // compute box, e-stop, antenna, status beacon
  body.add(at(rounded(0.18, 0.15, 0.07, 0.015, M.black), 0.09, 0, 0.32));
  for (let i = 0; i < 5; i++) body.add(box(0.12, 0.004, 0.004, M.steel, 0.09, -0.076, 0.335 + i * 0.01));
  body.add(box(0.06, 0.06, 0.03, M.yellow, -0.29, 0.17, 0.335));
  body.add(at(cylZ(0.022, 0.024, 0.02, M.red, 20), -0.29, 0.17, 0.36));
  body.add(strut([-0.29, -0.17, 0.32], [-0.29, -0.17, 0.52], 0.004, M.black));
  body.add(at(cylZ(0.008, 0.008, 0.03, M.black, 8), -0.29, -0.17, 0.52));
  const beaconMat = glow(0x2ecc71, 1.2);
  body.add(at(cylZ(0.02, 0.02, 0.02, M.black, 16), -0.2, -0.13, 0.33));
  body.add(at(cylZ(0.017, 0.017, 0.04, beaconMat, 16), -0.2, -0.13, 0.36));

  // RPLIDAR S3 on a riser at the front
  body.add(box(0.07, 0.07, 0.03, M.black, 0.27, 0, 0.335));
  body.add(box(0.056, 0.056, 0.018, M.body, 0.27, 0, 0.359));
  const lidar = new THREE.Group(); lidar.position.set(0.27, 0, 0.383); body.add(lidar);
  lidar.add(cylZ(0.027, 0.027, 0.03, M.black, 24));
  lidar.add(cylZ(0.0275, 0.0275, 0.01, glow(0x8a1010, 0.6), 24));
  lidar.add(box(0.012, 0.01, 0.006, M.alu, 0.022, 0, 0.016));        // marker shows the turret spinning

  // mast: 40 x 40 extrusion with slots, base plate, gussets, cable; tribrach and scanner on top
  const top = scannerZ - (sensor === "blk360" ? 0.08 : 0.12);
  const mx = -0.08, mz0 = 0.325, mh = top - 0.02 - mz0;
  body.add(box(0.12, 0.12, 0.01, M.alu, mx, 0, mz0 + 0.005));
  body.add(box(0.04, 0.04, mh, M.alu, mx, 0, mz0 + mh / 2));
  for (const [dx, dy, w, d] of [[0.0201, 0, 0.002, 0.008], [-0.0201, 0, 0.002, 0.008], [0, 0.0201, 0.008, 0.002], [0, -0.0201, 0.008, 0.002]])
    body.add(box(w, d, mh * 0.98, M.black, mx + dx, dy, mz0 + mh / 2));
  for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]])
    body.add(strut([mx + dx * 0.055, dy * 0.055, mz0 + 0.01], [mx + dx * 0.021, dy * 0.021, mz0 + 0.09], 0.004, M.alu));
  body.add(strut([mx - 0.03, 0.0, mz0 + 0.02], [mx - 0.03, 0.0, top - 0.04], 0.005, M.black));
  body.add(at(cylZ(0.05, 0.055, 0.02, M.black, 24), mx, 0, top - 0.01));
  const scanner = sensor === "blk360" ? blk360() : rtc360();
  scanner.position.set(mx, 0, top); body.add(scanner);

  g.userData = { wheels, scanner, lidar, beaconMat, headMat, body, kind: "ground" };
  return g;
}

const BEACON = { idle: new THREE.Color(0x2ecc71), driving: new THREE.Color(0xffa31a), scanning: new THREE.Color(0x35d0ff) };
// s: { dt (wall s), simDt, vx, vy (world m/s), yaw, yawRate, state, phase, wall }
export function animateRanger(g, s) {
  const u = g.userData;
  const c = Math.cos(s.yaw), sn = Math.sin(s.yaw);
  const vbx = c * s.vx + sn * s.vy, vby = -sn * s.vx + c * s.vy, w = s.yawRate || 0;
  const moving = Math.hypot(vbx, vby) > 0.02 || Math.abs(w) > 0.02;
  for (const W of u.wheels) {
    if (moving) {                                     // swerve kinematics: each wheel points along its own velocity
      const wx = vbx - w * W.y, wy = vby + w * W.x;
      let a = Math.atan2(wy, wx), sp = Math.hypot(wx, wy);
      if (a > Math.PI / 2) { a -= Math.PI; sp = -sp; } else if (a < -Math.PI / 2) { a += Math.PI; sp = -sp; }
      W.target = a; W.speed = sp;
    } else W.speed = 0;
    const da = W.target - W.angle;
    W.angle += Math.sign(da) * Math.min(Math.abs(da), 7 * s.dt + 4 * Math.abs(s.simDt));   // keeps up when fast-forwarding
    W.steer.rotation.z = W.angle;
    W.spin.rotation.y += THREE.MathUtils.clamp(W.speed * s.simDt / WHEEL_R, -0.6, 0.6);
  }
  u.lidar.rotation.z += s.dt * 9;
  const st = s.state === "scanning" ? "scanning" : moving ? "driving" : "idle";
  u.beaconMat.emissive.copy(BEACON[st]);
  u.beaconMat.emissiveIntensity = st === "driving" ? (Math.sin(s.wall * 10) > 0 ? 2.2 : 0.25)
    : st === "scanning" ? 1.2 + 0.8 * Math.sin(s.wall * 6) : 1.0;
  u.headMat.emissiveIntensity = moving ? 1.8 : 0.6;
  u.body.position.z = moving ? 0.003 * Math.sin(s.wall * 23) : 0;      // a little ride vibration
  animateScanner(u.scanner, { scanning: st === "scanning", phase: s.phase, dt: s.dt, wall: s.wall });
}

// ------------------------------------------------------------------ crane
// Hangar overhead crane: double box-girder bridge spanning y, end trucks with wheels on the
// runway, trolley with hoist and drum, two-fall rope to a hook block, cradle with the scanner.
export function crane(spanY = 70, runwayZ = 20.9, sensor = "rtc360", color = 0xffb020) {
  const g = new THREE.Group();
  const bridge = new THREE.Group(); g.add(bridge);
  for (const dx of [-0.8, 0.8]) {
    bridge.add(at(rounded(0.5, spanY, 1.2, 0.06, M.craneYellow), dx, 0, runwayZ + 0.1));
    bridge.add(box(0.08, spanY, 0.08, M.steel, dx, 0, runwayZ + 1.34));                       // trolley rail
    for (let y = -spanY / 2 + 2; y < spanY / 2 - 1; y += 4)                                    // stiffeners
      bridge.add(box(0.52, 0.04, 1.1, M.steel, dx, y, runwayZ + 0.7));
  }
  bridge.add(box(1.2, spanY - 6, 0.04, M.steel, -1.65, 0, runwayZ + 0.12));                    // walkway
  bridge.add(box(0.04, spanY - 6, 0.04, M.yellow, -2.2, 0, runwayZ + 1.1));                    // handrail
  const truckWheels = [];
  for (const sy of [-1, 1]) {
    bridge.add(at(rounded(4.4, 0.7, 0.9, 0.08, M.craneYellow), 0, sy * (spanY / 2), runwayZ - 0.2));
    for (const sx of [-1.6, 1.6]) {
      const wh = at(cylY(0.3, 0.16, M.steel, 20), sx, sy * (spanY / 2), runwayZ - 0.25); bridge.add(wh);
      wh.add(box(0.5, 0.17, 0.06, M.black)); truckWheels.push(wh);
    }
    bridge.add(at(cylY(0.22, 0.5, M.body, 16), 0, sy * (spanY / 2 - 0.6), runwayZ + 0.1));      // travel drive
  }
  const trolley = new THREE.Group(); bridge.add(trolley);
  trolley.add(at(rounded(2.6, 2.2, 0.35, 0.08, M.craneYellow), 0, 0, runwayZ + 1.42));
  const trolleyWheels = [];
  for (const dx of [-0.8, 0.8]) for (const dy of [-0.85, 0.85]) {
    const wh = at(cylX(0.16, 0.12, M.steel, 16), dx, dy, runwayZ + 1.5); trolley.add(wh);
    wh.add(box(0.13, 0.25, 0.04, M.black)); trolleyWheels.push(wh);
  }
  const drum = at(cylX(0.38, 1.5, M.grey, 24), 0, 0.2, runwayZ + 2.1); trolley.add(drum);
  for (let i = -6; i <= 6; i++) drum.add(at(cylX(0.39, 0.03, M.steel, 24), i * 0.1, 0, 0));
  drum.add(box(1.52, 0.05, 0.05, M.black, 0, 0, 0.36));             // marker shows the drum turning
  trolley.add(at(cylX(0.25, 0.7, M.body, 20), 1.15, 0.2, runwayZ + 2.1));                      // hoist motor
  trolley.add(box(0.6, 0.6, 0.6, M.body, -1.05, 0.2, runwayZ + 2.1));                          // gearbox
  trolley.add(box(0.7, 0.4, 0.5, M.shell, 0, -0.75, runwayZ + 1.85));                         // control panel
  const beaconMat = glow(0xff9900, 0.3);
  trolley.add(at(cylZ(0.09, 0.09, 0.18, beaconMat, 16), 0.9, -0.85, runwayZ + 1.75));
  const ropes = [];
  for (const dx of [-0.12, 0.12]) {
    const rope = cylZ(0.016, 0.016, 1, M.black, 6); rope.position.x = dx; trolley.add(rope); ropes.push(rope);
  }
  const hook = new THREE.Group(); trolley.add(hook);
  hook.add(at(rounded(0.55, 0.32, 0.55, 0.06, M.craneYellow), 0, 0, 0.25));
  hook.add(at(cylY(0.2, 0.12, M.steel, 20), 0, 0, 0.62));                                    // sheave
  for (let i = 0; i < 4; i++) hook.add(box(0.585, 0.355, 0.05, i % 2 ? M.hazard : M.yellow, 0, 0, 0.33 + i * 0.1));
  const hk = new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.025, 8, 16, Math.PI * 1.5), M.steel);
  hk.rotation.x = Math.PI / 2; hk.position.z = 0.1; hook.add(hk);
  const cradle = new THREE.Group(); hook.add(cradle);
  for (let a = 0; a < 4; a++) {                                       // four slings to a ring frame
    const ca = Math.cos(a * Math.PI / 2 + Math.PI / 4), sa = Math.sin(a * Math.PI / 2 + Math.PI / 4);
    cradle.add(strut([0, 0, 0.02], [0.18 * ca, 0.18 * sa, -0.55], 0.006, M.black));
  }
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.015, 8, 32), M.alu); ring.position.z = -0.55; cradle.add(ring);
  cradle.add(at(cylZ(0.15, 0.15, 0.03, M.body, 24), 0, 0, -0.6));
  cradle.add(at(cylZ(0.16, 0.16, 0.012, glow(color, 0.8), 24), 0, 0, -0.58));
  const sc = sensor === "blk360" ? blk360() : rtc360(); sc.rotation.x = Math.PI; sc.position.z = -0.62; cradle.add(sc);
  g.userData = { bridge, trolley, hook, ropes, drum, truckWheels, trolleyWheels, beaconMat, runwayZ, scanner: sc, kind: "crane", last: null };
  return g;
}

export function setCrane(g, bx, ty, scannerZ, dropM = 0.9) {
  const u = g.userData;
  u.bridge.position.x = bx;
  u.trolley.position.y = ty;
  const hz = scannerZ + dropM;               // bottom of the hook block
  u.hook.position.z = hz;
  const top = u.runwayZ + 2.1, bot = hz + 0.62;
  for (const r of u.ropes) { r.scale.z = Math.max(0.1, top - bot); r.position.z = (top + bot) / 2; }
  if (u.last) {                              // wheels roll and the drum turns with the motion
    const dbx = bx - u.last[0], dty = ty - u.last[1], dz = hz - u.last[2];
    for (const w of u.truckWheels) w.rotation.y += THREE.MathUtils.clamp(dbx / 0.3, -0.6, 0.6);
    for (const w of u.trolleyWheels) w.rotation.x -= THREE.MathUtils.clamp(dty / 0.16, -0.6, 0.6);
    u.drum.rotation.x += THREE.MathUtils.clamp(dz / 0.38, -0.6, 0.6);
    u.moving = Math.abs(dbx) + Math.abs(dty) + Math.abs(dz) > 1e-4;
  }
  u.last = [bx, ty, hz];
}

export function animateCrane(g, s) {
  const u = g.userData;
  const moving = s.state === "moving" || u.moving;
  u.beaconMat.emissiveIntensity = moving ? (Math.sin(s.wall * 9) > 0 ? 3 : 0.2) : 0.25;
  animateScanner(u.scanner, { scanning: s.state === "scanning", phase: s.phase, dt: s.dt, wall: s.wall });
}

export function animateFixed(g, s) {
  animateScanner(g.userData.scanner, { scanning: s.state === "scanning", phase: s.phase, dt: s.dt, wall: s.wall });
}
