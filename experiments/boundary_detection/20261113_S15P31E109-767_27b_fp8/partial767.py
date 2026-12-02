"""중간 집계(판정용 아님): 8비트 1초 답이 23편이 안 될 때, 끝난 편만 양자화 전(759) 같은 편과 견준다. 재료는 score_ing.py, 동사는 731 score_verb.py 함수 그대로.
python partial767.py <8비트 답 폴더>   → 화면 표(마크다운)"""
import json, pathlib, statistics as st, sys
ME = pathlib.Path(__file__).resolve().parent
src = pathlib.Path(sys.argv[1]); sys.argv = [sys.argv[0]]
import score_ing as S  # noqa: E402
sys.path.insert(0, str(ME.parent / "20261113_S15P31E109-731_27b_grouping")); import score_verb as V  # noqa: E402
b = S.ld(ME.parent / "20261113_S15P31E109-759_27b_interval_1s/runs/20261113_run1/out/out_1s/seq")
f = {k: v for k, v in S.ld(src).items() if not k.endswith("_phase") and not k.startswith("_")}
Tb, Tf = S.NS["tally"](S.names(b)), S.NS["tally"](S.names(f))
vb, vf = V.tally({k: b[k] for k in f}), V.tally(f)
print("| 영상 | 재료 맞은 초 양자화 전 → 8비트 | 동사 맞음 | 영상 1분당 처리 초 | 판독 끝남 | 판독 입력/출력 토큰 |\n|---|---|---|---|---|---|")
for v in sorted(f):
    x = f[v]; m = [c["meta"] for c in x["calls"] if c["stage"] == "read"][0]
    print(f"| {v} | {Tb[v][0]/Tb[v][1]:.3f} → {Tf[v][0]/Tf[v][1]:.3f} | {V.rate(vb,[v],0):.3f} → {V.rate(vf,[v],0):.3f} | "
          f"{b[v]['timing']['total_s']/(b[v]['seconds']/60):.1f} → {x['timing']['total_s']/(x['seconds']/60):.1f} | {m.get('finish')} | {m.get('in_tokens')}/{m.get('out_tokens')} |")
for g, pre in (("3인칭", "sha256-"), ("1인칭", "P")):
    vs = [v for v in f if v.startswith(pre)]
    if not vs:
        continue
    hb = sum(Tb[v][0] for v in vs); hf = sum(Tf[v][0] for v in vs); n = sum(Tb[v][1] for v in vs)
    per = [f[v]["timing"]["total_s"] / (f[v]["seconds"] / 60) for v in vs]
    perb = [b[v]["timing"]["total_s"] / (b[v]["seconds"] / 60) for v in vs]
    print(f"\n{g} {len(vs)}편: 재료 맞은 초 {hb/n:.3f} → {hf/n:.3f} (분모 {n}초), 동사 {V.rate(vb,vs,0):.3f} → {V.rate(vf,vs,0):.3f}, "
          f"영상 1분당 처리 초 가운데 값 {st.median(perb):.1f} → {st.median(per):.1f}, 최대 {max(perb):.1f} → {max(per):.1f}, "
          f"전체 합 {sum(b[v]['timing']['total_s'] for v in vs)/sum(b[v]['seconds']/60 for v in vs):.1f} → {sum(f[v]['timing']['total_s'] for v in vs)/sum(f[v]['seconds']/60 for v in vs):.1f}")
