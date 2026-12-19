"""Motion planning on the sensed world model.

Ground robots: a 2-D traversability grid from the occupancy columns between 0.2 m and the top of
the scanner. A cell is blocked if any sensed geometry is in its column (inflated by the
robot radius plus clearance) or if its column has not been seen to be free. Dijkstra from
the robot gives travel distance to every reachable cell, and the path to the chosen one.

Crane: the cradle moves in a vertical column under the hook. A target height is allowed
only if the whole column from the travel height down to the target is known free
(radius = cradle radius + clearance), and the travel corridor at the travel height is
free of sensed geometry.
"""
from __future__ import annotations

import heapq
import math

import numpy as np
from scipy import ndimage

from hangarscan.autonomy.occupancy import Occupancy, FREE, OCC_OBJ, OCC_MAP


def _disk(r_cells: int) -> np.ndarray:
    g = np.arange(-r_cells, r_cells + 1)
    X, Y = np.meshgrid(g, g, indexing="ij")
    return (X * X + Y * Y) <= r_cells * r_cells


class GroundGrid:
    def __init__(self, occ: Occupancy, z_lo: float, z_hi: float, radius: float,
                 free_frac: float = 0.5):
        v = occ.v
        k0, k1 = int((z_lo - occ.lo[2]) / v), int(math.ceil((z_hi - occ.lo[2]) / v))
        band = occ.grid[:, :, k0:k1]
        occupied = ((band == OCC_OBJ) | (band == OCC_MAP)).any(2)
        free = (band == FREE).mean(2) >= free_frac
        r = int(math.ceil(radius / v))
        blocked = ndimage.binary_dilation(occupied, structure=_disk(r))
        # keep away from the walls / catwalk columns as well
        self.trav = free & ~blocked
        self.occ = occ
        self.v = v

    def cell(self, xy) -> tuple[int, int]:
        ij = np.floor((np.asarray(xy) - self.occ.lo[:2]) / self.v).astype(int)
        return int(ij[0]), int(ij[1])

    def xy(self, ij) -> np.ndarray:
        return self.occ.lo[:2] + (np.asarray(ij, float) + 0.5) * self.v

    def nearest_trav(self, ij, max_r: int = 8):
        i, j = ij
        if 0 <= i < self.trav.shape[0] and 0 <= j < self.trav.shape[1] and self.trav[i, j]:
            return ij
        best = None
        for di in range(-max_r, max_r + 1):
            for dj in range(-max_r, max_r + 1):
                a, b = i + di, j + dj
                if 0 <= a < self.trav.shape[0] and 0 <= b < self.trav.shape[1] and self.trav[a, b]:
                    d = di * di + dj * dj
                    if best is None or d < best[0]:
                        best = (d, (a, b))
        return best[1] if best else None

    def dijkstra(self, start, max_dist: float = 200.0):
        nx, ny = self.trav.shape
        dist = np.full((nx, ny), np.inf)
        par = np.full((nx, ny, 2), -1, np.int32)
        si, sj = start
        dist[si, sj] = 0.0
        h = [(0.0, si, sj)]
        nb = [(-1, 0, 1), (1, 0, 1), (0, -1, 1), (0, 1, 1),
              (-1, -1, 1.4142), (-1, 1, 1.4142), (1, -1, 1.4142), (1, 1, 1.4142)]
        lim = max_dist / self.v
        trav = self.trav
        while h:
            d, i, j = heapq.heappop(h)
            if d > dist[i, j] or d > lim:
                continue
            for di, dj, c in nb:
                a, b = i + di, j + dj
                if 0 <= a < nx and 0 <= b < ny and trav[a, b]:
                    nd = d + c
                    if nd < dist[a, b]:
                        dist[a, b] = nd
                        par[a, b] = (i, j)
                        heapq.heappush(h, (nd, a, b))
        return dist * self.v, par

    def path(self, par, goal) -> np.ndarray:
        cells = [goal]
        i, j = goal
        while par[i, j, 0] >= 0:
            i, j = int(par[i, j, 0]), int(par[i, j, 1])
            cells.append((i, j))
        cells.reverse()
        pts = self.xy(np.array(cells))
        return self._shortcut(pts)

    def _shortcut(self, pts: np.ndarray) -> np.ndarray:
        if len(pts) <= 2:
            return pts
        out = [pts[0]]
        i = 0
        while i < len(pts) - 1:
            j = len(pts) - 1
            while j > i + 1 and not self._los(pts[i], pts[j]):
                j -= 1
            out.append(pts[j])
            i = j
        return np.array(out)

    def _los(self, a, b) -> bool:
        n = int(np.linalg.norm(b - a) / (self.v * 0.5)) + 2
        for s in np.linspace(0, 1, n):
            i, j = self.cell(a + (b - a) * s)
            if not self.trav[i, j]:
                return False
        return True


