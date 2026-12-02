"""S15P31E109-371 1단계: EK100 사람 주석만으로 '조리대에 시선이 머무는' 3분 구간 후보를 고른다(영상·모델 없음).

규칙(영상을 보기 전에 정함):
- 대상: EPIC_100_train/validation 주석이 있는 영상. S15P31E109-369 선정 36편은 제외.
- 창: 길이 L=180초, 15초 간격으로 민다. 창 안 행위(시작이 창 안) 수 >= 4개/분.
- 조리 동작 비율 >= 0.35 (COOK 동사), 설거지 동작 비율 <= 0.15 (WASH 동사),
  시점 이동을 부르는 대상(VIEW: 냉장고·찬장·서랍·문·쓰레기통 등) 행위 <= 1개,
  주석 구간 합집합이 창의 60% 이상(주석이 빽빽해 정답이 촘촘한 곳).
- 영상마다 조건을 만족하는 창 중 조리 비율이 가장 높은 하나(같으면 VIEW 적은 것, 그다음 이른 것).
출력: candidates.json
"""
import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
EK = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_share_v1/data")
PREV = HERE.parent / "20261101_S15P31E109-369_ek100_luna_seg"
L, STEP = 180, 15
COOK = {"cut", "chop", "slice", "dice", "peel", "grate", "stir", "mix", "pour", "pour-into", "pour-onto", "flip", "fry",
        "season", "sprinkle", "add", "scoop", "squeeze", "break", "crack", "knead", "roll", "spread", "whisk", "mash",
        "toss", "scrape", "press", "sprinkle-on", "cut-into", "sieve", "beat", "stir-in", "coat", "crush", "fold",
        "flatten", "tear", "turn"}
WASH = {"rinse", "wash", "lather", "dry", "clean", "wipe", "scrub", "soak", "squeeze-out"}
VIEW = {"fridge", "cupboard", "drawer", "door", "freezer", "bin", "light", "dishwasher", "machine:washing",
        "microwave", "window", "rubbish", "bag:rubbish"}


def ts(s):
    h, m, x = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(x)


def coverage(iv, w0, w1):
    tot, cur = 0.0, None
    for s, e in sorted((max(s, w0), min(e, w1)) for s, e in iv):
        if cur and s <= cur[1]:
            cur[1] = max(cur[1], e)
        else:
            if cur:
                tot += cur[1] - cur[0]
            cur = [s, e]
    return tot + (cur[1] - cur[0] if cur else 0)


def main():
    used = set()
    for p in PREV.glob("selection_*.json"):
        used |= set(json.loads(p.read_text(encoding="utf-8")).get("videos", []))
    acts = {}
    for split in ("train", "validation"):
        for r in csv.DictReader((EK / f"EPIC_100_{split}.csv").open(encoding="utf-8")):
            acts.setdefault(r["video_id"], []).append((ts(r["start_timestamp"]), ts(r["stop_timestamp"]), r["verb"], r["noun"], split))
    out = []
    for v, a in sorted(acts.items()):
        if v in used:
            continue
        a.sort()
        best = None
        for w0 in range(0, int(a[-1][1]) - L, STEP):
            ins = [x for x in a if w0 <= x[0] < w0 + L]
            if len(ins) < L / 60 * 4:
                continue
            cook = sum(x[2] in COOK for x in ins) / len(ins)
            wash = sum(x[2] in WASH for x in ins) / len(ins)
            view = sum(x[3] in VIEW or x[3].split(":")[0] in VIEW for x in ins)
            cov = coverage([(x[0], x[1]) for x in ins], w0, w0 + L) / L
            if cook >= 0.35 and wash <= 0.15 and view <= 1 and cov >= 0.6:
                key = (-cook, view, w0)
                if best is None or key < best[0]:
                    best = (key, dict(video_id=v, split=ins[0][4], start_s=w0, dur_s=L, n_actions=len(ins),
                                      cook=round(cook, 3), wash=round(wash, 3), view=view, coverage=round(cov, 3)))
        if best:
            out.append(best[1])
    doc = dict(rule=__doc__.strip().splitlines()[2:9], excluded=sorted(used), windows=out)
    (HERE / "candidates.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out), "windows,", len({w["video_id"].split("_")[0] for w in out}), "participants", file=sys.stderr)


if __name__ == "__main__":
    main()
