"""Ground-truth world. THE ONLY MODULE THAT LOADS THE OBJECT STL.

The object mesh is used for exactly three things, all on the simulator side:
  1. the ray caster that produces simulated sensor returns (sim/tls.py),
  2. the truth-side collision audit (sim/collision.py),
  3. the judge-style score after the run (eval/score.py).
Nothing in hangarscan/autonomy may import this module; tests/test_isolation.py checks it.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import open3d as o3d
import trimesh

HANGAR_ID = 0
OBJECT_ID = 1


def _to_o3d(m: trimesh.Trimesh) -> o3d.t.geometry.TriangleMesh:
    tm = o3d.t.geometry.TriangleMesh()
    tm.vertex.positions = o3d.core.Tensor(np.asarray(m.vertices, np.float32))
    tm.triangle.indices = o3d.core.Tensor(np.asarray(m.faces, np.int32))
    return tm


def as_built(mesh: trimesh.Trimesh, sigma: float, wavelength: float, seed: int) -> trimesh.Trimesh:
    """The real building is not its CAD model: apply a smooth random deviation field.

    Walls, roof and catwalks move by a few centimetres with a long wavelength, as in a
    real steel hangar. The floor (z <= 0) is kept flat to within the same field's vertical
    part. The autonomy only ever sees the CAD map, so its map-based ICP carries this error
    and the surveyed targets must carry the datum.
    """
    if sigma <= 0:
        return mesh
    m = mesh.copy()
    v, f = trimesh.remesh.subdivide_to_size(m.vertices, m.faces, max_edge=wavelength / 4)
    rng = np.random.default_rng(seed)
    k = rng.normal(0, 1, (6, 3)) / wavelength * 2 * np.pi
    ph = rng.uniform(0, 2 * np.pi, (6, 3))
    amp = rng.normal(0, sigma / np.sqrt(3), (6, 3))
    disp = np.zeros_like(v)
    for i in range(6):
        for ax in range(3):
            disp[:, ax] += amp[i, ax] * np.sin(v @ k[i] + ph[i, ax])
    disp[v[:, 2] <= 0.01, 2] *= 0.2
    return trimesh.Trimesh(v + disp, f, process=False)


class TruthWorld:
    def __init__(self, hangar_path: Path, object_path: Path, as_built_sigma: float = 0.0,
                 as_built_wavelength: float = 12.0, seed: int = 0):
        from hangarscan.config import split_crane
        static, self.crane_parts = split_crane(trimesh.load(hangar_path, force="mesh"))
        self.hangar = as_built(static, as_built_sigma, as_built_wavelength, seed)
        # object_path=None gives the empty hangar (used for scanner commissioning)
        self.object = trimesh.load(object_path, force="mesh") if object_path else None
        self.scene = o3d.t.geometry.RaycastingScene()
        self.scene.add_triangles(_to_o3d(self.hangar))   # geometry id 0
        self.obj_scene = None
        if self.object is not None:
            self.scene.add_triangles(_to_o3d(self.object))   # geometry id 1
            self.obj_scene = o3d.t.geometry.RaycastingScene()
            self.obj_scene.add_triangles(_to_o3d(self.object))
        self.hangar_scene = o3d.t.geometry.RaycastingScene()
        self.hangar_scene.add_triangles(_to_o3d(self.hangar))

    def cast(self, origins: np.ndarray, dirs: np.ndarray):
        rays = np.concatenate([np.broadcast_to(origins, dirs.shape), dirs], 1).astype(np.float32)
        r = self.scene.cast_rays(o3d.core.Tensor(rays))
        return (r["t_hit"].numpy(), r["primitive_normals"].numpy(), r["geometry_ids"].numpy())

    def object_distance(self, pts: np.ndarray) -> np.ndarray:
        if self.obj_scene is None:
            return np.full(len(pts), np.inf, np.float32)
        q = o3d.core.Tensor(np.asarray(pts, np.float32))
        return self.obj_scene.compute_distance(q).numpy()

    def hangar_distance(self, pts: np.ndarray) -> np.ndarray:
        q = o3d.core.Tensor(np.asarray(pts, np.float32))
        return self.hangar_scene.compute_distance(q).numpy()

    def sweep_hits_object(self, p0: np.ndarray, p1: np.ndarray) -> bool:
        """True if any point's straight move p0[i] -> p1[i] passes through the object surface.

        Works on any triangle soup (no watertightness needed), unlike a parity inside test:
        a body cannot get inside the object without one of its points crossing the surface."""
        if self.obj_scene is None:
            return False
        d = np.asarray(p1, np.float64) - np.asarray(p0, np.float64)
        L = np.linalg.norm(d, axis=1)
        m = L > 1e-6
        if not m.any():
            return False
        rays = np.concatenate([p0[m], d[m] / L[m, None]], 1).astype(np.float32)
        t = self.obj_scene.cast_rays(o3d.core.Tensor(rays))["t_hit"].numpy()
        return bool((t <= L[m]).any())

    def inside_object(self, pts: np.ndarray) -> np.ndarray:
        if self.obj_scene is None:
            return np.zeros(len(pts), bool)
        q = o3d.core.Tensor(np.asarray(pts, np.float32))
        # ray-parity test; a single ray grazing an edge can miscount, so take a 5-ray vote
        return self.obj_scene.compute_occupancy(q, nsamples=5).numpy() > 0.5
