"""Worker process for one web run: python -m hangarscan.worker <run_dir>

Reads <run_dir>/object.stl (handed to the simulator only), runs the mission, and writes
status.json, progress.log, partial.json, live_points.bin, scan.ply, replay.json,
preview.bin, summary.json and report.html into <run_dir>.
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path
from hangarscan.run import dumps


def main(run_dir: str):
    d = Path(run_dir)
    status = d / "status.json"

    def set_status(**kw):
        s = json.loads(status.read_text()) if status.exists() else {}
        s.update(kw)
        tmp = d / "status.json.tmp"
        tmp.write_text(dumps(s))
        tmp.replace(status)

    log = open(d / "progress.log", "a", encoding="utf-8", buffering=1)

    def progress(msg):
        log.write(f"{time.strftime('%H:%M:%S')} {msg}\n")

    set_status(state="running", started=time.time())
    try:
        from hangarscan.run import run
        from hangarscan.report import write_report
        summary = run(d / "object.stl", d, score=True, progress=progress, verbose=False)
        write_report(d)
        brief = {k: summary.get(k) for k in ("time_to_full_scan_s", "n_points", "n_scans", "collisions",
                                             "score", "wall_time_s")}
        brief["registration_error_vs_truth"] = {
            k: v for k, v in (summary.get("registration_error_vs_truth") or {}).items() if k != "per_scan"}
        set_status(state="done", finished=time.time(), summary=brief)
    except Exception as e:  # report the failure to the page
        progress("ERROR " + repr(e))
        log.write(traceback.format_exc())
        set_status(state="error", error=repr(e), finished=time.time())
    finally:
        log.close()


if __name__ == "__main__":
    main(sys.argv[1])
