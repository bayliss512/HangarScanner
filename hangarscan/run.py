"""Run one full autonomous scan: STL in, stitched PLY out.

    python -m hangarscan.run --object data/b787_10.stl --out runs/787

The object STL is handed to the simulator only (TruthWorld). The autonomy stack receives
the hangar map and the simulator API. With --score the judge-style score is computed
after the PLY is written (that step reads the object STL as ground truth, like a judge).
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
import math

import numpy as np
import trimesh

from hangarscan.config import Config, hangar_stl_path
from hangarscan.sim.world import TruthWorld
from hangarscan.sim.simulator import Simulator
from hangarscan.autonomy.mission import Mission
from hangarscan.autonomy.fusion import write_ply


def _finite(o):
    """NaN and inf are not JSON: browsers refuse the whole file. Write them as null."""
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return float(o) if math.isfinite(o) else None
    return o


def dumps(o, **kw) -> str:
    return json.dumps(_finite(o), default=float, allow_nan=False, **kw)


def place_object(src: Path, dst: Path, yaw_deg: float, dx: float, dy: float) -> Path:
    """Test helper: move/rotate an object in the hangar (the judges do this themselves)."""
    m = trimesh.load(src, force="mesh")
    c = m.bounds.mean(0)
    T = trimesh.transformations.rotation_matrix(np.deg2rad(yaw_deg), [0, 0, 1], point=[c[0], c[1], 0])
    m.apply_transform(T)
    m.apply_translation([dx, dy, 0])
    m.export(dst)
    return dst


class LiveWriter:
    """Streams a run to disk as it is computed, for the live viewer.

    live_points.bin grows by a sample of each merged scan's points (x, y, z float32 +
    uint16 scan index); partial.json holds the robot keyframes, scans and events so far.
    """

    def __init__(self, out: Path, sim):
        self.out = out
        self.sim = sim
        self.rng = np.random.default_rng(1)
        (out / "live_points.bin").write_bytes(b"")
        self.n_written = 0

    def __call__(self, mission, rec, obj):
        if len(obj):
            k = min(len(obj), 20000)
            sel = self.rng.choice(len(obj), k, replace=False) if len(obj) > k else np.arange(len(obj))
            a = np.zeros(k, dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("s", "<u2")])
            a["x"], a["y"], a["z"] = obj[sel, 0], obj[sel, 1], obj[sel, 2]
            a["s"] = rec["id"]
            with open(self.out / "live_points.bin", "ab") as f:
                f.write(a.tobytes())
            self.n_written += k
        self.write(mission, done=False)

    def write(self, mission, done: bool):
        part = {
            "done": done,
            "live_edge_t": max([s["t_end"] for s in mission.scans], default=0.0),
            "agents": {a.id: {"kind": a.kind, "sensor": a.sensor, "keyframes": a.keyframes}
                       for a in self.sim.agents.values()},
            "scans": mission.scans,
            "timeline": mission.timeline,
            "events": self.sim.log[-400:],
            "collisions": self.sim.collisions,
            "roi": [list(map(float, mission.roi[0])), list(map(float, mission.roi[1]))] if mission.roi else None,
            "fiducials": self.sim.fiducial_map()[0].round(3).tolist(),
            "live_points": self.n_written,
        }
        tmp = self.out / "partial.json.tmp"
        tmp.write_text(dumps(part))
        tmp.replace(self.out / "partial.json")


def run(object_path: Path, out: Path, seed: int | None = None, score: bool = False,
        progress=None, verbose=True) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    cfg = Config.load()
    if seed is not None:
        cfg.system["run"]["seed"] = seed
    seed = cfg.system["run"]["seed"]
    hp = hangar_stl_path()
    simc = cfg.system["simulation"]
    t0 = time.time()
    world = TruthWorld(hp, object_path, simc["hangar_as_built_sigma_m"],
                       simc["hangar_as_built_wavelength_m"], seed=1234)
    sim = Simulator(world, cfg, seed=seed)
    live = LiveWriter(out, sim)
    mission = Mission(sim, cfg, hp, progress=progress, verbose=verbose, on_scan=live)
    res = mission.run()
    sim.audit_robot_pairs()
    live.write(mission, done=True)
    pts = res["points"]
    scan_agent = {s["id"]: s["agent"] for s in mission.scans}
    agent_ids = list(sim.agents)
    tag = np.array([agent_ids.index(scan_agent[i]) for i in range(len(mission.scans))], np.uint8) \
        if mission.scans else np.zeros(0, np.uint8)
    src = tag[res["scan_idx"]] if len(pts) else np.zeros(0, np.uint8)
    write_ply(out / "scan.ply", pts, src)
    if os.environ.get("HANGARSCAN_DUMP_RAW"):     # design studies: unfiltered cloud + errors
        raw = mission.raw_result
        np.savez(out / "raw_fused.npz", pts=raw["points"], err=raw["err"].astype(np.float32))

    errs = sim.scan_pose_errors(mission.est_poses)
    summary = {
        "object_file": Path(object_path).name,
        "hangar_file": hp.name,
        "seed": seed,
        "time_to_full_scan_s": mission.t_full,
        "n_points": int(len(pts)),
        "n_scans": len(mission.scans),
        "collisions": sim.collisions,
        "registration_error_vs_truth": {
            "mean_mm": float(np.mean([e["dt_mm"] for e in errs])) if errs else None,
            "rms_mm": float(np.sqrt(np.mean([e["dt_mm"] ** 2 for e in errs]))) if errs else None,
            "max_mm": float(np.max([e["dt_mm"] for e in errs])) if errs else None,
            "note": "simulator-side audit: estimated scan poses vs true poses",
            "per_scan": errs,
        },
        "wall_time_s": time.time() - t0,
        "agents": {a.id: {"kind": a.kind, "sensor": a.sensor,
                          "battery_end": round(a.battery, 3)} for a in sim.agents.values()},
    }
    if score:
        from hangarscan.eval.score import score_cloud
        summary["score"] = score_cloud(pts.astype(np.float64), object_path)
    # replay for the viewer: true robot motion (simulator truth, display only), scans,
    # progress timeline, collisions, and a preview of the cloud tagged with scan index
    rng = np.random.default_rng(0)
    k = min(len(pts), 600_000)
    sel = rng.choice(len(pts), k, replace=False) if len(pts) > k else np.arange(len(pts))
    prev = np.zeros(k, dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("s", "<u2")])
    if k:
        prev["x"], prev["y"], prev["z"] = pts[sel, 0], pts[sel, 1], pts[sel, 2]
        prev["s"] = res["scan_idx"][sel]
    (out / "preview.bin").write_bytes(prev.tobytes())
    replay = {
        "summary": {k2: v for k2, v in summary.items() if k2 != "agents"},
        "agents": {a.id: {"kind": a.kind, "sensor": a.sensor, "keyframes": a.keyframes}
                   for a in sim.agents.values()},
        "scans": mission.scans,
        "timeline": mission.timeline,
        "events": sim.log,
        "fiducials": sim.fiducial_map()[0].round(3).tolist(),
        "roi": [list(map(float, mission.roi[0])), list(map(float, mission.roi[1]))] if mission.roi else None,
    }
    (out / "replay.json").write_text(dumps(replay))
    (out / "summary.json").write_text(dumps(summary, indent=2))
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--object", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--score", action="store_true", help="judge-style score after the run")
    ap.add_argument("--place", nargs=3, type=float, metavar=("YAW_DEG", "DX", "DY"),
                    help="test only: rotate/translate the object before the run")
    a = ap.parse_args()
    obj = a.object
    if a.place:
        a.out.mkdir(parents=True, exist_ok=True)
        obj = place_object(a.object, a.out / "object_placed.stl", *a.place)
    s = run(obj, a.out, a.seed, a.score)
    print(json.dumps({k: v for k, v in s.items() if k not in ("agents",)}, indent=2, default=float))


if __name__ == "__main__":
    main()
