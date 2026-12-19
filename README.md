# Hangar Scan: autonomous scanning of an unknown object in a hangar

[![CI](https://github.com/bayliss512/HangarScanner/actions/workflows/ci.yml/badge.svg)](https://github.com/bayliss512/HangarScanner/actions/workflows/ci.yml) · Live simulator: https://hangarscanner.ashleybayliss.com

A fleet of real, commercially available scanners finds an unknown object in the hangar,
plans where to scan from next, registers every scan to the surveyed hangar, and fuses the
scans into one stitched point cloud (PLY, hangar world frame).

- Fixed laser scanners on brackets on the catwalk guardrails do the search and the high views.
- One laser scanner hangs from the hangar's own overhead crane, in a cradle on the hook.
- Ground robots carry laser scanners around and under the object.

All points come from simulated sensors. The autonomy never reads the object STL and never
receives a true pose (see "Rules compliance").

## Quick start (local)

Python 3.11–3.13. On Windows, use `py -3.12` or similar in place of `python3`.

```bash
git clone <this repo> hangar-scan && cd hangar-scan
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# scan an object (writes runs/my_object/scan.ply)
python -m hangarscan.run --object path/to/object.stl --out runs/my_object

# same, plus the judge-style score against the STL after the run (simulator side)
python -m hangarscan.run --object path/to/object.stl --out runs/my_object --score
```

Outputs in `--out`:

| File | What it is |
|---|---|
| `scan.ply` | Stitched point cloud, binary PLY, hangar world frame (m), with a per-point sensor tag |
| `summary.json` | Time to full scan, points, scans, collisions, registration audit, score (with `--score`) |
| `replay.json` | Full run log: robot keyframes, scans, plans, events, collisions (drives the viewer) |
| `report.html` | Human-readable run report (written by the web service; `python -c "from hangarscan.report import write_report; write_report('runs/my_object')"`) |

Options: `--seed N` (simulation noise seed), `--place YAW_DEG DX DY` (rotate and shift the
object in the hangar before the run, to test random placements).

### The hangar model

`hangarscan.config.hangar_stl_path()` uses `data/Hangar_model.stl` (the challenge's hangar
STL) when it exists. Otherwise it uses `data/hangar_procedural.stl`, which is generated
from the published dimensions by `python -m hangarscan.sim.hangar_gen`. The official STL is
GMR's file, so it is not committed: download it from the challenge's Environment page into
`data/Hangar_model.stl`. The live simulator and the published results use the official STL;
CI uses the procedural stand-in.

Each hangar has its own one-time fixed-scanner commissioning file,
`config/commissioning_<hangar file stem>.json` (both are committed). To redo it:

```bash
python -m hangarscan.commission     # empty hangar only; no object involved
```

## Web service (shareable link)

```bash
pip install -r requirements.txt
uvicorn server.app:app --host 0.0.0.0 --port 7860
# open http://localhost:7860
```

The page offers:

- **Live mode:** the run plays in 3-D while it is computed. Controls: play/pause,
  speed 1×–1000×, a time slider and "Live" to jump to the live edge.
- **Background mode:** a progress view only; the PLY, the report and the run log are
  offered as downloads when the run is complete. The run link (`/#run=<id>`) can be
  bookmarked and reopened later.

The 3-D view shows the hangar (roof and front wall cut away), product models of every
platform with joint motion (steered robot wheels, crane bridge, trolley and hoist), robot paths,
scanner fields of view while scanning, the fiducial targets, the growing point cloud, and
collisions (red marker and banner, also listed in the report).

### Deploying the link (Hugging Face Spaces, free)

1. Create a Space: SDK **Docker**, hardware "CPU basic" or better (8 vCPU recommended).
2. Push this repository to the Space (`git remote add space https://huggingface.co/spaces/<user>/<space>` then `git push space main`).
3. The Space builds the `Dockerfile` and serves port 7860. The link stays up while the Space runs.

Any Docker host works the same way (Render, Fly.io, a VM): `docker build -t hangarscan . && docker run -p 7860:7860 hangarscan`.

## How it works

```
hangarscan/
  sim/          TRUTH SIDE: the only code that loads the object STL
    world.py        hangar + object meshes, as-built hangar deviations, ray casting
    tls.py          terrestrial laser scanner model (datasheet FOV, step, timing, noise)
    simulator.py    platforms, motion, batteries, odometry, crane sensors, collision audit
    hangar_gen.py   procedural hangar from the published dimensions
  autonomy/     ROBOT SIDE: sees only the hangar map and the simulator's sensor API
    hangar_map.py   hangar STL as the prior map
    registration.py scan registration: point-to-plane ICP to the map, then surveyed targets
    occupancy.py    3-D occupancy grid (free / object / map), per-voxel sampling quality
    detect.py       object detection (points that are not the hangar)
    nbv.py          next-best-view gain (visibility ray casting, sampling deficit)
    paths.py        ground-robot path planning, crane collision-free moves and timing
    fusion.py       best-point-per-voxel fusion, binary PLY
    mission.py      event-driven multi-robot mission
  eval/score.py  judge-style coverage (3 mm / 10 mm / 100 mm) and RMS, after the run
  commission.py  one-time fixed-scanner survey (empty hangar)
  run.py         CLI and run outputs
server/          FastAPI app and three.js viewer
config/          system.yaml (layout, speeds, noise), sensors.yaml (sensor configuration file)
```

**Mission.**

1. Every scanner takes one fast full-dome search scan at t = 0.
2. Points far from the hangar map are clustered into the object and its bounding box.
3. The output point spacing is set from the object's estimated size, so small parts get
   fine spacing and large structures stay within the point budget.
4. Fixed scanners take one high-resolution scan limited to the object.
5. The crane and the ground robots then repeat a plan–move–scan loop, each on its own
   clock (event-driven, so they work in parallel):
   - Candidate scanner positions are scored by expected new surface quality per second.
     Visibility is ray-cast through the hangar and the object as seen so far.
   - Targets reserved by another robot are excluded.
   - A robot stops when its best view adds less than 0.6 % of the remaining surface, or
     when the whole fleet's progress has levelled off once the object is explored.

**Registration.** Each scan is first aligned to the hangar map by robust point-to-plane
ICP. The platform's own sensors give the starting pose: wheel odometry, or the crane's
laser distance sensors. The hangar is not built exactly to its CAD drawing, so the
simulator adds smooth as-built deviations of about 15 mm that the autonomy never sees.
The final pose therefore comes from the surveyed black-and-white targets on the walls,
the catwalk rails and the roof. The scanner's target detections are matched to the
survey, and a weighted least-squares fit gives the pose.

Fixed scanners are commissioned once, in the empty hangar, and each run checks them against the targets.

## Rules compliance

| Rule | How |
|---|---|
| Real hardware, real specs | `config/sensors.yaml` (datasheet values and links) and `research/hardware.md` (sources for every number) |
| ≤ 20 perception sensors | 13: 8 BLK360 laser scanners and 5 RPLIDAR S3 obstacle lidars (one per ground robot) |
| No STL shortcuts | Only `hangarscan/sim` loads the object, to ray-cast it. `tests/test_isolation.py` checks this statically and at run time |
| No ground-truth poses | The autonomy gets odometry, crane sensors and scans; poses come from ICP and target registration. The simulator audits the error after the run (`registration_error_vs_truth`) |
| Own registration and stitching | `autonomy/icp.py`, `registration.py`, `fusion.py` |
| Fully autonomous, no per-object tuning | One config for all objects; no object-specific parameters |
| No contact, collisions logged | Truth-side collision audit on every move (`sim/simulator.py`); listed in `summary.json`, the report and the viewer |

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q -m "not slow"     # unit + isolation tests (~5 s)
pytest -q                   # plus two full scored missions (~5 min)
python tools/smoke_web.py https://hangarscanner.ashleybayliss.com   # live site: upload, run, download PLY
```

| Suite | What it checks |
|---|---|
| `tests/test_core.py` | Rigid transforms and Umeyama fit; **scan registration recovers the true pose to < 5 mm / 0.05° from a 0.3 m / 2° prior**; target matching is one-to-one; fusion averages a scan per voxel; the robot obstacle stop ignores the floor but not walls; PLY round-trips (and opens in trimesh); the error model; the judge-style scorer; object detection; ground-robot paths detour round obstacles and never cross unknown space; ≤ 20 perception sensors; every sensor and platform is a real, specified product; the BOM covers every sensor and robot |
| `tests/test_isolation.py` | The autonomy never imports the simulator or opens the object STL (static checks, plus file-open tracing during a real run) |
| `tests/test_mission.py` | A full autonomous mission on the capsule, scored against the STL: coverage, RMS, zero collisions, scan-pose error vs truth, valid world-frame PLY |
| `tests/test_server.py` | Web endpoints, upload validation, path traversal |
| `tools/smoke_web.py` | A deployed service end to end over HTTP |

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request: lint
(ruff, JS syntax), the unit tests on Python 3.12 and 3.13, the scored end-to-end mission,
and a build of the production Docker image followed by the web smoke test against it.
