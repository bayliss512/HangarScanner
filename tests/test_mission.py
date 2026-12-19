"""End-to-end: a full autonomous mission on the capsule test object, scored against the STL.

Thresholds are loose enough to tolerate run-to-run noise but catch regressions in
registration, planning, collision handling or output format.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
OBJ = ROOT / "data" / "test_objects" / "capsule_stand.stl"


@pytest.fixture(scope="module")
def mission(tmp_path_factory):
    from hangarscan.run import run
    out = tmp_path_factory.mktemp("mission")
    return out, run(OBJ, out, score=True, verbose=False)


@pytest.mark.slow
def test_mission_coverage_and_accuracy(mission):
    _, s = mission
    sc = s["score"]
    assert sc["coverage_100mm"] > 0.98, sc
    assert sc["coverage_10mm"] > 0.80, sc
    assert sc["rms_mm"] < 4.0, sc


@pytest.mark.slow
def test_mission_has_no_collisions_and_finishes_in_time(mission):
    _, s = mission
    assert s["collisions"] == []
    assert s["time_to_full_scan_s"] < 15 * 60


@pytest.mark.slow
def test_registration_error_against_truth(mission):
    _, s = mission
    reg = s["registration_error_vs_truth"]
    assert reg["rms_mm"] < 3.0 and reg["max_mm"] < 8.0, reg


@pytest.mark.slow
def test_outputs_are_complete_and_valid(mission):
    out, s = mission
    from hangarscan.autonomy.fusion import read_ply_xyz
    for f in ("scan.ply", "summary.json", "replay.json", "preview.bin"):
        assert (out / f).stat().st_size > 0, f
    pts = read_ply_xyz(out / "scan.ply")
    assert len(pts) == s["n_points"] > 100_000
    assert np.isfinite(pts).all()
    # world frame: the cloud lies inside the hangar, not around the scanner origin
    assert (np.abs(pts[:, 0]) < 40).all() and (np.abs(pts[:, 1]) < 36).all() and (pts[:, 2] > -0.1).all()
