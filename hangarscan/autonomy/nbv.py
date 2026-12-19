"""Next-best-view selection.

Targets come only from sensed data:
  * surface targets: object voxels whose best sampling spacing so far is coarser than the
    goal spacing (so they still need a closer or more square-on look);
  * frontier targets: unknown voxels inside the object's region of interest that touch
    known-free space. Undersides, gaps and hidden faces show up here before any point
    has been measured on them.

For each candidate station the planner ray-casts to a sample of targets against the
hangar map plus a cube mesh of the object voxels sensed so far. A target counts if it is
in range, inside the scanner's elevation limits and not occluded. The gain of a surface
target is how much the predicted spacing reduces its deficit; a frontier target is worth a
fixed fraction of a surface voxel. A target that a view promised to improve (or, for
unknown space, to resolve) but did not is worth half as much after each such failure, so
the fleet stops returning to surface it can only see edge-on or space it can never see.
Candidates are ranked by gain per second of
(travel + scan) time. Targets that another robot's pending scan will cover are reserved.
"""
from __future__ import annotations

import numpy as np
import open3d as o3d
from scipy import ndimage

from hangarscan.autonomy.occupancy import Occupancy, FREE, UNKNOWN


def cube_mesh(centers: np.ndarray, size: float):
    h = size / 2
    corners = np.array([[x, y, z] for x in (-h, h) for y in (-h, h) for z in (-h, h)])
    faces = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4],
                      [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]])
    n = len(centers)
    V = (centers[:, None, :] + corners[None]).reshape(-1, 3)
    F = (faces[None] + 8 * np.arange(n)[:, None, None]).reshape(-1, 3)
    return V, F


