"""9일차 양자화 비교 표본 (S15P31E109-483). 모델 호출 없음, 판독 전에 고정.

규칙: day8 분할 잠금(t4/split_lock.json)의 dev 중 F5 참조가 있는 67클립(frames_manifest_dev.json)에서,
원본 그룹(source_key + 잠금 파일의 근접 중복 쌍) 안에 개발10·day5·day6·day7 창 실험 클립이 하나라도 있으면 그룹째 뺀다.
남은 클립을 모두 쓴다(부분 추출 없음). final·train은 열지 않는다.
dev67은 T3/T5에서 이미 평가에 쓰였으므로 '창 실험 미사용 dev'라고 부르고, 미노출 자료라고 하지 않는다.

  python day9_quant/make_sample.py
"""
import json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP / "day4_e2e"))
import fine as F  # noqa: E402
REPO = EXP.parents[2]
lock = json.loads((EXP / "day8_gates/t4/split_lock.json").read_text(encoding="utf-8"))
man = json.loads((EXP / "day8_gates/frames_manifest_dev.json").read_text(encoding="utf-8"))["clips"]
ai = {"ai100-" + c["clip_sha256"][:12]: c for c in json.loads((REPO / "data/ai_training_100_20261021/manifest.json").read_text(encoding="utf-8"))["clips"]}
parent = {v: v for v in ai}
def find(v):
    while parent[v] != v:
        parent[v] = parent[parent[v]]; v = parent[v]
    return v
by = {}
for v in sorted(ai):
    by.setdefault(ai[v]["source_key"], []).append(v)
for vs in by.values():
    for v in vs[1:]:
        parent[find(vs[0])] = find(v)
for p in lock["near_duplicate_pairs"]:
    parent[find(p["a"])] = find(p["b"])
exposed = set(F.L.CLIPS)
for f in ("day5_prompt/sample48.json", "day6_overlap/sample48.json", "day7_overlap_id/sample_new.json"):
    d = json.loads((EXP / f).read_text(encoding="utf-8"))
    exposed |= {w["clip"] for w in d["windows"]}
    c = d.get("clips", [])
    exposed |= set(c if isinstance(c, list) else c.keys())
bad_groups = {find(v) for v in exposed if v in parent}
clips = sorted(v for v in man if find(v) not in bad_groups)
groups = {}
for v in clips:
    groups.setdefault(find(v), []).append(v)
out = dict(rule=__doc__.split("\n\n")[1], clips=clips, group_of={v: find(v) for v in clips}, n_groups=len(groups),
           seconds=sum(man[v]["seconds"] for v in clips), excluded_dev67=len(man) - len(clips))
(HERE / "sample.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
print(len(clips), "clips", len(groups), "groups", round(out["seconds"] / 60, 1), "min")
