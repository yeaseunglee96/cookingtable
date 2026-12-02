"""376 마무리 계산(사후 분석). 새 Luna 호출 없음. 저장소 코드(376 브랜치 사본)를 그대로 부르고 경로만 이 PC로 바꾼다."""
import json, pathlib, random, sys
import numpy as np
ROOT = pathlib.Path(r"C:/Users/SSAFY/Desktop/robotable_hj_workspace/shared-data/ek100")
X = ROOT / "code376/experiments/boundary_detection"
sys.path.insert(0, str(X / "20261102_S15P31E109-376_luna_call_reduction"))
sys.path.insert(0, str(X / "20261102_S15P31E109-375_s1_strength"))
import lab
lab.ROOT = ROOT; lab.WORK = ROOT / "local-data/ek100_work"
import ek_eval; ek_eval.EK_DATA = ROOT / "local-data/ek100_share_v1/data"
import sim  # LUNA_RUNS b120e3 등록, luna_rows 바꿔치기(376과 같은 상태)
import run_iter as ri
# GPU는 f5가 쓰는 중이라 라벨 글 임베딩만 CPU로 돌린다(같은 모델·fp32, 결과 차이는 부동소수 반올림 수준).
import torch, zeroshot as zs
torch.set_num_threads(4)
def _text_embed_cpu(strings, tag="b16"):
    import open_clip
    arch, pt, _ = zs.PAIRS[tag]
    if (tag,) not in zs._TXT:
        m, _, _ = open_clip.create_model_and_transforms(arch, pretrained=pt, device="cpu"); m.eval()
        zs._TXT[(tag,)] = (m, open_clip.get_tokenizer(arch), {})
    m, tok, cache = zs._TXT[(tag,)]
    todo = [s for s in set(strings) if s not in cache]
    for i in range(0, len(todo), 256):
        with torch.no_grad():
            t = m.encode_text(tok(todo[i:i + 256])).float()
        for s, f in zip(todo[i:i + 256], torch.nn.functional.normalize(t, dim=-1).numpy()):
            cache[s] = f
    return np.stack([cache[s] for s in strings])
zs.text_embed = _text_embed_cpu
from ek_eval import match_boundaries
N, SEED = 2000, 20261102
data = lab.dataset("locked"); vids = list(data)
assert len(vids) == 35, len(vids)
S = {"base_b16_w1": {v: ri.CONFIGS["base_b16_w1"](v) for v in vids}}
for k in ("b120f", "b120e2", "b120e3"):
    S[k] = {v: ri.lfuse(v, (k,)) for v in vids}
out = {"note": "사후 분석(2026-11-02). 376 브랜치 코드 그대로, 이 PC에서 다시 만든 EK100 프레임·CLIP B/16 임베딩 사용. 새 Luna 호출 0."}
# 0) 재현 확인: 잠금 세트 굵기 곡선
out["curves"] = {k: lab.curve(s, data, with_random=False)[1] for k, s in S.items()}
out["best_d"] = {k: lab.curve(s, data, with_random=False)[0] for k, s in S.items()}
# 1) 고정 d(375 locked_eval 방식) 쌍 부트스트랩
def counts(scores, d, lv):
    return {v: (len(match_boundaries(p := lab.pick(scores[v], round(d * x["duration"] / 60), dur=x["duration"]), x["refs"][lv], 2.0)), len(p), len(x["refs"][lv])) for v, x in data.items()}
def f1(c, vs):
    tp = sum(c[v][0] for v in vs); k = sum(c[v][1] for v in vs); n = sum(c[v][2] for v in vs); return 2 * tp / (k + n) if k + n else 0.0
rng = random.Random(SEED); boots = [[rng.choice(vids) for _ in vids] for _ in range(N)]
def fixed(name, da, do):
    return counts(S[name], da, "action"), counts(S[name], do, "object")
def main_of(C, vs): return (f1(C[0], vs) + f1(C[1], vs)) / 2
def diff(Ca, Cb):
    d = sorted(main_of(Ca, s) - main_of(Cb, s) for s in boots)
    return dict(point=round(main_of(Ca, vids) - main_of(Cb, vids), 4), lo95=round(d[int(.025 * N)], 4), hi95=round(d[int(.975 * N) - 1], 4))
fx = {}
for name, (da, do) in {"base_b16_w1": (15, 10), "b120f": (12, 8), "b120e2": (12, 8), "b120e3": (12, 8), "b120e2@12/10(A2)": (12, 10)}.items():
    C = fixed(name.split("@")[0], da, do); fx[name] = C
    out.setdefault("fixed_d", {})[name] = dict(d_action=da, d_object=do, F_action=round(f1(C[0], vids), 4), F_object=round(f1(C[1], vids), 4), main=round(main_of(C, vids), 4))
out["fixed_d_diffs"] = {"b120e3 - b120f (12/8)": diff(fx["b120e3"], fx["b120f"]), "b120e2 - b120f (12/8)": diff(fx["b120e2"], fx["b120f"]),
                        "b120f - base": diff(fx["b120f"], fx["base_b16_w1"]), "b120e3 - base": diff(fx["b120e3"], fx["base_b16_w1"]),
                        "b120e2@12/10 - base": diff(fx["b120e2@12/10(A2)"], fx["base_b16_w1"])}
# 2) 376 방식(boot.py와 같은 계산): 반복마다 최고 d를 다시 고름
def boot376(a, b):
    point = lab.curve(S[a], data, with_random=False)[0]["main"] - lab.curve(S[b], data, with_random=False)[0]["main"]
    r = random.Random(SEED); ds = []
    for _ in range(N):
        bs = [r.choice(vids) for _ in vids]
        d = {f"{v}#{i}": data[v] for i, v in enumerate(bs)}
        ds.append(lab.curve({f"{v}#{i}": S[a][v] for i, v in enumerate(bs)}, d, with_random=False)[0]["main"]
                  - lab.curve({f"{v}#{i}": S[b][v] for i, v in enumerate(bs)}, d, with_random=False)[0]["main"])
    lo, hi = np.percentile(ds, [2.5, 97.5]); return dict(diff=round(point, 4), ci=[round(float(lo), 4), round(float(hi), 4)])
out["best_d_diffs"] = {f"{a} - b120f": boot376(a, "b120f") for a in ("b120e3", "b120e2")}
p = pathlib.Path(sys.argv[1]); p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: out[k] for k in ("best_d", "fixed_d", "fixed_d_diffs", "best_d_diffs")}, ensure_ascii=False, indent=1))
