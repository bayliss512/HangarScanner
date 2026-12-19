"""Simulator facade: the only interface between the autonomy stack and the true world.

The autonomy calls `capture`, `drive`, `crane_move` and the battery query. Every value
it gets back is a sensor measurement or a platform estimate with noise (encoders,
odometry, crane position sensors). True poses stay inside this module and are only
written to the run log for the truth-side audit and the replay viewer.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from hangarscan.config import Config, fiducial_layout, fixed_scanner_nominal
from hangarscan.config import ground_unit
from hangarscan.geometry import pose_T, perturb_T, make_T, rot_xyz, yaw_of, pose_error
from hangarscan.sim.tls import TLSModel
from hangarscan.sim.world import TruthWorld

DEG = np.pi / 180


@dataclass
class Agent:
    id: str
    kind: str                     # fixed | crane | ground
    sensor: str
    T_true: np.ndarray            # true scanner pose
    keyframes: list = field(default_factory=list)
    audit_pts: np.ndarray | None = None       # body points at the last collision audit
    battery: float = 1.0          # state of charge 0..1 (mobile platforms)
    odo_pose: np.ndarray | None = None  # ground robot: estimated (x, y, yaw)
    true_xy_yaw: np.ndarray | None = None
    crane_state: np.ndarray | None = None  # bridge x, trolley y, scanner z (true)


class Simulator:
    def __init__(self, world: TruthWorld, cfg: Config, seed: int = 0):
        self.world = world
        self.cfg = cfg
        self.rng = np.random.default_rng(seed)
        self.log: list[dict] = []
        self.collisions: list[dict] = []
        self.true_scan_poses: dict[str, np.ndarray] = {}
        self.tls: dict[str, TLSModel] = {}
        sysc = cfg.system
        # installation-level errors are a property of the building, not of the run
        irng = np.random.default_rng(sysc["simulation"].get("installation_seed", 2026))
        # --- fiducials: surveyed positions known to the autonomy; truth = survey + error
        self.fid_nominal, self.fid_n = fiducial_layout(cfg)
        self.fid_true = self.fid_nominal + irng.normal(
            0, sysc["fiducials"]["survey_sigma_m"], self.fid_nominal.shape)
        self.agents: dict[str, Agent] = {}
        fs = sysc["fixed_scanners"]
        ie = fs["install_error"]
        for u in fixed_scanner_nominal(cfg):
            Tn = pose_T(u["x"], u["y"], u["z"], u["yaw"])
            # each bracket's install error depends only on the building and the unit's id,
            # so installing a subset of the brackets leaves the others' errors unchanged
            urng = np.random.default_rng([sysc["simulation"].get("installation_seed", 2026),
                                          *u["id"].encode()])
            Tt = perturb_T(Tn, urng, ie["xyz_m"],
                           [ie["tilt_deg"] * DEG, ie["tilt_deg"] * DEG, ie["yaw_deg"] * DEG])
            self.agents[u["id"]] = Agent(u["id"], "fixed", fs["sensor"], Tt)
        cr = sysc["crane"]
        if cr.get("enabled", True):
            z0 = cr["hook_top_z"] - cr["cradle_drop_m"]
            a = Agent(cr["id"], "crane", cr["sensor"], np.eye(4))
            a.crane_state = np.array([cr["park"]["x"], cr["park"]["y"], z0])
            a.true_xy_yaw = np.array([0.0, 0.0, self.rng.normal(0, cr["position_sensors"]["yaw_sigma_deg"] * DEG)])
            a.T_true = self._crane_T(a)
            self.agents[a.id] = a
        gr = sysc["ground_robots"]
        self.platform = cfg.platform(gr["platform"])
        for u in gr["units"]:
            d = u["dock"]
            xyz = np.array([d["x"], d["y"], d["yaw_deg"] * DEG])
            a = Agent(u["id"], "ground", gr["sensor"], np.eye(4))
            a.true_xy_yaw = xyz.copy()
            a.odo_pose = xyz.copy()
            a.T_true = self._ground_T(a)
            self.agents[a.id] = a
        for a in self.agents.values():
            self._key(a, 0.0, "idle")
        self.tls_cache: dict[str, TLSModel] = {}

    # ------------------------------------------------------------------ poses
    def _crane_T(self, a: Agent) -> np.ndarray:
        x, y, z = a.crane_state
        sw = self.cfg.system["crane"]["sway_sigma_m"]
        return make_T(rot_xyz(*self.rng.normal(0, 0.003 * DEG, 2), a.true_xy_yaw[2]),
                      [x + self.rng.normal(0, sw), y + self.rng.normal(0, sw), z])

    def _ground_T(self, a: Agent) -> np.ndarray:
        x, y, yaw = a.true_xy_yaw
        h = ground_unit(self.cfg, a.id)["scanner_height_m"]
        # platform tilt is compensated by the scanner's tilt sensor; residual ~0.005 deg
        return make_T(rot_xyz(*self.rng.normal(0, 0.005 * DEG, 2), yaw), [x, y, h])

    def _tls(self, sensor: str) -> TLSModel:
        if sensor not in self.tls_cache:
            self.tls_cache[sensor] = TLSModel(self.cfg.sensor(sensor), self.rng)
        return self.tls_cache[sensor]

    def _key(self, a: Agent, t: float, state: str, **extra):
        T = a.T_true
        k = {"t": round(float(t), 3), "x": float(T[0, 3]), "y": float(T[1, 3]),
             "z": float(T[2, 3]), "yaw": yaw_of(T), "state": state}
        if a.kind == "crane":
            k.update(bx=float(a.crane_state[0]), ty=float(a.crane_state[1]))
        if a.kind != "fixed":
            k["battery"] = round(a.battery, 4)
        k.update(extra)
        a.keyframes.append(k)

    def _turn_in_place(self, a: Agent, x: float, y: float, yaw: float, dyaw: float, t: float, wr: float):
        """Keyframes either side of a turn on the spot, so a replay turns, then drives.

        Built from the pose directly (no random draws), so recording them does not change
        the run."""
        if abs(dyaw) < 0.5 * DEG:
            return
        z = float(a.T_true[2, 3])
        for tt, yy in ((t, yaw), (t + abs(dyaw) / wr, yaw + dyaw)):
            a.keyframes.append({"t": round(float(tt), 3), "x": float(x), "y": float(y), "z": z,
                                "yaw": float((yy + np.pi) % (2 * np.pi) - np.pi), "state": "driving",
                                "battery": round(a.battery, 4)})

    # ------------------------------------------------------------------ public API
    # The autonomy may call only the methods in this section (tests/test_isolation.py).
    def agent_ids(self) -> list[str]:
        return list(self.agents)

    def agent_kind(self, agent_id: str) -> str:
        return self.agents[agent_id].kind

    def odometry(self, agent_id: str) -> np.ndarray:
        """The ground robot's own odometry estimate (x, y, yaw); not the true pose."""
        return self.agents[agent_id].odo_pose.copy()

    def log_event(self, ev: dict):
        self.log.append(ev)

    def fiducial_map(self) -> tuple[np.ndarray, np.ndarray]:
        """Surveyed target positions (what a real survey hands over)."""
        return self.fid_nominal.copy(), self.fid_n.copy()

    def battery(self, agent_id: str) -> float:
        return self.agents[agent_id].battery

    def capture(self, agent_id: str, t: float, setting: str, rois, dome_step_deg: float = 0.4):
        """Run one TLS scan. Returns (ScanData, prior pose estimate, finish time)."""
        a = self.agents[agent_id]
        if a.kind == "crane":
            a.T_true = self._crane_T(a)          # residual sway at the scan
        tls = self._tls(a.sensor)
        scan = tls.capture(self.world, agent_id, a.T_true, setting, rois, dome_step_deg,
                           (self.fid_true, self.fid_n), self.cfg.system["fiducials"],
                           max_rays=self.cfg.system["simulation"].get("max_rays_per_scan"))
        key = f"{agent_id}@{t:.1f}"
        scan.meta["key"] = key
        self.true_scan_poses[key] = a.T_true.copy()
        prior = self._prior(a)
        self._drain(a, scan.duration_s, active=False)
        self._key(a, t, "scanning", setting=setting)
        self._key(a, t + scan.duration_s, "idle")
        self.log.append({"t": t, "type": "scan", "agent": agent_id, "setting": setting,
                         "duration_s": scan.duration_s, "points": int(len(scan.points)),
                         "targets": int(len(scan.targets)), "rays": scan.n_rays, "key": key})
        return scan, prior, t + scan.duration_s

    def _prior(self, a: Agent) -> np.ndarray:
        """Pose estimate from the platform's own sensors (never the truth)."""
        if a.kind == "fixed":
            u = next(u for u in fixed_scanner_nominal(self.cfg) if u["id"] == a.id)
            return pose_T(u["x"], u["y"], u["z"], u["yaw"])
        if a.kind == "crane":
            ps = self.cfg.system["crane"]["position_sensors"]
            x, y, z = a.crane_state
            return pose_T(x + self.rng.normal(0, ps["xy_sigma_m"]),
                          y + self.rng.normal(0, ps["xy_sigma_m"]),
                          z + self.rng.normal(0, ps["z_sigma_m"]), 0.0)
        x, y, yaw = a.odo_pose
        return pose_T(x, y, ground_unit(self.cfg, a.id)["scanner_height_m"], yaw)

    def _drain(self, a: Agent, dt: float, active: bool):
        if a.kind != "ground":
            return
        life = self.platform["battery"]["life_h"] * 3600
        a.battery = max(0.0, a.battery - dt / life * (1.0 if active else 0.6))

    # ------------------------------------------------------------ ground motion
    def drive(self, agent_id: str, t: float, path_xy: np.ndarray, final_yaw: float):
        """Drive a planned path. Returns (finish time, odometry pose estimate, status).

        The robot's own obstacle sensor (platform obstacle_stop) stops it if the next step
        would bring the body within its stop distance of real geometry (status 'blocked');
        this is the platform's built-in safety stop, so it is reported, not hidden.
        Each start and stop costs v / accel (accelerate and brake at the platform limit).
        """
        a = self.agents[agent_id]
        sp = self.cfg.system["ground_robots"]
        v = sp["speed_mps"]
        wr = sp["turn_rate_dps"] * DEG
        od = sp["odometry"]
        status = "ok"
        x, y, yaw = a.true_xy_yaw
        ox, oy, oyaw = a.odo_pose
        self._key(a, t, "driving")
        if len(path_xy) > 1:
            t += v / self.platform.get("accel_mps2", 1.0)
        for wp in list(path_xy[1:]) + [None]:
            if wp is None:
                tgt_yaw = final_yaw
                dyaw = (tgt_yaw - yaw + np.pi) % (2 * np.pi) - np.pi
                self._turn_in_place(a, x, y, yaw, dyaw, t, wr)
                t += abs(dyaw) / wr
                yaw += dyaw + self.rng.normal(0, 0.3 * DEG)
                oyaw += dyaw
                break
            dx, dy = wp[0] - ox, wp[1] - oy   # the robot steers by its own estimate
            L = math.hypot(dx, dy)
            if L < 1e-6:
                continue
            head = math.atan2(dy, dx)
            dyaw = (head - oyaw + np.pi) % (2 * np.pi) - np.pi
            self._turn_in_place(a, x, y, yaw, dyaw, t, wr)
            t += abs(dyaw) / wr
            yaw += dyaw
            oyaw = head
            n = max(1, int(L / 0.25))
            for i in range(n):
                step = L / n
                # true motion: commanded step + slip; odometry integrates the command
                yaw += self.rng.normal(0, od["yaw_drift_deg_per_m"] * DEG * math.sqrt(step))
                s_true = step * (1 + self.rng.normal(0, od["drift_frac"]))
                nx, ny = x + s_true * math.cos(yaw), y + s_true * math.sin(yaw)
                if self._blocked(nx, ny, yaw, a.id):
                    status = "blocked"
                    break
                x, y = nx, ny
                ox, oy = ox + step * math.cos(oyaw), oy + step * math.sin(oyaw)
                t += step / v
                a.true_xy_yaw = np.array([x, y, yaw])
                a.T_true = self._ground_T(a)
                self._drain(a, step / v, active=True)
                if i % 4 == 3 or i == n - 1:      # every metre and at each waypoint
                    self._key(a, t, "driving")
                self._audit_ground(a, t)
            if status == "blocked":
                break
        a.true_xy_yaw = np.array([x, y, yaw])
        a.odo_pose = np.array([ox, oy, oyaw])
        a.T_true = self._ground_T(a)
        t += sp["settle_s"]
        self._key(a, t, "idle")
        if status == "blocked":
            self.log.append({"t": t, "type": "ground_blocked", "agent": agent_id})
        return t, a.odo_pose.copy(), status

    def relocalise(self, agent_id: str, T_est: np.ndarray, sigma_xy: float = 0.002):
        """The autonomy feeds back the scan-registered pose (fiducial/ICP) to reset drift."""
        a = self.agents[agent_id]
        a.odo_pose = np.array([T_est[0, 3], T_est[1, 3], yaw_of(T_est)])

    def _body_pts(self, x, y, yaw, agent_id: str | None = None) -> np.ndarray:
        # oriented hull of platform + mast + scanner for the truth audit (platform body_m)
        L, W, H = (self.platform["body_m"][k] for k in ("length", "width", "height"))
        gr = ground_unit(self.cfg, agent_id) if agent_id else self.cfg.system["ground_robots"]
        H = max(H, gr["body_height_m"])
        c, s = math.cos(yaw), math.sin(yaw)
        # the wheels touch the floor by design, so the hull starts above the floor by more
        # than the obstacle stop distance (otherwise the floor would read as an obstacle)
        z0 = self.platform["obstacle_stop"]["stop_distance_m"] + 0.05
        gx, gy, gz = np.meshgrid(np.linspace(-L / 2, L / 2, 6), np.linspace(-W / 2, W / 2, 3),
                                 np.linspace(z0, H, 6), indexing="ij")
        p = np.stack([gx.ravel(), gy.ravel(), gz.ravel()], 1)
        return np.stack([x + c * p[:, 0] - s * p[:, 1], y + s * p[:, 0] + c * p[:, 1], p[:, 2]], 1)

    def _blocked(self, x, y, yaw, agent_id: str | None = None) -> bool:
        p = self._body_pts(x, y, yaw, agent_id)
        d = np.minimum(self.world.object_distance(p), self.world.hangar_distance(p))
        return bool(d.min() < self.platform["obstacle_stop"]["stop_distance_m"])

    def _audit_ground(self, a: Agent, t: float):
        p = self._body_pts(*a.true_xy_yaw, a.id)
        do = self.world.object_distance(p)
        if do.min() < 0.005 or self._swept_through(a, p):
            self._collide(a, t, "object", float(do.min()))
        dh = self.world.hangar_distance(p)
        if dh.min() < 0.005:
            self._collide(a, t, "hangar", float(dh.min()))

    # ------------------------------------------------------------- crane motion
    def crane_move(self, t: float, target_xyz: np.ndarray, travel_z: float):
        """Hoist to travel_z, traverse bridge/trolley together, lower to target z."""
        a = next(x for x in self.agents.values() if x.kind == "crane")
        cr = self.cfg.system["crane"]
        x0, y0, z0 = a.crane_state
        x1, y1, z1 = target_xyz
        zt = max(travel_z, z0, z1)
        segs = [np.array([x0, y0, zt]), np.array([x1, y1, zt]), np.array([x1, y1, z1])]
        cur = a.crane_state.copy()
        self._key(a, t, "moving")
        for nxt in segs:
            d = nxt - cur
            tx = self._trap(abs(d[0]), cr["bridge_speed_mps"], cr["accel_mps2"])
            ty = self._trap(abs(d[1]), cr["trolley_speed_mps"], cr["accel_mps2"])
            tz = self._trap(abs(d[2]), cr["hoist_speed_mps"], cr["accel_mps2"])
            dur = max(tx, ty, tz)
            if dur <= 0:
                continue
            n = max(2, int(np.linalg.norm(d) / 0.5))
            for i in range(1, n + 1):
                p = cur + d * i / n
                a.crane_state = p
                a.T_true = self._crane_T(a)
                self._audit_crane(a, t + dur * i / n)
                if i % 4 == 0 or i == n:
                    self._key(a, t + dur * i / n, "moving")
            cur = nxt.copy()
            t += dur
        # hook block may rotate a little during the move
        a.true_xy_yaw[2] += self.rng.normal(0, 0.5 * DEG)
        t += cr["settle_s"]
        a.crane_state = cur
        a.T_true = self._crane_T(a)
        self._key(a, t, "idle")
        return t

    @staticmethod
    def _trap(d: float, v: float, acc: float) -> float:
        if d <= 0:
            return 0.0
        da = v * v / acc
        return 2 * math.sqrt(d / acc) if d < da else d / v + v / acc

    def _crane_pts(self, a: Agent) -> np.ndarray:
        x, y, z = a.crane_state
        cr = self.cfg.system["crane"]
        g = np.linspace(-0.3, 0.3, 4)
        X, Y, Z = np.meshgrid(g, g, np.linspace(-0.2, cr["cradle_drop_m"], 5), indexing="ij")
        p = np.stack([x + X.ravel(), y + Y.ravel(), z + Z.ravel()], 1)
        rope = np.stack([np.full(10, x), np.full(10, y),
                         np.linspace(z + cr["cradle_drop_m"], 20.3, 10)], 1)
        return np.concatenate([p, rope])

    def _audit_crane(self, a: Agent, t: float):
        p = self._crane_pts(a)
        do = self.world.object_distance(p)
        if do.min() < 0.005 or self._swept_through(a, p):
            self._collide(a, t, "object", float(do.min()))

    # ---------------------------------------------------------------- audits
    def _swept_through(self, a: Agent, p: np.ndarray) -> bool:
        """Did the body pass through the object surface since the last audit? Catches thin
        parts stepped over between audits, and works on non-watertight STLs."""
        prev, a.audit_pts = a.audit_pts, p
        return prev is not None and prev.shape == p.shape and self.world.sweep_hits_object(prev, p)

    def _collide(self, a: Agent, t: float, what: str, dist: float):
        ev = {"t": round(t, 2), "type": "collision", "agent": a.id, "with": what,
              "x": float(a.T_true[0, 3]), "y": float(a.T_true[1, 3]), "z": float(a.T_true[2, 3]),
              "min_distance_m": dist}
        if self.collisions and self.collisions[-1]["agent"] == a.id and \
                self.collisions[-1]["with"] == what and t - self.collisions[-1]["t"] < 2.0:
            return
        self.collisions.append(ev)
        self.log.append(ev)

    def audit_robot_pairs(self, dt: float = 0.5, min_sep: float = 1.3):
        """Post-run robot-robot check on the true trajectories (ground robot pairs)."""
        robots = [a for a in self.agents.values() if a.kind == "ground"]
        if len(robots) < 2:
            return
        t_end = max(k["t"] for a in robots for k in a.keyframes)
        ts = np.arange(0, t_end, dt)
        tr = {}
        for a in robots:
            kt = np.array([k["t"] for k in a.keyframes])
            kx = np.array([k["x"] for k in a.keyframes])
            ky = np.array([k["y"] for k in a.keyframes])
            tr[a.id] = np.stack([np.interp(ts, kt, kx), np.interp(ts, kt, ky)], 1)
        ids = list(tr)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                d = np.linalg.norm(tr[ids[i]] - tr[ids[j]], axis=1)
                hit = np.nonzero(d < min_sep)[0]
                if hit.size:
                    k = hit[0]
                    ev = {"t": float(ts[k]), "type": "collision", "agent": ids[i],
                          "with": ids[j], "min_distance_m": float(d[hit].min())}
                    self.collisions.append(ev)
                    self.log.append(ev)

    def scan_pose_errors(self, est: dict[str, np.ndarray]) -> list[dict]:
        out = []
        for k, Te in est.items():
            if k in self.true_scan_poses:
                dt, da = pose_error(Te, self.true_scan_poses[k])
                out.append({"key": k, "dt_mm": dt * 1000, "drot_deg": np.rad2deg(da)})
        return out
