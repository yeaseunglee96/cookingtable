"""T4 교사·분할 감사 (S15P31E109-494). 모델 호출 없음. 결과: t4/split_lock.json, t4/teacher_audit.json

1. 원본 그룹: AI100 129클립을 source_key로 묶고, 근접 중복(3초 프레임 dHash 64비트, 해밍 거리 ≤ 6인 프레임이
   어느 쪽 클립 프레임의 30% 이상)인 클립 쌍도 같은 그룹으로 합친다.
2. 분할 잠금(그룹 단위, 위에서부터 우선):
   - final: day3 검증 풀 15클립이 든 그룹. 학습·체크포인트 고르기에 쓰지 않는다.
   - human_check: 사람 검수 Dataset(16편)과 같은 유튜브 원본이며 원본 시간 구간이 겹치는 그룹. 교사 대조에만 쓰고 학습에서 뺀다.
   - dev: 개발10, day5·day6·day7 표본, F5 시험 20클립이 든 그룹(이미 평가에 노출됨). 학생 개발 평가(T3·T5)용.
   - train: 나머지. W4A16 보정 8편·408 선택 목록은 판독 평가에 쓰지 않았으므로 train에 둔다.
3. 교사(Luna 1초, 370 v4f) 감사: 초 누락, 빈 verb, verb none인데 object 있음, 1초짜리 깜빡임(앞뒤가 같고 가운데만 다름).
   학생 목표 변환 규칙과 보류 규칙을 함께 적는다(학생이 보는 3초 시각에만 붙임).
4. 사람 검수 대조: human_check 구간에서 사람 구간 경계와 Luna 듬성 경계(by_d 2)를 ±5초로 맞춰 본다.

  python day8_gates/t4_split_teacher_audit.py
"""
import csv, glob, json, os, pathlib, re, sys
import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parent
WS = pathlib.Path("C:/Users/SSAFY/Desktop/robotable_hj_workspace")
REPO = WS / "S15P31E109-435-vlm"
sys.path.insert(0, str(D / "day4_e2e"))
import fine as F  # noqa: E402
FR = WS / "shared-data/ai100/frames_1fps_640"
TEACH = REPO / "experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/runs/ai100_b120w448_v4f"
OUT = HERE / "t4"


