"""Web service for the judges: upload an STL, watch or wait, download the PLY.

    uvicorn server.app:app --host 0.0.0.0 --port 7860

Runs are queued and executed one at a time in a separate process (hangarscan.worker).
Both modes run the same simulation:
  * live mode: the page plays the run while it is computed, with a fast-forward control
    and a "jump to live" button;
  * background mode: the page shows progress only and offers the PLY and the report as
    downloads when the run is complete (the run id link can be bookmarked).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from hangarscan.config import hangar_stl_path  # noqa: E402

RUNS = Path(os.environ.get("HANGARSCAN_RUNS", ROOT / "runs_web"))
RUNS.mkdir(parents=True, exist_ok=True)
STATIC = ROOT / "server" / "static"
MAX_UPLOAD = 200 * 1024 * 1024

app = FastAPI(title="Hangar Scan - autonomous scanning simulation")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def revalidate_ui(request, call_next):
    """Make browsers and the Cloudflare edge revalidate the UI (ETag -> 304) so a deploy shows
    up at once, instead of new HTML being served with a stylesheet or script cached for hours."""
    resp = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        resp.headers.setdefault("Cache-Control", "no-cache")
    return resp

_queue: list[str] = []
_lock = threading.Lock()


def _status(rid: str) -> dict:
    p = RUNS / rid / "status.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _write_status(rid: str, **kw):
    s = _status(rid)
    s.update(kw)
    (RUNS / rid / "status.json").write_text(json.dumps(s, default=float))


def _worker_loop():
    while True:
        rid = None
        with _lock:
            if _queue:
                rid = _queue.pop(0)
        if rid is None:
            time.sleep(0.5)
            continue
        subprocess.run([sys.executable, "-m", "hangarscan.worker", str(RUNS / rid)], cwd=ROOT)


threading.Thread(target=_worker_loop, daemon=True).start()


def _run_dir(rid: str) -> Path:
    if not rid.replace("-", "").isalnum():
        raise HTTPException(400, "bad run id")
    d = RUNS / rid
    if not d.exists():
        raise HTTPException(404, "unknown run")
    return d


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text(encoding="utf-8")


_hangar_static: bytes | None = None


def hangar_static_stl() -> bytes:
    """Hangar for the viewer, without the crane's moving parts (the viewer animates its own)."""
    global _hangar_static
    if _hangar_static is None:
        import trimesh
        from hangarscan.config import split_crane
        static, _ = split_crane(trimesh.load(hangar_stl_path(), force="mesh"))
        _hangar_static = static.export(file_type="stl")
    return _hangar_static


@app.get("/api/hangar.stl")
def hangar():
    return Response(hangar_static_stl(), media_type="model/stl")


@app.post("/api/runs")
async def create_run(file: UploadFile = File(...), mode: str = Form("live")):
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "STL larger than 200 MB")
    if len(data) < 84:
        raise HTTPException(400, "not an STL file")
    rid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    d = RUNS / rid
    d.mkdir(parents=True)
    (d / "object.stl").write_bytes(data)
    try:  # validate before queueing
        import trimesh
        m = trimesh.load(d / "object.stl", force="mesh")
        if len(m.faces) == 0:
            raise ValueError("no triangles")
    except Exception as e:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(400, f"could not read STL: {e}")
    _write_status(rid, state="queued", mode=mode, filename=file.filename, created=time.time(),
                  triangles=int(len(m.faces)))
    with _lock:
        _queue.append(rid)
        pos = len(_queue)
    return {"id": rid, "queue_position": pos}


@app.get("/api/runs")
def list_runs():
    out = []
    for d in sorted(RUNS.iterdir(), reverse=True)[:50]:
        if d.is_dir():
            s = _status(d.name)
            out.append({"id": d.name, "state": s.get("state"), "filename": s.get("filename")})
    return out


@app.get("/api/runs/{rid}")
def run_status(rid: str):
    d = _run_dir(rid)
    s = _status(rid)
    log = (d / "progress.log").read_text(encoding="utf-8").splitlines()[-40:] if (d / "progress.log").exists() else []
    with _lock:
        if rid in _queue:
            s["queue_position"] = _queue.index(rid) + 1
    s["log"] = log
    s["files"] = sorted(p.name for p in d.iterdir() if p.suffix in (".ply", ".json", ".html"))
    return s


@app.get("/api/runs/{rid}/partial")
def partial(rid: str):
    p = _run_dir(rid) / "partial.json"
    if not p.exists():
        return JSONResponse({"agents": {}, "scans": [], "live_edge_t": 0, "done": False})
    return Response(p.read_bytes(), media_type="application/json")


@app.get("/api/runs/{rid}/points")
def live_points(rid: str, offset: int = 0):
    """Live point samples from record `offset` on (14 bytes per record)."""
    p = _run_dir(rid) / "live_points.bin"
    if not p.exists():
        return Response(b"", media_type="application/octet-stream")
    with open(p, "rb") as f:
        f.seek(offset * 14)
        data = f.read()
    data = data[: len(data) // 14 * 14]
    return Response(data, media_type="application/octet-stream")


@app.get("/api/runs/{rid}/file/{name}")
def run_file(rid: str, name: str):
    allowed = {"scan.ply": "application/octet-stream", "replay.json": "application/json",
               "summary.json": "application/json", "report.html": "text/html",
               "preview.bin": "application/octet-stream", "object.stl": "model/stl",
               "progress.log": "text/plain"}
    if name not in allowed:
        raise HTTPException(404)
    p = _run_dir(rid) / name
    if not p.exists():
        raise HTTPException(404, "not ready")
    dl = name in ("scan.ply", "summary.json", "replay.json")
    return FileResponse(p, media_type=allowed[name], filename=f"{rid}_{name}" if dl else None)


@app.get("/healthz")
def health():
    return {"ok": True, "queue": len(_queue)}
