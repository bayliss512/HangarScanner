"""Package a finished run as a self-contained offline viewer (no server needed).

    python tools/make_demo.py runs/b787 docs/demo [--official-hangar] [--with-object]

Writes <out>/index.html, <out>/static/* and <out>/demo_data.js. Open index.html in a
browser. The page's API calls are answered from the embedded run, so the 3-D replay,
playback controls and layers work exactly as on the live service.

By default the demo embeds no challenge-supplied mesh, so it can be committed: the hangar
shown is our procedural stand-in (same published dimensions) and the object layer is left
out; the scanned points, robot paths and scan poses are the run's own output.
--official-hangar embeds data/Hangar_model.stl instead; --with-object embeds the object STL.
"""
from __future__ import annotations

import argparse
import base64
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from hangarscan.config import DATA_DIR, split_crane  # noqa: E402

SHIM = """<script>
// offline demo: answer the viewer's API calls from the embedded run
(function () {
  const D = window.DEMO;
  const b64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)).buffer;
  const bin = { hangar: b64(D.hangar_b64), object: D.object_b64 ? b64(D.object_b64) : null,
                preview: b64(D.preview_b64) };
  const json = (o) => new Response(JSON.stringify(o), { headers: { "content-type": "application/json" } });
  const realFetch = window.fetch.bind(window);
  window.fetch = async (url, opts) => {
    const u = String(url);
    if (u.includes("/api/hangar.stl")) return new Response(bin.hangar);
    if (u.match(/\\/api\\/runs\\/demo\\/partial/)) return json(D.partial);
    if (u.match(/\\/api\\/runs\\/demo\\/points/)) return new Response(new ArrayBuffer(0));
    if (u.includes("/api/runs/demo/file/preview.bin")) return new Response(bin.preview);
    if (u.includes("/api/runs/demo/file/object.stl"))
      return bin.object ? new Response(bin.object) : new Response("", { status: 404 });
    if (u.match(/\\/api\\/runs\\/demo$/)) return json(D.status);
    if (u.endsWith("/api/runs")) return json([{ id: "demo", state: "done", filename: D.status.filename }]);
    return realFetch(url, opts);
  };
  if (!location.hash.includes("run=")) location.hash = "run=demo&mode=live";
})();
</script>
"""


def hangar_mesh_bytes(official: bool) -> bytes:
    import trimesh
    name = "Hangar_model.stl" if official else "hangar_procedural.stl"
    static, _ = split_crane(trimesh.load(DATA_DIR / name, force="mesh"))
    return static.export(file_type="stl")


def main(run_dir: str, out_dir: str, official_hangar: bool = False, with_object: bool = False):
    rd, od = Path(run_dir), Path(out_dir)
    od.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "server" / "static", od / "static", dirs_exist_ok=True)
    replay = json.loads((rd / "replay.json").read_text())
    summary = json.loads((rd / "summary.json").read_text())
    partial = json.loads((rd / "partial.json").read_text()) if (rd / "partial.json").exists() else {
        "agents": replay["agents"], "scans": replay["scans"], "timeline": replay.get("timeline", []),
        "events": replay.get("events", []), "fiducials": replay.get("fiducials", []),
        "roi": replay.get("roi"), "collisions": summary.get("collisions", [])}
    partial["done"] = True
    partial["live_edge_t"] = max(s["t_end"] for s in partial["scans"])
    obj = None
    if with_object:
        obj = Path(rd / "object.stl")
        if not obj.exists():
            obj = ROOT / "data" / summary["object_file"]
            if not obj.exists():
                obj = next((ROOT / "data").rglob(summary["object_file"]))
    # web runs store the upload as object.stl; status.json keeps the uploaded file name
    sp = rd / "status.json"
    fname = json.loads(sp.read_text()).get("filename") if sp.exists() else None
    fname = fname or summary["object_file"]
    status = {"state": "done", "mode": "live", "filename": fname, "log": [
        f"Recorded run: {fname}, {summary['n_scans']} scans, {summary['n_points']:,} points. "
        "Offline demo: the PLY, report and log downloads are on the live service."],
        "summary": {k: summary.get(k) for k in ("time_to_full_scan_s", "n_points", "n_scans", "collisions",
                                                "registration_error_vs_truth", "score", "wall_time_s")}}
    status["summary"]["registration_error_vs_truth"] = {
        k: v for k, v in (summary.get("registration_error_vs_truth") or {}).items() if k != "per_scan"}
    data = {"partial": partial, "status": status,
            "hangar_b64": base64.b64encode(hangar_mesh_bytes(official_hangar)).decode(),
            "object_b64": base64.b64encode(obj.read_bytes()).decode() if obj else None,
            "preview_b64": base64.b64encode((rd / "preview.bin").read_bytes()).decode()}
    (od / "demo_data.js").write_text("window.DEMO = " + json.dumps(data) + ";\n")
    html = (ROOT / "server" / "static" / "index.html").read_text(encoding="utf-8")
    html = html.replace('<script type="module" src="static/app.js"></script>',
                        '<script src="demo_data.js"></script>\n' + SHIM +
                        '<script type="module" src="static/app.js"></script>')
    html = html.replace("<title>", "<title>[offline demo] ")
    # the run's PLY, report and log are not embedded, so hide their download buttons
    html = html.replace("</head>", "<style>#downloads{display:none!important}</style>\n</head>")
    (od / "index.html").write_text(html, encoding="utf-8")
    mb = sum(p.stat().st_size for p in od.rglob("*") if p.is_file()) / 1e6
    print(f"wrote {od / 'index.html'} ({mb:.1f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--official-hangar", action="store_true")
    ap.add_argument("--with-object", action="store_true")
    a = ap.parse_args()
    main(a.run_dir, a.out_dir, a.official_hangar, a.with_object)
