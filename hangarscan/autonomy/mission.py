"""Autonomous mission: search, detect, plan, scan, register, merge.

This module talks to the world only through the Simulator API (capture, drive,
crane_move, battery, fiducial_map). It never opens the object STL; the only geometry file
it reads is the hangar map.

Timeline
  t = 0      every scanner (fixed, crane, ground robots at their docks) takes a low-resolution
             full-dome search scan at the same time.
  search end all search scans are registered to the surveyed target datum; points the
             hangar map does not explain are clustered into the object's region of interest.
  then       the fixed scanners take one high-resolution scan of the region of interest.
             The crane and the ground robots run an event loop: when a robot finishes a scan, the
             scan is registered and merged, the world model is updated, and that robot
             picks its next station by expected gain per second. Robots stop when no
             station adds enough; the last scan's end time is the time to full scan.
"""
from __future__ import annotations

import heapq
import json
import math
import time
from pathlib import Path

import numpy as np

import open3d as o3d

from hangarscan.config import Config, commissioning_path, ground_unit
from hangarscan.geometry import apply_T, inv_T, pose_T, yaw_of, pose_error
from hangarscan.autonomy.hangar_map import HangarMap
from hangarscan.autonomy.registration import register_scan, voxel_down
from hangarscan.autonomy.icp import PlaneTarget, icp_point_to_plane
from hangarscan.autonomy.occupancy import Occupancy
from hangarscan.autonomy.detect import object_points, find_object
from hangarscan.autonomy.fusion import Accumulator, point_error
from hangarscan.autonomy.nbv import ViewPlanner
from hangarscan.autonomy.paths import GroundGrid, CraneModel


def roi_windows(T_est: np.ndarray, lo: np.ndarray, hi: np.ndarray, pad: float = 0.03):
    """Azimuth/elevation window (sensor frame) that contains the region-of-interest box."""
    c = T_est[:3, 3]
    if np.all(c >= lo) and np.all(c <= hi):
        return [(-np.pi, np.pi, -np.pi / 2, np.pi / 2)]
    g = [np.linspace(lo[i], hi[i], 5) for i in range(3)]
    P = np.stack(np.meshgrid(*g, indexing="ij"), -1).reshape(-1, 3)
    q = apply_T(inv_T(T_est), P)
    az = np.arctan2(q[:, 1], q[:, 0])
    el = np.arctan2(q[:, 2], np.hypot(q[:, 0], q[:, 1]))
    e0, e1 = el.min() - pad, el.max() + pad
    inside_xy = lo[0] <= c[0] <= hi[0] and lo[1] <= c[1] <= hi[1]
    if inside_xy:
        return [(-np.pi, np.pi, e0, e1)]
    a = np.sort(az)
    gaps = np.diff(np.concatenate([a, [a[0] + 2 * np.pi]]))
    k = int(np.argmax(gaps))
    start, end = a[(k + 1) % len(a)], a[k]
    if end < start:
        end += 2 * np.pi
    start, end = start - pad, end + pad
    if end > np.pi:
        return [(start, np.pi, e0, e1), (-np.pi, end - 2 * np.pi, e0, e1)]
    return [(start, end, e0, e1)]


