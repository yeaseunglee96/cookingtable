"""v2: 작업 영역을 9:16으로 잘라 확대한 대표 장면 vs 원본 장면 (S15P31E109-409). 정의는 preregistration.md의 v2 절.

  python crop.py boxes                → runs/v2/boxes.json   (작업 영역 상자, 호출 없음)
  python crop.py run [클립 ...]       장면을 만들고 Luna로 판정 → runs/v2/<클립>/result.json
  python crop.py score                → runs/v2/results.json

단계·시각(pos60, read)은 v1(keyframe.py)과 같다. 장면은 두 조건 모두 원본 영상(video.mp4)의 같은 순간에서 만든다.
  orig      전체 화면을 448×252로 줄인 것 (v1과 같은 크기)
  crop      클립 작업 영역의 9:16 창을 252×448로 (픽셀 수가 orig와 같다)
  crop_step 그 단계 동안의 작업 영역 9:16 창 (단계가 8초 미만이면 crop과 같은 창)
"""
from __future__ import annotations

import json
import os
import pathlib
import random
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

import keyframe as K

L = K.L
OUT = K.HERE / "runs" / "v2"
CACHE = L.WS / "shared-data/keyframe409_v2_frames"  # 장면 이미지(저장소 밖)
CLIPS = L.WS / "S15P31E109/data/ai_training_100_20261021/clips"
CONDS = ("orig", "crop", "crop_step")
TIMES = ("pos60", "read")
HEIGHTS = (0.5, 0.625, 0.75, 0.875, 1.0)  # 창 높이 후보(화면 높이 비율). 작은 것부터
MASS = 0.5  # 창이 움직임 질량의 이 비율 이상을 담으면 그 높이를 쓴다
STEP_MIN = 8
DIFF = 25
OW, OH = 448, 252


def video(v):
    return next(CLIPS.glob(v.removeprefix("ai100-") + "*")) / "video.mp4"


