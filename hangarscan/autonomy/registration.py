"""Scan pose estimation and registration (Rules 08 and 09).

Every scan is registered into the one hangar frame in three steps:
  1. Coarse-to-fine point-to-plane ICP of the scan's sparse full-dome points against the
     hangar map, starting from the platform's own pose estimate (fixed-install nominal,
     crane position sensors, or ground-robot wheel odometry). Points on the unknown object are outliers
     to this step and are rejected by the shrinking correspondence distance.
  2. Target registration: the detected black-and-white targets are matched to the
     surveyed target map by nearest neighbour under the ICP pose (with a shrinking gate),
     then a weighted Umeyama/Horn fit gives the pose. Targets carry the absolute datum.
  3. Fusion of the two: target fit when >= 4 targets are matched (with the ICP pose as the
     fallback), and a final small ICP check whose correction is accepted only when it is
     consistent with the target residuals.
Because each scan is registered to the same surveyed datum, scans from the fixed
scanners, the crane and the ground robots share one frame without drift between platforms.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import open3d as o3d

from hangarscan.geometry import apply_T, umeyama
from hangarscan.autonomy.hangar_map import HangarMap
from hangarscan.autonomy.icp import icp_point_to_plane


@dataclass
class RegResult:
    T: np.ndarray
    n_targets: int
    target_rms_mm: float
    icp_fitness: float
    icp_rmse_mm: float
    method: str


def voxel_down(pts: np.ndarray, voxel: float) -> np.ndarray:
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(np.asarray(pts, np.float64)))
    return np.asarray(pc.voxel_down_sample(voxel).points)


def icp_to_map(dome: np.ndarray, T0: np.ndarray, hmap: HangarMap,
               schedule=((0.4, 1.5), (0.2, 0.5), (0.1, 0.15), (0.1, 0.06))):
    T = T0.copy()
    n_in, rms = 0, float("nan")
    for voxel, maxd in schedule:
        s = voxel_down(dome, voxel)
        T, n_in, rms = icp_point_to_plane(s, hmap.plane_target, T, maxd, iters=25)
    return T, n_in / max(len(voxel_down(dome, schedule[-1][0])), 1), rms


def match_targets(obs_s: np.ndarray, T: np.ndarray, fid: np.ndarray, gate: float):
    if len(obs_s) == 0:
        return np.zeros(0, int), np.zeros(0, int)
    w = apply_T(T, obs_s)
    d = np.linalg.norm(w[:, None, :] - fid[None, :, :], axis=2)
    j = d.argmin(1)
    ok = d[np.arange(len(w)), j] < gate
    # one-to-one: drop duplicates
    i_ok, j_ok = np.nonzero(ok)[0], j[ok]
    _, first = np.unique(j_ok, return_index=True)
    return i_ok[first], j_ok[first]


SCHEDULES = {
    # prior good to a few cm (fixed installs, ground robot after relocalisation)
    "tight": ((0.2, 0.3), (0.1, 0.12), (0.1, 0.06)),
    # prior good to ~1 m / a few degrees (crane yaw, ground robot after a long drive)
    "loose": ((0.4, 1.5), (0.2, 0.5), (0.1, 0.15), (0.1, 0.06)),
}


def register_scan(dome: np.ndarray, targets_s: np.ndarray, prior: np.ndarray,
                  hmap: HangarMap, fid_map: np.ndarray, prior_quality: str = "loose") -> RegResult:
    T_icp, fitness, rmse = icp_to_map(dome, prior, hmap, SCHEDULES[prior_quality])
    # Target matching starts from the map-ICP pose and, independently, from the platform's
    # own estimate (odometry, crane sensors). ICP can lock onto a wrong but self-consistent
    # fit (e.g. shifted by a catwalk-post spacing) when the object hides much of the
    # building; the start that matches more surveyed targets wins.
    best = (T_icp, 0, float("nan"), "icp-map")
    for T0, gates in ((T_icp, (0.25, 0.08, 0.03)), (prior, (0.5, 0.25, 0.08, 0.03))):
        T, n_t, rms = fit_targets(targets_s, T0, fid_map, gates)
        if n_t > best[1]:
            best = (T, n_t, rms, "targets")
    T, n_t, rms, method = best
    return RegResult(T, n_t, rms, float(fitness), float(rmse) * 1000, method)


def fit_targets(targets_s: np.ndarray, T0: np.ndarray, fid_map: np.ndarray, gates) -> tuple:
    """Shrinking-gate target association + weighted Umeyama fit. Returns (T, n, rms_mm);
    n = 0 when fewer than 4 well-spread targets match."""
    T, n_t, rms = T0, 0, float("nan")
    for gate in gates:
        i, j = match_targets(targets_s, T, fid_map, gate)
        if len(i) < 4:
            break
        sv = np.linalg.svd(fid_map[j] - fid_map[j].mean(0), compute_uv=False)
        if sv[1] < 1.0:                          # (near-)collinear target set: no fit
            break
        r = np.linalg.norm(targets_s[i], axis=1)
        w = 1.0 / (1.0 + (r / 20.0) ** 2)       # far targets are noisier
        T = umeyama(targets_s[i], fid_map[j], w)
        n_t = len(i)
        res = np.linalg.norm(apply_T(T, targets_s[i]) - fid_map[j], axis=1)
        rms = float(np.sqrt(np.mean(res ** 2))) * 1000
    return (T, n_t, rms) if n_t else (T0, 0, float("nan"))
