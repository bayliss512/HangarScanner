# System write-up

## Idea in one paragraph

A hangar already has a high, fast, collision-free robot: its overhead crane. We hang a
Leica BLK360 laser scanner from the crane hook to see the whole top of the object. Five
AgileX Ranger Mini 3.0 wheeled robots carry BLK360s, four on a 1.2 m mast and one on a
0.6 m mast that fits under low wings, and drive around and under it for the low views:
wing undersides, landing gear, the belly. Two
more BLK360s on opposite corners of the catwalk find the object at t = 0 and add high
views. Every scan is registered to a surveyed network of black-and-white targets. A
next-best-view planner decides where each robot scans next, and all scans of a patch are
combined, weighted by their predicted accuracy, into one stitched PLY.

## Results (simulation, Boeing 787 sample object, GMR's official hangar)

| Measure | Result |
|---|---|
| Hardware cost | $332,824 ($297,678-$408,105 range; see BOM) |
| Time to full scan | 10.9 min simulated, 71 scans (22 min of compute on the web server) |
| Coverage within 100 mm | 99.7 % |
| Coverage within 10 mm / 3 mm | 75.4 % / 10.6 % |
| RMS point error | 3.9 mm (median 1.85 mm) |
| Scan pose error vs truth | 1.8 mm RMS, 6.1 mm max |
| Collisions | 0 (robot-object, robot-hangar and robot-robot) |
| Points in PLY | 15.9 M (10.9 mm spacing, set from the object's size) |

Live site run 20261219-224700-7d4d0e, with S5 on its short mast. Results vary between
runs because the planner samples candidate positions at random and parallel numerics
differ between machines: the same configuration took 9.0 min on a workstation (99.7 %,
3.9 mm), and earlier versions of this fleet 8.5 to 10.0 min (99.2 to 99.7 %, 3.8 to 3.9 mm).

**How we got here.** Our first design (crane + 2 Spots with RTC360s + 8 catwalk BLK360s)
reached 99.8 % within 100 mm and 3.3 mm RMS, but took 30.9 min and cost $774k. The
results board's fastest entry is 11.3 min at $337k. A design study on the 787 then
compared fleets; times are simulated scan time:

| Design | Cost | Time | Within 100 mm | RMS |
|---|---|---|---|---|
| Crane (RTC360) + 2 Spots (RTC360) + 8 fixed | $774k | 30.9 min | 99.8 % | 3.3 mm |
| 3 Ranger Minis + 6 fixed, no crane | $305k | 10.3 min | 93.2 % | 5.4 mm |
| Crane + 3 Ranger Minis + 4 fixed | $295k | 15.1 min | 99.7 % | 5.1 mm |
| Crane + 4 Ranger Minis + 4 fixed | $339k | 10.3 min | 98.8 % | 3.8 mm |
| **Crane + 5 Ranger Minis + 2 fixed (chosen)** | **$333k** | **8.5-10.9 min** | **99.2-99.7 %** | **3.8-3.9 mm** |

Without the crane, the tops of the fuselage and wings are only seen at grazing angles,
and coverage falls. Robots buy more speed than catwalk scanners do: two fixed scanners
are enough to find the object, and the money for the other six pays for more robots.
RMS is limited by the BLK360's angular noise on surfaces seen at a steep angle. An
RTC360 on every robot would bring it down but would add about $350k.

## Other objects

The planner has no knowledge of the 787: it finds whatever is in the hangar and plans every
view from what has been scanned so far. To check that, the same system (same settings,
same seed) was run on other objects. The rows without a mast note predate the short mast. The two generic aircraft come from
`tools/make_test_objects.py`, which builds them from primitives at typical sizes and places
them off-centre and rotated; their STLs are open outer skins rather than closed solids.

| Object | Time | Within 100 mm | Within 10 mm | RMS | Collisions |
|---|---|---|---|---|---|
| Boeing 787, official placement (all 1.2 m masts) | 10.0 min | 99.3 % | 75.4 % | 3.9 mm | 0 |
| Boeing 787, turned 180° and moved 3.6 m | 11.7 min | 99.6 % | 75.3 % | 4.0 mm | 0 |
| Medium helicopter, 16 m, turned -40° | 13.6 min | 99.0 % | 95.6 % | 2.3 mm | 0 |
| Large business jet, 26 m, turned 25° (all 1.2 m masts) | 14.5 min | 85.9 % | 80.9 % | 2.5 mm | 0 |
| Large business jet, with S5 on a 0.6 m mast | 15.4 min | 97.6 % | 94.0 % | 2.4 mm | 0 |
| Boeing 787, with S5 on a 0.6 m mast | 9.0 / 10.9 min | 99.7 % | 73.8 / 75.4 % | 3.9 mm | 0 |

What these runs found, and what changed:

- **The planner kept chasing what it could not see.** On the business jet one robot spent
  13 minutes rescanning the wing undersides from outside, each scan adding nothing. Views
  now learn from failure for unknown space as well as for seen surface: a target a view was
  expected to resolve, but did not, counts for half as much each time. Business jet:
  20.0 to 14.5 min with the same coverage. The 787 was unaffected (10.0 min both ways).
- **False collisions on open meshes.** The simulator's collision check used a ray-parity
  inside test, which miscounts on an STL that is not a closed solid and reported robots
  0.5 to 1.4 m clear of the jet as colliding. It now checks whether the body's points
  passed through the object surface since the last check, which works on any triangle
  mesh and still catches thin parts stepped over between checks.
- **Low-slung aircraft: one short mast.** The business jet's wing and belly undersides sit
  1.2 to 1.5 m above the floor: at a 1.2 m scanner height they are only seen edge-on, and a
  1.3 m tall robot cannot drive under them. Robot S5 now carries its BLK360 on a 0.6 m
  fixed mast (0.7 m tall overall, no extra cost: a shorter extrusion). The planner gives
  each robot its own scanner height and its own drivable map, so S5 goes under the wings
  and scans them from below. Business jet: 85.9 to 97.6 % within 100 mm and 80.9 to
  94.0 % within 10 mm; the 787 lost nothing (9.0 and 10.9 min in two runs, 99.7 %). A lifting mast was
  considered and not chosen: it would cost about $2-4k and 10-20 s per height change.
- **The crane stays at the top on the 787.** Its hoist runs at 5 m/min, so dropping from
  18.6 m to a closer view and back costs minutes for one 30 s scan. Offering the planner
  midway heights as well changed nothing on either aircraft: it never chose them. On the
  smaller aircraft it does lower (to 4-6 m), where the object's top is low.
- **Small objects end on the crane.** On both small aircraft the robots are done in 4 to
  8 minutes; the crane then spends several more improving sample spacing on the top
  surfaces, because the output spacing target is finer for a smaller object.

## Hardware choices

- **Laser scanners, not cameras or robot lidars.** The output is scored at millimetres. A
  survey-grade scanner gives millimetre points at 3-20 m in one 30 s full-dome scan, with
  no motion blur and no drift. Robot-grade lidars (2-3 cm) and photogrammetry
  (texture-dependent) cannot reach that.
- **BLK360 everywhere (value).** At $25.8k it is a quarter of an RTC360's price and scans a
  12 mm full dome in 30 s. Eight scanners on eight platforms see far more of the object at
  once than a few premium ones would. The quality loss is in RMS (3.9 mm, against 3.3 mm
  for the RTC360 design), not coverage.
- **Wheels rather than legs.** A hangar floor is flat concrete. The Ranger Mini 3.0
  ($10.9k-$17.5k) drives at up to 2 m/s with four-wheel independent steering, so it
  turns on the spot and moves sideways under a wing. Spot ($111.7k with dock) walks at
  1.0-1.6 m/s. One Spot costs as much as seven Ranger Minis. The trade-off is that wheels
  cannot step over hoses or chocks: the floor around the aircraft must be clear (see the
  BOM's safety notes).
- **Obstacle lidar.** Each robot has a SLAMTEC RPLIDAR S3 ($549) that stops it before
  anything within 0.15 m of its body. It is counted as a perception sensor even though
  its points are not in the cloud.
- **The crane.** It reaches the whole floor area from above at 0.3-0.5 m/s without
  touching the floor or the object. We add only position sensors: two SICK DL100 laser
  distance sensors and a hoist encoder. The crane then gives the scan a pose prior good
  to a few millimetres, and the targets do the rest.
- **Registration targets.** 358 HDS black-and-white sticker targets (walls at three
  heights, catwalk rails, a 6 m roof grid) cost $1.6k. With a one-day total-station
  survey they make every scan's pose independent of odometry and of the hangar's
  as-built deviations from its CAD model.

## Autonomy

1. **Search (t = 0).** All 8 scanners take a fast full-dome scan. Points more than 5 cm
   from the hangar map are clustered into the object and its bounding box. The output
   point spacing is set from the object's estimated surface area (3–12 mm) to keep the
   PLY under 25 M points.
2. **Registration.** Each scan is aligned to the hangar map by robust point-to-plane ICP
   (Tukey weights, pose prior from odometry or crane sensors). The scanner's target
   detections are then matched to the surveyed target map, and a weighted Umeyama fit
   gives the final pose. Mobile scans are refined by ICP against the cloud built so far,
   regularised towards the target solution. If map ICP locks onto a wrong fit (it can
   when the object hides much of the building), target matching is also tried from the
   platform's own pose estimate, and whichever start matches more targets wins. Fixed
   scanners were surveyed once at commissioning, and each run re-checks them against
   the targets.
3. **Mapping.** A 0.2 m occupancy grid (free / object / hangar) is carved by every ray.
   Each object voxel keeps its best expected quality: sample spacing, and point accuracy
   expressed as an equivalent spacing.
4. **Next best view.** The targets are object voxels below the goal quality and frontier
   voxels. Each candidate scanner position (crane: a 2.5 m grid at its lowest
   collision-free height; ground robots: reachable cells on a 0.2 m traversability grid) is scored
   by expected quality gain per second of travel plus scan. Visibility is ray-cast through
   the hangar and the object seen so far. Targets claimed by one robot are reserved from
   the others, and so are the other robots' positions, goals and routes (2 m corridor).
5. **Motion.** A ground robot follows a Dijkstra path with line-of-sight shortcuts; unknown space
   counts as blocked. The crane moves at its current height when the corridor is free,
   otherwise it hoists to the top first, with trapezoidal speed profiles and a settle
   time.
6. **Stop.** A robot stops when its best view would add less than 0.6 % of the object
   surface, or is not worth its travel time. The planner also learns: targets a view
   promised to improve but did not are down-weighted. The whole fleet stops once the
   unexplored frontier is under 2 % of its peak and the last 90 s reduced the quality
   deficit by less than 3 % of its starting value.
7. **Fusion.** Each point gets a predicted error (range noise, angular noise, incidence,
   registration uncertainty). A scan's points are averaged per output voxel, then all
   scans that saw a voxel are combined by inverse-variance weighting, so overlap reduces
   noise instead of being thrown away. A confidence filter then drops points predicted
   worse than 4 mm wherever a better point lies within 30 mm (coverage is kept; in the
   study this took RMS from 4.9 to 3.8 mm). The result is written as a binary PLY in
   the hangar frame.

## Realism in the simulator

- **Scanner model.** Datasheet field of view, angular step, range limits and scan times
  per setting. Range and angular noise are taken from the datasheet and made 1.5x worse
  for the BLK360 (Leica does not publish them separately). The model also adds
  incidence-dependent noise and dropout, and a per-scan range bias.
- **The hangar is not its CAD file.** A smooth as-built deviation of 15 mm RMS is added
  to the true hangar. The autonomy never sees it, so map ICP alone is biased.
- **Installation and survey errors.** Bracket installation errors (2 cm, 0.5°) and target
  survey errors (0.5 mm) are fixed per building.
- **Platform errors.** Wheel odometry drifts 1 % plus 0.1°/m, with slip. The crane sensors
  have 3–5 mm noise and the cradle sways about 2 mm.
- **Robot limits.** Battery drain for scanning and driving, acceleration and braking at
  the platform limit, the obstacle-lidar safety stop, and the crane's real speeds.
- **Collisions** are checked on the true geometry for every motion. Robot–robot
  separation is audited after the run.

## Rules compliance

- **No STL shortcuts.** Only the simulator package loads the object, and only to ray-cast
  it. An automated test checks the imports and traces file opens during a full run.
- **No ground-truth poses.** The autonomy receives scans, odometry and crane sensor
  readings only. True poses are used after the run to audit the registration error.
- **No per-object tuning.** One configuration file is used for every object.
- **Perception sensors.** 13 of the 20 allowed: 8 BLK360 laser scanners and 5 obstacle
  lidars.
