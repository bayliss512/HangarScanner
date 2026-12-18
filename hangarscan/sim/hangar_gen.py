"""Procedural stand-in for the challenge hangar, built from the published dimensions.

Used only when the official Hangar_model.stl is not available (development, unit tests).
The official STL always takes precedence (see world.load_hangar).

Published geometry (Environment page): clear floor 80 x 72 m, eaves 24 m, ridge 31 m,
walls/floor/roof 0.5 m thick; catwalk decks at 6 m and 12 m, 1.5 m wide, 0.15 m thick,
guardrails 1.1 m with posts at <= 1.5 m; crane runway I-beams (0.9 m deep, 0.4 m flange)
along the long walls with underside at 20 m; double-girder bridge parked at x = -12 m,
trolley at y = 6 m, hook block down to 19.5 m.
"""
from __future__ import annotations

import numpy as np
import trimesh

HX, HY = 40.0, 36.0          # half clear floor (x = length, y = width)
EAVES, RIDGE, T = 24.0, 31.0, 0.5


def _box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    b = trimesh.creation.box(extents=hi - lo)
    b.apply_translation((lo + hi) / 2)
    return b


def _shell():
    parts = [
        _box([-HX - T, -HY - T, -T], [HX + T, HY + T, 0.0]),            # floor
        _box([-HX - T, -HY - T, 0], [-HX, HY + T, EAVES]),              # end wall -x
        _box([HX, -HY - T, 0], [HX + T, HY + T, EAVES]),                # end wall +x
        _box([-HX, -HY - T, 0], [HX, -HY, EAVES]),                      # long wall -y
        _box([-HX, HY, 0], [HX, HY + T, EAVES]),                        # long wall +y
    ]
    # gable infill on the end walls (triangle prism) and two roof slabs
    for x0 in (-HX - T, HX):
        tri = [[-HY - T, EAVES], [HY + T, EAVES], [0.0, RIDGE + T]]
        pts = [[x, y, z] for x in (x0, x0 + T) for y, z in tri]
        parts.append(trimesh.convex.convex_hull(np.array(pts)))
    rise_ang = np.arctan2(RIDGE - EAVES, HY)
    slab_len = np.hypot(HY, RIDGE - EAVES) + 0.6
    for s in (-1, 1):
        slab = trimesh.creation.box(extents=[2 * HX + 2 * T, slab_len, T])
        slab.apply_transform(trimesh.transformations.rotation_matrix(-s * rise_ang, [1, 0, 0]))
        slab.apply_translation([0, s * HY / 2, (EAVES + RIDGE) / 2 + T / 2])
        parts.append(slab)
    return parts


def _catwalk(z_top):
    w, t = 1.5, 0.15
    parts = []
    # decks along the four walls
    parts.append(_box([-HX, -HY, z_top - t], [HX, -HY + w, z_top]))
    parts.append(_box([-HX, HY - w, z_top - t], [HX, HY, z_top]))
    parts.append(_box([-HX, -HY + w, z_top - t], [-HX + w, HY - w, z_top]))
    parts.append(_box([HX - w, -HY + w, z_top - t], [HX, HY - w, z_top]))
    # guardrails on the inner edge: posts every 1.5 m, top rail, mid rail, toe board
    e = w  # inner edge offset from the wall
    runs = [
        ((-HX + e, -HY + e), (HX - e, -HY + e)),
        ((-HX + e, HY - e), (HX - e, HY - e)),
        ((-HX + e, -HY + e), (-HX + e, HY - e)),
        ((HX - e, -HY + e), (HX - e, HY - e)),
    ]
    for (x0, y0), (x1, y1) in runs:
        L = np.hypot(x1 - x0, y1 - y0)
        n = int(np.ceil(L / 1.5))
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        horiz = abs(uy) < 0.5
        for i in range(n + 1):
            px, py = x0 + ux * L * i / n, y0 + uy * L * i / n
            parts.append(_box([px - 0.03, py - 0.03, z_top], [px + 0.03, py + 0.03, z_top + 1.1]))
        for zc, hh in ((z_top + 1.1, 0.025), (z_top + 0.55, 0.02), (z_top + 0.075, 0.075)):
            if horiz:
                parts.append(_box([x0, y0 - 0.02, zc - hh], [x1, y0 + 0.02, zc + hh]))
            else:
                parts.append(_box([x0 - 0.02, y0, zc - hh], [x0 + 0.02, y1, zc + hh]))
    return parts


def _ibeam(x0, x1, yc, z_bot, depth, flange, web=0.02, tf=0.03):
    return [
        _box([x0, yc - flange / 2, z_bot], [x1, yc + flange / 2, z_bot + tf]),
        _box([x0, yc - flange / 2, z_bot + depth - tf], [x1, yc + flange / 2, z_bot + depth]),
        _box([x0, yc - web / 2, z_bot + tf], [x1, yc + web / 2, z_bot + depth - tf]),
    ]


def _crane():
    parts = []
    y_run = HY - 1.0
    for s in (-1, 1):
        parts += _ibeam(-HX, HX, s * y_run, 20.0, 0.9, 0.4)
        for x in np.arange(-HX + 4, HX, 8.0):   # wall brackets ~8 m
            ylo, yhi = sorted((s * HY, s * (y_run - 0.2)))
            parts.append(_box([x - 0.2, ylo, 19.4], [x + 0.2, yhi, 20.0]))
    # bridge: end trucks on the runways plus two 1.2 m girders spanning y
    xb = -12.0
    for s in (-1, 1):
        parts.append(_box([xb - 2.0, s * y_run - 0.3, 20.9], [xb + 2.0, s * y_run + 0.3, 21.7]))
    for dx in (-0.8, 0.8):
        g = _ibeam(-y_run, y_run, 0.0, 21.0, 1.2, 0.5)
        for b in g:  # rotate girder to run along y at x = xb + dx
            b.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 0, 1]))
            b.apply_translation([xb + dx, 0, 0])
        parts += g
    # trolley and hook block
    parts.append(_box([xb - 1.2, 5.0, 22.2], [xb + 1.2, 7.0, 23.0]))
    parts.append(_box([xb - 0.02, 5.98, 20.3], [xb + 0.02, 6.02, 22.2]))       # rope
    parts.append(_box([xb - 0.3, 5.8, 19.5], [xb + 0.3, 6.2, 20.3]))           # hook block
    return parts


def build_hangar() -> trimesh.Trimesh:
    parts = _shell() + _catwalk(6.0) + _catwalk(12.0) + _crane()
    m = trimesh.util.concatenate(parts)
    m.merge_vertices()
    return m


if __name__ == "__main__":
    import sys
    m = build_hangar()
    out = sys.argv[1] if len(sys.argv) > 1 else "hangar_procedural.stl"
    m.export(out)
    print(out, len(m.faces), m.bounds)
