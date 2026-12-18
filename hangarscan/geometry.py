"""Small rigid-transform helpers shared by the simulator and the autonomy stack."""
from __future__ import annotations

import numpy as np


def rot_z(yaw: float) -> np.ndarray:
    c, s = np.cos(yaw), np.sin(yaw)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def rot_xyz(roll: float, pitch: float, yaw: float) -> np.ndarray:
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    return rot_z(yaw) @ ry @ rx


def make_T(R: np.ndarray, t) -> np.ndarray:
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = np.asarray(t, float)
    return T


def pose_T(x, y, z, yaw=0.0, roll=0.0, pitch=0.0) -> np.ndarray:
    return make_T(rot_xyz(roll, pitch, yaw), [x, y, z])


def inv_T(T: np.ndarray) -> np.ndarray:
    R, t = T[:3, :3], T[:3, 3]
    Ti = np.eye(4)
    Ti[:3, :3] = R.T
    Ti[:3, 3] = -R.T @ t
    return Ti


def apply_T(T: np.ndarray, pts: np.ndarray) -> np.ndarray:
    return pts @ T[:3, :3].T + T[:3, 3]


def yaw_of(T: np.ndarray) -> float:
    return float(np.arctan2(T[1, 0], T[0, 0]))


def perturb_T(T: np.ndarray, rng: np.random.Generator, sig_xyz, sig_rpy) -> np.ndarray:
    """Right-perturb a pose with Gaussian translation (m) and roll/pitch/yaw (rad) noise."""
    sig_xyz = np.broadcast_to(np.asarray(sig_xyz, float), (3,))
    sig_rpy = np.broadcast_to(np.asarray(sig_rpy, float), (3,))
    d = rng.normal(0.0, 1.0, 3) * sig_xyz
    r = rng.normal(0.0, 1.0, 3) * sig_rpy
    D = make_T(rot_xyz(*r), [0, 0, 0])
    out = T @ D
    out[:3, 3] += d
    return out


def pose_error(Ta: np.ndarray, Tb: np.ndarray) -> tuple[float, float]:
    """Translation (m) and rotation (rad) difference between two poses."""
    dt = float(np.linalg.norm(Ta[:3, 3] - Tb[:3, 3]))
    R = Ta[:3, :3].T @ Tb[:3, :3]
    ang = float(np.arccos(np.clip((np.trace(R) - 1) / 2, -1.0, 1.0)))
    return dt, ang


def umeyama(src: np.ndarray, dst: np.ndarray, w: np.ndarray | None = None) -> np.ndarray:
    """Rigid transform T (no scale) minimising sum w * |T src - dst|^2."""
    if w is None:
        w = np.ones(len(src))
    w = w / w.sum()
    ms, md = (w[:, None] * src).sum(0), (w[:, None] * dst).sum(0)
    S = (w[:, None] * (src - ms)).T @ (dst - md)
    U, _, Vt = np.linalg.svd(S)
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ D @ U.T
    return make_T(R, md - R @ ms)
