"""Build docs/BOM.pdf from config/bom.yaml and docs/writeup.md.

    python tools/make_bom.py [--results runs/b787/summary.json]

The BOM table lists make, model, quantity, unit price, extended price, source and notes
(premium-hardware justifications go in Notes). The system write-up is appended after it.
The write-up is plain Markdown: '#'/'##' headings, paragraphs, '-' bullets and '|' tables.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, LongTable, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent.parent
INK = colors.HexColor("#1d1d1f")
MUTED = colors.HexColor("#6b6b6b")
LINE = colors.HexColor("#dcd8cc")
HEAD = colors.HexColor("#f1eee6")

ss = getSampleStyleSheet()
S = {
    "title": ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, leading=24,
                            alignment=TA_LEFT, textColor=INK, spaceAfter=2),
    "sub": ParagraphStyle("s", parent=ss["Normal"], fontSize=9.5, textColor=MUTED, spaceAfter=10),
    "h1": ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=15, leading=19,
                         textColor=INK, spaceBefore=10, spaceAfter=6),
    "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15,
                         textColor=INK, spaceBefore=8, spaceAfter=4),
    "p": ParagraphStyle("p", parent=ss["Normal"], fontSize=9.5, leading=13.5, textColor=INK, spaceAfter=5),
    "li": ParagraphStyle("li", parent=ss["Normal"], fontSize=9.5, leading=13.5, textColor=INK,
                         leftIndent=12, bulletIndent=3, spaceAfter=2),
    "cell": ParagraphStyle("c", parent=ss["Normal"], fontSize=7.6, leading=9.4, textColor=INK),
    "cellb": ParagraphStyle("cb", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=7.6, leading=9.4),
    "cellr": ParagraphStyle("cr", parent=ss["Normal"], fontSize=7.6, leading=9.4, alignment=2),
}


def esc(s) -> str:
    s = str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`(.+?)`", r"<font face='Courier'>\1</font>", s)
    s = re.sub(r"\[(.+?)\]\((https?://[^)]+)\)", r"<link href='\2' color='#1f5a96'>\1</link>", s)
    return s


def money(v: float) -> str:
    return f"${v:,.0f}"


def bom_table(bom: dict, width: float):
    hdr = ["#", "Item", "Make / model", "Qty", "Unit (USD)", "Extended", "Source", "Notes"]
    rows = [[Paragraph(f"<b>{h}</b>", S["cell"]) for h in hdr]]
    total = 0.0
    n = 0
    style = [("GRID", (0, 0), (-1, -1), 0.4, LINE), ("BACKGROUND", (0, 0), (-1, 0), HEAD),
             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    for grp in bom["groups"]:
        rows.append([Paragraph(f"<b>{esc(grp['name'])}</b>", S["cell"])] + [""] * 7)
        r = len(rows) - 1
        style += [("SPAN", (0, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), colors.HexColor("#faf8f3"))]
        for it in grp["items"]:
            n += 1
            ext = it["qty"] * it["unit_usd"]
            total += ext
            src = it.get("source", "")
            src_p = f"<link href='{src}' color='#1f5a96'>{esc(it.get('source_label', 'link'))}</link>" \
                if src.startswith("http") else esc(src)
            price_basis = it.get("price_basis", "")
            rows.append([
                Paragraph(str(n), S["cell"]),
                Paragraph(esc(it["item"]), S["cell"]),
                Paragraph(f"<b>{esc(it['make'])}</b> {esc(it['model'])}", S["cell"]),
                Paragraph(str(it["qty"]), S["cellr"]),
                Paragraph(money(it["unit_usd"]) if it["unit_usd"] else "$0", S["cellr"]),
                Paragraph(money(ext), S["cellr"]),
                Paragraph(src_p + (f"<br/><font color='#6b6b6b'>{esc(price_basis)}</font>" if price_basis else ""), S["cell"]),
                Paragraph(esc(it.get("notes", "")), S["cell"]),
            ])
    rows.append(["", Paragraph("<b>Total</b>", S["cell"]), "", "", "", Paragraph(f"<b>{money(total)}</b>", S["cellr"]), "", ""])
    style += [("BACKGROUND", (0, len(rows) - 1), (-1, len(rows) - 1), HEAD)]
    fr = [0.03, 0.13, 0.17, 0.04, 0.08, 0.08, 0.17, 0.30]
    t = LongTable(rows, colWidths=[f * width for f in fr], repeatRows=1)
    t.setStyle(TableStyle(style))
    return t, total, n


def md_flow(md: str, width: float):
    out = []
    lines = md.splitlines()
    i = 0
    para: list[str] = []

    def flush():
        if para:
            out.append(Paragraph(esc(" ".join(para)), S["p"]))
            para.clear()
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip():
            flush(); i += 1; continue
        if ln.startswith("## "):
            flush(); out.append(Paragraph(esc(ln[3:]), S["h2"]))
        elif ln.startswith("# "):
            flush(); out.append(Paragraph(esc(ln[2:]), S["h1"]))
        elif ln.lstrip().startswith("- "):
            flush(); out.append(Paragraph(esc(ln.lstrip()[2:]), S["li"], bulletText="•"))
        elif ln.startswith("|"):
            flush()
            tbl = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    tbl.append(cells)
                i += 1
            ncol = max(len(r) for r in tbl)
            data = [[Paragraph(("<b>%s</b>" if r_i == 0 else "%s") % esc(c), S["cell"]) for c in r + [""] * (ncol - len(r))]
                    for r_i, r in enumerate(tbl)]
            t = Table(data, colWidths=[width / ncol] * ncol, repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, LINE), ("BACKGROUND", (0, 0), (-1, 0), HEAD),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            out += [t, Spacer(1, 6)]
            continue
        else:
            para.append(ln.strip())
        i += 1
    flush()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bom", default=str(ROOT / "config" / "bom.yaml"))
    ap.add_argument("--writeup", default=str(ROOT / "docs" / "writeup.md"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "BOM.pdf"))
    a = ap.parse_args()
    bom = yaml.safe_load(Path(a.bom).read_text(encoding="utf-8"))
    page = landscape(A4)
    doc = SimpleDocTemplate(a.out, pagesize=page, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=13 * mm, bottomMargin=13 * mm,
                            title=bom.get("title", "Bill of materials"), author=bom.get("team", ""))
    W = page[0] - 28 * mm
    story = [Paragraph(esc(bom.get("title", "Bill of materials")), S["title"]),
             Paragraph(esc(bom.get("subtitle", "")), S["sub"])]
    t, total, n = bom_table(bom, W)
    story.append(t)
    story.append(Spacer(1, 6))
    for note in bom.get("footnotes", []):
        story.append(Paragraph(esc(note), ParagraphStyle("fn", parent=S["p"], fontSize=8, textColor=MUTED, spaceAfter=2)))
    wp = Path(a.writeup)
    if wp.exists():
        story.append(PageBreak())
        story += md_flow(wp.read_text(encoding="utf-8"), W * 0.72)

    def footer(c, d):
        c.saveState(); c.setFont("Helvetica", 7.5); c.setFillColor(MUTED)
        c.drawString(14 * mm, 7 * mm, bom.get("footer", ""))
        c.drawRightString(page[0] - 14 * mm, 7 * mm, f"Page {d.page}")
        c.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(f"wrote {a.out}: {n} line items, total {money(total)}")


if __name__ == "__main__":
    main()
