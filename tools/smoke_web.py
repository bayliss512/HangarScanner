"""Smoke-test a running Hangar Scan web service: upload an STL, wait, download and check the PLY.

    python tools/smoke_web.py http://127.0.0.1:7860
    python tools/smoke_web.py https://hangarscanner.ashleybayliss.com

Uses only the standard library so it can run anywhere (CI, the host, a laptop).
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def req(url, data=None, headers=None, timeout=60):
    r = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.status, resp.read()


def main(base: str, obj: Path, timeout_s: int) -> int:
    base = base.rstrip("/")
    for path in ("/healthz", "/", "/static/app.js", "/static/style.css", "/api/hangar.stl"):
        st, body = req(base + path)
        assert st == 200 and body, path
        print(f"ok  GET {path} ({len(body)} B)")

    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"mode\"\r\n\r\nbackground\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{obj.name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + obj.read_bytes() + f"\r\n--{b}--\r\n".encode()
    st, r = req(base + "/api/runs", body, {"Content-Type": f"multipart/form-data; boundary={b}"})
    rid = json.loads(r)["id"]
    print(f"ok  POST /api/runs -> {rid}")

    t0 = time.time()
    while True:
        s = json.loads(req(f"{base}/api/runs/{rid}")[1])
        if s.get("state") in ("done", "error"):
            break
        if time.time() - t0 > timeout_s:
            print(f"FAIL run did not finish in {timeout_s}s (state {s.get('state')})")
            return 1
        time.sleep(5)
    if s["state"] != "done":
        print("FAIL run errored:", s.get("error"))
        return 1
    sm = s["summary"]
    print(f"ok  run done in {time.time() - t0:.0f}s: sim {sm['time_to_full_scan_s'] / 60:.1f} min, "
          f"{sm['n_points']} points, {len(sm['collisions'])} collisions")

    st, ply = req(f"{base}/api/runs/{rid}/file/scan.ply", timeout=300)
    head = ply[:400].split(b"end_header")[0].decode("ascii")
    n = int(next(l for l in head.splitlines() if l.startswith("element vertex")).split()[-1])
    assert head.startswith("ply\nformat binary_little_endian 1.0") and n == sm["n_points"] > 0
    print(f"ok  scan.ply {len(ply)} B, {n} vertices")
    for f in ("report.html", "summary.json", "replay.json"):
        assert req(f"{base}/api/runs/{rid}/file/{f}")[0] == 200, f
    print("ok  report, summary, replay")
    if sm["collisions"]:
        print("FAIL collisions:", sm["collisions"])
        return 1
    return 0


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:7860"
    obj = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "test_objects" / "capsule_stand.stl"
    sys.exit(main(base, obj, int(sys.argv[3]) if len(sys.argv) > 3 else 900))
