"""Configuration loading and the shared hangar layout (fiducials, nominal installs)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"

# Published hangar interior (Environment page).
HANGAR_HALF_X = 40.0
HANGAR_HALF_Y = 36.0
HANGAR_EAVES = 24.0
HANGAR_RIDGE = 31.0
CATWALK_WIDTH = 1.5


def load_yaml(name: str) -> dict:
    with open(CONFIG_DIR / name, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class Config:
    system: dict
    sensors: dict
    platforms: dict = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Config":
        """config/system.yaml and config/sensors.yaml; HANGARSCAN_SYSTEM / HANGARSCAN_SENSORS
        point at other files (design studies)."""
        def read(env: str, name: str) -> dict:
            p = os.environ.get(env)
            if not p:
                return load_yaml(name)
            with open(p, "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        sens = read("HANGARSCAN_SENSORS", "sensors.yaml")
        return cls(read("HANGARSCAN_SYSTEM", "system.yaml"), sens["sensors"], sens.get("platforms", {}))

    def sensor(self, key: str) -> dict:
        return self.sensors[key]

    def platform(self, key: str) -> dict:
        """Robot platform spec (speed, battery, body size, obstacle stop) from sensors.yaml."""
        return self.platforms[key]


def hangar_stl_path() -> Path:
    """Official hangar STL if present, otherwise the procedural stand-in."""
    for name in ("Hangar_model.stl", "hangar.stl"):
        p = DATA_DIR / name
        if p.exists() and p.stat().st_size > 10_000:
            return p
    p = DATA_DIR / "hangar_procedural.stl"
    if not p.exists():
        from hangarscan.sim.hangar_gen import build_hangar
        build_hangar().export(p)
    return p


def commissioning_path(hangar: Path | None = None) -> Path:
    """Fixed-scanner commissioning file for this hangar model (one per hangar STL)."""
    stem = (hangar or hangar_stl_path()).stem
    return CONFIG_DIR / f"commissioning_{stem}.json"


def split_crane(mesh):
    """Split the hangar mesh into static structure and the movable crane parts.

    The published crane bridge (double girder, end trucks, trolley, hook block) is parked at
    x = -12 m. Our system drives that crane, so its bridge, trolley and hook are not static
    map geometry: faces whose centroid lies in the parked-bridge zone above 19.4 m and away
    from the runway beams are removed from the static map and modelled as the moving crane.
    """
    import trimesh
    c = mesh.triangles_center
    zone = (c[:, 0] > -15.0) & (c[:, 0] < -9.0) & (np.abs(c[:, 1]) < 34.5) & (c[:, 2] > 19.4)
    static = trimesh.Trimesh(mesh.vertices, mesh.faces[~zone], process=False)
    crane = trimesh.Trimesh(mesh.vertices, mesh.faces[zone], process=False)
    static.remove_unreferenced_vertices()
    crane.remove_unreferenced_vertices()
    return static, crane


def fiducial_layout(cfg: Config) -> tuple[np.ndarray, np.ndarray]:
    """Nominal (surveyed) target centres and their outward normals, hangar frame.

    Targets sit on the four inner walls at fixed heights, between the catwalk decks.
    """
    f = cfg.system["fiducials"]
    sp = f["wall_spacing_m"]
    pts, nrm = [], []
    off = 0.01
    for z in f["wall_heights_m"]:
        for x in np.arange(-HANGAR_HALF_X + sp / 2, HANGAR_HALF_X, sp):
            pts.append([x, -HANGAR_HALF_Y + off, z]); nrm.append([0, 1, 0])
            pts.append([x, HANGAR_HALF_Y - off, z]); nrm.append([0, -1, 0])
        for y in np.arange(-HANGAR_HALF_Y + sp / 2, HANGAR_HALF_Y, sp):
            pts.append([-HANGAR_HALF_X + off, y, z]); nrm.append([1, 0, 0])
            pts.append([HANGAR_HALF_X - off, y, z]); nrm.append([-1, 0, 0])
    if f.get("catwalk_rail"):
        # target plates on guardrail posts, facing into the hangar, 0.8 m above each deck
        e = CATWALK_WIDTH + 0.06
        for deck in (6.0, 12.0):
            z = deck + 0.8
            for x in np.arange(-HANGAR_HALF_X + e + 2.0, HANGAR_HALF_X - e, 6.0):
                pts.append([x, -HANGAR_HALF_Y + e, z]); nrm.append([0, 1, 0])
                pts.append([x, HANGAR_HALF_Y - e, z]); nrm.append([0, -1, 0])
            for y in np.arange(-HANGAR_HALF_Y + e + 2.0, HANGAR_HALF_Y - e, 6.0):
                pts.append([-HANGAR_HALF_X + e, y, z]); nrm.append([1, 0, 0])
                pts.append([HANGAR_HALF_X - e, y, z]); nrm.append([-1, 0, 0])
    if f.get("ceiling_grid_m"):
        # targets hung under the roof purlins, facing down (visible from every platform)
        g = f["ceiling_grid_m"]
        rise = HANGAR_RIDGE - HANGAR_EAVES
        for x in np.arange(-HANGAR_HALF_X + g / 2, HANGAR_HALF_X, g):
            if abs(x + 12.0) < 3.0:      # keep clear of the parked crane bridge zone
                continue
            for y in np.arange(-HANGAR_HALF_Y + g / 2, HANGAR_HALF_Y, g):
                z = HANGAR_EAVES + rise * (1 - abs(y) / HANGAR_HALF_Y) - f.get("ceiling_drop_m", 1.0)
                pts.append([x, y, z]); nrm.append([0, 0, -1])
    return np.array(pts, float), np.array(nrm, float)


def ground_unit(cfg: Config, agent_id: str) -> dict:
    """A ground robot's settings: the fleet defaults with that unit's own overrides
    (e.g. a shorter mast: scanner_height_m and body_height_m)."""
    gr = cfg.system["ground_robots"]
    u = next(u for u in gr["units"] if u["id"] == agent_id)
    return {**{k: v for k, v in gr.items() if k != "units"}, **u}


def fixed_scanner_nominal(cfg: Config) -> list[dict]:
    fs = cfg.system["fixed_scanners"]
    out = []
    for u in fs["units"]:
        z = float(u["deck"]) + fs["bracket_height_m"]
        # face the hangar centre (yaw only matters for the scan grid origin)
        yaw = float(np.arctan2(-u["y"], -u["x"])) if (u["x"] or u["y"]) else 0.0
        out.append({"id": u["id"], "x": u["x"], "y": u["y"], "z": z, "yaw": yaw})
    return out
