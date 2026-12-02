"""마디 6-1: SELECTION_RULES.md의 기준으로 지금 가진 영상에서 권장 학습 묶음을 고른다(모델 호출 없음).

규칙(값은 SELECTION_RULES.md 표와 같게 둔다):
 R0 학습 가능(clips.json trainable: 720p 이상, 채점용·잠근 채널·채점 원본 아님)이고 꼬리표가 있는 클립만.
 R1 조리하는 장면이 거의 없는 클립 제외: idle_frames(손이 조리하지 않는 사진 수, 12장 중) >= IDLE_MAX 이거나 hands_visible == none.
    (쉬는 장면이 많은 클립 자체는 빼지 않는다. 채점 영상처럼 냄비가 끓는 동안 손이 안 보이는 화면을 배워야 하기 때문이다)
 R5 편집 컷이 많은 클립(edit_cuts many)은 묶음의 CUT_MAX 이하(거치 촬영이 주).
 R2 채널 하나는 묶음의 CH_MAX 이하. 넘치는 채널은 꼬리표 조합이 겹치지 않게(아직 적게 뽑힌 값을 가진 클립 먼저) 고른다.
 R3 1인칭(EPIC 묶음 또는 viewpoint first_person)은 묶음의 FP_MAX 이하(3인칭 거치가 주, 1인칭은 보조).
 R4 원본 하나(source_key)에서 SRC_MAX 클립 이하.
python select_set.py <tags.jsonl> <clips.json> <출력 recommended_train_set.json>
"""
import collections, json, math, pathlib, sys

IDLE_MAX, CH_MAX, FP_MAX, SRC_MAX, CUT_MAX = 10, 0.05, 0.20, 3, 0.35
AXES_MIN = {"cuisine": 10, "viewpoint": 10, "actions": 10, "ingredients": 10, "setting": 10}
MIN_N = 10

tags = {json.loads(l)["clip"]: json.loads(l) for l in open(sys.argv[1], encoding="utf-8")}
clips = {c["clip"]: c for c in json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))["clips"]}


def vals(t, a):
    v = t[a]; return v if isinstance(v, list) else [v]


def is_fp(c, t):
    return c["bundle"].startswith("EPIC") or t["viewpoint"] == "first_person"


pool, dropped = [], collections.Counter()
for k, c in clips.items():
    x = tags.get(k)
    if not c["trainable"]:
        dropped["학습 불가(잠금·720p 미만·채점 원본)"] += 1; continue
    if not x or not x["tags"]:
        dropped["꼬리표 없음"] += 1; continue
    t = x["tags"]
    if t["idle_frames"] >= IDLE_MAX or t["hands_visible"] == "none":
        dropped[f"조리 장면 적음(idle_frames>={IDLE_MAX} 또는 손 없음)"] += 1; continue
    pool.append(k)


def chan(k):
    return clips[k]["channel"] or clips[k]["channel_key"]


# 채널 상한은 묶음 크기에 달려 있어, 묶음 크기 N을 바꿔 가며 고정점을 찾는다
def build(N):
    cap = max(1, math.floor(CH_MAX * N)); fpcap = math.floor(FP_MAX * N)
    chosen, cnt_ch, cnt_src, cover = [], collections.Counter(), collections.Counter(), collections.Counter()
    n_fp = n_cut = 0; cutcap = math.floor(CUT_MAX * N)
    # 아직 적게 뽑힌 값을 많이 가진 클립부터(희소한 종류 먼저), 같은 점수면 클립 ID 순
    rest = sorted(pool)
    while rest:
        def gain(k):
            t = tags[k]["tags"]
            return sum(1.0 / (1 + cover[(a, v)]) for a in AXES_MIN for v in vals(t, a))
        rest.sort(key=lambda k: (-gain(k), k))
        k = rest.pop(0); c = clips[k]; t = tags[k]["tags"]
        if cnt_ch[chan(k)] >= cap or cnt_src[c["source_key"]] >= SRC_MAX:
            continue
        if is_fp(c, t) and n_fp >= fpcap:
            continue
        if t["edit_cuts"] == "many" and n_cut >= cutcap:
            continue
        n_fp += is_fp(c, t); n_cut += t["edit_cuts"] == "many"
        chosen.append(k); cnt_ch[chan(k)] += 1; cnt_src[c["source_key"]] += 1
        for a in AXES_MIN:
            for v in vals(t, a):
                cover[(a, v)] += 1
    return chosen


