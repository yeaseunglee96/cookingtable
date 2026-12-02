"""Score s1bench candidates against the 로보터블 정답 라벨 spreadsheet (one sheet per video).

Each sheet row is "<time range> | <label>"; times are Korean like "1분 7~12", "2분 15초~25초",
"56~1분 5초", "00초". Boundary timestamps are the start of every row after the first (deduped,
0 excluded). Labels text is not used. Sheets are mapped to Dataset videos explicitly below
(recipe number + last timestamp ≈ video length).

    python -I tools/compare_xlsx_answers.py --xlsx <file.xlsx> --out results/xlsx_compare
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from s1bench.dataset import load_boundaries, load_manifest  # noqa: E402
from s1bench.evaluate import match  # noqa: E402

SHEETS = {
    "김치우동2": "sha256-a4662d08597e", "토마토 파스타 1": "sha256-4dfe8fdaf17a",
    "토마토 파스타2": "sha256-237df28acd31", "토마토 파스타3": "sha256-d9d173a08b13",
    "리조또1": "sha256-ca2f567d41c9", "리조또2": "sha256-ae125f5dd5b3", "리조또3": "sha256-aa528944a4a3",
    "불고기1": "sha256-07562391322b", "불고기2": "sha256-e278c5b57242", "불고기3": "sha256-42eb79bb7b8d",
    "필라프1": "sha256-f52dc07b0853", "필라프2": "sha256-276115a77d94", "필라프3": "sha256-e65db103d9c6",
}


def side(text):
    """Return (minutes or None, seconds or None) for one side of a range."""
    t = text.replace(" ", "")
    if not t:
        return None, None
    m = re.fullmatch(r"(?:(\d+)분)?(\d+)?초?", t)
    if not m:
        raise ValueError(f"unparsed time: {text!r}")
    mins = int(m.group(1)) if m.group(1) else None
    secs = int(m.group(2)) if m.group(2) else (0 if mins is not None else None)
    return mins, secs


def parse_range(cell):
    left, _, right = str(cell).partition("~")
    lm, ls = side(left)
    rm, rs = side(right) if right else (None, None)
    if ls is None and lm is None:
        return None, None
    start = (lm or 0) * 60 + (ls or 0)
    end = None
    if rs is not None or rm is not None:
        # "1분 7~12" / "2분 15초~25초": a right side without minutes inherits the left's minutes.
        end = (rm if rm is not None else (lm or 0)) * 60 + (rs or 0)
    return start, end


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", required=True)
    ap.add_argument("--candidates", default=str(HERE / "results/unified/candidates"))
    ap.add_argument("--out", default=str(HERE / "results/xlsx_compare"))
    ap.add_argument("--budget", default="4")
    ap.add_argument("--tols", default="3,5")
    a = ap.parse_args()
    import openpyxl
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tols = [float(t) for t in a.tols.split(",")]
    S = {s.video_id: s for s in load_manifest()}
    wb = openpyxl.load_workbook(a.xlsx, read_only=True, data_only=True)
    answers, notes = {}, []
    for ws in wb.worksheets:
        vid = SHEETS.get(ws.title)
        if vid is None:
            notes.append(f"sheet {ws.title!r}: not a Dataset video, skipped")
            continue
        starts, prev, labels = [], None, {}
        for r in list(ws.iter_rows(values_only=True))[1:]:
            if not r or r[0] is None or str(r[0]).strip() == "":
                continue
            s, e = parse_range(r[0])
            if s is None:
                continue
            if prev is not None and s < prev:
                notes.append(f"{ws.title}: start {s}s earlier than previous start {prev}s (kept)")
            if starts and s > 0:  # label of the row that starts at this boundary (diagnosis only)
                labels.setdefault(float(s), str(r[1] or "").strip())
            starts.append(s)
            prev = s
        bounds = sorted({float(x) for x in starts[1:] if x > 0})
        answers[vid] = {"sheet": ws.title, "boundaries": bounds, "labels": [labels.get(b, "") for b in bounds]}
    (out / "xlsx_boundaries.json").write_text(json.dumps(answers, ensure_ascii=False, indent=1), encoding="utf-8")

    rows, agree = [], []
    totals = {}
    for vid, info in answers.items():
        rec = json.loads((Path(a.candidates) / f"{vid}.json").read_text(encoding="utf-8"))
        xa = info["boundaries"]
        ds = load_boundaries(S[vid])
        for tol in tols:
            m = match(ds, xa, tol)  # agreement: Dataset as reference, spreadsheet as "prediction"
            agree.append({"video_id": vid, "sheet": info["sheet"], "tol": tol, "dataset": len(ds),
                          "xlsx": len(xa), "matched": m["found"],
                          "f1": 2 * m["found"] / (len(ds) + len(xa)) if ds or xa else None})
        for meth, budgets in rec["methods"].items():
            c = budgets.get(a.budget) or budgets.get("preset")
            if c is None:
                continue
            for ref_name, ref in (("xlsx", xa), ("dataset", ds)):
                for tol in tols:
                    f = match(ref, c, tol)["found"]
                    t = totals.setdefault((meth, ref_name, tol), [0, 0, 0])
                    t[0] += f; t[1] += len(ref); t[2] += len(c)
                    rows.append({"video_id": vid, "sheet": info["sheet"], "method": meth, "reference": ref_name,
                                 "tol": tol, "refs": len(ref), "cands": len(c), "found": f,
                                 "f1": 2 * f / (len(ref) + len(c)) if ref or c else None})
    with (out / "per_video.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with (out / "label_agreement.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(agree[0])); w.writeheader(); w.writerows(agree)
    summ = [{"method": m, "reference": r, "tol": t, "found": v[0], "refs": v[1], "cands": v[2],
             "precision": v[0] / v[2] if v[2] else 0, "recall": v[0] / v[1] if v[1] else 0,
             "f1": 2 * v[0] / (v[1] + v[2]) if v[1] + v[2] else 0} for (m, r, t), v in totals.items()]
    with (out / "summary.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summ[0])); w.writeheader(); w.writerows(summ)
    (out / "parse_notes.txt").write_text("\n".join(notes), encoding="utf-8")
    print("\n".join(notes))
    print("videos", len(answers), "xlsx boundaries", sum(len(v["boundaries"]) for v in answers.values()))


if __name__ == "__main__":
    main()
