"""Pod 입력 만들기 (S15P31E109-494). T4 잠금 뒤, Pod 전에 실행. 모델 호출 없음.

- frames_manifest_dev.json: dev 분할 클립의 초 수(F5 참조 n).
- t6_examples.json: train 분할 클립을 sha256("435-t6|clip") 순으로 보며, 24초 격자 창(시작 0·24·48…) 가운데
  보류 프레임이 없고 verb가 none이 아닌 사진이 4장 이상인 첫 창을 클립마다 하나씩, 첫 4클립. 목표는 t6_train_wiring.target_rows 규칙(교사 Luna 1초 라벨, 학생 시각에만).
- 프레임 묶음(scratchpad/day8_frames.tar): dev 클립 + T6 클립의 3초 프레임(640px 원본 그대로).
"""
import hashlib, json, os, pathlib, sys, tarfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
WS = pathlib.Path("C:/Users/SSAFY/Desktop/robotable_hj_workspace")
REPO = WS / "S15P31E109-435-vlm"
FR = WS / "shared-data/ai100/frames_1fps_640"
TEACH = REPO / "experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/runs/ai100_b120w448_v4f"
SCR = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None


def main():
    sys.path.insert(0, str(HERE.parent / "day4_e2e"))
    import fine as F
    from t6_train_wiring import target_rows
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    lock = json.loads((HERE / "t4/split_lock.json").read_text(encoding="utf-8"))
    dev = [v for v in lock["split"]["dev"] if v in refs]   # F5 참조가 없는 클립(F5가 시험 원본과 겹쳐 뺀 것)은 평가하지 않는다
    no_ref = sorted(set(lock["split"]["dev"]) - set(dev))
    json.dump({"clips": {v: {"seconds": refs[v]["n"]} for v in dev}, "dev_without_ref_not_evaluated": no_ref},
              open(HERE / "frames_manifest_dev.json", "w", encoding="utf-8"), indent=1)
    exs = []
    for v in sorted(lock["split"]["train"], key=lambda v: hashlib.sha256(f"435-t6|{v}".encode()).hexdigest()):
        L = {int(r["t"]): r for r in json.loads((TEACH / v / "labels.json").read_text(encoding="utf-8"))}
        n = max(L) + 1
        k = lambda t: F.key(L[t]) if t in L else None
        for s0 in range(0, n - 24 + 1, 24):
            ts = list(range(s0, s0 + 24, 3))
            if any(t not in L or not str(L[t].get("verb", "")).strip() for t in ts):
                continue
            if any(t > 0 and k(t - 1) is not None and k(t - 1) == k(t + 1) and k(t) != k(t - 1) for t in ts):
                continue
            if sum(str(L[t]["verb"]).strip().lower() != "none" for t in ts) < 4:
                continue
            exs.append(dict(clip=v, ts=ts, target=target_rows(L, ts)))
            break
        if len(exs) == 4:
            break
    json.dump(dict(rule=__doc__.split("- t6_examples.json:")[1].split("- 프레임")[0].strip(), examples=exs),
              open(HERE / "t6_examples.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    secs = sum(refs[v]["n"] for v in dev)
    print("dev", len(dev), "클립", round(secs / 60, 1), "분 / T6 예제", [e["clip"] for e in exs])
    if SCR:
        with tarfile.open(SCR, "w") as tf:
            have = set(json.loads((HERE.parent / "selection_dev10.json").read_text())["videos"]) | set(json.loads((HERE.parent / "day6_overlap/frames_manifest_ov.json").read_text())["clips"])
            for v in [x for x in dev + [e["clip"] for e in exs] if x not in have]:   # 개발10·day6 프레임은 볼륨에 이미 있다
                for t in range(0, refs[v]["n"] if v in refs else len(os.listdir(FR / v)), 3):
                    p = FR / v / f"{t:05d}.jpg"
                    tf.add(p, arcname=f"day8_frames/{v}/{t:05d}.jpg")
        print("tar", os.path.getsize(SCR))


if __name__ == "__main__":
    main()
