"""Package a finished run as a self-contained offline viewer (no server needed).

    python tools/make_demo.py runs/b787 docs/demo

Writes <out>/index.html, <out>/static/* and <out>/demo_data.js. Open index.html in a
browser. The page's API calls are answered from the embedded run, so the 3-D replay,
playback controls and layers work exactly as on the live service.
"""
from __future__ import annotations

import base64
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server.app import hangar_static_stl  # noqa: E402

SHIM = """<script>
// offline demo: answer the viewer's API calls from the embedded run
(function () {
  const D = window.DEMO;
  const b64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)).buffer;
  const bin = { hangar: b64(D.hangar_b64), object: b64(D.object_b64), preview: b64(D.preview_b64) };
  const json = (o) => new Response(JSON.stringify(o), { headers: { "content-type": "application/json" } });
  const realFetch = window.fetch.bind(window);
  window.fetch = async (url, opts) => {
    const u = String(url);
    if (u.includes("/api/hangar.stl")) return new Response(bin.hangar);
    if (u.match(/\\/api\\/runs\\/demo\\/partial/)) return json(D.partial);
    if (u.match(/\\/api\\/runs\\/demo\\/points/)) return new Response(new ArrayBuffer(0));
    if (u.includes("/api/runs/demo/file/preview.bin")) return new Response(bin.preview);
    if (u.includes("/api/runs/demo/file/object.stl")) return new Response(bin.object);
    if (u.match(/\\/api\\/runs\\/demo$/)) return json(D.status);
    if (u.endsWith("/api/runs")) return json([{ id: "demo", state: "done", filename: D.status.filename }]);
    return realFetch(url, opts);
  };
  if (!location.hash.includes("run=")) location.hash = "run=demo&mode=live";
})();
</script>
"""


def main(run_dir: str, out_dir: str):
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
    obj = Path(rd / "object.stl")
    if not obj.exists():
        obj = ROOT / "data" / summary["object_file"]
        if not obj.exists():
            obj = next((ROOT / "data").rglob(summary["object_file"]))
    status = {"state": "done", "mode": "live", "filename": summary["object_file"], "log": [
        f"Recorded run: {summary['object_file']}, {summary['n_scans']} scans, {summary['n_points']:,} points"],
        "summary": {k: summary.get(k) for k in ("time_to_full_scan_s", "n_points", "n_scans", "collisions",
                                                "registration_error_vs_truth", "score", "wall_time_s")}}
    status["summary"]["registration_error_vs_truth"] = {
        k: v for k, v in (summary.get("registration_error_vs_truth") or {}).items() if k != "per_scan"}
    data = {"partial": partial, "status": status,
            "hangar_b64": base64.b64encode(hangar_static_stl()).decode(),
            "object_b64": base64.b64encode(obj.read_bytes()).decode(),
            "preview_b64": base64.b64encode((rd / "preview.bin").read_bytes()).decode()}
    (od / "demo_data.js").write_text("window.DEMO = " + json.dumps(data) + ";\n")
    html = (ROOT / "server" / "static" / "index.html").read_text(encoding="utf-8")
    html = html.replace('<script type="module" src="static/app.js"></script>',
                        '<script src="demo_data.js"></script>\n' + SHIM +
                        '<script type="module" src="static/app.js"></script>')
    html = html.replace("<title>", "<title>[offline demo] ")
    (od / "index.html").write_text(html, encoding="utf-8")
    mb = sum(p.stat().st_size for p in od.rglob("*") if p.is_file()) / 1e6
    print(f"wrote {od / 'index.html'} ({mb:.1f} MB)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
