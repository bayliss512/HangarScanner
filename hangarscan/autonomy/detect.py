"""Object search: find whatever the hangar map does not explain.

Registered search-scan points are compared with the hangar map. Points more than a few
centimetres from any map surface are object candidates. They are binned into 0.25 m
cells, small isolated clusters (noise, mixed pixels) are dropped, and the remaining cells
give the object's region of interest. Nothing here knows what the object is.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from hangarscan.autonomy.hangar_map import HangarMap


def object_points(world_pts: np.ndarray, hmap: HangarMap, thr: float = 0.06,
                  margin_in: float = 0.3) -> np.ndarray:
    """Points not explained by the hangar map and inside the clear interior."""
    if len(world_pts) == 0:
        return np.zeros(0, bool)
    lo, hi = hmap.bounds
    p = world_pts
    inside = (p[:, 0] > lo[0] + 0.5 + margin_in) & (p[:, 0] < hi[0] - 0.5 - margin_in) & \
             (p[:, 1] > lo[1] + 0.5 + margin_in) & (p[:, 1] < hi[1] - 0.5 - margin_in) & \
             (p[:, 2] > 0.015)
    m = np.zeros(len(p), bool)
    idx = np.nonzero(inside)[0]
    if idx.size:
        m[idx] = hmap.distance(p[idx]) > thr
    return m


def find_object(cand: np.ndarray, cell: float = 0.25, min_cluster_cells: int = 3):
    """Cluster candidate points; return (bbox_lo, bbox_hi, n_clusters) or None."""
    if len(cand) < 20:
        return None
    lo = cand.min(0)
    ijk = np.floor((cand - lo) / cell).astype(int)
    shape = ijk.max(0) + 1
    if np.prod(shape) > 60_000_000:
        cell *= 2
        ijk = np.floor((cand - lo) / cell).astype(int)
        shape = ijk.max(0) + 1
    occ = np.zeros(shape, bool)
    cnt = np.zeros(shape, np.int32)
    np.add.at(cnt, tuple(ijk.T), 1)
    occ = cnt >= 2
    lab, n = ndimage.label(occ, structure=np.ones((3, 3, 3)))
    if n == 0:
        return None
    sizes = ndimage.sum(occ, lab, index=np.arange(1, n + 1))
    keep = np.nonzero(sizes >= min_cluster_cells)[0] + 1
    if keep.size == 0:
        return None
    mask = np.isin(lab, keep)
    cells = np.argwhere(mask)
    blo = lo + cells.min(0) * cell
    bhi = lo + (cells.max(0) + 1) * cell
    return blo, bhi, int(keep.size)
