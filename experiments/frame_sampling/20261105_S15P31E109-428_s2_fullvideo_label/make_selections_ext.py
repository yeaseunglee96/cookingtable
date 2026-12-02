"""S15P31E109-428 추가 실험(사전 등록 13절)의 보낼 초를 정한다(모델 호출 0).
1단계: U5·U6·U8·U10(k초마다 + 마지막 초)
2단계(k* 결정 뒤): S1_r{4,8}_m0_{k*}(S1 지점 그 초 + k*초마다) · S1_r{4,8}_m0_mid(S1 지점 그 초 + 이웃 지점 사이 중간점) · 각각 같은 장수 일정 간격 UC_…
실행: python make_selections_ext.py 1   /   python make_selections_ext.py 2 <k*>
"""
import json
import pathlib
import sys

from coverage import _c399 as K, load

HERE = pathlib.Path(__file__).resolve().parent


def conds(c, stage, k):
    n = c["n"]
    if stage == 1:
        for s in (5, 6, 8, 10):
            yield f"U{s}", set(range(0, n, s)) | {n - 1}
        return
    for r in ("4", "8"):
        for tag, safe in ((str(k), K.safety(str(k), c["s1"][r], n)), ("mid", K.safety("mid", c["s1"][r], n))):
            s = K.around(c["s1"][r], 0, n) | safe
            yield f"S1_r{r}_m0_{tag}", s
            yield f"UC_r{r}_m0_{tag}", K.uniform(n, len(s))


def main():
    stage = int(sys.argv[1])
    k = int(sys.argv[2]) if stage == 2 else None
    out = {}
    for c in load():
        if c["part"] != "test":
            continue
        n_frames = len(list((HERE / "cache" / c["key"] / "480p" / "frames").glob("*.jpg"))) or c["n"]
        c = dict(c, n=min(c["n"], n_frames))
        for name, sec in conds(c, stage, k):
            out.setdefault(name, {})[c["key"]] = sorted(sec)
    d = HERE / "selections" / "test"
    for name, sel in out.items():
        (d / f"{name}.json").write_text(json.dumps(sel), encoding="utf-8")
    print(" ".join(out))


if __name__ == "__main__":
    main()
