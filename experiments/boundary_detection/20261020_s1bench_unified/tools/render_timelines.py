"""Render the timeline comparisons from results/viz/*.json as standalone SVG files.

Each chart stacks rows on a shared time axis: answer rows (ticks, × where the method missed)
and method rows (solid tick = matched, dashed = unmatched, dot = also matches the Dataset
answers where a chart has two answer sets). Hover a tick in a browser for its time and label.

    python tools/render_timelines.py
"""
from __future__ import annotations

import html
import json
from pathlib import Path

VIZ = Path(__file__).resolve().parents[1] / "results/viz"
W, L, R, RH = 1000, 250, 14, 24
INK, BLUE, ORANGE, BAND = "#5F5E5A", "#2a78d6", "#eb6834", "#EF9F27"


def fmt(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def svg_doc(panels, title):
    out, y = [], 10
    legend = [("line", INK, "", "Answer timestamp"), ("line", BLUE, "", "Candidate, matched"),
              ("line", BLUE, "3 2", "Candidate, unmatched (dashed)"), ("dot", BLUE, "", "Candidate also on a Dataset answer"),
              ("x", ORANGE, "", "Answer missed")]
    x = 0
    for kind, col, dash, text in legend:
        if kind == "line":
            out.append(f'<line x1="{x+4}" y1="{y}" x2="{x+4}" y2="{y+12}" stroke="{col}" stroke-width="2"'
                       + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")
        elif kind == "dot":
            out.append(f'<circle cx="{x+4}" cy="{y+6}" r="3" fill="{col}"/>')
        else:
            out.append(f'<path d="M{x} {y+2} l8 8 M{x} {y+10} l8 -8" stroke="{col}" stroke-width="1.5" fill="none"/>')
        out.append(f'<text x="{x+14}" y="{y+10}" class="s">{text}</text>')
        x += 14 + 7 * len(text) + 18
    y += 26
    for p in panels:
        dur = p["dur"]
        sx = lambda t: round(L + t / p["maxd"] * (W - L - R), 1)  # noqa: E731
        out.append(f'<text x="0" y="{y+14}" class="h">{html.escape(p["title"])}</text>')
        out.append(f'<text x="0" y="{y+30}" class="s">{html.escape(p["subtitle"])}</text>')
        y += 40
        top, n = y, len(p["rows"])
        if p.get("band"):
            b0, b1 = p["band"]
            out.append(f'<rect x="{sx(b0)}" y="{top}" width="{round(sx(b1)-sx(b0),1)}" height="{RH*n}" fill="{BAND}" fill-opacity="0.15"/>')
        for g in p.get("guides", []):
            out.append(f'<line x1="{sx(g)}" y1="{top}" x2="{sx(g)}" y2="{top+RH*n}" stroke="{INK}" stroke-opacity="0.18"/>')
        for i, row in enumerate(p["rows"]):
            ry = top + RH * i
            weight = ' class="h2"' if row.get("answer") else ' class="s"'
            out.append(f'<text x="0" y="{ry+16}"{weight}>{html.escape(row["label"])}</text>')
            if row.get("value"):
                out.append(f'<text x="{L-8}" y="{ry+16}" class="s" text-anchor="end">{html.escape(row["value"])}</text>')
            out.append(f'<line x1="{L}" y1="{ry+RH-3}" x2="{sx(dur)}" y2="{ry+RH-3}" stroke="{INK}" stroke-opacity="0.35" stroke-width="0.6"/>')
            for t in row.get("ticks", []):
                col = INK if row.get("answer") else BLUE
                dash = "" if t.get("hit", True) else ' stroke-dasharray="3 2" stroke-opacity="0.75"'
                out.append(f'<line x1="{sx(t["t"])}" y1="{ry+4}" x2="{sx(t["t"])}" y2="{ry+RH-6}" stroke="{col}" '
                           f'stroke-width="2" stroke-linecap="round"{dash}><title>{html.escape(t.get("title", fmt(t["t"])))}</title></line>')
                if t.get("dot"):
                    out.append(f'<circle cx="{sx(t["t"])}" cy="{ry+RH-3}" r="2.6" fill="{BLUE}"/>')
            for m in row.get("misses", []):
                xx, cy = sx(m), ry + RH / 2 - 1
                out.append(f'<path d="M{xx-3} {cy-3} L{xx+3} {cy+3} M{xx+3} {cy-3} L{xx-3} {cy+3}" stroke="{ORANGE}" '
                           f'stroke-width="1.5" fill="none"><title>missed {fmt(m)}</title></path>')
        y = top + RH * n + 4
        for t in range(0, int(dur) + 1, 60):
            out.append(f'<line x1="{sx(t)}" y1="{y}" x2="{sx(t)}" y2="{y+4}" stroke="{INK}"/>')
            out.append(f'<text x="{sx(t)}" y="{y+16}" class="s" text-anchor="middle">{t // 60}:00</text>')
        y += 34
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{y}" viewBox="0 0 {W} {y}" role="img">'
            f'<title>{html.escape(title)}</title><style>text{{font-family:"Segoe UI","Malgun Gothic",sans-serif;'
            f'fill:#2C2C2A}}.s{{font-size:12px;fill:#444441}}.h{{font-size:15px;font-weight:600}}.h2{{font-size:12px;font-weight:600}}</style>'
            f'<rect width="100%" height="100%" fill="#ffffff"/>')
    return head + "".join(out) + "</svg>"


def answer_row(label, times, labels=None, missed=()):
    labels = labels or [""] * len(times)
    return {"label": label, "answer": True, "misses": list(missed),
            "ticks": [{"t": t, "title": f"{label} {fmt(t)} {l}".strip()} for t, l in zip(times, labels)]}


def method_row(name, cands, hits, value="", dots=()):
    hits, dots = set(hits), set(dots)
    return {"label": name.replace("_1fps", ""), "value": value,
            "ticks": [{"t": c, "hit": c in hits, "dot": c in dots, "title": f"{name} {fmt(c)}"} for c in cands]}


def best_worst(d):
    panels = []
    for tag, v in d.items():
        rows = [answer_row("Dataset answers", v["gt"], missed=sorted(set(v["gt"]) - {p[0] for p in v["pairs"]})),
                method_row("egemma_kts", v["cands"], [p[1] for p in v["pairs"]], f'F1 {v["f1"]:.3f}')]
        panels.append({"title": f'{tag}: {v["dish"]} ({v["video_id"]})', "dur": v["duration"], "maxd": 420,
                       "subtitle": f'P {v["precision"]:.3f} · R {v["recall"]:.3f} · F1 {v["f1"]:.3f} · 4/min, ±5 s',
                       "rows": [rows[0], rows[1]], "guides": []})
    return panels


def top10(d):
    panels = []
    for v in d["videos"]:
        rows = [answer_row("Dataset answers", v["gt"])]
        for (name, pooled), r in zip(d["methods"], v["rows"]):
            row = method_row(name, r["c"], r["hit"], f'{r["f1"]:.3f} (all {pooled:.3f})')
            row["misses"] = r["miss"]
            rows.append(row)
        panels.append({"title": f'{v["tag"]}: {v["dish"]} ({v["id"]})', "dur": v["dur"], "maxd": 395.2,
                       "subtitle": f'{len(v["gt"])} answers · top 10 methods at 4/min, ±5 s · F1 this video (all 32 videos)',
                       "rows": rows, "guides": v["gt"]})
    return panels


def three_way(d, maxd):
    panels = []
    for vid, v in d.items():
        hx = {p[1] for p in v["pairs"]}; hd = {p[1] for p in v["ds_pairs"]}
        rows = [answer_row("Spreadsheet answers", v["gt"], v.get("labels"), sorted(set(v["gt"]) - {p[0] for p in v["pairs"]})),
                method_row("egemma_kts", v["cands"], hx | hd, f'{v["f1"]:.3f} / {v["df1"]:.3f}', hd),
                answer_row("Dataset answers", v["ds"], v.get("ds_labels"), sorted(set(v["ds"]) - {p[0] for p in v["ds_pairs"]}))]
        panels.append({"title": f'{v["sheet"]} ({vid})', "dur": v["dur"], "maxd": maxd,
                       "subtitle": f'vs spreadsheet P {v["p"]:.3f} R {v["r"]:.3f} F1 {v["f1"]:.3f} · vs Dataset P {v["dp"]:.3f} '
                                   f'R {v["dr"]:.3f} F1 {v["df1"]:.3f} · method value column: F1 spreadsheet / Dataset',
                       "rows": rows, "guides": []})
    return panels


def pasta3(d):
    rows = [answer_row("Spreadsheet answers", d["xa"], d["xl"])]
    for r in d["rows"]:
        hx = {a for a, _ in r["hx"]}; hd = {a for a, _ in r["hd"]}
        row = method_row(r["m"], r["c"], hx, f'{r["fx"]:.3f} / {r["fd"]:.3f}', hd)
        row["misses"] = r["xmiss"]
        rows.append(row)
    rows.append(answer_row("Dataset answers", d["ds"], d["dlab"]))
    return [{"title": f'토마토 파스타3 ({d["vid"]})', "dur": d["dur"], "maxd": d["dur"], "band": d["band"],
             "subtitle": "shaded: stir/simmer stretch 2:54–5:41 · × = spreadsheet answer missed · value: F1 spreadsheet / Dataset",
             "rows": rows, "guides": d["xa"]}]


JOBS = {
    "viz_egemma_kts_best_worst.json": ("egemma_kts best and worst video", best_worst),
    "viz_top10_shared_pair.json": ("Top 10 methods on the shared best/worst pair", top10),
    "viz_xlsx_vs_egemma_kts_low2.json": ("Spreadsheet vs egemma_kts vs Dataset: lowest two", lambda d: three_way(d, 270)),
    "viz_xlsx_vs_egemma_kts_bigdiff2.json": ("Spreadsheet vs egemma_kts vs Dataset: biggest F1 gap", lambda d: three_way(d, 285)),
    "viz_pasta3_top6.json": ("토마토 파스타3: top 6 methods", pasta3),
}


def main():
    for name, (title, build) in JOBS.items():
        src = VIZ / name
        if not src.exists():
            continue
        dst = src.with_suffix(".svg")
        dst.write_text(svg_doc(build(json.loads(src.read_text(encoding="utf-8"))), title), encoding="utf-8")
        print("wrote", dst.name)


if __name__ == "__main__":
    main()