def dhash(p):
    im = Image.open(p).convert("L").resize((9, 8), Image.BILINEAR)
    a = np.asarray(im, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def yt(u):
    m = re.search(r"(?:v=|youtu\.be/|youtube:)([\w-]{11})", u or "")
    return m.group(1) if m else None


def main():
    OUT.mkdir(exist_ok=True)
    man = json.loads((REPO / "data/ai_training_100_20261021/manifest.json").read_text(encoding="utf-8"))["clips"]
    clips = {"ai100-" + c["clip_sha256"][:12]: c for c in man}
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    ids = sorted(clips)
    # 1. 근접 중복
    cache = OUT / "dhash_3s.json"   # 다시 돌릴 때 프레임을 또 읽지 않도록 저장(해시만, 이미지 아님)
    if cache.exists():
        H = {v: np.array(x, dtype=np.uint64) for v, x in json.loads(cache.read_text()).items()}
    else:
        H = {}
        for v in ids:
            fs = sorted(glob.glob(str(FR / v / "*.jpg")))
            H[v] = np.array([dhash(f) for f in fs if int(pathlib.Path(f).stem) % 3 == 0], dtype=np.uint64)
        cache.write_text(json.dumps({v: [int(x) for x in a] for v, a in H.items()}))
    def frac(a, b):
        x = a[:, None] ^ b[None, :]
        pc = np.zeros(x.shape, dtype=np.uint8)
        for s in range(0, 64, 8):
            pc += np.unpackbits(((x >> np.uint64(s)) & np.uint64(255)).astype(np.uint8)[..., None], axis=-1).sum(-1).astype(np.uint8)
        d = pc.min(1)
        return float((d <= 6).mean())
    parent = {v: v for v in ids}
    def find(v):
        while parent[v] != v:
            parent[v] = parent[parent[v]]; v = parent[v]
        return v
    def union(a, b):
        parent[find(a)] = find(b)
    by_src = {}
    for v in ids:
        by_src.setdefault(clips[v]["source_key"], []).append(v)
    for vs in by_src.values():
        for v in vs[1:]:
            union(vs[0], v)
    near = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if clips[a]["source_key"] == clips[b]["source_key"] or len(H[a]) == 0 or len(H[b]) == 0:
                continue
            f = max(frac(H[a], H[b]), frac(H[b], H[a]))
            if f >= 0.3:
                near.append(dict(a=a, b=b, frac=round(f, 3))); union(a, b)
    groups = {}
    for v in ids:
        groups.setdefault(find(v), []).append(v)
    # 2. 분할
    pool = set(json.loads((D / "day3_pool/selection_pool.json").read_text(encoding="utf-8"))["videos"])
    dev10 = set(json.loads((D / "selection_dev10.json").read_text())["videos"])
    samp = set()
    for p in ("day5_prompt/sample48.json", "day6_overlap/sample48.json", "day7_overlap_id/sample_new.json"):
        samp |= {w["clip"] for w in json.loads((D / p).read_text(encoding="utf-8"))["windows"]}
    f5test = set(json.loads((F.F5 / "split.json").read_text(encoding="utf-8"))["test"])
    hum = list(csv.DictReader(open(REPO / "Dataset/manifest.csv", encoding="utf-8")))
    human_hits = []
    for v in ids:
        c = clips[v]; k = yt(c["source_key"])
        keep = c["original_keep"]; lo, hi = json.loads(keep) if isinstance(keep, str) else keep
        for h in hum:
            if yt(h["source_url"]) == k and k:
                hs, he = float(h["source_start_s"] or 0), float(h["source_end_s"] or 0)
                ov = min(hi, he) - max(lo, hs)
                if ov > 0:
                    human_hits.append(dict(clip=v, video_id=h["video_id"], annotator=h["annotator"], status=h["annotation_status"],
                                           overlap_s=round(ov, 1), ai_keep=[lo, hi], human_src=[hs, he], annotation=h["annotation_path"]))
    hum_clips = {x["clip"] for x in human_hits}
    split = {}
    for g, vs in groups.items():
        s = set(vs)
        tag = "final" if s & pool else "human_check" if s & hum_clips else "dev" if s & (dev10 | samp | f5test) else "train"
        for v in vs:
            split[v] = tag
    cnt = {t: sorted(v for v in ids if split[v] == t) for t in ("train", "dev", "final", "human_check")}
    secs = {t: int(sum(refs[v]["n"] for v in vs if v in refs)) for t, vs in cnt.items()}
    lock = dict(rule=__doc__.split("2. 분할 잠금")[1].split("3. 교사")[0].strip(), near_duplicate_pairs=near,
                groups=len(groups), counts={t: len(v) for t, v in cnt.items()}, seconds=secs, split=cnt,
                human_overlap=human_hits)
    (OUT / "split_lock.json").write_text(json.dumps(lock, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    # 3. 교사 감사
    agg = dict(clips=0, seconds=0, missing_s=0, empty_verb=0, none_with_object=0, flicker_1s=0, student_frames=0, student_held=0)
    per = {}
    for v in ids:
        p = TEACH / v / "labels.json"
        if not p.exists():
            per[v] = "labels.json 없음"; continue
        L = json.loads(p.read_text(encoding="utf-8")); byt = {int(r["t"]): r for r in L}
        n = refs.get(v, {}).get("n", max(byt) + 1)
        miss = [t for t in range(n) if t not in byt]
        k = lambda t: F.key(byt[t]) if t in byt else None
        ev = sum(1 for r in L if not str(r.get("verb", "")).strip())
        nwo = sum(1 for r in L if str(r.get("verb", "")).strip().lower() == "none" and str(r.get("object", "")).strip())
        fl = {t for t in range(1, n - 1) if k(t - 1) is not None and k(t - 1) == k(t + 1) and k(t) != k(t - 1)}
        held = [t for t in range(0, n, 3) if t not in byt or t in fl or not str(byt[t].get("verb", "")).strip()]
        agg["clips"] += 1; agg["seconds"] += n; agg["missing_s"] += len(miss); agg["empty_verb"] += ev
        agg["none_with_object"] += nwo; agg["flicker_1s"] += len(fl); agg["student_frames"] += len(range(0, n, 3)); agg["student_held"] += len(held)
        per[v] = dict(n=n, missing=len(miss), empty_verb=ev, none_with_object=nwo, flicker=len(fl), held=len(held))
    # 4. 사람 대조
    cmp = []
    for x in human_hits:
        rows = list(csv.DictReader(open(REPO / x["annotation"], encoding="utf-8")))
        off = x["ai_keep"][0] - x["human_src"][0]   # 사람 영상 시각 = 원본 시각 − human_src[0]; AI 클립 시각 = 원본 − ai_keep[0]
        hb = sorted({round(float(r["start_s"]) - off, 1) for r in rows} | {round(float(r["end_s"]) - off, 1) for r in rows})
        n = refs[x["clip"]]["n"]
        hb = [b for b in hb if 1 < b < n - 1]
        lb = [b for b in refs[x["clip"]]["by_d"]["2"]]
        m = F.L.match(lb, hb, 5.0)
        P, R, F1 = F.prf(m, len(lb), len(hb))
        cmp.append(dict(clip=x["clip"], annotator=x["annotator"], human_bounds=len(hb), luna_coarse=len(lb), f1_5s=F1, precision=P, recall=R))
    teacher = dict(rule=dict(
        target="학생 목표는 3초 시각 t(0,3,6,…)에만 붙인다. verb·object는 Luna 라벨 그대로(소문자·공백 정리). "
               "verb가 none이면 verb='', object='', visibility='not_visible'. 그 밖은 visibility='observed'. state=''(교사에 state 칸이 없다).",
        hold="t에서 교사 초가 없거나, verb가 비었거나, 1초 깜빡임이면 그 사진은 학습 손실에서 뺀다(행은 남기고 가중치 0)."),
        totals=agg, held_ratio=round(agg["student_held"] / max(agg["student_frames"], 1), 4), per_clip=per, human_compare=cmp)
    (OUT / "teacher_audit.json").write_text(json.dumps(teacher, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(dict(groups=len(groups), near=near, counts=lock["counts"], seconds=secs, human=len(human_hits),
                          teacher=agg, held_ratio=teacher["held_ratio"], human_compare=cmp), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
