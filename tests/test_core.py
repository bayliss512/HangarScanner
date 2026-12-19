"""Fast unit tests of the core algorithms: geometry, registration, fusion, scoring, planning,
and the challenge constraints that the configuration must respect."""
from __future__ import annotations

import numpy as np
import pytest
import trimesh

from hangarscan.config import Config, fiducial_layout, hangar_stl_path
from hangarscan.geometry import apply_T, inv_T, pose_T, pose_error, perturb_T, umeyama
from hangarscan.autonomy.fusion import Accumulator, point_error, read_ply_xyz, write_ply
from hangarscan.autonomy.registration import match_targets, register_scan
from hangarscan.autonomy.detect import find_object
from hangarscan.autonomy.occupancy import Occupancy, FREE, OCC_OBJ
from hangarscan.autonomy.paths import GroundGrid
from hangarscan.eval.score import score_cloud

RNG = np.random.default_rng(42)


@pytest.fixture(scope="module")
def cfg():
    return Config.load()


# ------------------------------------------------------------------ geometry
def test_inverse_and_compose():
    T = pose_T(3.0, -2.0, 1.5, yaw=0.7, roll=0.05, pitch=-0.02)
    assert np.allclose(T @ inv_T(T), np.eye(4), atol=1e-12)
    p = RNG.normal(size=(50, 3))
    assert np.allclose(apply_T(inv_T(T), apply_T(T, p)), p, atol=1e-12)


def test_umeyama_recovers_pose_with_noise():
    T = pose_T(12.0, -7.0, 4.0, yaw=1.1, roll=0.01, pitch=0.02)
    src = RNG.uniform(-30, 30, size=(40, 3))
    dst = apply_T(T, src) + RNG.normal(0, 0.001, size=src.shape)
    dt, ang = pose_error(umeyama(src, dst), T)
    assert dt < 0.002 and np.degrees(ang) < 0.01


def test_umeyama_never_returns_reflection():
    src = RNG.normal(size=(10, 3))
    dst = src * np.array([1, 1, -1])            # a mirror image has no rigid solution
    R = umeyama(src, dst)[:3, :3]
    assert np.linalg.det(R) == pytest.approx(1.0)


# ------------------------------------------------------------------ registration
def test_target_matching_is_one_to_one():
    fid = np.array([[0, 0, 0], [5, 0, 0], [0, 5, 0], [0, 0, 5.0]])
    obs = np.vstack([fid, fid[:1] + 0.01])      # two observations near the same target
    i, j = match_targets(obs, np.eye(4), fid, gate=0.05)
    assert len(j) == len(set(j.tolist())) == 4


@pytest.fixture(scope="module")
def hmap():
    from hangarscan.autonomy.hangar_map import HangarMap
    return HangarMap(hangar_stl_path(), sample_spacing=0.3)


def _synthetic_scan(hmap, cfg, T_true, rng, max_range=40.0):
    """Points of the hangar and the surveyed targets as a scanner at T_true would see them."""
    pts = np.asarray(hmap.cloud.points)
    near = np.linalg.norm(pts - T_true[:3, 3], axis=1) < max_range
    seen = pts[near][::3]
    dome = apply_T(inv_T(T_true), seen) + rng.normal(0, 0.002, seen.shape)
    fid, _ = fiducial_layout(cfg)
    fn = fid[np.linalg.norm(fid - T_true[:3, 3], axis=1) < max_range]
    targets = apply_T(inv_T(T_true), fn) + rng.normal(0, 0.001, fn.shape)
    return dome, targets, fid


def test_registration_recovers_pose_from_a_bad_prior(hmap, cfg):
    rng = np.random.default_rng(7)
    T_true = pose_T(-8.0, 6.0, 0.45, yaw=0.6)
    dome, targets, fid = _synthetic_scan(hmap, cfg, T_true, rng)
    prior = perturb_T(T_true, rng, [0.3, 0.3, 0.05], np.radians([0.5, 0.5, 2.0]))
    res = register_scan(dome, targets, prior, hmap, fid, "loose")
    dt, ang = pose_error(res.T, T_true)
    assert res.method == "targets" and res.n_targets >= 4
    assert dt < 0.005, f"translation error {dt * 1000:.1f} mm"
    assert np.degrees(ang) < 0.05


