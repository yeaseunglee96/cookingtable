"""S15P31E109-399: 판독 결과(segments.json)를 정답 labels.ai.csv(앞 120초, 마스크 적용)와 비교한다.

경계(팀 공용 tools/boundary_eval.match_boundaries, -314 F1 재현 확인):
  - 원래: 이어 붙인 구간의 시작 시각을 모두 경계로 센다(호출 경계에 강제 경계가 생김 — 초기 결과의 결함, 보존용).
  - seam: 호출 경계 ±1초의 예측·정답 경계를 모두 제외(정답의 30초 계산 경계 처리와 같음). **주 지표(사전 등록 C).**
  - merge: seam + 같은 낱말 라벨이 이어지면 경계로 세지 않음.
  - cm(개수 맞춤): seam 위에서 예측이 정답보다 많으면 양옆 구간 중 짧은 쪽이 가장 짧은 경계부터 지워 정답 수에 맞춤.
  - short: 5초 미만 정답 구간의 시작 경계 재현율(seam 기준).
상태 라벨: MoF(글자 일치), Edit, 구간 F1@{10,25,50}, 임베딩 유사도(라벨 전체·동작=첫 낱말·대상=나머지 낱말·description),
          섞은 바닥(같은 클립 시간 섞기).
비용: 영상 1분당 입력·출력 토큰.
실행: python score.py runs/dev_A [--embed]  →  <run>/scores.csv
"""
import csv
import json
import math
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/boundary_eval"))
from boundary_eval import match_boundaries  # noqa: E402
from coverage import load_clips, masked  # noqa: E402

TOLS = (1, 3, 5)
IOUS = (0.1, 0.25, 0.5)
SHORT_S = 5
EMB_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def norm(label):
    return re.sub(r"[^a-z0-9 ]", "", (label or "").lower()).strip()


def per_second(segs, n, key="label"):
    out = [""] * n
    for s in segs:
        for t in range(max(0, math.floor(float(s["start_s"]))), min(n, math.ceil(float(s["end_s"])))):
            out[t] = s.get(key) or ""
    return out


def runs_of(labels):
    segs, start = [], 0
    for t in range(1, len(labels) + 1):
        if t == len(labels) or labels[t] != labels[start]:
            segs.append((start, t, labels[start])); start = t
    return segs


def edit_score(a, b):
    a, b = [x[2] for x in a], [x[2] for x in b]
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] != b[j - 1]))
    return 100 * (1 - d[-1] / max(len(a), len(b), 1))


def seg_f1(pred, gt, thr, use_label):
    used, tp = set(), 0
    for ps, pe, pl in pred:
        best, bi = 0, None
        for i, (gs, ge, gl) in enumerate(gt):
            if i in used or (use_label and pl != gl):
                continue
            inter = max(0, min(pe, ge) - max(ps, gs)); union = max(pe, ge) - min(ps, gs)
            if union and inter / union > best:
                best, bi = inter / union, i
        if bi is not None and best >= thr:
            tp += 1; used.add(bi)
    fp, fn = len(pred) - tp, len(gt) - tp
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


def count_match(pred, k, n):
    """예측 경계를 k개로 줄인다: 양옆 구간 중 짧은 쪽이 가장 짧은 경계부터 지움(앞쪽 우선)."""
    p = sorted(pred)
    while len(p) > k:
        edges = [0.0] + p + [float(n)]
        cost = [min(edges[i + 1] - edges[i], edges[i + 2] - edges[i + 1]) for i in range(len(p))]
        p.pop(cost.index(min(cost)))
    return p


def f1(pred, gt, tol):
    tp = len(match_boundaries(pred, gt, tol))
    return tp, (2 * tp / (len(pred) + len(gt)) if pred or gt else 0.0)


