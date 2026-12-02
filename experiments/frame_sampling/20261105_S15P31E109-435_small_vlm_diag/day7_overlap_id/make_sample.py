"""day7 새 표본(S15P31E109-483). 판독 전에 실행해 sample_new.json·frames_manifest_new.json을 만든다. 모델 호출 없음.

규칙: F5 참조가 있는 AI100 중 개발10·검증 풀·W4A16 보정·408 선택 목록·day6 표본과 그 원본(source_key)을 모두 뺀 클립 중
24초 이상인 것. 원본이 같은 클립이 여럿이면 sha256("435-day7|clip")이 가장 작은 한 편만 쓴다. 클립마다 24초 격자 창(start=0,24,…, start+24 ≤ 길이)을 모두 쓴다. 고르는 단계가 없다.
"""
import glob, hashlib, json, os, pathlib, re
HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parent
W = "C:/Users/SSAFY/Desktop/robotable_hj_workspace"
refs = json.load(open(W + "/S15P31E109-luna-ref-bench/experiments/boundary_detection/20261102_ai100_luna_reference_benchmark/runs/ref/reference_boundaries.json", encoding="utf-8"))["clips"]
dev = set(json.load(open(D / "selection_dev10.json"))["videos"])
pool = set(json.load(open(D / "day3_pool/selection_pool.json", encoding="utf-8"))["videos"])
calib = set(json.load(open(D / "day2_quant/calib_clips.json", encoding="utf-8"))["clips"])
used = set(json.load(open(D / "day6_overlap/sample48.json", encoding="utf-8"))["clips"])
m = json.load(open(W + "/S15P31E109-435-vlm/data/ai_training_100_20261021/manifest.json", encoding="utf-8"))["clips"]
by = {"ai100-" + c["clip_sha256"][:12]: c for c in m}
sel = set()
for f in glob.glob(W + "/S15P31E109-435-vlm/experiments/frame_sampling/20261104_S15P31E109-408_s2_v6_adaptive/selections/**/*.json", recursive=True):
    t = open(f, encoding="utf-8").read(); sel |= {"ai100-" + x for x in re.findall(r"(?<![0-9a-f])[0-9a-f]{12}(?![0-9a-f])", t)}
    n = os.path.basename(f)[:-5]
    if re.fullmatch(r"[0-9a-f]{12}", n): sel.add("ai100-" + n)
excl = dev | pool | calib | sel | used
ex_src = {by[v]["source_key"] for v in excl if v in by}
clips = sorted(v for v in refs if v in by and v not in excl and by[v]["source_key"] not in ex_src and refs[v]["n"] >= 24)
best = {}
for v in clips:
    k = by[v]["source_key"]; h = hashlib.sha256(f"435-day7|{v}".encode()).hexdigest()
    if k not in best or h < best[k][0]: best[k] = (h, v)
clips = sorted(v for _, v in best.values())
assert len({by[v]["source_key"] for v in clips}) == len(clips), "원본이 겹치는 클립이 있다"
wins = []
for v in clips:
    for s in range(0, refs[v]["n"] - 24 + 1, 24):
        ch = any(s < b < s + 24 for b in refs[v]["by_d"]["8"])
        wins.append(dict(clip=v, start=s, ref_change=ch, stratum="new25"))
json.dump(dict(rule=__doc__.strip(), clips=clips, excluded_clip_count=len(excl), windows=wins),
          open(HERE / "sample_new.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({"clips": {v: {"seconds": refs[v]["n"]} for v in clips}}, open(HERE / "frames_manifest_new.json", "w", encoding="utf-8"), indent=1)
print(len(clips), "클립", len(wins), "구간", "변화 있음", sum(w["ref_change"] for w in wins))