class Mission:
    def __init__(self, sim, cfg: Config, hangar_path: Path, progress=None, verbose=True,
                 on_scan=None):
        self.sim = sim
        self.rng = np.random.default_rng(cfg.system['run']['seed'] + 17)
        self.on_scan = on_scan or (lambda *_: None)
        self.cfg = cfg
        self.rc = cfg.system["run"]
        self.verbose = verbose
        self.progress = progress or (lambda *_: None)
        t = time.time()
        self.hmap = HangarMap(hangar_path)
        self.fid, _ = sim.fiducial_map()
        self.occ = Occupancy(self.rc["occupancy_voxel_m"], self.hmap)
        self.acc = Accumulator(self.rc["output_voxel_m"], self.rc["max_output_points"])
        self.spec = cfg.sensor("rtc360")
        sec = {"fixed": "fixed_scanners", "crane": "crane", "ground": "ground_robots"}
        self.specs = {aid: cfg.sensor(cfg.system[sec[sim.agent_kind(aid)]]["sensor"])
                      for aid in sim.agent_ids()}
        self.vp = ViewPlanner(self.occ, self.hmap, goal_spacing=self.rc["output_voxel_m"] * 1.2,
                              seed=self.rc["seed"])
        self.scans: list[dict] = []
        self.est_poses: dict[str, np.ndarray] = {}
        self.roi = None
        self.timeline: list[dict] = []
        self.wall_t0 = time.time()
        cr = cfg.system["crane"]
        self.crane_cmd = np.array([cr["park"]["x"], cr["park"]["y"], cr["hook_top_z"] - cr["cradle_drop_m"]])
        self.ref_acc = Accumulator(0.02, 10 ** 9)
        self.step_eff = {}
        self.commissioned = {}
        cp = commissioning_path()
        if cp.exists():
            d = json.loads(cp.read_text())
            self.commissioned = {k: np.array(v["T"]) for k, v in d["scanners"].items()}
        else:
            self._say(f"no {cp.name}: fixed scanners use run-time registration only")
        self._say(f"map ready in {time.time() - t:.1f}s")

    def _say(self, msg):
        if self.verbose:
            print(f"[{time.time() - self.wall_t0:7.1f}s] {msg}", flush=True)
        self.progress(msg)

    def _spec(self, aid: str) -> dict:
        return self.specs[aid]

    def _plateau(self, t: float, d0: float) -> bool:
        """Fleet-level stop: the unexplored frontier is (nearly) gone and the whole team
        reduced the quality deficit by less than plateau_fraction of its starting value
        over the last plateau_window_s. (Early on, exploring finds new surface and the
        deficit grows, which must not read as a plateau.)"""
        w, f = self.rc.get("plateau_window_s", 300.0), self.rc.get("plateau_fraction", 0.04)
        tl = [e for e in self.timeline if e["t"] <= t]
        if not tl or tl[-1]["t"] - tl[0]["t"] < w:
            return False
        fpeak = max(e.get("frontier", 0) for e in tl)
        if tl[-1].get("frontier", 0) > self.rc.get("plateau_frontier_fraction", 0.02) * fpeak:
            return False
        past = [e for e in tl if e["t"] <= tl[-1]["t"] - w]
        if not past:
            return False
        return (past[-1]["deficit"] - tl[-1]["deficit"]) < f * d0

    def _err_fn(self, aid: str):
        """Accuracy expressed as an equivalent spacing: a point with predicted error e is
        worth no more than a sample spacing of k*e (k = run.quality_err_factor)."""
        spec, k = self._spec(aid), self.rc.get("quality_err_factor", 2.5)
        return lambda r, c: k * point_error(np.asarray(r, float), np.asarray(c, float), spec, 0.001)

    # ------------------------------------------------------------- scan intake
    def _register(self, aid: str, scan, prior):
        kind = self.sim.agent_kind(aid)
        if kind == "fixed" and aid in self.commissioned:
            Tc = self.commissioned[aid]
            reg = register_scan(scan.dome_points, scan.targets, Tc, self.hmap, self.fid, "tight")
            dt, da = pose_error(reg.T, Tc)
            if dt < 0.010 and da < np.deg2rad(0.05):
                # run-time target check agrees with the commissioning survey: keep the
                # survey (averaged over several scans, so it is the better estimate)
                reg.T = Tc
                reg.method = "commissioned+checked"
            else:
                self._say(f"{aid}: run-time check differs from commissioning by "
                          f"{dt*1000:.1f} mm; using run-time registration")
            return reg
        quality = "tight" if kind == "fixed" else "loose"
        return register_scan(scan.dome_points, scan.targets, prior, self.hmap, self.fid, quality)

    def _refine_to_cloud(self, scan, T, obj_mask, reg):
        """Refine a mobile scan against the merged cloud (cloud-to-cloud registration).

        Point-to-plane ICP of this scan's object points onto the reference cloud built from
        earlier scans, regularised by the target registration (directions the overlap
        cannot constrain stay at the target solution). Accepted only for a small, well-
        supported correction.
        """
        if self.ref_acc is None or len(self.ref_acc) < 5000 or obj_mask.sum() < 3000:
            return T, None
        src_s = scan.points[obj_mask].astype(np.float64)
        src_s = voxel_down(src_s, 0.015)
        W = apply_T(T, src_s)
        lo, hi = W.min(0) - 0.3, W.max(0) + 0.3
        rp, _, _ = self.ref_acc.result()
        rp = rp[np.all((rp >= lo) & (rp <= hi), axis=1)].astype(np.float64)
        if len(rp) < 3000:
            return T, None
        pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(rp))
        pc.estimate_normals(o3d.geometry.KDTreeSearchParamKNN(12))
        tgt = PlaneTarget(rp, np.asarray(pc.normals))
        st = max(reg.target_rms_mm / 1e3 / math.sqrt(max(reg.n_targets, 1)), 0.0015) \
            if reg.n_targets >= 4 else 0.01
        sr = np.deg2rad(0.005 if reg.n_targets >= 4 else 0.05)
        info = np.diag([1 / sr ** 2] * 3 + [1 / st ** 2] * 3)
        T2, n_in, rms = icp_point_to_plane(src_s, tgt, T, 0.03, iters=20, tukey_k=0.01,
                                           prior_info=info, T_prior=T)
        dt, da = pose_error(T2, T)
        if n_in < 2000 or dt > 0.015 or da > np.deg2rad(0.1):
            return T, {"accepted": False, "n_in": n_in, "dt_mm": dt * 1000}
        return T2, {"accepted": True, "n_in": n_in, "dt_mm": dt * 1000, "rms_mm": rms * 1000}

    def _integrate(self, aid: str, t_end: float, scan, prior, reg=None, search=False):
        reg = reg or self._register(aid, scan, prior)
        T = reg.T
        refine = None
        if not search and self.sim.agent_kind(aid) != "fixed" and self.roi is not None:
            W0 = apply_T(T, scan.points.astype(np.float64))
            lo, hi = self.roi
            m0 = object_points(W0, self.hmap, thr=0.05) & np.all((W0 >= lo) & (W0 <= hi), axis=1)
            T, refine = self._refine_to_cloud(scan, T, m0, reg)
        key = scan.meta["key"]
        if not search and "sim_step_rad" in scan.meta:
            self.step_eff[aid] = scan.meta["sim_step_rad"]
        self.est_poses[key] = T
        origin = T[:3, 3]
        W = apply_T(T, scan.points.astype(np.float64))
        D = apply_T(T, scan.dome_points.astype(np.float64))
        self.occ.carve(origin, np.concatenate([W, D]), max_rays=250_000, rng=self.rng)
        m = object_points(W, self.hmap, thr=0.05)
        if self.roi is not None:
            lo, hi = self.roi
            m &= np.all((W >= lo) & (W <= hi), axis=1)
        obj, rng_ = W[m], scan.ranges[m].astype(np.float64)
        sid = len(self.scans)
        if len(obj):
            spacing = self._spec(aid)["resolution_settings"][scan.setting]["spacing_mm_at_10m"] / 1e3
            spacing = max(spacing, scan.meta.get("sim_step_rad", 0) * 10)
            self.occ.add_object_points(obj, origin, spacing, self._err_fn(aid))
            flat = self.occ.flat(self.occ.ijk(obj))
            nrm = self.occ.normals(flat)
            u = (obj - origin) / np.maximum(rng_, 1e-6)[:, None]
            cosi = np.abs(np.einsum("ij,ij->i", u, nrm))
            reg_sig = (reg.target_rms_mm / 1e3 / math.sqrt(max(reg.n_targets, 1))
                       if reg.n_targets >= 4 else 0.006)
            if refine and refine.get("accepted"):
                reg_sig = max(refine["rms_mm"] / 1e3 / 3, 0.0008)
            perr = point_error(rng_, cosi, self._spec(aid), reg_sig)
            self.acc.add(obj, perr, sid, reg_sig)
            self.ref_acc.add(obj, perr, sid, reg_sig)
        kind = self.sim.agent_kind(aid)
        if kind == "ground":
            self.sim.relocalise(aid, T)
        self.scans.append({"id": sid, "agent": aid, "kind": kind, "t_start": t_end - scan.duration_s,
                           "t_end": t_end, "setting": scan.setting, "key": key,
                           "pose": [float(v) for v in (*T[:3, 3], yaw_of(T))],
                           "n_points": int(len(scan.points)), "n_object": int(len(obj)),
                           "targets": reg.n_targets,
                           # no targets in view (map ICP): no target RMS, null in JSON
                           "target_rms_mm": (float(reg.target_rms_mm)
                                             if math.isfinite(reg.target_rms_mm) else None),
                           "reg": reg.method, "search": search, "refine": refine})
        self.on_scan(self, self.scans[-1], obj)
        return obj

    # ------------------------------------------------------------------ search
    def search(self):
        setting = self.rc["search_setting"]
        full = [(-np.pi, np.pi, -np.pi / 2, np.pi / 2)]
        t_end = 0.0
        cand = []
        for aid in self.sim.agent_ids():
            scan, prior, te = self.sim.capture(aid, 0.0, setting, full)
            t_end = max(t_end, te)
            reg = self._register(aid, scan, prior)
            W = apply_T(reg.T, scan.points.astype(np.float64))
            cand.append(W[object_points(W, self.hmap, thr=0.08)])
            self._pending_search = getattr(self, "_pending_search", []) + [(aid, te, scan, prior, reg)]
            self._say(f"search scan {aid}: {reg.method}, {reg.n_targets} targets")
        cand = np.concatenate(cand) if cand else np.zeros((0, 3))
        det = find_object(cand)
        if det is None:
            self._say("no object found in the search scans")
            return t_end, False
        lo, hi, ncl = det
        self.roi = (lo - 0.6, hi + 0.6)
        self.vp.set_roi(*self.roi)
        # output spacing from the object's size: fine for small parts, capped point count
        # for large structures (seen area from the search x 1.5 for the unseen faces)
        cells = np.unique(np.floor(cand / 0.2).astype(np.int64), axis=0)
        area = max(len(cells) * 0.04 * 1.5, 0.5)
        vox = float(np.clip(math.sqrt(area / self.rc["max_output_points"]),
                            self.rc.get("min_output_voxel_m", 0.003), self.rc.get("max_output_voxel_m", 0.012)))
        self.acc = Accumulator(vox, self.rc["max_output_points"])
        self.vp.goal = vox * 1.2
        self.out_voxel = vox
        self._say(f"object found: {ncl} clusters, ROI {np.round(lo, 2)} .. {np.round(hi, 2)}; "
                  f"est. area {area:.0f} m2 -> output spacing {vox*1000:.1f} mm")
        for aid, te, scan, prior, reg in self._pending_search:
            self._integrate(aid, te, scan, prior, reg, search=True)
        return t_end, True

    def _grow_roi(self, obj: np.ndarray):
        """Grow the ROI if a scan finds object points near its boundary."""
        if len(obj) == 0:
            return
        lo, hi = self.roi
        near_lo = np.any(obj < lo + 0.3, axis=0)
        near_hi = np.any(obj > hi - 0.3, axis=0)
        if near_lo.any() or near_hi.any():
            self.roi = (np.where(near_lo, lo - 2.0, lo), np.where(near_hi, hi + 2.0, hi))
            self.vp.set_roi(*self.roi)

    # ------------------------------------------------------------------ planning
    def _plan_ground(self, aid: str, t: float, busy: dict):
        sp = ground_unit(self.cfg, aid)       # per robot: a short-mast robot fits under more
        grid = GroundGrid(self.occ, 0.2, sp["body_height_m"] + 0.2,
                        sp["footprint_radius_m"] + sp["clearance_m"])
        # robot-robot separation: other robots' positions and goals are blocked, and so is
        # the corridor of any path another robot is still driving at time t
        r = int(2.0 / grid.v)
        free = grid.trav.copy()
        for other, b in busy.items():
            if other == aid or b is None:
                continue
            cells = [grid.cell(b["xy"])]
            if b.get("path") is not None and b["until"] > t:
                # the path is a few waypoints joined by straight segments: block along them
                wp = np.asarray(b["path"])
                for p0, p1 in zip(wp[:-1], wp[1:]):
                    n = max(2, int(np.linalg.norm(p1 - p0) / grid.v) + 1)
                    cells += [grid.cell(q) for q in np.linspace(p0, p1, n)]
            for i, j in cells:
                grid.trav[max(i - r, 0):i + r + 1, max(j - r, 0):j + r + 1] = False
        x, y, yaw = self.sim.odometry(aid)
        i0, j0 = grid.cell((x, y))                    # never block the robot's own footprint
        k = int(0.8 / grid.v)
        sl = (slice(max(i0 - k, 0), i0 + k + 1), slice(max(j0 - k, 0), j0 + k + 1))
        grid.trav[sl] = free[sl]
        start = grid.nearest_trav(grid.cell((x, y)))
        if start is None:
            return None
        dist, par = grid.dijkstra(start)
        lo, hi = self.roi
        reach = np.isfinite(dist)
        ii, jj = np.nonzero(reach)
        keep = (ii % 5 == 0) & (jj % 5 == 0)
        ii, jj = ii[keep], jj[keep]
        P = grid.xy(np.stack([ii, jj], 1))
        inroi = (P[:, 0] > lo[0] - 8) & (P[:, 0] < hi[0] + 8) & (P[:, 1] > lo[1] - 8) & (P[:, 1] < hi[1] + 8)
        ii, jj, P = ii[inroi], jj[inroi], P[inroi]
        if len(P) == 0:
            return None
        if len(P) > 350:
            sel = self.rng.choice(len(P), 350, replace=False)
            ii, jj, P = ii[sel], jj[sel], P[sel]
        C = np.column_stack([P, np.full(len(P), sp["scanner_height_m"])])
        setting = self.rc["detail_setting"]
        step = self._spec(aid)["resolution_settings"][setting]["spacing_mm_at_10m"] / 1e4
        step = max(step, self.step_eff.get(aid, step))   # simulation thinning, if any
        rmax = self._spec(aid)["resolution_settings"][setting].get("max_range_m", 60)
        g, cov = self.vp.gains(aid, C, step, min(rmax, 40), np.deg2rad(self._spec(aid)["elevation_limits_deg"]),
                               self._err_fn(aid))
        travel = dist[ii, jj] / sp["speed_mps"] + sp["settle_s"] + 3.0
        score = g / (travel + self._spec(aid)["resolution_settings"][setting]["scan_time_s"] + 20)
        k = int(np.argmax(score))
        return {"gain": float(g[k]), "rate": float(score[k]), "goal": C[k], "cell": (int(ii[k]), int(jj[k])),
                "path": grid.path(par, (int(ii[k]), int(jj[k]))), "covered": cov[k],
                "yaw": math.atan2(0.5 * (lo[1] + hi[1]) - C[k][1], 0.5 * (lo[0] + hi[0]) - C[k][0])}

    def _plan_crane(self, aid: str, t: float, cur_xyz):
        cr = self.cfg.system["crane"]
        cm = CraneModel(self.occ, cr)
        lo, hi = self.roi
        xs = np.arange(max(lo[0] - 4, cr["x_limits"][0]), min(hi[0] + 4, cr["x_limits"][1]) + 0.01, 2.5)
        ys = np.arange(max(lo[1] - 4, cr["y_limits"][0]), min(hi[1] + 4, cr["y_limits"][1]) + 0.01, 2.5)
        cands, tt = [], []
        XY = [(x, y) for x in xs for y in ys]
        if len(XY) > 300:
            XY = [XY[i] for i in self.rng.choice(len(XY), 300, replace=False)]
        for x, y in XY:
            zlow = cm.lowest_free_z(x, y)
            for z in sorted({round(zlow, 2), round(min(cm.z_top, max(zlow, hi[2] + 2.5)), 2), round(cm.z_top, 2)}):
                if z < zlow - 1e-6:
                    continue
                b = np.array([x, y, z])
                zt = cm.travel_z(cur_xyz, b)
                if zt is None:
                    continue
                cands.append(b)
                tt.append(cm.travel_time(cur_xyz, b, zt))
        if not cands:
            return None
        C = np.array(cands)
        setting = self.rc["detail_setting"]
        step = self._spec(aid)["resolution_settings"][setting]["spacing_mm_at_10m"] / 1e4
        step = max(step, self.step_eff.get(aid, step))   # simulation thinning, if any
        g, cov = self.vp.gains(aid, C, step, 40, np.deg2rad(self._spec(aid)["elevation_limits_deg"]),
                               self._err_fn(aid))
        score = g / (np.array(tt) + self._spec(aid)["resolution_settings"][setting]["scan_time_s"] + 20)
        k = int(np.argmax(score))
        zt = cm.travel_z(cur_xyz, C[k])
        return {"gain": float(g[k]), "rate": float(score[k]), "goal": C[k], "covered": cov[k], "travel_z": zt}

    # ------------------------------------------------------------------ run
    def run(self):
        t_search, found = self.search()
        if not found:
            return self.finish(t_search)
        self.vp.refresh()
        total0 = self.vp.remaining()
        # relative to the object surface seen in the search; the frontier count depends on
        # how much of the hangar the search left unknown, which is not a property of the object
        min_gain = max(5.0, self.rc["min_gain_fraction"] * total0["surface"])
        # ...and when the best view is not worth its trip: gain per second (travel + scan)
        # below what the minimum gain would give over one typical scan cycle (2.5 min)
        min_rate = min_gain / self.rc.get("min_rate_cycle_s", 150.0)
        self._say(f"targets after search: {total0}; stop below gain {min_gain:.0f}")
        heap = []
        pending = {}
        busy = {}
        for aid in self.sim.agent_ids():
            heapq.heappush(heap, (t_search + 1.0, aid))
        t_last = t_search
        while heap:
            t, aid = heapq.heappop(heap)
            kind = self.sim.agent_kind(aid)
            if aid in pending:
                scan, prior = pending.pop(aid)
                obj = self._integrate(aid, t, scan, prior)
                self._grow_roi(obj)
                self.vp.release(aid)
                t_last = max(t_last, t)
                self.vp.refresh()
                rem = self.vp.remaining()
                self.timeline.append({"t": t, **rem, "points": len(self.acc)})
                self._say(f"t={t:7.1f}s {aid} scan merged; remaining {rem}; cloud {len(self.acc):,}")
            if t > self.rc["max_mission_s"]:
                continue
            if self._plateau(t, total0["deficit"]):
                if kind != "fixed":
                    self._say(f"t={t:7.1f}s {aid} done (fleet progress has levelled off)")
                continue
            setting = self.rc["detail_setting"]
            if kind == "fixed":
                if not any(s["agent"] == aid and not s["search"] for s in self.scans):
                    T_est = self.est_poses[[s for s in self.scans if s["agent"] == aid][-1]["key"]]
                    rois = roi_windows(T_est, *self.roi)
                    scan, prior, te = self.sim.capture(aid, t, setting, rois)
                    pending[aid] = (scan, prior)
                    heapq.heappush(heap, (te, aid))
                continue
            if kind == "ground":
                if self.sim.battery(aid) < 0.15:
                    self._say(f"{aid} battery low, retiring")
                    continue
                busy[aid] = None
                plan = self._plan_ground(aid, t, busy)
                moving = [b["until"] for o, b in busy.items() if o != aid and b and b.get("until", 0) > t]
                if plan is None and moving:
                    # boxed in by another robot's path: wait until it arrives, then replan
                    busy[aid] = {"xy": tuple(self.sim.odometry(aid)[:2])}
                    heapq.heappush(heap, (min(moving) + 0.1, aid))
                    continue
                if plan is None or plan["gain"] < min_gain or plan["rate"] < min_rate:
                    self._say(f"t={t:7.1f}s {aid} done (best gain {plan['gain'] if plan else 0:.0f})")
                    busy[aid] = {"xy": tuple(self.sim.odometry(aid)[:2])}
                    continue
                self.vp.reserve(aid, plan["covered"])
                t_arr, odo, status = self.sim.drive(aid, t, plan["path"], plan["yaw"])
                busy[aid] = {"xy": tuple(plan["goal"][:2]), "path": plan["path"], "until": t_arr}
                T_est = pose_T(odo[0], odo[1], ground_unit(self.cfg, aid)["scanner_height_m"], odo[2])
                scan, prior, te = self.sim.capture(aid, t_arr, setting, roi_windows(T_est, *self.roi))
                pending[aid] = (scan, prior)
                heapq.heappush(heap, (te, aid))
                self.sim.log_event({"t": t, "type": "plan", "agent": aid, "gain": plan["gain"],
                                     "goal": [float(v) for v in plan["goal"]], "walk": status})
            elif kind == "crane":
                cur = self.crane_cmd.copy()   # commanded position (closed loop on encoders)
                plan = self._plan_crane(aid, t, cur)
                if plan is None or plan["gain"] < min_gain or plan["rate"] < min_rate:
                    self._say(f"t={t:7.1f}s {aid} done (best gain {plan['gain'] if plan else 0:.0f})")
                    continue
                self.vp.reserve(aid, plan["covered"])
                t_arr = self.sim.crane_move(t, plan["goal"], plan["travel_z"])
                self.crane_cmd = plan["goal"].copy()
                T_est = pose_T(*plan["goal"], 0.0)
                scan, prior, te = self.sim.capture(aid, t_arr, setting, roi_windows(T_est, *self.roi))
                pending[aid] = (scan, prior)
                heapq.heappush(heap, (te, aid))
                self.sim.log_event({"t": t, "type": "plan", "agent": aid, "gain": plan["gain"],
                                     "goal": [float(v) for v in plan["goal"]]})
        return self.finish(t_last)

    # ------------------------------------------------------------------ output
    def finish(self, t_full: float):
        pts, err, src = self.acc.result()
        self.raw_result = {"points": pts, "err": err, "scan_idx": src}
        keep = confidence_filter(pts, err, self.rc.get("confidence_filter"))
        if not keep.all():
            self._say(f"confidence filter: dropped {(~keep).sum():,} low-confidence points "
                      f"that better points already cover")
        pts, err, src = pts[keep], err[keep], src[keep]
        self.t_full = t_full
        self.result = {"points": pts, "err": err, "scan_idx": src}
        self._say(f"mission complete: time to full scan {t_full / 60:.1f} min, {len(pts):,} points")
        return self.result


def confidence_filter(pts: np.ndarray, err: np.ndarray, cf: dict | None) -> np.ndarray:
    """Drop points whose predicted error exceeds cf['max_err_mm'] when a point within
    cf['cover_radius_m'] is below it: the surface is already covered by a better
    measurement, so the poor one only adds error. Points with no better neighbour stay
    (coverage first). Standard confidence filtering in TLS processing software."""
    keep = np.ones(len(pts), bool)
    if not cf or len(pts) == 0:
        return keep
    from scipy.spatial import cKDTree
    bad = err > cf["max_err_mm"] / 1000
    if not bad.any() or bad.all():
        return keep
    d, _ = cKDTree(pts[~bad]).query(pts[bad], distance_upper_bound=cf["cover_radius_m"], workers=-1)
    keep[np.nonzero(bad)[0][np.isfinite(d)]] = False
    return keep