class ViewPlanner:
    def __init__(self, occ: Occupancy, hmap, goal_spacing: float, cap_spacing: float = 0.05,
                 frontier_weight: float = 0.35, max_targets: int = 6000, seed: int = 0):
        self.occ = occ
        self.hmap = hmap
        self.goal = goal_spacing
        self.cap = cap_spacing
        self.fw = frontier_weight
        self.max_targets = max_targets
        self.fails: dict[int, int] = {}
        self.promised: dict[str, tuple] = {}
        self.promised_unknown: dict[str, np.ndarray] = {}
        self.rng = np.random.default_rng(seed)
        self.roi_lo = self.roi_hi = None
        self.reserved: dict[str, np.ndarray] = {}
        self.scene = None

    def set_roi(self, lo, hi):
        self.roi_lo, self.roi_hi = np.asarray(lo, float), np.asarray(hi, float)

    def deficit(self, s):
        return np.clip((np.minimum(s, self.cap) - self.goal) / (self.cap - self.goal), 0, 1)

    # ------------------------------------------------------------------ targets
    def refresh(self):
        """Rebuild the occlusion scene and the target set from the current model."""
        occ = self.occ
        st = occ.stats
        obj = st["idx"]
        best = st["best"]
        cen = occ.centers(np.array(np.unravel_index(obj, occ.shape)).T) if len(obj) else np.zeros((0, 3))
        need = self.deficit(best) > 0.02
        self.s_idx, self.s_pos, self.s_best = obj[need], cen[need], best[need]
        self.s_nrm = occ.normals(self.s_idx) if need.any() else np.zeros((0, 3))
        # frontier voxels within the ROI
        lo = np.maximum(occ.ijk(self.roi_lo[None])[0], 0)
        hi = np.minimum(occ.ijk(self.roi_hi[None])[0] + 1, occ.shape)
        sub = occ.grid[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
        free_nb = ndimage.binary_dilation(sub == FREE, structure=ndimage.generate_binary_structure(3, 1))
        fr = np.argwhere((sub == UNKNOWN) & free_nb) + lo
        self.f_idx = occ.flat(fr) if len(fr) else np.zeros(0, np.int64)
        self.f_pos = occ.centers(fr) if len(fr) else np.zeros((0, 3))
        # occlusion scene: hangar + object voxel cubes
        V, F = cube_mesh(cen, occ.v * 0.98) if len(cen) else (np.zeros((0, 3)), np.zeros((0, 3), int))
        sc = o3d.t.geometry.RaycastingScene()
        hm = o3d.t.geometry.TriangleMesh()
        hm.vertex.positions = o3d.core.Tensor(np.asarray(self.hmap.mesh.vertices, np.float32))
        hm.triangle.indices = o3d.core.Tensor(np.asarray(self.hmap.mesh.faces, np.int32))
        sc.add_triangles(hm)
        if len(V):
            om = o3d.t.geometry.TriangleMesh()
            om.vertex.positions = o3d.core.Tensor(V.astype(np.float32))
            om.triangle.indices = o3d.core.Tensor(F.astype(np.int32))
            sc.add_triangles(om)
        self.scene = sc

    def remaining(self) -> dict:
        return {"surface": int(len(self.s_idx)), "frontier": int(len(self.f_idx)),
                "deficit": float(self.deficit(self.s_best).sum())}

    def _sample(self, agent_id: str):
        res = np.concatenate([v for k, v in self.reserved.items() if k != agent_id]) \
            if len(self.reserved) > 1 or (self.reserved and agent_id not in self.reserved) else np.zeros(0, np.int64)
        s_ok = ~np.isin(self.s_idx, res) if len(res) else np.ones(len(self.s_idx), bool)
        f_ok = ~np.isin(self.f_idx, res) if len(res) else np.ones(len(self.f_idx), bool)
        si, fi = np.nonzero(s_ok)[0], np.nonzero(f_ok)[0]
        ns = min(len(si), int(self.max_targets * 0.7))
        nf = min(len(fi), self.max_targets - ns)
        si = self.rng.choice(si, ns, replace=False) if len(si) > ns else si
        fi = self.rng.choice(fi, nf, replace=False) if len(fi) > nf else fi
        ws = len(np.nonzero(s_ok)[0]) / max(ns, 1)
        wf = len(np.nonzero(f_ok)[0]) / max(nf, 1)
        return si, fi, ws, wf

    # ------------------------------------------------------------------ scoring
    def gains(self, agent_id: str, cands: np.ndarray, step_rad: float, rmax: float,
              el_lim, err_fn=None) -> tuple[np.ndarray, list]:
        """Expected gain (in surface-voxel units) for each candidate scanner position."""
        si, fi, ws, wf = self._sample(agent_id)
        P = np.concatenate([self.s_pos[si], self.f_pos[fi]])
        kind_s = np.concatenate([np.ones(len(si), bool), np.zeros(len(fi), bool)])
        out = np.zeros(len(cands))
        covered = []
        if len(P) == 0:
            return out, [np.zeros(0, np.int64)] * len(cands)
        nrm = self.s_nrm[si]
        d0 = self.deficit(self.s_best[si])
        fw_s = np.concatenate([0.5 ** np.array([self.fails.get(int(i), 0) for i in self.s_idx[si]], float),
                               0.5 ** np.array([self.fails.get(int(i), 0) for i in self.f_idx[fi]], float)])
        for c_i, c in enumerate(cands):
            v = P - c
            d = np.linalg.norm(v, axis=1)
            u = v / np.maximum(d, 1e-6)[:, None]
            el = np.arcsin(np.clip(u[:, 2], -1, 1))
            ok = (d > 0.6) & (d < rmax) & (el >= el_lim[0]) & (el <= el_lim[1])
            ok[~kind_s] &= d[~kind_s] < 25.0
            idx = np.nonzero(ok)[0]
            if idx.size == 0:
                covered.append(np.zeros(0, np.int64))
                continue
            rays = np.concatenate([np.broadcast_to(c, (idx.size, 3)), u[idx]], 1).astype(np.float32)
            t = self.scene.cast_rays(o3d.core.Tensor(rays))["t_hit"].numpy()
            vis = idx[t >= d[idx] - self.occ.v * 1.0]
            g = 0.0
            vs = vis[kind_s[vis]]
            cov_ids = []
            if vs.size:
                cosi = np.abs(np.einsum("ij,ij->i", u[vs], nrm[vs]))
                s_pred = step_rad * d[vs] / np.maximum(cosi, 0.2)
                if err_fn is not None:
                    s_pred = np.maximum(s_pred, err_fn(d[vs], cosi))
                gain_s = np.clip(d0[vs] - self.deficit(s_pred), 0, None)
                # grazing views rarely return usable points (dropout near max incidence)
                gain_s[cosi < 0.3] = 0.0
                # targets an earlier view promised to improve but did not are worth less
                gain_s *= fw_s[vs]
                g += ws * gain_s.sum()
                cov_ids.append(self.s_idx[si[vs[gain_s > 0.3 * d0[vs]]]])
            vf = vis[~kind_s[vis]]
            if vf.size:
                # unknown space an earlier view should have resolved but did not (inside the
                # object, or only seen edge-on) is worth less each time
                g += wf * self.fw * fw_s[vf].sum()
                cov_ids.append(self.f_idx[fi[vf - len(si)]])
            out[c_i] = g
            covered.append(np.concatenate(cov_ids) if cov_ids else np.zeros(0, np.int64))
        return out, covered

    def _deficit_of(self, ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        st = self.occ.stats
        if not len(st["idx"]) or not len(ids):
            return np.zeros(0, np.int64), np.zeros(0)
        pos = np.minimum(np.searchsorted(st["idx"], ids), len(st["idx"]) - 1)
        ok = st["idx"][pos] == ids
        return ids[ok], self.deficit(st["best"][pos[ok]])

    def reserve(self, agent_id: str, ids: np.ndarray):
        self.reserved[agent_id] = ids
        u = np.unique(ids)
        self.promised[agent_id] = self._deficit_of(u)
        self.promised_unknown[agent_id] = u[np.isin(u, self.f_idx)]

    def release(self, agent_id: str):
        """Called after the agent's scan is merged: learn which promises were not kept."""
        self.reserved.pop(agent_id, None)
        unk = self.promised_unknown.pop(agent_id, np.zeros(0, np.int64))
        if len(unk):
            still = unk[self.occ.grid.reshape(-1)[unk] == UNKNOWN]
            for i in still.tolist():
                self.fails[i] = self.fails.get(i, 0) + 1
        ids, before = self.promised.pop(agent_id, (np.zeros(0, np.int64), np.zeros(0)))
        if len(ids):
            ids2, after = self._deficit_of(ids)
            if len(ids2) == len(ids):
                missed = ids[(before - after) < 0.25 * before]
                for i in missed.tolist():
                    self.fails[i] = self.fails.get(i, 0) + 1
