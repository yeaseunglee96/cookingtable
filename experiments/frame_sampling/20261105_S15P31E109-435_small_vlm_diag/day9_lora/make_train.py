"""LoRA 학습 자료 만들기 (S15P31E109-494, day9 preregistration.md). 학습 전에 실행. 모델 호출 없음.

- train_windows.json: day8 T4가 잠근 train 36편의 24초 격자 창(시작 0·24·…, 시작+24 ≤ 길이) 전부.
  사진 8장(3초 간격)마다 교사(Luna 1초, 370 v4f) 목표 행과 보류 여부(hold)를 붙인다.
  목표 변환(day9 규칙, T4 규칙에서 바꿈): verb none → verb "none", object "", visibility "not_visible".
  그 밖은 verb·object 소문자·공백 정리, visibility "observed". state는 비운다(교사에 칸이 없음).
  보류: 그 초가 없거나 verb가 비었거나 1초 깜빡임(앞뒤 초 라벨이 같고 가운데만 다름).
- frames_manifest_final.json: final 18편의 초 수.
- 프레임 묶음(인자로 경로를 주면): train·final 클립의 3초 프레임(640px 원본 그대로).
"""
import json, os, pathlib, re, sys, tarfile

HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parent
sys.path.insert(0, str(D / "day4_e2e"))
import fine as F  # noqa: E402
WS = pathlib.Path("C:/Users/SSAFY/Desktop/robotable_hj_workspace")
FR = WS / "shared-data/ai100/frames_1fps_640"
TEACH = WS / "S15P31E109-435-vlm/experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/runs/ai100_b120w448_v4f"


def norm(x):
    return re.sub(r"\s+", " ", str(x or "").strip().lower())


def row(r, i):
    verb, obj = norm(r.get("verb")), norm(r.get("object"))
    if verb == "none":
        return {"id": i + 1, "verb": "none", "object": "", "state": "", "visibility": "not_visible"}
    return {"id": i + 1, "verb": verb, "object": obj, "state": "", "visibility": "observed"}


def main():
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    split = json.loads((D / "day8_gates/t4/split_lock.json").read_text(encoding="utf-8"))["split"]
    wins = []; held = frames = 0
    for v in split["train"]:
        L = {int(r["t"]): r for r in json.loads((TEACH / v / "labels.json").read_text(encoding="utf-8"))}
        n = refs[v]["n"]
        k = lambda t: F.key(L[t]) if t in L else None
        for s in range(0, n - 24 + 1, 24):
            ts = list(range(s, s + 24, 3))
            tg, hd = [], []
            for i, t in enumerate(ts):
                h = t not in L or not norm(L[t].get("verb")) or (0 < t < n - 1 and k(t - 1) is not None and k(t - 1) == k(t + 1) and k(t) != k(t - 1))
                tg.append(row(L.get(t, {"verb": "none"}), i)); hd.append(bool(h))
            wins.append(dict(clip=v, ts=ts, target=tg, hold=hd))
            held += sum(hd); frames += len(hd)
    json.dump(dict(rule=__doc__.strip(), windows=wins, held_frames=held, frames=frames),
              open(HERE / "train_windows.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"clips": {v: {"seconds": refs[v]["n"]} for v in split["final"]}},
              open(HERE / "frames_manifest_final.json", "w", encoding="utf-8"), indent=1)
    print("train 창", len(wins), "사진", frames, "보류", held, "final", len(split["final"]), "편", sum(refs[v]["n"] for v in split["final"]) // 60, "분")
    if len(sys.argv) > 1:
        with tarfile.open(sys.argv[1], "w") as tf:
            for v in split["train"] + split["final"]:
                for t in range(0, refs[v]["n"], 3):
                    tf.add(FR / v / f"{t:05d}.jpg", arcname=f"day9_frames/{v}/{t:05d}.jpg")
        print("tar", os.path.getsize(sys.argv[1]))


if __name__ == "__main__":
    main()