def call_edges(cond_dir):
    """판독 호출(또는 정답 생성 방식의 30초 창)이 끊기는 시각."""
    cores = []
    for r in sorted(cond_dir.glob("call_*/receipt.json")):
        c = json.loads(r.read_text(encoding="utf-8")).get("core")
        if c:
            cores.append(c[0])
    for r in sorted(cond_dir.glob("win_*/accepted.json")):
        cores.append(json.loads(r.read_text(encoding="utf-8"))["core"][0])
    return sorted(cores)[1:]


def embedder():
    import torch
    from transformers import AutoModel, AutoTokenizer
    tok, model = AutoTokenizer.from_pretrained(EMB_MODEL), AutoModel.from_pretrained(EMB_MODEL).eval()
    cache = {}

    def emb(texts):
        new = [t for t in set(texts) if t not in cache]
        for i in range(0, len(new), 256):
            batch = new[i:i + 256]
            x = tok(batch, padding=True, truncation=True, return_tensors="pt")
            with torch.no_grad():
                h = model(**x).last_hidden_state
            m = x["attention_mask"].unsqueeze(-1).float()
            v = torch.nn.functional.normalize((h * m).sum(1) / m.sum(1), dim=-1)
            cache.update(zip(batch, v.tolist()))
        return [cache[t] for t in texts]
    return emb


def cos(a, b):
    return sum(x * y for x, y in zip(a, b))


def verb_obj(label):
    w = norm(label).split()
    return (w[0] if w else ""), " ".join(w[1:])


DATA = ROOT / "data/ai_training_100_20261021"
GT_DESC = {c["clip_sha256"][:12]: json.loads((DATA / c["project"]).read_text(encoding="utf-8")).get("segments", [])
           for c in json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))["clips"]}


