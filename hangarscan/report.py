"""Self-contained HTML run report (the background-mode deliverable)."""
from __future__ import annotations

import html
import json
from pathlib import Path


def _fmt(v, nd=1):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:,.{nd}f}"
    return f"{v:,}" if isinstance(v, int) else html.escape(str(v))


def write_report(run_dir: Path) -> Path:
    d = Path(run_dir)
    s = json.loads((d / "summary.json").read_text())
    rp = json.loads((d / "replay.json").read_text())
    sc = s.get("score") or {}
    reg = s.get("registration_error_vs_truth") or {}
    rows = []
    for x in rp["scans"]:
        ref = x.get("refine") or {}
        rows.append(
            f"<tr><td>{x['id']}</td><td>{x['agent']}</td><td>{x['t_start']/60:.1f}</td>"
            f"<td>{x['t_end']/60:.1f}</td><td>{x['setting']}{' (search)' if x['search'] else ''}</td>"
            f"<td>{x['n_object']:,}</td><td>{x['targets']}</td><td>{x['reg']}</td>"
            f"<td>{'%.1f mm' % ref['dt_mm'] if ref.get('accepted') else '-'}</td></tr>")
    coll = s.get("collisions") or []
    coll_html = "<p>None detected.</p>" if not coll else "<ul>" + "".join(
        f"<li>t = {c['t']:.1f} s: {html.escape(c['agent'])} with {html.escape(str(c['with']))}</li>" for c in coll) + "</ul>"
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Hangar scan report - {html.escape(s['object_file'])}</title>
<style>
body{{font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;max-width:980px;margin:32px auto;padding:0 20px;color:#1d1d1f}}
h1{{font-size:26px;margin-bottom:4px}} .sub{{color:#666;margin-top:0}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0}}
.k{{border:1px solid #e4e1d8;border-radius:10px;padding:12px}} .k b{{display:block;font-size:22px}}
.k span{{color:#666;font-size:12px;text-transform:uppercase;letter-spacing:.04em}}
table{{border-collapse:collapse;width:100%;font-size:13px}} td,th{{border-bottom:1px solid #eee;padding:4px 6px;text-align:left}}
th{{color:#666;font-weight:500}} .note{{color:#666;font-size:13px}}
</style></head><body>
<h1>Hangar scan report</h1>
<p class="sub">Object file: {html.escape(s['object_file'])} &middot; hangar: {html.escape(s['hangar_file'])} &middot; seed {s['seed']}</p>
<div class="kpis">
<div class="k"><span>Time to full scan</span><b>{s['time_to_full_scan_s']/60:.1f} min</b></div>
<div class="k"><span>Coverage within 3 mm</span><b>{_fmt(sc.get('coverage_3mm', 0)*100)} %</b></div>
<div class="k"><span>Coverage within 100 mm</span><b>{_fmt(sc.get('coverage_100mm', 0)*100)} %</b></div>
<div class="k"><span>RMS point error</span><b>{_fmt(sc.get('rms_mm'), 2)} mm</b></div>
<div class="k"><span>Points in PLY</span><b>{s['n_points']:,}</b></div>
<div class="k"><span>Scans</span><b>{s['n_scans']}</b></div>
<div class="k"><span>Collisions</span><b>{len(coll)}</b></div>
<div class="k"><span>Pose error (RMS)</span><b>{_fmt(reg.get('rms_mm'), 2)} mm</b></div>
</div>
<p class="note">Coverage and RMS are computed after the run by the simulator against the
uploaded STL, with the judging rules (3 mm cover, 100 mm reject). The pose error compares
each scan's estimated pose with the simulator's true pose. Neither value is used by the
autonomy during the run.</p>
<p><a href="scan.ply">Download stitched point cloud (PLY)</a> &middot; <a href="summary.json">summary.json</a>
&middot; <a href="replay.json">run log (replay.json)</a></p>
<h2>Collisions</h2>{coll_html}
<h2>Scans</h2>
<table><tr><th>#</th><th>Platform</th><th>Start (min)</th><th>End (min)</th><th>Setting</th>
<th>Object points</th><th>Targets</th><th>Registration</th><th>Cloud refine</th></tr>
{''.join(rows)}</table>
</body></html>"""
    p = d / "report.html"
    p.write_text(page, encoding="utf-8")
    return p
