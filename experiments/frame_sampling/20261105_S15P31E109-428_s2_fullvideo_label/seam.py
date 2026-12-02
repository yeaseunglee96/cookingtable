"""S15P31E109-428 사후 분석: 64장 묶음 경계(이음새)에서 라벨이 끊기는가(모델 호출 0).
각 호출의 core 시작 초를 이음새로 보고, 판독 라벨이 바뀌는 비율과 그 바뀜이 정답 경계(±2초) 없이 생긴 비율을
이음새와 나머지 판독 초에서 비교한다. 실행: python score_lex 환경에서 python seam.py → runs/test/lex/seam.json
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import coverage as C  # noqa: E402
import score as SC  # noqa: E402
import score_lex as X  # noqa: E402

CONDS = ["U1", "U2", "U4", "U8", "S1_r8_m0_mid", "UC_r8_m0_mid"]


def main():
    clips = json.loads((HERE / "eval_clips.json").read_text(encoding="utf-8"))["clips"]
    L = {c["key"]: c for c in C.load(gt_test=True)}
    out = {}
    for cond in CONDS:
        a = dict(seam=0, seam_chg=0, seam_word=0, seam_spur=0, other=0, other_chg=0, other_word=0, other_spur=0)
        for k in clips:
            c, d = L[k], HERE / "runs" / "test" / k / f"480p_b64_{cond}"
            n = c["n"]
            segs = json.loads((d / "segments.json").read_text(encoding="utf-8"))
            lab = SC.filled(segs, n)[0]
            grp = [X.parse(x)[0] or x for x in lab]
            calls = sorted(d.glob("call_*/receipt.json"))
            seams = {json.loads(p.read_text(encoding="utf-8"))["seconds"][0] for p in calls[1:]}
            read = sorted(t for p in calls for t in json.loads(p.read_text(encoding="utf-8"))["seconds"] if t > 0)
            gtb = [s for s, _, _ in c["segs_l"][1:]]
            for t in read:
                key = "seam" if t in seams else "other"
                a[key] += 1
                if lab[t] != lab[t - 1]:
                    a[key + "_chg"] += 1
                    a[key + "_word"] += grp[t] == grp[t - 1]  # 라벨 글만 바뀌고 동작 묶음은 같음
                    a[key + "_spur"] += not any(abs(b - t) <= 2 for b in gtb)
        out[cond] = a
        r = lambda x, y: x / y if y else float("nan")
        print(f"{cond:14s} 이음새 {a['seam']:4d}곳: 라벨 바뀜 {r(a['seam_chg'], a['seam']):.0%} (글만 바뀜 {r(a['seam_word'], a['seam_chg']):.0%}, 정답 경계 없음 {r(a['seam_spur'], a['seam_chg']):.0%})"
              f" | 나머지 판독 초: 라벨 바뀜 {r(a['other_chg'], a['other']):.0%} (글만 {r(a['other_word'], a['other_chg']):.0%}, 정답 경계 없음 {r(a['other_spur'], a['other_chg']):.0%})")
    (HERE / "runs" / "test" / "lex" / "seam.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
