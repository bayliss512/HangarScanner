"""Merge registered scans into one point cloud (Rule 09).

The cloud is a sparse voxel hash at the output resolution. Each scan's points are first
averaged per voxel (voxel-grid filter). Then every scan that saw a voxel is combined into
one point by inverse-variance weighting, using a predicted error that combines the
scanner's range noise, angular noise at that range, incidence, and the registration
uncertainty of that scan. Registration errors are independent between scans, so they
average down too. A close, square-on ground-robot measurement dominates a grazing 40 m
catwalk measurement of the same patch, and the output density is even (one point per voxel).
"""
from __future__ import annotations

import numpy as np

KEY_BITS = 21
KEY_OFF = 1 << (KEY_BITS - 1)


def _keys(pts: np.ndarray, v: float) -> np.ndarray:
    q = np.floor(pts / v).astype(np.int64) + KEY_OFF
    return (q[:, 0] << (2 * KEY_BITS)) | (q[:, 1] << KEY_BITS) | q[:, 2]


class Accumulator:
    def __init__(self, voxel: float, max_points: int):
        self.v = voxel
        self.max_points = max_points
        self.keys = np.zeros(0, np.int64)
        self.pts = np.zeros((0, 3), np.float32)
        self.err = np.zeros(0, np.float32)
        self.src = np.zeros(0, np.uint16)   # index of the scan each point came from
        self._pend: list[tuple] = []
        self._pend_n = 0

    def add(self, pts: np.ndarray, err: np.ndarray, src_id: int, reg_sigma: float = 0.0):
        """Add one registered scan. Its points are first averaged per voxel (a voxel-grid
        filter): n independent measurements of the same patch give a point whose random
        error is about 1/sqrt(n) of one measurement. Registration and bias errors are
        common to the scan, so they do not average out (reg_sigma stays in err)."""
        if len(pts) == 0:
            return
        k = _keys(pts, self.v)
        order = np.argsort(k, kind="stable")
        k, p, e = k[order], pts[order].astype(np.float64), err[order].astype(np.float64)
        start = np.ones(len(k), bool)
        start[1:] = k[1:] != k[:-1]
        idx = np.nonzero(start)[0]
        # inverse-variance weighted mean of the scan's points in each voxel
        w = 1.0 / np.maximum(e, 1e-6) ** 2
        mean = np.add.reduceat(p * w[:, None], idx) / np.add.reduceat(w, idx)[:, None]
        # random part shrinks with averaging; the scan's registration error does not
        rand = np.sqrt(np.maximum(e ** 2 - reg_sigma ** 2, 0.0))
        wr = 1.0 / np.maximum(rand, 1e-5) ** 2
        e_out = np.sqrt(1.0 / np.add.reduceat(wr, idx) + reg_sigma ** 2)
        self._pend.append((k[idx], mean.astype(np.float32), e_out.astype(np.float32),
                           np.full(len(idx), src_id, np.uint16)))
        self._pend_n += len(idx)
        if self._pend_n > 25_000_000:
            self.flush()

    def flush(self):
        """Fold pending scans into the map: per voxel, the inverse-variance weighted mean of
        all scans' voxel means. Stored as running sums so later scans keep refining it."""
        if not self._pend:
            return
        k = np.concatenate([self.keys] + [p[0] for p in self._pend])
        p = np.concatenate([self.pts] + [p[1] for p in self._pend]).astype(np.float64)
        e = np.concatenate([self.err] + [p[2] for p in self._pend]).astype(np.float64)
        s = np.concatenate([self.src] + [p[3] for p in self._pend])
        self._pend, self._pend_n = [], 0
        order = np.lexsort((e, k))            # by key, then lowest error first
        k, p, e, s = k[order], p[order], e[order], s[order]
        first = np.ones(len(k), bool)
        first[1:] = k[1:] != k[:-1]
        idx = np.nonzero(first)[0]
        w = 1.0 / np.maximum(e, 1e-6) ** 2
        wsum = np.add.reduceat(w, idx)
        self.pts = (np.add.reduceat(p * w[:, None], idx) / wsum[:, None]).astype(np.float32)
        self.err = np.sqrt(1.0 / wsum).astype(np.float32)
        self.keys, self.src = k[idx], s[idx]   # src: the scan that contributed most

    def __len__(self):
        self.flush()
        return len(self.keys)

    def result(self):
        self.flush()
        n = len(self.keys)
        if n > self.max_points:   # keep the most accurate points
            keep = np.argpartition(self.err, self.max_points)[: self.max_points]
            return self.pts[keep], self.err[keep], self.src[keep]
        return self.pts, self.err, self.src


def point_error(ranges: np.ndarray, cosi: np.ndarray, spec: dict, reg_sigma: float) -> np.ndarray:
    """Predicted 1-sigma error along the surface normal (m)."""
    n = spec["noise"]
    real = n.get("realism_factor", 1.0)
    r10, r20 = n["range_noise_mm"]["at_10m"] / 1e3, n["range_noise_mm"]["at_20m"] / 1e3
    sr = real * np.maximum(r10 + (r20 - r10) / 10 * (ranges - 10), r10 * 0.5) / np.sqrt(np.maximum(cosi, 0.15))
    sa = real * n["angular_accuracy_arcsec"] * np.pi / 648000 / np.sqrt(2) * ranges
    sin_i = np.sqrt(np.clip(1 - cosi ** 2, 0, 1))
    return np.sqrt((sr * cosi) ** 2 + (sa * sin_i) ** 2 + reg_sigma ** 2)


def write_ply(path, pts: np.ndarray, src: np.ndarray | None = None):
    """Binary little-endian PLY: float x,y,z (+ uchar sensor tag)."""
    pts = np.asarray(pts, np.float32)
    n = len(pts)
    header = ["ply", "format binary_little_endian 1.0",
              "comment Hangar Scan Challenge - stitched point cloud, hangar frame, metres",
              f"element vertex {n}", "property float x", "property float y", "property float z"]
    if src is not None:
        header.append("property uchar sensor")
    header.append("end_header")
    with open(path, "wb") as f:
        f.write(("\n".join(header) + "\n").encode("ascii"))
        if src is None:
            f.write(pts.tobytes())
        else:
            rec = np.zeros(n, dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("s", "u1")])
            rec["x"], rec["y"], rec["z"], rec["s"] = pts[:, 0], pts[:, 1], pts[:, 2], src
            f.write(rec.tobytes())


def read_ply_xyz(path) -> np.ndarray:
    with open(path, "rb") as f:
        props, n = [], 0
        while True:
            line = f.readline().decode("ascii").strip()
            if line.startswith("element vertex"):
                n = int(line.split()[-1])
            elif line.startswith("property"):
                props.append(line.split())
            elif line == "end_header":
                break
        tmap = {"float": "<f4", "float32": "<f4", "double": "<f8", "uchar": "u1", "uint8": "u1",
                "int": "<i4", "uint": "<u4", "short": "<i2", "ushort": "<u2"}
        dt = np.dtype([(p[2], tmap[p[1]]) for p in props])
        a = np.frombuffer(f.read(n * dt.itemsize), dtype=dt, count=n)
    return np.stack([a["x"], a["y"], a["z"]], 1).astype(np.float64)
