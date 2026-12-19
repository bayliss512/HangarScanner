"""One-time commissioning of the fixed scanners (run once per installation, not per test).

In the EMPTY hangar (no object), each fixed scanner takes several target scans. Each scan
is registered to the surveyed target network (and the hangar map), and the poses are
averaged. The result is stored in config/commissioning_<hangar>.json and used as each fixed
scanner's pose estimate in every run, where a run-time target check verifies it.
This is the same procedure a survey crew would follow after installing the brackets.

    python -m hangarscan.commission
"""
from __future__ import annotations

import json

import numpy as np
from scipy.spatial.transform import Rotation

from hangarscan.config import Config, commissioning_path, hangar_stl_path
from hangarscan.sim.world import TruthWorld
from hangarscan.sim.simulator import Simulator
from hangarscan.autonomy.hangar_map import HangarMap
from hangarscan.autonomy.registration import register_scan

N_SCANS = 5


def average_poses(Ts: list[np.ndarray]) -> np.ndarray:
    R = Rotation.from_matrix([T[:3, :3] for T in Ts]).mean().as_matrix()
    out = np.eye(4)
    out[:3, :3] = R
    out[:3, 3] = np.mean([T[:3, 3] for T in Ts], axis=0)
    return out


def commission(verbose: bool = True) -> dict:
    cfg = Config.load()
    simc = cfg.system["simulation"]
    hp = hangar_stl_path()
    world = TruthWorld(hp, None, simc["hangar_as_built_sigma_m"], simc["hangar_as_built_wavelength_m"], seed=1234)
    sim = Simulator(world, cfg, seed=99)
    hmap = HangarMap(hp)
    fid, _ = sim.fiducial_map()
    out = {}
    for aid, a in sim.agents.items():
        if a.kind != "fixed":
            continue
        Ts, nt = [], []
        for k in range(N_SCANS):
            scan, prior, _ = sim.capture(aid, float(k * 30), "low", [], dome_step_deg=0.2)
            r = register_scan(scan.dome_points, scan.targets, prior, hmap, fid, "tight")
            Ts.append(r.T)
            nt.append(r.n_targets)
        T = average_poses(Ts)
        spread = float(np.std([t[:3, 3] for t in Ts], axis=0).max() * 1000)
        out[aid] = {"T": T.tolist(), "targets_per_scan": int(np.mean(nt)), "spread_mm": spread}
        if verbose:
            from hangarscan.geometry import pose_error
            e = pose_error(T, a.T_true)
            print(f"{aid}: {np.mean(nt):.0f} targets/scan, spread {spread:.2f} mm "
                  f"(sim audit: {e[0]*1000:.2f} mm, {np.rad2deg(e[1]):.4f} deg)")
    commissioning_path(hp).write_text(json.dumps(
        {"hangar_file": hp.name, "scans_per_scanner": N_SCANS, "scanners": out}, indent=2))
    return out


if __name__ == "__main__":
    commission()
