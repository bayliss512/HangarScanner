"""Voxel world model built only from sensed rays (plus the hangar map).

States: UNKNOWN (never observed), FREE (a ray passed through), OCC_OBJ (a sensed return that
the hangar map does not explain), OCC_MAP (hangar structure from the map). The planners
treat UNKNOWN as an obstacle, so robots only move through space a sensor has seen.

Per object voxel we also keep running point statistics (count, sum, scatter) so the view
planner can estimate a surface normal and the best sampling density reached so far.
"""
from __future__ import annotations

import numpy as np

from hangarscan.config import HANGAR_HALF_X, HANGAR_HALF_Y, HANGAR_RIDGE

UNKNOWN, FREE, OCC_OBJ, OCC_MAP = 0, 1, 2, 3


class Occupancy:
    def __init__(self, voxel: float, hmap=None):
        self.v = voxel
        self.lo = np.array([-HANGAR_HALF_X, -HANGAR_HALF_Y, -0.2])
        hi = np.array([HANGAR_HALF_X, HANGAR_HALF_Y, HANGAR_RIDGE + 0.5])
        self.shape = np.ceil((hi - self.lo) / voxel).astype(int)
        self.grid = np.zeros(self.shape, np.uint8)
        # floor slab is structure
        self.grid[:, :, : int(np.ceil(0.2 / voxel))] = OCC_MAP
        if hmap is not None:
            self._mark_map(hmap)
        # object-voxel statistics (dict keyed by flat index)
        self.stats: dict[str, np.ndarray] = {
            "idx": np.zeros(0, np.int64), "n": np.zeros(0), "s": np.zeros((0, 3)),
            "ss": np.zeros((0, 6)), "best": np.zeros(0)}

    # ---------------------------------------------------------------- indexing
    def ijk(self, pts: np.ndarray) -> np.ndarray:
        return np.floor((pts - self.lo) / self.v).astype(np.int64)

    def inside(self, ijk: np.ndarray) -> np.ndarray:
        return np.all((ijk >= 0) & (ijk < self.shape), axis=1)

    def flat(self, ijk: np.ndarray) -> np.ndarray:
        return np.ravel_multi_index(ijk.T, self.shape)

    def centers(self, ijk: np.ndarray) -> np.ndarray:
        return self.lo + (ijk + 0.5) * self.v

    def _mark_map(self, hmap):
        # every voxel that the hangar surface passes through is structure
        import trimesh
        n = int(hmap.mesh.area / (self.v / 3) ** 2)
        pts, _ = trimesh.sample.sample_surface(hmap.mesh, n, seed=1)
        pts = np.concatenate([pts, hmap.mesh.vertices])
        ijk = self.ijk(pts)
        ijk = ijk[self.inside(ijk)]
        self.grid.reshape(-1)[self.flat(ijk)] = OCC_MAP

    # ---------------------------------------------------------------- updates
    def carve(self, origin: np.ndarray, hits: np.ndarray, max_rays: int = 200_000,
              rng: np.random.Generator | None = None):
        """Mark voxels between the sensor and each return as FREE."""
        if len(hits) == 0:
            return
        if len(hits) > max_rays:
            rng = rng or np.random.default_rng(0)
            hits = hits[rng.choice(len(hits), max_rays, replace=False)]
        d = hits - origin
        L = np.linalg.norm(d, axis=1)
        u = d / L[:, None]
        step = self.v * 0.6
        nmax = int(L.max() / step)
        g = self.grid.reshape(-1)
        sx, sy, sz = self.shape
        lo = self.lo
        inv = 1.0 / self.v
        for s0 in range(0, nmax, 48):
            ts = np.arange(s0, min(s0 + 48, nmax), dtype=np.float32) * step
            rows = np.nonzero(L - self.v * 0.75 > ts[0])[0]
            if rows.size == 0:
                break
            p = origin.astype(np.float32) + u[rows, None, :].astype(np.float32) * ts[None, :, None]
            valid = ts[None, :] < (L[rows, None] - self.v * 0.75)
            p = p[valid]
            i = ((p[:, 0] - lo[0]) * inv).astype(np.int64)
            j = ((p[:, 1] - lo[1]) * inv).astype(np.int64)
            k = ((p[:, 2] - lo[2]) * inv).astype(np.int64)
            ok = (i >= 0) & (i < sx) & (j >= 0) & (j < sy) & (k >= 0) & (k < sz)
            f = (i[ok] * sy + j[ok]) * sz + k[ok]
            f = f[g[f] == UNKNOWN]
            g[f] = FREE

    def add_object_points(self, pts: np.ndarray, origin: np.ndarray, spacing_at_10m: float,
                          err_fn=None):
        """Mark object voxels and update their point statistics.

        best = smallest expected sample spacing seen in the voxel, from range and incidence
        (the incidence uses the voxel normal estimated from the points so far). With err_fn,
        a view only counts as fine if it is also accurate: the quality figure is
        max(spacing, err_fn(range, cos_incidence)), so a far, noisy view leaves a deficit.
        """
        if len(pts) == 0:
            return np.zeros(0, np.int64)
        ijk = self.ijk(pts)
        ok = self.inside(ijk)
        pts, ijk = pts[ok], ijk[ok]
        f = self.flat(ijk)
        g = self.grid.reshape(-1)
        g[f[g[f] != OCC_MAP]] = OCC_OBJ
        uf, inv = np.unique(f, return_inverse=True)
        n = np.bincount(inv).astype(float)
        s = np.stack([np.bincount(inv, pts[:, i]) for i in range(3)], 1)
        ss = np.stack([np.bincount(inv, pts[:, a] * pts[:, b])
                       for a, b in ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))], 1)
        st = self.stats
        pos = np.searchsorted(st["idx"], uf)
        found = (pos < len(st["idx"])) & (st["idx"][np.minimum(pos, len(st["idx"]) - 1)] == uf) \
            if len(st["idx"]) else np.zeros(len(uf), bool)
        if found.any():
            p = pos[found]
            st["n"][p] += n[found]; st["s"][p] += s[found]; st["ss"][p] += ss[found]
        new = ~found
        if new.any():
            idx = np.concatenate([st["idx"], uf[new]])
            order = np.argsort(idx)
            st["idx"] = idx[order]
            st["n"] = np.concatenate([st["n"], n[new]])[order]
            st["s"] = np.concatenate([st["s"], s[new]])[order]
            st["ss"] = np.concatenate([st["ss"], ss[new]])[order]
            st["best"] = np.concatenate([st["best"], np.full(new.sum(), np.inf)])[order]
        # expected spacing from this scan at the voxel
        nrm = self.normals(uf)
        c = st["s"][np.searchsorted(st["idx"], uf)] / st["n"][np.searchsorted(st["idx"], uf)][:, None]
        dv = c - origin
        r = np.linalg.norm(dv, axis=1)
        cosi = np.abs(np.einsum("ij,ij->i", dv / r[:, None], nrm))
        spacing = spacing_at_10m * r / 10.0 / np.maximum(cosi, 0.2)
        if err_fn is not None:
            spacing = np.maximum(spacing, err_fn(r, cosi))
        p = np.searchsorted(st["idx"], uf)
        st["best"][p] = np.minimum(st["best"][p], spacing)
        return uf

    def normals(self, flat_idx: np.ndarray) -> np.ndarray:
        st = self.stats
        p = np.searchsorted(st["idx"], flat_idx)
        n = st["n"][p][:, None]
        m = st["s"][p] / n
        ss = st["ss"][p] / n
        C = np.zeros((len(p), 3, 3))
        C[:, 0, 0], C[:, 1, 1], C[:, 2, 2] = ss[:, 0], ss[:, 1], ss[:, 2]
        C[:, 0, 1] = C[:, 1, 0] = ss[:, 3]
        C[:, 0, 2] = C[:, 2, 0] = ss[:, 4]
        C[:, 1, 2] = C[:, 2, 1] = ss[:, 5]
        C -= m[:, :, None] * m[:, None, :]
        w, V = np.linalg.eigh(C + 1e-12 * np.eye(3))
        nrm = V[:, :, 0]
        nrm[(st["n"][p] < 4)] = np.array([0, 0, 1.0])
        return nrm

    # ---------------------------------------------------------------- queries
    def object_voxels(self) -> np.ndarray:
        return np.argwhere(self.grid == OCC_OBJ)
