"""Robust point-to-plane ICP with a prebuilt KD-tree on the target cloud.

Optionally regularised by a pose prior (information matrix), so directions the geometry
cannot constrain stay at the prior value.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from hangarscan.geometry import make_T, rot_xyz


class PlaneTarget:
    def __init__(self, pts: np.ndarray, normals: np.ndarray):
        self.pts = np.asarray(pts, np.float64)
        self.n = np.asarray(normals, np.float64)
        self.tree = cKDTree(self.pts)


def _exp(xi: np.ndarray) -> np.ndarray:
    return make_T(rot_xyz(xi[0], xi[1], xi[2]), xi[3:])


def icp_point_to_plane(src: np.ndarray, tgt: PlaneTarget, T0: np.ndarray, max_d: float,
                       iters: int = 30, tukey_k: float | None = None,
                       prior_info: np.ndarray | None = None, T_prior: np.ndarray | None = None,
                       min_pts: int = 50):
    """Returns (T, n_inliers, rms). Rotation parametrised as small roll/pitch/yaw increments."""
    T = T0.copy()
    k = tukey_k or max_d
    n_in, rms = 0, float("nan")
    # perturb about the sensor origin so rotation and translation stay decoupled
    c = T0[:3, 3].copy()
    Tc, Tci = make_T(np.eye(3), c), make_T(np.eye(3), -c)
    for _ in range(iters):
        p = src @ T[:3, :3].T + T[:3, 3]
        d, j = tgt.tree.query(p, distance_upper_bound=max_d, workers=-1)
        ok = np.isfinite(d)
        if ok.sum() < min_pts:
            break
        p, q, n = p[ok], tgt.pts[j[ok]], tgt.n[j[ok]]
        r = np.einsum("ij,ij->i", p - q, n)
        w = np.where(np.abs(r) < k, (1 - (r / k) ** 2) ** 2, 0.0)
        J = np.concatenate([np.cross(p - c, n), n], 1)      # d r / d [w, t]
        H = (J * w[:, None]).T @ J
        g = (J * w[:, None]).T @ r
        if prior_info is not None and T_prior is not None:
            D = Tci @ T @ np.linalg.inv(T_prior) @ Tc      # small left error, sensor-centred
            e = np.array([D[2, 1], D[0, 2], D[1, 0], *D[:3, 3]])
            H = H + prior_info
            g = g + prior_info @ e
        try:
            xi = -np.linalg.solve(H + 1e-9 * np.eye(6), g)
        except np.linalg.LinAlgError:
            break
        T = Tc @ _exp(xi) @ Tci @ T
        n_in = int((w > 0).sum())
        rms = float(np.sqrt(np.sum(w * r * r) / max(w.sum(), 1e-9)))
        if np.linalg.norm(xi[:3]) < 1e-7 and np.linalg.norm(xi[3:]) < 1e-6:
            break
    return T, n_in, rms