# ------------------------------------------------------------------ fusion and output
def test_accumulator_keeps_lowest_error_point_per_voxel():
    acc = Accumulator(voxel=0.01, max_points=10)
    p = np.array([[0.001, 0.001, 0.001]])
    acc.add(p, np.array([0.005]), 0)
    acc.add(p + 0.002, np.array([0.001]), 1)    # same voxel, better
    acc.add(p + 0.5, np.array([0.003]), 2)      # another voxel
    pts, err, src = acc.result()
    assert len(pts) == 2
    assert sorted(src.tolist()) == [1, 2]


def test_accumulator_caps_points_keeping_the_best():
    acc = Accumulator(voxel=0.01, max_points=5)
    pts = np.arange(20)[:, None] * np.array([[0.1, 0, 0]])
    acc.add(pts, np.arange(1, 21, dtype=float), 0)
    _, err, _ = acc.result()
    assert np.allclose(sorted(err.tolist()), [1, 2, 3, 4, 5])


def test_accumulator_averages_a_scans_points_per_voxel():
    # 400 noisy hits on one 10 mm voxel of a flat patch (z = 0), from one scan
    acc = Accumulator(voxel=0.01, max_points=10)
    xy = RNG.uniform(0.001, 0.009, (400, 2))
    z = 0.005 + np.clip(RNG.normal(0, 0.0015, 400), -0.0045, 0.0045)
    acc.add(np.column_stack([xy, z]), np.full(400, 0.0015), 0, reg_sigma=0.0005)
    pts, err, _ = acc.result()
    assert len(pts) == 1
    assert abs(pts[0, 2] - 0.005) < 0.0004            # noise averaged out (about sigma/20)
    assert 0.0005 <= err[0] < 0.0006                  # registration error remains


def test_ply_round_trip(tmp_path):
    pts = RNG.normal(size=(1000, 3)).astype(np.float32)
    src = RNG.integers(0, 11, 1000).astype(np.uint8)
    p = tmp_path / "x.ply"
    write_ply(p, pts, src)
    head = p.read_bytes()[:300].decode("ascii", "replace")
    assert head.startswith("ply\nformat binary_little_endian 1.0\n")
    assert "element vertex 1000" in head
    assert np.allclose(read_ply_xyz(p), pts)
    # the file is readable by a standard library too
    assert len(trimesh.load(p).vertices) == 1000


def test_point_error_model_grows_with_range_and_grazing(cfg):
    spec = cfg.sensor("rtc360")
    r = np.array([5.0, 10.0, 30.0])
    e_r = point_error(r, np.ones(3), spec, 0.0)
    assert np.all(np.diff(e_r) > 0)
    e_c = point_error(np.full(3, 10.0), np.array([1.0, 0.5, 0.2]), spec, 0.0)
    assert e_c[0] < e_c[2]


# ------------------------------------------------------------------ scoring
def test_score_perfect_and_offset_clouds(tmp_path):
    box = trimesh.creation.box(extents=[0.5, 0.3, 0.2])     # 0.62 m2: 400k points ~1.2 mm apart
    p = tmp_path / "box.stl"
    box.export(p)
    cloud, _ = trimesh.sample.sample_surface(box, 400_000, seed=1)
    s = score_cloud(cloud, p, n_samples=50_000)
    assert s["coverage_3mm"] > 0.99 and s["rms_mm"] < 0.5
    far = score_cloud(cloud + [0, 0, 0.02], p, n_samples=50_000)
    assert far["coverage_3mm"] < 0.6 and far["rms_mm"] > 5


# ------------------------------------------------------------------ detection and planning
def test_find_object_box_around_cluster():
    blob = RNG.uniform([4, -2, 0.1], [7, 1, 3.0], size=(5000, 3))
    lo, hi, n = find_object(blob)
    assert n == 1
    cell = 0.25                                                   # box is cell-quantised
    assert np.all(lo <= np.array([4, -2, 0.1]) + cell) and np.all(hi >= np.array([7, 1, 3.0]) - cell)
    assert np.all(lo > np.array([4, -2, 0.1]) - 2 * cell) and np.all(hi < np.array([7, 1, 3.0]) + 2 * cell)