def motion_map(v, s=None, e=None):
    """1fps 640px 프레임의 이웃 차이(> 25)가 난 횟수 지도. s·e를 주면 그 초 범위만."""
    fs = sorted((L.FRAMES / v).glob("*.jpg"))
    if s is not None:
        fs = [f for f in fs if s <= int(f.stem) < e]
    step = max(1, len(fs) // 600)
    prev, acc = None, None
    for f in fs[::step]:
        g = np.asarray(Image.open(f).convert("L"), dtype=np.int16)
        if prev is not None:
            m = (np.abs(g - prev) > DIFF).astype(np.float32)
            acc = m if acc is None else acc + m
        prev = g
    return acc, prev.shape


def best_window(acc, shape):
    """움직임 질량을 MASS 이상 담는 가장 작은 9:16 창(화면 비율 좌표 x0,y0,x1,y1). 질량이 없으면 가운데 전체 높이."""
    H, W = shape
    if acc is None or acc.sum() == 0:
        w = H * 9 / 16
        return [(W - w) / 2 / W, 0.0, (W + w) / 2 / W, 1.0], 0.0, 1.0
    ii = np.pad(acc, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    tot = acc.sum()
    for hr in HEIGHTS:
        h = int(round(H * hr)); w = min(W, int(round(h * 9 / 16)))
        win = ii[h:, w:] - ii[:-h, w:] - ii[h:, :-w] + ii[:-h, :-w]
        y, x = np.unravel_index(np.argmax(win), win.shape)
        frac = float(win[y, x] / tot)
        if frac >= MASS or hr == HEIGHTS[-1]:
            return [x / W, y / H, (x + w) / W, (y + h) / H], frac, hr


def boxes():
    out = {}
    for v in K.VIDS:
        acc, shp = motion_map(v)
        box, frac, hr = best_window(acc, shp)
        steps = {}
        for r in K.candidates(v):
            if r["end"] - r["start"] >= STEP_MIN:
                a2, s2 = motion_map(v, r["start"], r["end"])
                b2, f2, h2 = best_window(a2, s2)
                steps[str(r["step"])] = dict(box=[round(x, 4) for x in b2], mass=round(f2, 3), height=h2)
        out[v] = dict(box=[round(x, 4) for x in box], mass=round(frac, 3), height=hr, steps=steps)
        print(v, out[v]["box"], out[v]["mass"], hr, len(steps), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "boxes.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")


def make_images(v, rows, bx):
    """필요한 (시각, 조건) 장면을 영상에서 만들어 캐시에 저장. 반환 {(step, t, cond): path}."""
    import cv2
    need = {}
    for r in rows:
        sb = bx["steps"].get(str(r["step"]), {}).get("box", bx["box"])
        for m in TIMES:
            t = r["t"][m]
            need.setdefault(t, {})["orig"] = None
            need[t]["crop"] = tuple(bx["box"])
            need[t][f"crop_step{r['step']}"] = tuple(sb)
    cap = None
    paths = {}
    for t in sorted(need):
        for key in need[t]:
            paths[(t, key)] = CACHE / v / f"{t:05d}_{key}.jpg"
        for key, box in need[t].items():
            if paths[(t, key)].exists():
                continue
            if cap is None:
                cap = cv2.VideoCapture(str(video(v)))
            cap.set(cv2.CAP_PROP_POS_MSEC, (t + 0.5) * 1000.0)  # 1fps 프레임 n번 ≈ 영상 n+0.5초(실측)
            ok, f = cap.read()
            if not ok:
                raise RuntimeError(f"{v} {t}초 프레임을 못 읽음")
            im = Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
            for k2, b2 in need[t].items():
                q2 = CACHE / v / f"{t:05d}_{k2}.jpg"
                q2.parent.mkdir(parents=True, exist_ok=True)
                if b2 is None:
                    im.resize((OW, OH), Image.LANCZOS).save(q2, quality=85)
                else:
                    W, H = im.size
                    c = im.crop((round(b2[0] * W), round(b2[1] * H), round(b2[2] * W), round(b2[3] * H)))
                    c.resize((OH, OW), Image.LANCZOS).save(q2, quality=85)
            break
    if cap is not None:
        cap.release()
    return paths


def run_clip(v):
    out = OUT / v
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    bx = json.loads((OUT / "boxes.json").read_text(encoding="utf-8"))[v]
    rows = K.candidates(v)
    paths = make_images(v, rows, bx)

    def key(r, c, t):
        return "orig" if c == "orig" else "crop" if c == "crop" else f"crop_step{r['step']}"

    items = sorted({(r["step"], r["t"][m], key(r, c, r["t"][m])) for r in rows for m in TIMES for c in CONDS})
    items = [it for it in items if not (it[2].startswith("crop_step") and paths[(it[1], it[2])].read_bytes() == paths[(it[1], "crop")].read_bytes())]
    rng = random.Random(f"409v2|{v}")
    rng.shuffle(items)  # 조건 이름을 숨기고 순서를 섞는다
    names = {r["step"]: r["name"] for r in rows}
    judged, recs = {}, []
    for g in range(0, len(items), K.PER_CALL):
        part = items[g:g + K.PER_CALL]
        lay = [f'Image {k + 1}: step "{names[sp]}"' for k, (sp, _, _) in enumerate(part)]
        imgs = [paths[(t, kk)] for _, t, kk in part]
        value = None
        for attempt in range(2):
            value, rec = L.ask(out / f"call{g // K.PER_CALL:02d}_try{attempt}", K.PROMPT.replace("{LAYOUT}", "\n".join(lay)), imgs)
            recs.append(rec)
            if isinstance(value, dict) and isinstance(value.get("photos"), list):
                break
        for r in (value or {}).get("photos", []) if isinstance(value, dict) else []:
            if isinstance(r, dict) and isinstance(r.get("id"), (int, float)) and 1 <= int(r["id"]) <= len(part):
                sp, t, kk = part[int(r["id"]) - 1]
                judged[f"{sp}|{t}|{kk}"] = dict(shows=r.get("shows"), hands=r.get("hands"))
    for r in rows:
        r["judge"] = {}
        for m in TIMES:
            t = r["t"][m]
            jc = judged.get(f'{r["step"]}|{t}|crop')
            js = judged.get(f'{r["step"]}|{t}|crop_step{r["step"]}', jc)  # 창이 같아 안 보낸 것은 crop 판정을 쓴다
            r["judge"][m] = dict(orig=judged.get(f'{r["step"]}|{t}|orig'), crop=jc, crop_step=js)
    res = dict(clip=v, box=bx, steps=rows, images=len(items), calls=recs)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(v, f"단계 {len(rows)} 장면 {len(items)} 판정 {len(judged)} 호출 {len(recs)}", flush=True)
    return res


def score():
    sys.stdout.reconfigure(encoding="utf-8")
    res = {v: json.loads((OUT / v / "result.json").read_text(encoding="utf-8")) for v in K.VIDS}
    f = {"yes": lambda j: j["shows"] == "yes", "yes_or_partial": lambda j: j["shows"] in ("yes", "partial"), "hands": lambda j: j["hands"] is True}

    def ok(s):
        return all(s["judge"][m][c] for m in TIMES for c in CONDS)

    def rate(m, c, metric, vs):
        xs = [f[metric](s["judge"][m][c]) for v in vs for s in res[v]["steps"] if ok(s)]
        return float(np.mean(xs)) if xs else float("nan"), len(xs)

    table = {m: {c: {metric: dict(zip(("rate", "n"), rate(m, c, metric, K.VIDS))) for metric in f} for c in CONDS} for m in TIMES}
    rng = np.random.default_rng(20261104)
    vids = [v for v in K.VIDS if res[v]["steps"]]

    def boot(a, b, metric, B=2000):
        d = lambda vs: rate(*a, metric, vs)[0] - rate(*b, metric, vs)[0]
        bs = [d([vids[i] for i in rng.integers(0, len(vids), len(vids))]) for _ in range(B)]
        return dict(v=round(d(vids), 4), ci=[round(x, 4) for x in np.nanpercentile(bs, [2.5, 97.5])])

    diffs = {"주: crop − orig @pos60 | yes 비율": boot(("pos60", "crop"), ("pos60", "orig"), "yes")}
    for metric in ("yes_or_partial", "hands"):
        diffs[f"crop − orig @pos60 | {metric}"] = boot(("pos60", "crop"), ("pos60", "orig"), metric)
    diffs["crop − orig @read | yes 비율"] = boot(("read", "crop"), ("read", "orig"), "yes")
    diffs["crop_step − orig @pos60 | yes 비율"] = boot(("pos60", "crop_step"), ("pos60", "orig"), "yes")
    diffs["crop_step − crop @pos60 | yes 비율"] = boot(("pos60", "crop_step"), ("pos60", "crop"), "yes")
    diffs["read+crop − pos60+orig | yes 비율"] = boot(("read", "crop"), ("pos60", "orig"), "yes")
    order = {"yes": 2, "partial": 1, "no": 0}
    pairs = Counter()
    for v in K.VIDS:
        for s in res[v]["steps"]:
            if ok(s):
                a, b = s["judge"]["pos60"]["orig"]["shows"], s["judge"]["pos60"]["crop"]["shows"]
                pairs[f"{a}->{b}"] += 1
    # 상자 크기와 효과: 창 높이별 crop − orig @pos60 yes
    by_h = {}
    for hr in HEIGHTS:
        vs = [v for v in vids if res[v]["box"]["height"] == hr]
        if vs:
            by_h[str(hr)] = dict(clips=len(vs), orig=round(rate("pos60", "orig", "yes", vs)[0], 3), crop=round(rate("pos60", "crop", "yes", vs)[0], 3),
                                 n=rate("pos60", "orig", "yes", vs)[1])
    # v1과 같은 시각의 원본 판정 일치(같은 장면을 다시 판정한 셈. 판정 흔들림의 기준선)
    v1 = {v: json.loads((K.OUT / v / "result.json").read_text(encoding="utf-8")) for v in K.VIDS}
    agree, n1 = 0, 0
    for v in K.VIDS:
        old = {s["step"]: s for s in v1[v]["steps"]}
        for s in res[v]["steps"]:
            j1, j2 = (old[s["step"]]["judge"].get("pos60") or {}), (s["judge"]["pos60"]["orig"] or {})
            if j1.get("shows") and j2.get("shows"):
                n1 += 1; agree += j1["shows"] == j2["shows"]
    cs = [c for v in K.VIDS for c in res[v]["calls"]]
    cost = dict(calls=len(cs), images=sum(res[v]["images"] for v in K.VIDS), wait_s=round(sum(c["elapsed_s"] for c in cs), 1),
                inp=sum(((c.get("usage") or {}).get("input_tokens") or 0) for c in cs), out=sum(((c.get("usage") or {}).get("output_tokens") or 0) for c in cs))
    out = dict(clips=len(K.VIDS), steps=sum(len(res[v]["steps"]) for v in K.VIDS), steps_scored=sum(ok(s) for v in K.VIDS for s in res[v]["steps"]),
               table=table, diffs=diffs, pos60_orig_to_crop=dict(pairs), by_box_height=by_h,
               v1_v2_orig_pos60_agreement=dict(agree=agree, n=n1, rate=round(agree / max(1, n1), 3)), cost=cost)
    (OUT / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "boxes":
        boxes()
    elif sys.argv[1] == "run":
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "6"))) as pool:
            list(pool.map(run_clip, sys.argv[2:] or K.VIDS))
    elif sys.argv[1] == "score":
        score()
