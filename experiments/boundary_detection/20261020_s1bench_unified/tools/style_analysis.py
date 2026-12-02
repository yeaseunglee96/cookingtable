"""What do S1 methods catch and miss? Event-type profile of candidates vs both answer sets.

Labels are used as an inventory of cooking events, not as exact truth:
  * each answer boundary gets an event type from the label of the step that starts there;
  * "caught" = some candidate within ±TOL s (nearest candidate, not one-to-one), so the
    measure reflects sensitivity rather than a ranking score;
  * catch rates are compared with Uniform spacing at the same budget (chance coverage).
Also profiles candidates that are far from every answer (which step they fall inside) and
tests complementarity: half budget from each of two methods vs the full budget of one.

    python tools/style_analysis.py            # writes results/style/
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from s1bench.dataset import load_intervals, load_manifest  # noqa: E402

CAND = HERE / "results/unified/candidates"
OUT = HERE / "results/style"
SHEETS = HERE / "references/spreadsheet"
TOL = 3.0
FAR = 5.0
BUDGET = "4"
EDGE = 20.0

TYPES = ["add solid", "add liquid", "add seasoning", "stir/mix", "flip/shake", "leave to cook",
         "heat/prep", "serve/clear", "other"]


SEASONING = (r"소금|후추|설탕|간장|깨소금|분말|가루|치즈|파마산|치킨스톡|잎|고추|season|salt|pepper|sesame|cheese|"
             r"parmesan|greens|garnish|drizzle|flakes|scallion|soysauce|peppercorn")
LIQUID = r"식용유|오일|물|소스|우유|oil|water|milk|sauce|broth"
SOLID = r"rice|egg|noodle|meat|vegetable|onion|pork|shrimp|ham|chicken|면|밥|고기|양파|김치|베이컨|버섯"


def event_type(label: str) -> str:
    """Event type of the step that starts at a boundary (what the cook begins doing)."""
    full = label.lower().replace(" ", "")
    outside = re.sub(r"\(.*?\)", "", full)  # Korean sheets list pot contents in brackets
    if re.search(r"serve|transfer|remove|clear|clean|drain|setaside|plate", full):
        return "serve/clear"
    if re.search(r"불켜|불키|불끄|turningon|turningoff|adjustingheat|preheat|heatingpan|heatingthe|reheat|예열|가열|"
                 r"heatingoil|prepare(the)?wok|식히", outside):
        return "heat/prep"
    is_add = (re.search(r"투입|넣기|넣고|^add|adding|^put|pour", outside) is not None
              or (re.search(r"넣", outside) is not None and "넣은상태" not in outside))
    if is_add or re.match(r"season|garnish|finishwithgreens|파마산", outside):
        if re.search(SEASONING, full):
            return "add seasoning"
        if re.search(LIQUID, full) and not re.search(SOLID, full):
            return "add liquid"
        return "add solid"
    if re.search(r"뒤집|흔들|flip|toss|tilt|shake", outside):
        return "flip/shake"
    if re.search(r"저어|젓|저으|섞|mix|stir|scramble|press|string", outside):
        return "stir/mix"
    if re.search(r"끓이|볶|대기|leaving|cooking|cook|heating|finish", outside):
        return "leave to cook"
    return "other"


def answer_sets():
    """{video_id: {"dataset": [(t, type, label)], "sheet": [...] or None}}"""
    out = {}
    for s in load_manifest():
        iv = sorted(load_intervals(s))
        out[s.video_id] = {"dataset": [(round(a, 3), event_type(l), l) for a, _, l in iv[1:]],
                           "dataset_iv": iv, "sheet": None, "sheet_iv": None, "dur": s.duration_s}
    with (SHEETS / "manifest.csv").open(encoding="utf-8-sig") as f:
        for m in csv.DictReader(f):
            if m["in_dataset"] != "True":
                continue
            with (SHEETS / m["labels_csv"]).open(encoding="utf-8-sig") as g:
                rows = [(float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv.DictReader(g)]
            seen, ev = set(), []
            for s0, _, l in rows[1:]:
                if s0 > 0 and s0 not in seen:
                    seen.add(s0)
                    ev.append((s0, event_type(l), l))
            out[m["video_id"]]["sheet"] = sorted(ev)
            out[m["video_id"]]["sheet_iv"] = rows
    return out


def nearest(t, cands):
    return min((abs(t - c) for c in cands), default=1e9)


def ongoing(t, iv):
    """Label of the interval that contains t (latest start <= t)."""
    lab = None
    for s0, _, l in iv:
        if s0 <= t:
            lab = l
    return lab


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cat = {}
    with (HERE / "report/method_catalog.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            cat[r["method_id"]] = r
    A = answer_sets()
    recs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(CAND.glob("*.json"))}
    methods = sorted(m for m in next(iter(recs.values()))["methods"] if BUDGET in next(iter(recs.values()))["methods"][m])

    # 1. catch rate by event type, per answer set
    rows = []
    for ref in ("dataset", "sheet"):
        for m in methods:
            hit, tot = Counter(), Counter()
            ctx_hit, ctx_tot = Counter(), Counter()
            for vid, rec in recs.items():
                ev = A[vid][ref]
                if ev is None:
                    continue
                c = rec["methods"][m][BUDGET]
                dur = A[vid]["dur"]
                times = [e[0] for e in ev]
                for i, (t, typ, _) in enumerate(ev):
                    ok = nearest(t, c) <= TOL
                    tot[typ] += 1; hit[typ] += ok
                    gap = min([abs(t - u) for j, u in enumerate(times) if j != i] or [1e9])
                    ctxs = ["all"]
                    ctxs.append("first 20 s" if t < EDGE else "last 20 s" if t > dur - EDGE else "middle")
                    ctxs.append("clustered (<3 s to next answer)" if gap < 3 else "isolated (>=3 s)")
                    for cx in ctxs:
                        ctx_tot[cx] += 1; ctx_hit[cx] += ok
            for typ in TYPES + list(ctx_tot):
                n = tot[typ] if typ in TYPES else ctx_tot[typ]
                h = hit[typ] if typ in TYPES else ctx_hit[typ]
                if n:
                    rows.append({"reference": ref, "method": m, "name": cat[m]["name"], "features": cat[m]["features"],
                                 "segmenter": cat[m]["segmenter"], "group": typ, "answers": n, "caught": h,
                                 "rate": round(h / n, 4)})
    with (OUT / "catch_by_event.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    # 2. where far-from-every-answer candidates land (step they fall inside)
    fp_rows = []
    for m in methods:
        kinds, n_far, n_all = Counter(), 0, 0
        for vid, rec in recs.items():
            c = rec["methods"][m][BUDGET]
            ds = [e[0] for e in A[vid]["dataset"]]
            sh = [e[0] for e in A[vid]["sheet"]] if A[vid]["sheet"] else []
            for t in c:
                n_all += 1
                if nearest(t, ds) > FAR and nearest(t, sh) > FAR:
                    n_far += 1
                    iv = A[vid]["sheet_iv"] or A[vid]["dataset_iv"]
                    lab = ongoing(t, iv) or iv[0][2]
                    kinds["during " + event_type(lab)] += 1
                    if t < EDGE:
                        kinds["(first 20 s)"] += 1
                    elif t > A[vid]["dur"] - EDGE:
                        kinds["(last 20 s)"] += 1
        for k, v in kinds.items():
            fp_rows.append({"method": m, "name": cat[m]["name"], "features": cat[m]["features"], "where": k,
                            "count": v, "share_of_far": round(v / n_far, 4) if n_far else 0,
                            "far": n_far, "candidates": n_all})
    with (OUT / "far_candidates.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(fp_rows[0])); w.writeheader(); w.writerows(fp_rows)

    # 3. complementarity: union of two methods at 2/min each vs one method at 4/min (Dataset answers)
    def caught_set(cands_by_vid, ref="dataset"):
        out = set()
        for vid, c in cands_by_vid.items():
            for t, typ, _ in A[vid][ref]:
                if nearest(t, c) <= TOL:
                    out.add((vid, t))
        return out
    reps = ["egemma_kts_1fps", "egemma_local_similarity_1fps", "clip_kts_1fps", "e109_pmsc_full_w5", "e109_hsv_tw5",
            "frame_difference_4fps", "optical_flow_4fps", "flowgebd_fn", "uniform"]
    total = sum(len(A[v]["dataset"]) for v in recs)
    comp = []
    for i, a in enumerate(reps):
        for b in reps[i:]:
            u = {v: sorted(set(r["methods"][a]["2"]) | set(r["methods"][b]["2"])) for v, r in recs.items()}
            k = sum(len(x) for x in u.values())
            hit = caught_set(u)
            comp.append({"a": cat[a]["name"], "b": cat[b]["name"], "candidates": k, "caught": len(hit),
                         "rate": round(len(hit) / total, 4),
                         "a_alone_4min": round(len(caught_set({v: r["methods"][a]["4"] for v, r in recs.items()})) / total, 4),
                         "b_alone_4min": round(len(caught_set({v: r["methods"][b]["4"] for v, r in recs.items()})) / total, 4)})
    with (OUT / "complementarity.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(comp[0])); w.writeheader(); w.writerows(comp)

    # event inventory for reference
    inv = []
    for ref in ("dataset", "sheet"):
        c = Counter(typ for v in A.values() if v[ref] for _, typ, _ in v[ref])
        ex = defaultdict(Counter)
        for v in A.values():
            for _, typ, l in (v[ref] or []):
                ex[typ][l] += 1
        for typ in TYPES:
            if c[typ]:
                inv.append({"reference": ref, "event": typ, "answers": c[typ],
                            "examples": "; ".join(l for l, _ in ex[typ].most_common(6))})
    with (OUT / "event_inventory.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(inv[0])); w.writeheader(); w.writerows(inv)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