class CraneModel:
    def __init__(self, occ: Occupancy, cfg: dict):
        self.occ = occ
        self.c = cfg
        self.z_top = cfg["hook_top_z"] - cfg["cradle_drop_m"]
        self.r = 0.35 + cfg["clearance_m"]

    def _disk_cells(self, x, y):
        v = self.occ.v
        r = int(math.ceil(self.r / v))
        i0, j0 = np.floor((np.array([x, y]) - self.occ.lo[:2]) / v).astype(int)
        g = np.arange(-r, r + 1)
        I, J = np.meshgrid(g, g, indexing="ij")
        m = (I * I + J * J) <= r * r
        ii, jj = i0 + I[m], j0 + J[m]
        ok = (ii >= 0) & (ii < self.occ.shape[0]) & (jj >= 0) & (jj < self.occ.shape[1])
        return ii[ok], jj[ok]

    def lowest_free_z(self, x, y) -> float:
        """Lowest scanner height reachable straight down from the top at (x, y)."""
        ii, jj = self._disk_cells(x, y)
        occ = self.occ
        k_top = int((self.z_top + self.c["cradle_drop_m"] - occ.lo[2]) / occ.v)
        k_min = int((self.c["min_scanner_z"] - occ.lo[2]) / occ.v)
        col = occ.grid[ii, jj, :]
        k = min(k_top, occ.shape[2] - 1)
        while k > k_min:
            layer = col[:, k - 1]
            if not np.all(layer == FREE):
                break
            k -= 1
        # cradle body extends 0.4 m below the scanner origin; keep clearance below it
        z = occ.lo[2] + k * occ.v + 0.4 + self.c["clearance_m"]
        return float(min(max(z, self.c["min_scanner_z"]), self.z_top))

    def corridor_free(self, a, b, z) -> bool:
        n = int(np.linalg.norm(np.asarray(b) - np.asarray(a)) / 0.5) + 2
        occ = self.occ
        k0 = int((z - 0.5 - occ.lo[2]) / occ.v)
        k1 = int((z + self.c["cradle_drop_m"] + 0.3 - occ.lo[2]) / occ.v) + 1
        for s in np.linspace(0, 1, n):
            p = np.asarray(a) + (np.asarray(b) - np.asarray(a)) * s
            ii, jj = self._disk_cells(*p)
            seg = occ.grid[ii, jj, max(k0, 0):min(k1, occ.shape[2])]
            if np.any((seg == OCC_OBJ) | (seg == OCC_MAP)):
                return False
        return True

    def travel_z(self, a_xyz, b_xyz) -> float | None:
        """Lowest safe travel height for a move: stay low if the corridor is free."""
        zt = max(a_xyz[2], b_xyz[2])
        if self.corridor_free(a_xyz[:2], b_xyz[:2], zt):
            return zt
        if self.corridor_free(a_xyz[:2], b_xyz[:2], self.z_top):
            return self.z_top
        return None

    def travel_time(self, a_xyz, b_xyz, zt: float) -> float:
        c = self.c

        def trap(d, v):
            if d <= 0:
                return 0.0
            acc = c["accel_mps2"]
            return 2 * math.sqrt(d / acc) if d < v * v / acc else d / v + v / acc
        up = trap(zt - a_xyz[2], c["hoist_speed_mps"])
        mv = max(trap(abs(b_xyz[0] - a_xyz[0]), c["bridge_speed_mps"]),
                 trap(abs(b_xyz[1] - a_xyz[1]), c["trolley_speed_mps"]))
        dn = trap(zt - b_xyz[2], c["hoist_speed_mps"])
        return up + mv + dn + c["settle_s"]
