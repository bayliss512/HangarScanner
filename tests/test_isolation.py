"""Rules 05 and 06: the autonomy never sees the object STL or a ground-truth pose.

* No module in hangarscan/autonomy imports the simulator package.
* The mission talks to the simulator only through the public sensor/actuator API.
* At run time, only the simulator opens the object file: a full mission is run with
  file-open tracing, and every open of the object path must come from hangarscan/sim.
"""
from __future__ import annotations

import ast
import builtins
import io
import os
import traceback
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
AUTONOMY = ROOT / "hangarscan" / "autonomy"
ALLOWED_SIM_API = {"agent_ids", "agent_kind", "odometry", "battery", "capture", "spot_walk",
                   "spot_relocalise", "crane_move", "fiducial_map", "log_event"}


def _modules():
    return sorted(AUTONOMY.glob("*.py"))


@pytest.mark.parametrize("path", _modules(), ids=lambda p: p.name)
def test_autonomy_does_not_import_simulator(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        for n in names:
            assert not n.startswith("hangarscan.sim"), f"{path.name} imports {n}"
            assert not n.startswith("hangarscan.eval"), f"{path.name} imports {n}"


def test_mission_uses_public_simulator_api_only():
    tree = ast.parse((AUTONOMY / "mission.py").read_text(encoding="utf-8"))
    used = set()
    for node in ast.walk(tree):
        # self.sim.<attr>
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) \
                and node.value.attr == "sim" and isinstance(node.value.value, ast.Name) \
                and node.value.value.id == "self":
            used.add(node.attr)
    assert used, "mission no longer uses self.sim?"
    assert used <= ALLOWED_SIM_API, f"non-public simulator access: {sorted(used - ALLOWED_SIM_API)}"


def test_no_truth_attributes_in_autonomy():
    banned = ("T_true", "true_xy_yaw", "crane_state", "true_scan_poses", ".world", "object_path")
    for path in _modules():
        src = path.read_text(encoding="utf-8")
        for b in banned:
            assert b not in src, f"{path.name} mentions {b}"


@pytest.mark.slow
def test_object_file_opened_only_by_simulator(tmp_path):
    obj = ROOT / "data" / "test_objects" / "capsule_stand.stl"
    target = os.path.normcase(str(obj.resolve()))
    offenders = []
    real_open, real_io_open = builtins.open, io.open

    def check(file):
        try:
            p = os.path.normcase(str(Path(file).resolve()))
        except Exception:
            return
        if p == target:
            stack = traceback.extract_stack()[:-2]
            frames = [f.filename for f in stack if "hangarscan" in f.filename]
            if frames and os.sep + "sim" + os.sep not in frames[-1]:
                offenders.append(frames[-1])

    def traced(file, *a, **k):
        if isinstance(file, (str, os.PathLike)):
            check(file)
        return real_open(file, *a, **k)

    builtins.open = traced
    io.open = traced
    try:
        from hangarscan.run import run
        run(obj, tmp_path / "out", score=False, verbose=False)
    finally:
        builtins.open, io.open = real_open, real_io_open
    assert not offenders, f"object file opened outside the simulator: {offenders}"
    assert (tmp_path / "out" / "scan.ply").stat().st_size > 1000
