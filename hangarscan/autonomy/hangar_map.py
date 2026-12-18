"""The autonomy's map: the hangar STL (the only geometry it may read, Rule 07)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import open3d as o3d
import trimesh


class HangarMap:
    def __init__(self, hangar_path: Path, sample_spacing: float = 0.15):
        from hangarscan.config import split_crane
        # the crane bridge/trolley/hook move with our system, so they are not static map
        self.mesh, self.crane_parts = split_crane(trimesh.load(hangar_path, force="mesh"))
        tm = o3d.t.geometry.TriangleMesh()
        tm.vertex.positions = o3d.core.Tensor(np.asarray(self.mesh.vertices, np.float32))
        tm.triangle.indices = o3d.core.Tensor(np.asarray(self.mesh.faces, np.int32))
        self.scene = o3d.t.geometry.RaycastingScene()
        self.scene.add_triangles(tm)
        # dense surface samples with normals, for point-to-plane ICP against the map
        n = int(self.mesh.area / sample_spacing ** 2)
        pts, fid = trimesh.sample.sample_surface_even(self.mesh, min(n, 3_000_000), seed=0)
        pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts))
        pc.normals = o3d.utility.Vector3dVector(self.mesh.face_normals[fid])
        self.cloud = pc
        self.bounds = self.mesh.bounds
        from hangarscan.autonomy.icp import PlaneTarget
        self.plane_target = PlaneTarget(pts, self.mesh.face_normals[fid])

    def distance(self, pts: np.ndarray) -> np.ndarray:
        if len(pts) == 0:
            return np.zeros(0, np.float32)
        return self.scene.compute_distance(o3d.core.Tensor(np.asarray(pts, np.float32))).numpy()

    def cast(self, origins: np.ndarray, dirs: np.ndarray) -> np.ndarray:
        rays = np.concatenate([np.broadcast_to(origins, dirs.shape), dirs], 1).astype(np.float32)
        return self.scene.cast_rays(o3d.core.Tensor(rays))["t_hit"].numpy()