def main():
    run = pathlib.Path(sys.argv[1]).resolve()
    emb = embedder() if "--embed" in sys.argv else None
    clips = {c["key"]: c for c in load_clips()}
    rows = []
    for rec_path in sorted(run.glob("*/*/receipt.json")):
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        cond = rec_path.parent
        clip = clips[rec["clip"]]
        n, unk = clip["n"], clip["unk"]
        segs = sorted(json.loads((cond / "segments.json").read_text(encoding="utf-8")), key=lambda s: float(s["start_s"]))
        ok = lambda t: t < n and not masked(t, unk)
        raw = [float(s["start_s"]) for s in segs[1:] if ok(float(s["start_s"]))]
        merged = [float(b["start_s"]) for a, b in zip(segs, segs[1:]) if norm(a["label"]) != norm(b["label"]) and ok(float(b["start_s"]))]
        edges = call_edges(cond)
        seam = lambda t: any(abs(t - e) <= 1 for e in edges)
        gt_all = [b for b, _ in clip["gt"]]
        gt_s = [b for b in gt_all if not seam(b)]
        pred_s = [b for b in raw if not seam(b)]
        merge_s = [b for b in merged if not seam(b)]
        cm = count_match(pred_s, len(gt_s), n)
        row = dict(clip=rec["clip"], res=rec["res"], batch=rec["batch"], selection=rec["selection"], frames=rec["frames"],
                   calls=rec["calls"], ok_calls=rec.get("ok_calls"), call_edges=len(edges),
                   gt_boundaries=len(gt_all), pred_boundaries=len(raw), gt_seam=len(gt_s), pred_seam=len(pred_s),
                   pred_merge=len(merge_s), pred_cm=len(cm))
        rng = random.Random(f"{rec['clip']}|rand")
        for tol in TOLS:
            tp, row[f"F1_{tol}"] = f1(raw, gt_all, tol)
            row[f"P{tol}"] = round(tp / len(raw), 4) if raw else 0.0
            row[f"R{tol}"] = round(tp / len(gt_all), 4) if gt_all else 0.0
            row[f"TP{tol}"] = tp
            for name, pr in (("seam", pred_s), ("merge", merge_s), ("cm", cm)):
                t2, v = f1(pr, gt_s, tol)
                row[f"F1{name}_{tol}"], row[f"TP{name}_{tol}"] = round(v, 4), t2
            rnd = [f1([rng.uniform(0, n) for _ in pred_s], gt_s, tol)[1] for _ in range(50)]
            row[f"F1rand_seam_{tol}"] = round(sum(rnd) / len(rnd), 4)
            row[f"F1_{tol}"] = round(row[f"F1_{tol}"], 4)
        # 명세서 지표: 재현율(±3·5초), 경계 평균 오차(±5초 안 짝의 |차|, 초), 판독 프레임 비율 — seam 기준
        for tol in (3, 5):
            row[f"recall_seam_{tol}"] = round(row[f"TPseam_{tol}"] / len(gt_s), 4) if gt_s else 0.0
            row[f"precision_seam_{tol}"] = round(row[f"TPseam_{tol}"] / len(pred_s), 4) if pred_s else 0.0
        errs = [abs(a - b) for a, b in match_boundaries(pred_s, gt_s, 5)]
        row["err_sum_s"], row["err_n"] = round(sum(errs), 2), len(errs)
        row["mean_err_s"] = round(sum(errs) / len(errs), 3) if errs else None
        row["frames_pct"] = round(100 * rec["frames"] / n, 1)
        gt_short = [s for s, e, _ in clip["segs"][1:] if e - s < SHORT_S and ok(s) and not seam(s)]
        hit = {r for _, r in match_boundaries(pred_s, gt_s, 3)}
        row["short_gt"], row["short_hit"] = len(gt_short), sum(s in hit for s in gt_short)
        pred_lab = per_second(segs, n)
        gt_lab = per_second([dict(start_s=s, end_s=e, label=l) for s, e, l in clip["segs"]], n)
        valid = [t for t in range(n) if gt_lab[t] and pred_lab[t]]
        row["MoF_exact"] = round(sum(norm(pred_lab[t]) == norm(gt_lab[t]) for t in valid) / len(valid), 4) if valid else 0.0
        pr_runs, gt_runs = runs_of([norm(x) for x in pred_lab]), runs_of([norm(x) for x in gt_lab])
        row["Edit"] = round(edit_score(pr_runs, gt_runs), 2)
        for thr in IOUS:
            row[f"segF1@{int(thr * 100)}_any"] = round(seg_f1(pr_runs, gt_runs, thr, False), 4)
            row[f"segF1@{int(thr * 100)}_label"] = round(seg_f1(pr_runs, gt_runs, thr, True), 4)
        if emb and valid:
            gd = per_second(GT_DESC[rec["clip"]], n, "description")  # 정답 description(project.ai.json segments)
            pd = per_second(segs, n, "description")
            perm = random.Random(f"{rec['clip']}|shuffle").sample(range(len(valid)), len(valid))
            for name, g, p in (("label", [gt_lab[t] for t in valid], [pred_lab[t] for t in valid]),
                               ("verb", [verb_obj(gt_lab[t])[0] for t in valid], [verb_obj(pred_lab[t])[0] for t in valid]),
                               ("obj", [verb_obj(gt_lab[t])[1] or "-" for t in valid], [verb_obj(pred_lab[t])[1] or "-" for t in valid]),
                               ("desc", [gd[t] or "-" for t in valid], [pd[t] or "-" for t in valid])):
                gv, pv = emb(g), emb(p)
                row[f"emb_{name}"] = round(sum(cos(a, b) for a, b in zip(gv, pv)) / len(valid), 4)
                row[f"emb_{name}_shuf"] = round(sum(cos(gv[i], pv[j]) for i, j in enumerate(perm)) / len(valid), 4)
            row["pred_desc_chars"] = round(sum(len(pd[t]) for t in valid) / len(valid), 1)
        mins = n / 60
        for k in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens"):
            row[f"{k}_per_min"] = round(rec.get(k, 0) / mins)
        row["elapsed_s"] = rec.get("elapsed_s")
        rows.append(row)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (run / "scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} rows -> {run / 'scores.csv'}")


if __name__ == "__main__":
    main()
