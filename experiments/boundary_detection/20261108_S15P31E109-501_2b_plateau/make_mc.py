"""대상 고르기 보조 과제 창 만들기(모델 호출 없음). 사례 1(LLaVAction)의 '헷갈리는 오답 보기'를 우리 형식으로 옮겼다.

python make_mc.py → pod/train_mc.json, pod/train_std.json
- 원본: 499 pod/train_ek_luna.json(EK100 학습 구간 Luna 1초 라벨, 3초 8장 창 826개). 시험 58편과 원본 영상 겹침 없음(499에서 검사).
- train_std.json: 원본 그대로(목표 = Luna 행 전체).
- train_mc.json: 같은 창·같은 장면에 "보기 목록에서 손이 다루는 대상을 고르라"는 지시. 보기 = 이 창의 Luna 대상 + 같은 구간(같은 주방)
  다른 창에서 나온 대상(헷갈리는 오답) + "none", 최대 8개, seed 고정 섞기. 목표 = 그 초의 Luna 대상(verb none이면 "none").
  보류 행(499 규칙)은 그대로 손실에서 뺀다.
"""
import json, pathlib, random

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent / "20261107_ek100_2b_reading" / "pod" / "train_ek_luna.json"
K = 8


def main():
    W = json.loads(SRC.read_text(encoding="utf-8"))["windows"]
    by_clip = {}
    for w in W:
        by_clip.setdefault(w["clip"], set()).update(r["object"] for r, h in zip(w["target"], w["hold"]) if not h and r["object"])
    rng = random.Random(20261108)
    mc, n_opts = [], []
    for w in W:
        own = [r["object"] for r, h in zip(w["target"], w["hold"]) if not h and r["object"]]
        own_u = list(dict.fromkeys(own))
        pool = sorted(by_clip[w["clip"]] - set(own_u)); rng.shuffle(pool)
        opts = own_u[:K - 1] + pool[:max(0, K - 1 - len(own_u))] + ["none"]
        rng.shuffle(opts)
        tgt = [{"id": r["id"], "object": (r["object"] if r["verb"] != "none" and r["object"] else "none")} for r in w["target"]]
        mc.append(dict(clip=w["clip"], ts=w["ts"], target=tgt, hold=w["hold"], every=w.get("every", 3), kind="mc", options=opts))
        n_opts.append(len(opts))
    (HERE / "pod").mkdir(exist_ok=True)
    (HERE / "pod" / "train_std.json").write_text(json.dumps(dict(windows=W), ensure_ascii=False), encoding="utf-8")
    (HERE / "pod" / "train_mc.json").write_text(json.dumps(dict(windows=mc), ensure_ascii=False), encoding="utf-8")
    st = dict(windows=len(W), clips=len(by_clip), mean_options=round(sum(n_opts) / len(n_opts), 2),
              mean_clip_vocab=round(sum(len(x) for x in by_clip.values()) / len(by_clip), 1))
    (HERE / "runs").mkdir(exist_ok=True)
    (HERE / "runs" / "mc_stats.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
    print(st)


if __name__ == "__main__":
    main()