N = len(pool)
for _ in range(30):
    ch = build(N)
    if len(ch) == N:
        break
    N = len(ch)
# 고정점에서 마지막으로 비율을 다시 확인(묶음이 줄면 상한도 준다)
while True:
    ch = build(N)
    cc = collections.Counter(chan(k) for k in ch); nfp = sum(is_fp(clips[k], tags[k]["tags"]) for k in ch)
    ncut = sum(tags[k]["tags"]["edit_cuts"] == "many" for k in ch)
    if max(cc.values()) <= max(1, math.floor(CH_MAX * len(ch))) and nfp <= math.floor(FP_MAX * len(ch)) and ncut <= math.floor(CUT_MAX * len(ch)):
        break
    N -= 1

cov = {a: collections.Counter(v for k in ch for v in vals(tags[k]["tags"], a)) for a in AXES_MIN}
short = {a: {v: n for v, n in cov[a].items() if n < AXES_MIN[a] and v not in ("other", "unknown", "mixed")} for a in AXES_MIN}
allvals = {"cuisine": ["korean", "chinese", "japanese", "western", "baking_dessert", "southeast_asian", "south_asian"],
           "viewpoint": ["fixed_front", "fixed_overhead", "fixed_side", "first_person", "handheld"],
           "setting": ["home_kitchen", "commercial_kitchen", "class_studio", "outdoor"]}
for a, vs in allvals.items():
    for v in vs:
        if cov[a][v] < AXES_MIN[a]:
            short[a][v] = cov[a][v]
cc = collections.Counter(chan(k) for k in ch)
out = dict(rule=__doc__.strip().splitlines()[2:10], params=dict(IDLE_MAX=IDLE_MAX, CH_MAX=CH_MAX, FP_MAX=FP_MAX, SRC_MAX=SRC_MAX, CUT_MAX=CUT_MAX, AXES_MIN=AXES_MIN),
           n=len(ch), pool=len(pool), dropped=dict(dropped),
           by_bundle=dict(collections.Counter(clips[k]["bundle"] for k in ch)),
           edit_cuts_many=sum(tags[k]["tags"]["edit_cuts"] == "many" for k in ch), channels=len(cc),
           viewpoint_x_idle=dict(collections.Counter(f'{tags[k]["tags"]["viewpoint"]}|idle{"6+" if tags[k]["tags"]["idle_frames"] >= 6 else "<6"}' for k in ch)), top_channel=cc.most_common(3), first_person=sum(is_fp(clips[k], tags[k]["tags"]) for k in ch),
           already_trained=dict(collections.Counter(u for k in ch for u in clips[k]["used_in"] if u in ("4-15", "4-20전부", "4-19"))),
           coverage={a: dict(cov[a].most_common()) for a in cov}, short_values=short,
           minutes=round(sum(clips[k]["seconds"] for k in ch) / 60, 1),
           clips=[dict(clip=k, clip_sha256=clips[k]["clip_sha256"], bundle=clips[k]["bundle"], channel=chan(k), source_key=clips[k]["source_key"],
                       volume_video=clips[k]["volume_video"], frames_from=clips[k]["frames_from"], used_in=clips[k]["used_in"],
                       seconds=clips[k]["seconds"]) for k in sorted(ch)])
pathlib.Path(sys.argv[3]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k != "clips"}, ensure_ascii=False, indent=0)[:3000])
