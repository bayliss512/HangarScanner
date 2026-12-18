"""Judge-style score of a point cloud against the ground-truth object (after the run).

Follows the brief: a surface sample is covered when a cloud point lies within 3 mm of it;
points more than 100 mm from the surface are ignored; points between 3 and 100 mm do not
cover but count in the RMS point error. The results page also reports coverage within
100 mm, so both are given. Surface samples are area-uniform.
"""
from __future__ import annotations

import numpy as np
import open3d as o3d
import trimesh
from scipy.spatial import cKDTree


def score_cloud(cloud: np.ndarray, object_path, n_samples: int = 1_000_000, seed: int = 0) -> dict:
    mesh = trimesh.load(object_path, force="mesh")
    samples, _ = trimesh.sample.sample_surface(mesh, n_samples, seed=seed)
    out = {"surface_area_m2": float(mesh.area), "n_points": int(len(cloud)), "n_samples": n_samples}
    if len(cloud) == 0:
        out.update(coverage_3mm=0.0, coverage_100mm=0.0, rms_mm=float("nan"))
        return out
    tm = o3d.t.geometry.TriangleMesh()
    tm.vertex.positions = o3d.core.Tensor(np.asarray(mesh.vertices, np.float32))
    tm.triangle.indices = o3d.core.Tensor(np.asarray(mesh.faces, np.int32))
    sc = o3d.t.geometry.RaycastingScene()
    sc.add_triangles(tm)
    d_pts = np.concatenate([sc.compute_distance(o3d.core.Tensor(c.astype(np.float32))).numpy()
                            for c in np.array_split(cloud, max(1, len(cloud) // 2_000_000))])
    used = d_pts <= 0.100
    tree = cKDTree(cloud[used])
    d_s, _ = tree.query(samples, distance_upper_bound=0.100, workers=-1)
    out.update(
        coverage_3mm=float(np.mean(d_s <= 0.003)),
        coverage_10mm=float(np.mean(d_s <= 0.010)),
        coverage_100mm=float(np.mean(d_s <= 0.100)),
        rms_mm=float(np.sqrt(np.mean(d_pts[used] ** 2)) * 1000),
        median_point_error_mm=float(np.median(d_pts[used]) * 1000),
        points_used=int(used.sum()),
        points_rejected_over_100mm=int((~used).sum()),
    )
    return out