def test_ground_path_goes_around_obstacles_and_never_through_unknown():
    occ = Occupancy(voxel=0.5)                                    # layer 0 is the floor slab
    occ.grid[:, :, 1:5] = FREE
    wall = occ.ijk(np.array([[0.0, -20.0, 1.0]]))[0]
    top = occ.ijk(np.array([[0.0, 20.0, 1.0]]))[0]
    occ.grid[wall[0], wall[1]:top[1] + 1, 1:5] = OCC_OBJ       # a wall across most of the floor
    g = GroundGrid(occ, 0.6, 1.6, radius=0.6)
    a, b = g.cell([-10.0, 0.0]), g.cell([10.0, 0.0])
    dist, par = g.dijkstra(a)
    assert np.isfinite(dist[b])
    assert dist[b] > 20.0 + 10.0                                  # had to detour round the wall
    path = g.path(par, b)
    s = np.linspace(0, 1, 400)
    for p0, p1 in zip(path[:-1], path[1:]):
        for q in p0 + (p1 - p0) * s[:, None]:
            assert g.trav[g.cell(q)], "path crosses a blocked cell"
    # unknown space is never traversable
    occ.grid[:, :, 1:5] = 0
    assert not GroundGrid(occ, 0.6, 1.6, radius=0.6).trav.any()


# ------------------------------------------------------------------ challenge constraints
def perception_sensors(cfg) -> dict[str, int]:
    """Every perception sensor in the system, by sensor key: the laser scanners plus each
    ground robot's obstacle lidar (counted even though its points are not in the cloud)."""
    s = cfg.system
    n: dict[str, int] = {}
    def add(k, q):
        n[k] = n.get(k, 0) + q
    add(s["fixed_scanners"]["sensor"], len(s["fixed_scanners"]["units"]))
    if s["crane"].get("enabled", True):
        add(s["crane"]["sensor"], 1)
    g = s["ground_robots"]
    add(g["sensor"], len(g["units"]))
    add(cfg.platform(g["platform"])["obstacle_stop"]["sensor"], len(g["units"]))
    return n


def test_perception_sensor_limit(cfg):
    assert sum(perception_sensors(cfg).values()) <= 20


def test_every_platform_uses_a_specified_real_sensor(cfg):
    for k in perception_sensors(cfg):
        spec = cfg.sensor(k)
        assert spec.get("make") and spec.get("datasheet", "").startswith("http"), k
    plat = cfg.platform(cfg.system["ground_robots"]["platform"])
    assert plat.get("make") and plat["battery"]["life_h"] > 0 and plat["battery"]["charge_h"] > 0


def test_bom_lists_every_sensor(cfg):
    import yaml
    from hangarscan.config import CONFIG_DIR
    bom = yaml.safe_load((CONFIG_DIR / "bom.yaml").read_text(encoding="utf-8"))
    items = [it for g in bom["groups"] for it in g["items"]]
    for key, need in perception_sensors(cfg).items():
        model = cfg.sensor(key)["model"].split()[0]          # e.g. "BLK360", "RPLIDAR"
        have = sum(it["qty"] for it in items if model in it.get("model", ""))
        assert have >= need, (key, have, need)
    plat = cfg.platform(cfg.system["ground_robots"]["platform"])
    have = sum(it["qty"] for it in items if plat["model"].split(" (")[0] in it.get("model", ""))
    assert have >= len(cfg.system["ground_robots"]["units"])
    assert all(it["unit_usd"] > 0 for it in items)


def test_ground_robot_obstacle_stop_ignores_the_floor_but_not_walls(cfg):
    from hangarscan.config import hangar_stl_path
    from hangarscan.sim.world import TruthWorld
    from hangarscan.sim.simulator import Simulator
    sim = Simulator(TruthWorld(hangar_stl_path(), None, 0.0, 12.0, seed=1), cfg, seed=1)
    d = cfg.system["ground_robots"]["units"][0]["dock"]
    assert not sim._blocked(d["x"], d["y"], 0.0)       # standing on the floor at its dock
    assert sim._blocked(-39.6, 0.0, 0.0)               # nose 0.04 m from the west wall


def test_commissioning_file_matches_the_installed_fixed_scanners(cfg):
    """The stored commissioning poses must describe the simulated installation (catches a
    stale file after the fixed-scanner list or the install model changes)."""
    import json
    from hangarscan.config import commissioning_path, hangar_stl_path
    from hangarscan.geometry import pose_error
    from hangarscan.sim.world import TruthWorld
    from hangarscan.sim.simulator import Simulator
    sim = Simulator(TruthWorld(hangar_stl_path(), None, 0.0, 12.0, seed=1), cfg, seed=1)
    com = json.loads(commissioning_path().read_text(encoding="utf-8"))["scanners"]
    for u in cfg.system["fixed_scanners"]["units"]:
        dt, _ = pose_error(np.array(com[u["id"]]["T"]), sim.agents[u["id"]].T_true)
        assert dt < 0.005, (u["id"], dt)


