"""Generic test aircraft for checking the autonomy on objects other than the 787.

    python tools/make_test_objects.py        # writes data/test_objects/{bizjet,helicopter}.stl

Both are built from primitives to typical published size classes (a large business jet,
a medium twin helicopter), are not models of any specific aircraft, and are placed off
the hangar centre so nothing about the 787's position carries over. Faces buried inside
other parts are removed, so the STL is an outer skin (not a closed solid, like many real
CAD exports).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh
from trimesh.creation import box, cone, cylinder, icosphere

OUT = Path(__file__).resolve().parent.parent / "data" / "test_objects"


def _x_axis(m):
    # trimesh cylinders and cones run along z; turn them to run along +x
    return m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))


def _at(m, x=0.0, y=0.0, z=0.0):
    return m.apply_translation([x, y, z])


def _planform(pts_xy, thick, z):
    """A flat surface (wing, tailplane): a convex outline extruded to a slab."""
    p = np.array(pts_xy, float)
    v = np.vstack([np.c_[p, np.full(len(p), z - thick / 2)], np.c_[p, np.full(len(p), z + thick / 2)]])
    return trimesh.convex.convex_hull(v)


def _fin(pts_xz, thick, y=0.0):
    """A vertical surface (fin): a convex outline in x-z extruded across y."""
    p = np.array(pts_xz, float)
    v = np.vstack([np.c_[p[:, 0], np.full(len(p), y - thick / 2), p[:, 1]],
                   np.c_[p[:, 0], np.full(len(p), y + thick / 2), p[:, 1]]])
    return trimesh.convex.convex_hull(v)


def bizjet() -> list[trimesh.Trimesh]:
    zc, r = 2.5, 1.3
    parts = [
        _at(_x_axis(cylinder(r, 15.0, sections=40)), 0, 0, zc),                       # cabin
        _at(_x_axis(cone(r, 4.0, sections=40)), 7.5, 0, zc),                           # nose
        _at(_x_axis(cone(r, 6.0, sections=40)).apply_transform(
            trimesh.transformations.rotation_matrix(np.pi, [0, 0, 1])), -7.5, 0, zc),  # tail cone
        _planform([(2.5, 0), (-1.5, 0), (-5.0, 9.6), (-3.6, 9.6)], 0.35, 1.6),         # wings
        _planform([(2.5, 0), (-1.5, 0), (-5.0, -9.6), (-3.6, -9.6)], 0.35, 1.6),
        _fin([(-9.0, 3.4), (-12.6, 3.4), (-14.6, 8.0), (-12.6, 8.0)], 0.3),            # fin
        _planform([(-12.4, 0), (-14.2, 0), (-15.4, 3.6), (-14.4, 3.6)], 0.22, 7.9),    # T-tail
        _planform([(-12.4, 0), (-14.2, 0), (-15.4, -3.6), (-14.4, -3.6)], 0.22, 7.9),
    ]
    for s in (-1, 1):                                                                   # rear engines
        parts.append(_at(_x_axis(cylinder(0.65, 3.6, sections=28)), -8.2, s * 2.1, 3.3))
        parts.append(_at(box([1.2, 0.9, 0.25]), -8.2, s * 1.35, 3.3))                  # pylons
    for x, y in ((6.0, 0.0), (-2.6, 2.0), (-2.6, -2.0)):                               # gear
        parts.append(_at(cylinder(0.09, 1.4, sections=12), x, y, 0.95))
        parts.append(_at(cylinder(0.33, 0.25, sections=20).apply_transform(
            trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])), x, y, 0.33))
    return parts


def helicopter() -> list[trimesh.Trimesh]:
    body = icosphere(subdivisions=3, radius=1.0)
    body.apply_scale([4.6, 1.25, 1.35])
    parts = [
        _at(body, 0, 0, 1.9),                                                           # cabin
        _at(_x_axis(cone(0.6, 7.5, sections=24)).apply_transform(
            trimesh.transformations.rotation_matrix(np.pi, [0, 0, 1])), -3.6, 0, 2.3),  # tail boom
        _fin([(-9.6, 2.2), (-10.8, 2.2), (-11.4, 4.2), (-10.6, 4.2)], 0.18),            # tail fin
        _planform([(-8.4, -1.4), (-9.2, -1.4), (-9.2, 1.4), (-8.4, 1.4)], 0.12, 2.5),   # stabiliser
        _at(cylinder(0.18, 1.3, sections=16), 0.2, 0, 3.75),                            # mast
        _at(cylinder(0.5, 0.35, sections=24), 0.2, 0, 4.4),                             # hub
        _at(box([2.4, 1.5, 0.7]), -0.6, 0, 3.15),                                       # engine deck
    ]
    for k in range(4):                                                                  # main rotor
        a = k * np.pi / 2 + 0.3
        blade = box([6.8, 0.5, 0.1])
        blade.apply_translation([3.9, 0, 0])
        blade.apply_transform(trimesh.transformations.rotation_matrix(a, [0, 0, 1]))
        parts.append(_at(blade, 0.2, 0, 4.45))
    for s in (-1, 1):                                                                   # skids
        parts.append(_at(_x_axis(cylinder(0.07, 5.2, sections=12)), 0.2, s * 1.3, 0.12))
        for x in (-1.2, 1.6):
            parts.append(_at(cylinder(0.06, 0.9, sections=10), x, s * 1.1, 0.55))
    return parts


# off-centre, rotated placements in the hangar frame
PLACEMENT = {"bizjet": (bizjet, 25, 9.0, -7.0), "helicopter": (helicopter, -40, -12.0, 9.0)}


def placed_parts(name: str) -> list[trimesh.Trimesh]:
    make, yaw, dx, dy = PLACEMENT[name]
    parts = make()
    z0 = min(p.bounds[0, 2] for p in parts)
    T = trimesh.transformations.rotation_matrix(np.radians(yaw), [0, 0, 1])
    T[:3, 3] = [dx, dy, -z0]
    return [p.apply_transform(T) for p in parts]


def outer_skin(parts: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    """Join the parts and drop the faces buried inside other parts, like a real aircraft
    model: only surface a scanner could ever see is left to be scored."""
    import open3d as o3d
    keep = []
    for i, p in enumerate(parts):
        v, f = trimesh.remesh.subdivide_to_size(p.vertices, p.faces, max_edge=0.25)
        q = trimesh.Trimesh(v, f, process=False)
        c = q.triangles_center
        buried = np.zeros(len(c), bool)
        for j, o in enumerate(parts):
            if j == i:
                continue
            sc = o3d.t.geometry.RaycastingScene()
            sc.add_triangles(o3d.core.Tensor(o.vertices.astype(np.float32)), o3d.core.Tensor(o.faces.astype(np.uint32)))
            buried |= sc.compute_occupancy(o3d.core.Tensor(c.astype(np.float32)), nsamples=3).numpy() > 0.5
        keep.append(trimesh.Trimesh(v, f[~buried], process=False))
    return trimesh.util.concatenate(keep)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name in PLACEMENT:
        m = outer_skin(placed_parts(name))
        m.export(OUT / f"{name}.stl")
        print(name, np.round(m.extents, 1), len(m.faces), "faces")
