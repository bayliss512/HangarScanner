"""Terrestrial laser scanner (TLS) model.

A scan is a constant-angle azimuth/elevation grid, exactly like a real phase/pulse TLS.
For each ray the simulator casts against the true scene (hangar + object) and returns the
measured point in the *sensor frame*, with:
  * range noise from the datasheet (interpolated over range, scaled by the realism factor,
    and inflated at oblique incidence, where the return signal is weaker),
  * a per-scan ranging offset (datasheet ranging accuracy),
  * angular noise on azimuth and elevation (datasheet angular accuracy),
  * dropouts beyond the maximum incidence angle and outside the min/max range.

Compute shortcut (not a physics shortcut): the real scanner sweeps the full dome. We only
evaluate rays inside the angular windows that can contain new data (the region-of-interest
windows the autonomy requests, which real scanners also support) plus a sparse full-dome
grid that the autonomy uses for registration against the hangar map. The scan time charged
is always the full-dome time for the chosen resolution setting.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from hangarscan.geometry import inv_T, apply_T
from hangarscan.sim.world import TruthWorld

ARCSEC = np.pi / (180 * 3600)
MAX_RAYS_PER_CAST = 3_000_000


@dataclass
class ScanData:
    """What the scanner hands to the autonomy stack. Sensor frame only, no truth."""
    sensor_id: str
    setting: str
    points: np.ndarray            # (N,3) float32, sensor frame, ROI windows at full resolution
    ranges: np.ndarray            # (N,) float32
    dome_points: np.ndarray       # (M,3) float32, sparse full-dome grid for registration
    targets: np.ndarray           # (K,3) float64, detected target centres, sensor frame
    duration_s: float
    n_rays: int = 0
    meta: dict = field(default_factory=dict)


class TLSModel:
    def __init__(self, spec: dict, rng: np.random.Generator):
        self.spec = spec
        self.rng = rng
        n = spec["noise"]
        self.real = float(n.get("realism_factor", 1.0))
        self.r10 = n["range_noise_mm"]["at_10m"] / 1000.0
        self.r20 = n["range_noise_mm"]["at_20m"] / 1000.0
        self.rng_const = n["ranging_accuracy"]["constant_mm"] / 1000.0
        self.rng_ppm = n["ranging_accuracy"]["ppm"] * 1e-6
        self.sig_ang = n["angular_accuracy_arcsec"] * ARCSEC / np.sqrt(2.0)
        self.max_inc = np.deg2rad(n.get("max_incidence_deg", 85))
        self.rmin = spec["range_m"]["min"]
        self.rmax = spec["range_m"]["max"]
        el = spec.get("elevation_limits_deg", [-60, 90])
        self.el_lim = np.deg2rad(el)
        self.tsig = spec.get("targets", {}).get("detect_sigma_mm", 1.0) / 1000.0

    # ------------------------------------------------------------------ helpers
    def step_rad(self, setting: str) -> float:
        s = self.spec["resolution_settings"][setting]
        return s["spacing_mm_at_10m"] / 1000.0 / 10.0

    def scan_time(self, setting: str) -> float:
        return float(self.spec["resolution_settings"][setting]["scan_time_s"])

    def range_sigma(self, r: np.ndarray) -> np.ndarray:
        slope = (self.r20 - self.r10) / 10.0
        return self.real * np.maximum(self.r10 + slope * (r - 10.0), self.r10 * 0.5)

    @staticmethod
    def dirs(az: np.ndarray, el: np.ndarray) -> np.ndarray:
        ce = np.cos(el)
        return np.stack([ce * np.cos(az), ce * np.sin(az), np.sin(el)], -1)

    def _grid(self, az0, az1, el0, el1, step):
        el0, el1 = max(el0, self.el_lim[0]), min(el1, self.el_lim[1])
        if el1 <= el0 or az1 <= az0:
            return np.zeros(0), np.zeros(0)
        az = np.arange(az0, az1, step)
        el = np.arange(el0, el1, step)
        A, E = np.meshgrid(az, el, indexing="xy")
        return A.ravel(), E.ravel()

    # ------------------------------------------------------------------ measure
    def _measure(self, world: TruthWorld, T: np.ndarray, az: np.ndarray, el: np.ndarray,
                 bias: float, rmax: float | None = None):
        rmax = rmax or self.rmax
        if az.size == 0:
            return np.zeros((0, 3), np.float32), np.zeros(0, np.float32)
        out_p, out_r = [], []
        R, o = T[:3, :3], T[:3, 3]
        for s in range(0, az.size, MAX_RAYS_PER_CAST):
            a, e = az[s:s + MAX_RAYS_PER_CAST], el[s:s + MAX_RAYS_PER_CAST]
            d_s = self.dirs(a, e)
            d_w = d_s @ R.T
            t, nrm, _gid = world.cast(o[None, :], d_w)
            ok = np.isfinite(t) & (t >= self.rmin) & (t <= rmax)
            cosi = np.abs(np.einsum("ij,ij->i", nrm, d_w))
            ok &= cosi >= np.cos(self.max_inc)
            # weak returns at grazing incidence drop out more often
            p_drop = np.clip((0.35 - cosi) / 0.35, 0, 1) * 0.6
            ok &= self.rng.random(t.shape) >= p_drop
            if not ok.any():
                continue
            t, cosi, a, e = t[ok].astype(np.float64), cosi[ok], a[ok], e[ok]
            sig = self.range_sigma(t) / np.sqrt(np.maximum(cosi, 0.15))
            r = t + bias + self.rng_ppm * t * self.rng.normal(0, 1, t.shape) \
                + sig * self.rng.normal(0, 1, t.shape)
            a = a + self.real * self.sig_ang * self.rng.normal(0, 1, a.shape)
            e = e + self.real * self.sig_ang * self.rng.normal(0, 1, e.shape)
            out_p.append((self.dirs(a, e) * r[:, None]).astype(np.float32))
            out_r.append(r.astype(np.float32))
        if not out_p:
            return np.zeros((0, 3), np.float32), np.zeros(0, np.float32)
        return np.concatenate(out_p), np.concatenate(out_r)

    def detect_targets(self, world: TruthWorld, T: np.ndarray, tgt_true: np.ndarray,
                       tgt_n: np.ndarray, max_range: float, max_inc_deg: float) -> np.ndarray:
        o = T[:3, 3]
        v = tgt_true - o
        d = np.linalg.norm(v, axis=1)
        u = v / d[:, None]
        ok = (d <= max_range) & (d >= self.rmin)
        ok &= (-np.einsum("ij,ij->i", u, tgt_n)) >= np.cos(np.deg2rad(max_inc_deg))
        q = apply_T(inv_T(T), tgt_true)
        el = np.arcsin(np.clip(q[:, 2] / np.maximum(d, 1e-9), -1, 1))
        ok &= (el >= self.el_lim[0]) & (el <= self.el_lim[1])
        idx = np.nonzero(ok)[0]
        if idx.size == 0:
            return np.zeros((0, 3))
        t, _, _ = world.cast(o[None, :], u[idx])
        vis = idx[t >= d[idx] - 0.05]          # nothing between the scanner and the target
        sig = self.real * self.tsig * (1.0 + d[vis] / 25.0)
        return q[vis] + self.rng.normal(0, 1, (vis.size, 3)) * sig[:, None]

    def capture(self, world: TruthWorld, sensor_id: str, T_true: np.ndarray, setting: str,
                rois: list[tuple[float, float, float, float]], dome_step_deg: float,
                targets: tuple[np.ndarray, np.ndarray], tcfg: dict,
                max_rays: int | None = None) -> ScanData:
        bias = self.rng.normal(0, self.rng_const * 0.5)
        step = self.step_rad(setting)
        # Simulation budget: a 3 mm full-dome scan is ~170 M points. Above max_rays the
        # simulator casts every k-th row/column of the real scanner grid (the same as
        # thinning the real scan), while the scan is still charged its full real duration.
        n_est = sum((a1 - a0) * (np.sin(e1) - np.sin(e0)) for (a0, a1, e0, e1) in rois) / step ** 2
        decim = 1.0
        if max_rays and n_est > max_rays:
            decim = float(np.ceil(np.sqrt(n_est / max_rays)))
            step *= decim
        az_all, el_all = [], []
        for (a0, a1, e0, e1) in rois:
            a, e = self._grid(a0, a1, e0, e1, step)
            az_all.append(a); el_all.append(e)
        az = np.concatenate(az_all) if az_all else np.zeros(0)
        el = np.concatenate(el_all) if el_all else np.zeros(0)
        rmax = self.spec["resolution_settings"][setting].get("max_range_m", self.rmax)
        pts, rng_ = self._measure(world, T_true, az, el, bias, rmax)
        ds = np.deg2rad(dome_step_deg)
        da, de = self._grid(-np.pi, np.pi, self.el_lim[0], self.el_lim[1], ds)
        dome, _ = self._measure(world, T_true, da, de, bias)
        tg = self.detect_targets(world, T_true, targets[0], targets[1],
                                 tcfg["max_detect_range_m"], tcfg["max_incidence_deg"])
        sd = ScanData(sensor_id, setting, pts, rng_, dome, tg, self.scan_time(setting),
                      n_rays=int(az.size + da.size))
        sd.meta["decimation"] = decim
        sd.meta["sim_step_rad"] = step
        return sd
