"""S15P31E109-428: 조건별로 보낼 초를 정한다(모델 호출 0). coverage.py의 조건 정의를 그대로 쓴다.
판독하는 22조건: U1(천장)·U2·U3·U4, S1 기준 3개(r4_m1·r4_m2·r8_m1) × 안전 프레임(없음·8초·중간점) × (S1, 같은 장수 일정 간격 UC).
실행: python make_selections.py → selections/<split>/<조건>.json ({clip12: [초...]})
"""
import json
import pathlib

from coverage import conds, load

HERE = pathlib.Path(__file__).resolve().parent
BASES = ["r4_m1", "r4_m2", "r8_m1"]
READ = ["U1", "U2", "U3", "U4"] + [f"{k}_{b}{sf}" for b in BASES for sf in ("", "_8", "_mid") for k in ("S1", "UC")]


def main():
    out = {}
    for c in load():
        n_frames = len(list((HERE / "cache" / c["key"] / "480p" / "frames").glob("*.jpg"))) or c["n"]
        c = dict(c, n=min(c["n"], n_frames))  # 임베딩 초 수와 실제 프레임 수 중 작은 쪽
        for name, sec in conds(c):
            if name in READ:
                out.setdefault(c["part"], {}).setdefault(name, {})[c["key"]] = sorted(sec)
    for split, d in out.items():
        (HERE / "selections" / split).mkdir(parents=True, exist_ok=True)
        for name, sel in d.items():
            (HERE / "selections" / split / f"{name}.json").write_text(json.dumps(sel), encoding="utf-8")
        print(split, {k: sum(map(len, v.values())) for k, v in d.items()})


if __name__ == "__main__":
    main()
