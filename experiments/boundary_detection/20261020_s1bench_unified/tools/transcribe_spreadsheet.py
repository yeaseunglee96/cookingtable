"""Transcribe the 로보터블 정답 라벨 spreadsheet into CSVs, separate from Dataset.

Writes references/spreadsheet/:
  source/<xlsx>                 the original workbook (byte copy) + SHA-256 in manifest.csv
  raw/<slug>.raw.csv            every non-empty row exactly as typed: row, time_text, label_text
  labels/<slug>.csv             start_s,end_s,label  (same header as Dataset label CSVs)
  manifest.csv                  sheet -> video mapping, counts, notes
  NOTES.md                      transcription rules and every normalization applied

Times are whole seconds as written. Rules for labels/*.csv:
  * "A~B": start=A, end=B. A right side without minutes inherits the left's ("1분 7~12" -> 67..72).
  * single time ("46초") or empty end ("0초~ 초"): end = next row's start (point event if equal).
  * label text: surrounding whitespace stripped; otherwise unchanged.
  * a reversed range is corrected only when it is unambiguous and the correction is logged.
Overlaps and gaps between rows are kept as written.

    python -I tools/transcribe_spreadsheet.py --xlsx "<path>.xlsx"
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
from compare_xlsx_answers import parse_range  # noqa: E402  (shared Korean time parser)

OUT = HERE / "references" / "spreadsheet"
# sheet -> (video oid12, location). Matched by recipe number and last timestamp vs video length.
VIDEOS = {
    "김치우동1": ("a1336aa30281", "video/"), "김치우동2": ("a4662d08597e", "Dataset"),
    "김치우동 3": ("c8d8368ca56c", "video/"),
    "토마토 파스타 1": ("4dfe8fdaf17a", "Dataset"), "토마토 파스타2": ("237df28acd31", "Dataset"),
    "토마토 파스타3": ("d9d173a08b13", "Dataset"),
    "리조또1": ("ca2f567d41c9", "Dataset"), "리조또2": ("ae125f5dd5b3", "Dataset"), "리조또3": ("aa528944a4a3", "Dataset"),
    "불고기1": ("07562391322b", "Dataset"), "불고기2": ("e278c5b57242", "Dataset"), "불고기3": ("42eb79bb7b8d", "Dataset"),
    "필라프1": ("f52dc07b0853", "Dataset"), "필라프2": ("276115a77d94", "Dataset"), "필라프3": ("e65db103d9c6", "Dataset"),
}
# Reversed ranges corrected by hand: (sheet, time_text) -> (start, end, reason)
CORRECTIONS = {
    ("리조또3", "1분17초~1분10초"): (61, 70, "start '1분17초' read as 1분1초: previous row ends at 1분1초 and this "
                                       "row ends at 1분10초, so 77 s would reverse the range"),
}


def slug(sheet: str, oid: str) -> str:
    return re.sub(r"\s+", "_", sheet.strip()) + "__" + oid


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def video_lengths(repo: Path) -> dict:
    lengths = {}
    for name in ("Dataset/manifest.csv", "video/manifest.csv"):
        p = repo / name
        if p.exists():
            with p.open(encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    oid = (r.get("oid") or "").removeprefix("sha256:")[:12]
                    if oid and r.get("duration_s"):
                        lengths.setdefault(oid, (float(r["duration_s"]), r.get("path", "")))
    return lengths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", required=True)
    ap.add_argument("--repo", default=r"C:\Users\SSAFY\projects\S15P31E109")
    a = ap.parse_args()
    import openpyxl
    src = Path(a.xlsx)
    for d in ("source", "raw", "labels"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    dest = OUT / "source" / src.name
    shutil.copyfile(src, dest)
    lengths = video_lengths(Path(a.repo))
    wb = openpyxl.load_workbook(dest, read_only=True, data_only=True)
    manifest, notes = [], []
    for ws in wb.worksheets:
        oid, where = VIDEOS[ws.title]
        name = slug(ws.title, oid)
        raw = [(i, r[0], r[1] if len(r) > 1 else None) for i, r in enumerate(ws.iter_rows(values_only=True), 1)]
        raw = [x for x in raw if x[1] is not None or x[2] is not None]
        header, body = raw[0], raw[1:]
        with (OUT / "raw" / f"{name}.raw.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["row", "time_text", "label_text"])
            for i, t, l in raw:
                w.writerow([i, "" if t is None else str(t), "" if l is None else str(l)])
        parsed, sheet_notes = [], []
        for i, t, l in body:
            text = "" if t is None else str(t)
            label = ("" if l is None else str(l)).strip()
            if not text.strip():
                sheet_notes.append(f"row {i}: empty time cell, skipped (label {label!r})")
                continue
            if (ws.title, text.strip()) in CORRECTIONS:
                s, e, why = CORRECTIONS[(ws.title, text.strip())]
                sheet_notes.append(f"row {i}: {text.strip()!r} -> {s}-{e} s ({why})")
            else:
                s, e = parse_range(text)
                if s is None:
                    sheet_notes.append(f"row {i}: unparsed time {text!r}, skipped")
                    continue
                if e is not None and e < s:
                    raise ValueError(f"{ws.title} row {i}: reversed range {text!r} needs a CORRECTIONS entry")
            parsed.append([i, s, e, label, text])
        for k, row in enumerate(parsed):
            if row[2] is None:
                nxt = parsed[k + 1][1] if k + 1 < len(parsed) else None
                row[2] = nxt if nxt is not None and nxt >= row[1] else row[1]
                kind = "point event" if row[2] == row[1] else f"end set to next start {row[2]} s"
                sheet_notes.append(f"row {row[0]}: {row[4].strip()!r} has no end; {kind}")
        for prev, cur in zip(parsed, parsed[1:]):
            if cur[1] < prev[2]:
                sheet_notes.append(f"row {cur[0]}: starts {cur[1]} s before previous row ends ({prev[2]} s); kept")
            elif cur[1] > prev[2] + 1:
                sheet_notes.append(f"rows {prev[0]}-{cur[0]}: gap {prev[2]}-{cur[1]} s; kept")
        with (OUT / "labels" / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["start_s", "end_s", "label"])
            for _, s, e, label, _ in parsed:
                w.writerow([f"{float(s):.3f}", f"{float(e):.3f}", label])
        starts = [p[1] for p in parsed]
        bounds = sorted({float(x) for x in starts[1:] if x > 0})
        dur, vpath = lengths.get(oid, (None, ""))
        manifest.append({"sheet": ws.title, "video_oid12": oid, "in_dataset": where == "Dataset",
                         "video_id": f"sha256-{oid}" if where == "Dataset" else "", "video_path": vpath,
                         "video_duration_s": f"{dur:.3f}" if dur else "", "last_time_s": max(p[2] for p in parsed),
                         "rows": len(parsed), "boundaries": len(bounds),
                         "labels_csv": f"labels/{name}.csv", "raw_csv": f"raw/{name}.raw.csv",
                         "header_cells": " | ".join(str(c) for c in header[1:] if c is not None)})
        notes.append((ws.title, sheet_notes))
    with (OUT / "manifest.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(manifest[0]))
        w.writeheader()
        w.writerows(manifest)
    lines = ["# Spreadsheet answer labels: transcription notes", "",
             f"Source: `source/{src.name}` (SHA-256 `{sha256(dest)}`), {len(manifest)} sheets.",
             "These are a separate answer set, kept outside `Dataset/`. They are not Dataset labels.", "",
             "## Rules", "", __doc__.split("Times are whole seconds as written.")[1].split("python -I")[0].strip(), "",
             "Benchmark boundaries are the start of every row after the first (deduplicated, 0 s excluded).", "",
             "## Per-sheet notes", ""]
    for sheet, sn in notes:
        lines.append(f"### {sheet}")
        lines += [f"- {n}" for n in sn] or ["- no normalization needed"]
        lines.append("")
    (OUT / "NOTES.md").write_text("\n".join(lines), encoding="utf-8")
    for m in manifest:
        print(m["sheet"], m["video_oid12"], "Dataset" if m["in_dataset"] else "video/", m["video_duration_s"],
              m["last_time_s"], m["rows"], m["boundaries"])


if __name__ == "__main__":
    main()
