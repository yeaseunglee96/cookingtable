"""재료 읽는 쪽 비교 시험(S15P31E109-524) 공용 정의. 모델 호출 없음.

구간(KTS 분당 8개 후보 경계), 대표 사진 시점, 지시문, 응답 해석을 한곳에 둔다.
이 파일의 값은 PREREG.md에 적은 대로 실행 전에 고정했다.
"""
import csv, json, os, pathlib, re, collections as CC

HERE = pathlib.Path(__file__).resolve().parent
# 작업 폴더(팀 저장소와 shared-data, drafts, wt-524-labeling이 나란히 있는 곳). 환경 변수 WS로 바꿀 수 있다.
WS = pathlib.Path(os.environ["WS"]) if os.environ.get("WS") else next((p for p in HERE.parents if (p / "shared-data").is_dir()), HERE.parents[1])
C524 = WS / "drafts" / "524_compare"
VID = WS / "wt-524-labeling" / "video" / "ek100_review"
EKF = WS / "shared-data/ek100/local-data/ek100_share_v1/data/EPIC_100_train.csv"
SELF = WS / "S15P31E109/experiments/boundary_detection/20261101_S15P31E109-371_ek100_stable_view/selection_stable_all.json"
RUNS2B = WS / "S15P31E109/experiments/boundary_detection/20261107_ek100_2b_reading/runs"
LUNA1S = WS / "S15P31E109/experiments/boundary_detection/20261101_S15P31E109-371_ek100_stable_view/runs/tst_b120w448_v4f"
FRAMES = HERE / "frames"          # frames/<폭>/<클립>/<초:05d>.jpg (저장소에 올리지 않는다)
N = 180
ALL = ["P02_109_s120", "P02_112_s375", "P07_10_s1290", "P15_02_s105", "P22_05_s510", "P22_07_s495",
       "P27_103_s810", "P28_04_s15", "P30_05_s375", "P37_101_s705", "P37_102_s225"]
# 사용자가 아직 라벨링하지 않은 영상: 라벨 글자·AI 출력 내용을 화면이나 보고서에 보이지 않는다(점수만).
HIDDEN = {"P27_103_s810", "P28_04_s15", "P37_102_s225"}
WIDTHS = {448: (448, 252), 672: (672, 378), 896: (896, 504), 1120: (1120, 630), 1280: (1280, 720)}  # 672·1120은 추가 시험에서 더함


def kts_edges(c):
    """후보 경계(KTS 분당 8개) → 구간 끝점 [0, ..., 180]."""
    for d in ("", "pair2/", "extra3/"):
        k = json.loads((C524 / f"{d}kts.json").read_text())
        if c in k:
            return [0] + k[c]["d8"] + [N]
    raise KeyError(c)


def segments(c):
    e = kts_edges(c)
    return [(a, b) for a, b in zip(e, e[1:])]


def rep(a, b):
    """구간 대표 사진 시점: 구간 한가운데 초(1장)."""
    return (a + b - 1) // 2


FREE = """This is one frame from a first-person cooking video. Name the main thing the person's hands are working on right now.
- If a food ingredient is being handled, name that ingredient (for example the vegetable being cut or peeled), not the tool.
- If no food is being handled, name the tool, container or appliance being used.
- If nothing is being handled, answer "none".
Use one or two plain English words, singular.
Return JSON only, no other text: {"object": "<name>"}"""

LIST = """These are {n} frames, in time order, from one 3-minute first-person cooking video.
List every food ingredient the person handles in this video, and separately the main tools, containers and appliances the person uses.
Only list things you can actually see being handled. Use one or two plain English words each, singular.
Return JSON only, no other text: {{"ingredients": ["<name>", ...], "tools": ["<name>", ...]}}"""

PICK = """This is one frame from a first-person cooking video. Name the main thing the person's hands are working on right now.
- If a food ingredient is being handled, name that ingredient (for example the vegetable being cut or peeled), not the tool.
- If no food is being handled, name the tool, container or appliance being used.
- If nothing is being handled, answer "none".
These are the things that appear in this video: {items}
Choose your answer from that list. If none of them fits, answer "other".
Return JSON only, no other text: {{"object": "<one item from the list, or none, or other>"}}"""


def parse_obj(text):
    """응답에서 object 값을 꺼낸다. 못 꺼내면 빈 문자열(오답으로 센다)."""
    if not text:
        return ""
    for m in re.finditer(r"\{[^{}]*\}", text, re.S):
        try:
            v = json.loads(m.group(0)).get("object")
            if isinstance(v, str):
                return v.strip().lower()
        except Exception:
            pass
    m = re.search(r'"object"\s*:\s*"([^"]*)"', text)
    return m.group(1).strip().lower() if m else ""


def parse_list(text):
    out = []
    try:
        d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
        for k in ("ingredients", "tools"):
            for x in d.get(k) or []:
                x = str(x).strip().lower()
                if x and x not in out:
                    out.append(x)
    except Exception:
        pass
    return out


def jobs_free():
    return [dict(clip=c, seg=i, a=a, b=b, t=rep(a, b)) for c in ALL for i, (a, b) in enumerate(segments(c))]


# ---------- 공개 사람 주석(EPIC-KITCHENS-100) : 커밋 07608bf727 lib524.py와 같은 식 ----------
def _sec(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


_SEL = None
_EK = None


def ek_events(c):
    global _SEL, _EK
    if _EK is None:
        _SEL = json.loads(SELF.read_text(encoding="utf-8"))["clips"]
        _EK = CC.defaultdict(list)
        for r in csv.DictReader(open(EKF, encoding="utf-8")):
            _EK[r["video_id"]].append(r)
    v = _SEL[c]["video_id"]; s = _SEL[c]["start_s"]; out = []
    for r in _EK[v]:
        a = _sec(r["start_timestamp"]) - s; b = _sec(r["stop_timestamp"]) - s
        if b > 0 and a < 180:
            out.append(dict(a=a, b=b, verb=r["verb"], noun=r["noun"], narr=r["narration"]))
    return sorted(out, key=lambda e: e["a"])


def toks(s):
    out = set()
    for w in re.split(r"[:\s_\-/]+", (s or "").lower()):
        if w:
            out.add(w[:-1] if w.endswith("s") and len(w) > 3 else w)
    return out
