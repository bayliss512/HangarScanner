# System write-up

## Idea in one paragraph

A hangar already has a high, fast, collision-free robot: its overhead crane. We hang a
Leica RTC360 laser scanner from the crane hook to see the whole top of the object. Two
Boston Dynamics Spot robots, each carrying an RTC360, walk around and under it for the
low views: wing undersides, landing gear, the belly. Eight Leica BLK360 scanners on the
catwalk rails find the object at t = 0 and add the high side views. Every scan is
registered to a surveyed network of black-and-white targets. A next-best-view planner
decides where each robot scans next. The best point per voxel goes into one stitched PLY.

## Results (simulation, Boeing 787 sample object)

| Measure | Result |
|---|---|
| Coverage within 100 mm | 99.8 % |
| Coverage within 10 mm / 3 mm | 96.5 % / 17.9 % |
| RMS point error | 3.3 mm (median 0.96 mm) |
| Time to full scan | 30.9 min simulated, 51 scans (15 min of compute on the web server) |
| Scan pose error vs truth | 1.0 mm RMS, 1.9 mm max |
| Collisions | 0 |
| Points in PLY | 18.4 M (11.6 mm spacing, set from the object's size) |

On the stand-in hangar, a faster setting (no accuracy weighting) gave 99.4 % within 100 mm in 17.7 min, at 78.6 % within 10 mm and 4.0 mm RMS. A 3 m test part: 99.9 % within 100 mm, 76 % within 3 mm, 1.9 mm RMS in 4.9 min.

Simulated on GMR's official hangar STL (live site run 20261219-043356-ac38d9). On our procedural stand-in hangar the same object gave 99.7 % within 100 mm, 94.3 % within 10 mm and 3.5 mm RMS in 25.4 min.

## Hardware choices

- **Laser scanners, not cameras or lidars.** The output is scored at millimetres. A
  survey-grade scanner gives 1–2 mm points at 5–20 m in one 100 s full-dome scan, with no
  motion blur and no drift. Robot-grade lidars (2–3 cm) and photogrammetry
  (texture-dependent) cannot reach the 3 mm coverage band.
- **RTC360 on the mobile platforms (premium).** Close range carries the output quality,
  so the three mobile scanners get the fastest, quietest scanner: 2 M pts/s and 0.4 mm
  range noise at 10 m. Leica also sells an RTC360 kit for Spot, so this is a shipping
  integration, not a custom mount.
- **BLK360 for the fixed scanners (value).** The fixed scanners see the object from
  20–50 m, where any scanner's points are later replaced by closer ones. Using BLK360s
  instead of RTC360s saves $563k. In simulation it cost no coverage at 100 mm, and the
  accuracy-aware planner sends the mobile scanners back to surfaces seen only from far.
- **The crane.** It reaches the whole floor area from above at 0.3–0.5 m/s without
  touching the floor or the object. We add only position sensors: two SICK DL100 laser
  distance sensors and a hoist encoder. The crane then gives the scan a pose prior good
  to a few millimetres, and the targets do the rest.
- **Spot rather than a wheeled base.** A real hangar floor has hoses, chocks, cables and
  tow bars. Spot steps over them, docks itself to charge, and has the integrated Leica
  kit. A Clearpath Husky A300 (about $30k) would cut $160k but needs a custom mast and
  cannot cross obstacles.
- **Registration targets.** 358 HDS black-and-white sticker targets (walls at three
  heights, catwalk rails, a 6 m roof grid) cost $1.6k. With a one-day total-station
  survey they make every scan's pose independent of odometry and of the hangar's
  as-built deviations from its CAD model.

## Autonomy

1. **Search (t = 0).** All 11 scanners take a fast full-dome scan. Points more than 5 cm
   from the hangar map are clustered into the object and its bounding box. The output
   point spacing is set from the object's estimated surface area (3–12 mm) to keep the
   PLY under 25 M points.
2. **Registration.** Each scan is aligned to the hangar map by robust point-to-plane ICP
   (Tukey weights, pose prior from odometry or crane sensors). The scanner's target
   detections are then matched to the surveyed target map, and a weighted Umeyama fit
   gives the final pose. Mobile scans are refined by ICP against the cloud built so far,
   regularised towards the target solution. Fixed scanners were surveyed once at
   commissioning, and each run re-checks them against the targets.
3. **Mapping.** A 0.2 m occupancy grid (free / object / hangar) is carved by every ray.
   Each object voxel keeps its best expected quality: sample spacing, and point accuracy
   expressed as an equivalent spacing.
4. **Next best view.** The targets are object voxels below the goal quality and frontier
   voxels. Each candidate scanner position (crane: a 2.5 m grid at its lowest
   collision-free height; Spot: reachable cells on a 0.2 m traversability grid) is scored
   by expected quality gain per second of travel plus scan. Visibility is ray-cast through
   the hangar and the object seen so far. Targets claimed by one robot are reserved from
   the others.
5. **Motion.** Spot follows a Dijkstra path with line-of-sight shortcuts; unknown space
   counts as blocked. The crane moves at its current height when the corridor is free,
   otherwise it hoists to the top first, with trapezoidal speed profiles and a settle
   time.
6. **Stop.** A robot stops when its best view would add less than 0.6 % of the object
   surface, or is not worth its travel time. The planner also learns: targets a view
   promised to improve but did not are down-weighted. The whole fleet stops when the
   last 5 minutes reduced the quality deficit by less than 4 % of its starting value.
7. **Fusion.** For each output voxel the point with the lowest predicted error is kept
   (range noise, angular noise, incidence, registration uncertainty). The result is
   written as a binary PLY in the hangar frame.

## Realism in the simulator

- **Scanner model.** Datasheet field of view, angular step, range limits and scan times
  per setting. Range and angular noise are taken from the datasheet and doubled for the
  RTC360 (×1.5 for the BLK360). The model also adds incidence-dependent noise and
  dropout, a per-scan range bias, and the 65 m range limit of the 3 mm setting.
- **The hangar is not its CAD file.** A smooth as-built deviation of 15 mm RMS is added
  to the true hangar. The autonomy never sees it, so map ICP alone is biased.
- **Installation and survey errors.** Bracket installation errors (2 cm, 0.5°) and target
  survey errors (0.5 mm) are fixed per building.
- **Platform errors.** Spot odometry drifts 1 % plus 0.1°/m, with slip. The crane sensors
  have 3–5 mm noise and the cradle sways about 2 mm.
- **Robot limits.** Battery drain for scanning and walking, and the crane's real speeds.
- **Collisions** are checked on the true geometry for every motion. Robot–robot
  separation is audited after the run.

## Rules compliance

- **No STL shortcuts.** Only the simulator package loads the object, and only to ray-cast
  it. An automated test checks the imports and traces file opens during a full run.
- **No ground-truth poses.** The autonomy receives scans, odometry and crane sensor
  readings only. True poses are used after the run to audit the registration error.
- **No per-object tuning.** One configuration file is used for every object.
- **Perception sensors.** 11 of the 20 allowed.
