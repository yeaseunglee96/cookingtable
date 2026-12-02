"""학습 대상 클립을 고른다. 모델 호출 없음.

python select_clips.py  → selection.json, locked_channels.json(없을 때만 만든다)

규칙(PREREG.md 1절). 세 단계로 고른다.
1단계: AI200 다음 AI100을 manifest 순서대로, 실제 채널당 최대 2개, 20초 미만 제외.
       AI200의 source_group은 채널이다. AI100의 source_group은 재생목록 이름이라 channels_ai100.json(yt-dlp 공개 메타데이터)을 쓴다.
       YouTube가 아닌 원본은 source_group을 채널로 본다. 채널을 모르는 YouTube 원본과 AI300에 있는 채널은 뺀다.
2단계: AI100의 주 채널(원본 98개 중 96개)에서 14클립까지 더한다. manifest 순서대로, 요리 이름(제목에서 뽑음)이 겹치지 않게.
3단계: AI300에서 잠그지 않은 채널의 클립을 manifest 순서대로 채널당 최대 2개 더한다.
잠금: AI300 source_group을 사전순으로 놓았을 때 3의 배수 번째 채널. 처음 고른 시점의 목록을 locked_channels.json에 남기고 이후에는 그 파일이 기준이다.
주 채널 합계는 전체의 3분의 1을 넘지 않아야 한다(넘으면 멈춘다).
"""
import collections as CC, datetime, json, os, pathlib, re
from common import HERE, DATA_ROOT, AI300_ROOT, MAX_S

CAP, MIN_DUR, MAIN_EXTRA = 2, 20, 14
MAIN = "youtube-channel:UCFlMUshYPqbpIrsyxyriDfA"
ch100 = json.loads((HERE / "channels_ai100.json").read_text(encoding="utf-8"))
titles = json.loads((HERE / "titles_ai100.json").read_text(encoding="utf-8"))
A100, A200, A300 = "data/ai_training_100_20261021", "data/ai_training_200_20261028", "data/ai_training_300_20261111"
load = lambda root, d: json.loads((root / d / "manifest.json").read_text(encoding="utf-8"))
m300 = load(AI300_ROOT, A300)

LP = HERE / "locked_channels.json"
if not LP.exists():
    order = sorted({c["source_group"] for c in m300["clips"]})
    LP.write_text(json.dumps(dict(rule="AI300 manifest의 source_group을 사전순으로 놓았을 때 3의 배수 번째 채널은 학습에 쓰지 않는다. 이 파일이 만들어진 뒤에는 이 파일이 기준이다. 목록에 없는 채널은 이 마디에서 쓰지 않는다.",
                                  made_at=datetime.datetime.now(datetime.timezone.utc).isoformat(), ai300_manifest_updated_at=m300["summary"]["updated_at"], channels_sorted=order,
                                  locked=[c for i, c in enumerate(order, 1) if i % 3 == 0], usable=[c for i, c in enumerate(order, 1) if i % 3]), ensure_ascii=False, indent=1), encoding="utf-8")
lock = json.loads(LP.read_text(encoding="utf-8"))
all300 = set(lock["channels_sorted"])

used, out, skip = CC.Counter(), [], CC.Counter()


def channel(b, c):
    if b != "ai100" or not c["source_key"].startswith("youtube:"):
        return c["source_group"]
    cid = ch100.get(c["source_key"], {}).get("channel_id")
    return f"youtube-channel:{cid}" if cid else None


def dish_of(key):
    t = titles.get(key, "")
    if " - " in t:
        return t.rsplit(" - ", 1)[1].strip()
    t = re.sub(r"빠르게 배우기!?", "", t)
    t = re.sub(r"^(20\d\d년?\s*)?[한중일양]식조리(기능사)?\s*(실기(영상)?)?\s*", "", t)
    return t.strip()


def add(b, d, c, ch, stage):
    used[ch] += 1
    out.append(dict(clip=f"{b}-{c['clip_sha256'][:12]}", bundle=b, stage=stage, clip_sha256=c["clip_sha256"], video=f"{d}/{c['video']}", channel=ch, source_key=c["source_key"],
                    duration_s=c["duration_s"], read_s=int(min(MAX_S, c["duration_s"])), width=c.get("width"), height=c.get("height"),
                    composition=c.get("composition") or "기록 없음(AI100, README상 대부분 주방 전체가 보이는 넓은 구도)", dish=c.get("dish") or dish_of(c["source_key"])))


# 1단계
for b, d in (("ai200", A200), ("ai100", A100)):
    for c in load(DATA_ROOT, d)["clips"]:
        ch = channel(b, c)
        why = "채널 모름" if ch is None else "AI300 채널" if ch in all300 else "20초 미만" if c["duration_s"] < MIN_DUR else "채널당 2개 초과" if used[ch] >= CAP else None
        if why:
            skip[f"1단계 {b}: {why}"] += 1
        else:
            add(b, d, c, ch, 1)
# 2단계
have = {x["clip"] for x in out}
dishes = {x["dish"] for x in out if x["channel"] == MAIN}
n = 0
for c in load(DATA_ROOT, A100)["clips"]:
    if n >= MAIN_EXTRA:
        break
    if channel("ai100", c) != MAIN or f"ai100-{c['clip_sha256'][:12]}" in have or c["duration_s"] < MIN_DUR:
        continue
    dish = dish_of(c["source_key"])
    if not dish or dish in dishes:
        skip["2단계: 요리 이름 겹침"] += 1
        continue
    dishes.add(dish); add("ai100", A100, c, MAIN, 2); n += 1
# 3단계
c3 = CC.Counter()
for c in m300["clips"]:
    ch = c["source_group"]
    why = "잠근 채널" if ch in lock["locked"] else "잠금 파일에 없는 채널" if ch not in lock["usable"] else "20초 미만" if c["duration_s"] < MIN_DUR else "채널당 2개 초과" if c3[ch] >= CAP else None
    p = AI300_ROOT / A300 / c["video"]
    if not why and (not p.exists() or p.stat().st_size < 1024):
        why = "클립 파일 없음"
    if why:
        skip[f"3단계: {why}"] += 1
    else:
        c3[ch] += 1; add("ai300", A300, c, ch, 3)

assert used[MAIN] * 3 <= len(out), ("주 채널이 3분의 1 초과", used[MAIN], len(out))
assert len({x["clip"] for x in out}) == len(out)
summary = dict(picked=len(out), by_bundle=CC.Counter(x["bundle"] for x in out), by_stage=CC.Counter(x["stage"] for x in out), channels=len(used), main_channel_clips=used[MAIN],
               read_seconds=sum(x["read_s"] for x in out), skipped=skip)
(HERE / "selection.json").write_text(json.dumps(dict(summary=summary, clips=out), ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=1))
print([x["dish"] for x in out if x["channel"] == MAIN])