def test_replay_shows_turns_on_the_spot_and_straight_drives(cfg):
    """A ground robot turns on the spot, then drives straight: the replay must have keyframes
    at each corner and either side of each turn, or the viewer cuts corners diagonally."""
    import math
    from hangarscan.config import hangar_stl_path
    from hangarscan.sim.world import TruthWorld
    from hangarscan.sim.simulator import Simulator
    sim = Simulator(TruthWorld(hangar_stl_path(), None, 0.0, 12.0, seed=1), cfg, seed=1)
    aid = next(i for i in sim.agent_ids() if sim.agent_kind(i) == "ground")
    x, y, _ = sim.odometry(aid)
    path = np.array([[x, y], [x + 3.3, y], [x + 3.3, y + 2.7]])
    sim.agents[aid].keyframes.clear()
    sim.drive(aid, 0.0, path, final_yaw=math.pi)
    k = sim.agents[aid].keyframes
    # every pair of keyframes is either a pure turn (no motion) or a straight move along the yaw
    for a, b in zip(k, k[1:]):
        d = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
        dyaw = abs((b["yaw"] - a["yaw"] + math.pi) % (2 * math.pi) - math.pi)
        if d > 0.05:
            assert dyaw < math.radians(3), (a, b)
            head = math.atan2(b["y"] - a["y"], b["x"] - a["x"])
            assert abs((head - b["yaw"] + math.pi) % (2 * math.pi) - math.pi) < math.radians(3)
    corner = [q for q in k if abs(q["x"] - (x + 3.3)) < 0.1 and abs(q["y"] - y) < 0.1]
    assert len({round(q["yaw"], 2) for q in corner}) >= 2      # it turned at the corner


def test_collision_check_works_on_open_meshes(tmp_path):
    """An STL that is not a closed solid (an outer skin, like many CAD exports) must not
    produce false collisions, and passing through a thin surface must still be caught."""
    import trimesh
    from hangarscan.config import hangar_stl_path
    from hangarscan.sim.world import TruthWorld
    sheet = trimesh.Trimesh([[0, -1, 1.0], [2, -1, 1.0], [2, 1, 1.0], [0, 1, 1.0]], [[0, 1, 2], [0, 2, 3]])
    f = tmp_path / "sheet.stl"
    sheet.export(f)
    w = TruthWorld(hangar_stl_path(), f, 0.0, 12.0, seed=1)
    below, above = np.array([[1.0, 0.0, 0.8]]), np.array([[1.0, 0.0, 1.2]])
    assert not w.sweep_hits_object(below, below + [0.3, 0, 0])   # moving under it: clear
    assert w.sweep_hits_object(below, above)                      # passing through it: hit


def test_short_mast_robot_scans_low_and_fits_under_more(cfg):
    from hangarscan.config import ground_unit, hangar_stl_path
    from hangarscan.sim.world import TruthWorld
    from hangarscan.sim.simulator import Simulator
    short = [u["id"] for u in cfg.system["ground_robots"]["units"] if "scanner_height_m" in u]
    assert short, "one robot carries the short mast"
    sim = Simulator(TruthWorld(hangar_stl_path(), None, 0.0, 12.0, seed=1), cfg, seed=1)
    for aid in sim.agent_ids():
        if sim.agent_kind(aid) == "ground":
            gu = ground_unit(cfg, aid)
            assert abs(sim.agents[aid].T_true[2, 3] - gu["scanner_height_m"]) < 1e-6
            assert gu["body_height_m"] > gu["scanner_height_m"]
            assert sim._body_pts(0, 0, 0, aid)[:, 2].max() == gu["body_height_m"]


def test_run_json_has_no_nan():
    import json
    from hangarscan.run import dumps
    s = dumps({"a": float("nan"), "b": [1.0, float("inf")], "c": {"d": 2.5}})
    assert json.loads(s, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c))) == \
        {"a": None, "b": [1.0, None], "c": {"d": 2.5}}
