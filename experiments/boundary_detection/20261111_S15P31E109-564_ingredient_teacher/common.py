"""재료 선생 라벨(마디 1-다-0, S15P31E109-564) 공용 정의. 모델 호출 없음.

구간, 대표 사진 시점, 사진 크기, 지시문, 응답 해석, 합의 규칙을 한곳에 둔다.
이 파일의 값은 PREREG.md에 적은 대로 모델을 부르기 전에 고정했다.
"""
import json, os, pathlib, re

HERE = pathlib.Path(__file__).resolve().parent
# 작업 폴더(팀 저장소, shared-data, drafts가 나란히 있는 곳). 환경 변수 WS로 바꿀 수 있다.
WS = pathlib.Path(os.environ["WS"]) if os.environ.get("WS") else next((p for p in HERE.parents if (p / "shared-data").is_dir()), HERE.parents[1])
# 실제 영상이 있는 체크아웃(LFS 내용이 받아져 있는 곳)
DATA_ROOT = pathlib.Path(os.environ.get("DATA_ROOT", WS / "S15P31E109"))
# AI300은 수집 중이라 수집 worktree에서 읽기만 한다(병합 뒤에는 DATA_ROOT에서 찾는다)
AI300_ROOT = pathlib.Path(os.environ.get("AI300_ROOT", WS / ".handoff-worktrees/ai300"))


def video_path(c):
    p = DATA_ROOT / c["video"]
    if p.exists() and p.stat().st_size > 1024:
        return p
    p = AI300_ROOT / c["video"]
    if p.exists() and p.stat().st_size > 1024:
        return p
    return WORK / "ai300_clips" / c["clip_sha256"] / "video.mp4"   # AI300 worktree가 LFS 포인터면 좁혀 받은 사본을 쓴다


# 저장소에 올리지 않는 작업물(임베딩, 사진)
WORK = pathlib.Path(os.environ.get("WORK", WS / "drafts" / "20261111_ingredient_teacher"))
FRAMES = WORK / "frames"          # frames/<크기>/<클립>/<초:05d>.jpg
EMB = WORK / "emb"
EMB_SOURCES = [WS / "shared-data/ai100/emb/egemma2_280tok_640_1fps_fp32",
               WS / "S15P31E109-400-egemma/experiments/boundary_detection/20261103_S15P31E109-400_ai100_egemma/emb"]

MAX_S = 480        # 클립마다 앞 480초만 쓴다(긴 클립 몇 개가 구간 수를 지배하지 않게 하고, 목록 호출의 사진을 64장 안으로 묶는다)
PER_MIN = 8        # 구간 경계 후보 분당 8개(앞 마디와 같음)
MIN_LEN = 2        # 구간 최소 길이(초)
SIZES = (448, 896, 1280)   # 긴 변 픽셀. 448은 목록용, 896은 2B, 1280은 Opus. 원본이 더 작으면 원본 크기.
LIST_SIZE, OPUS_SIZE, QWEN_SIZE = 448, 1280, 896


def selection():
    return json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["clips"]


def segments_all():
    return json.loads((HERE / "segments.json").read_text(encoding="utf-8"))


def rep(a, b):
    """구간 대표 사진 시점: 구간 한가운데 초(1장). 초 t의 사진은 영상 시각 t+0.5초의 장면이다."""
    return (a + b - 1) // 2


LIST = """These are {n} frames, in time order, from one cooking video. The camera may be fixed or worn by the cook.
List every food ingredient the person handles in this video, and separately the main tools, containers and appliances the person uses.
Only list things you can actually see being handled. Use one or two plain English words each, singular.
Return JSON only, no other text: {{"ingredients": ["<name>", ...], "tools": ["<name>", ...]}}"""

PICK = """This is one frame from a cooking video. Name the main thing the person's hands are working on right now.
- If a food ingredient is being handled, name that ingredient (for example the vegetable being cut or peeled), not the tool.
- If no food is being handled, name the tool, container or appliance being used.
- If no hands are visible in the frame, answer "none".
These are the things that appear in this video: {items}
Choose your answer from that list. If hands are visible but none of them fits, answer "other".
Return JSON only, no other text: {{"object": "<one item from the list, or none, or other>"}}"""

CHECK = """This is one frame from a cooking video. Someone labeled the main thing the person's hands are working on right now as: "{name}".
The label "none" means no hands are visible in the frame. Otherwise the label names the food ingredient being handled, or the tool, container or appliance being used if no food is being handled.
Is this label correct for this frame? Answer "yes", "no", or "unsure" if the frame does not let you decide.
Return JSON only, no other text: {{"verdict": "yes" | "no" | "unsure"}}"""


def parse_field(text, field):
    """응답에서 한 칸을 꺼낸다. 못 꺼내면 빈 문자열."""
    if not text:
        return ""
    for m in re.finditer(r"\{[^{}]*\}", text, re.S):
        try:
            v = json.loads(m.group(0)).get(field)
            if isinstance(v, str):
                return v.strip().lower()
        except Exception:
            pass
    m = re.search(r'"%s"\s*:\s*"([^"]*)"' % field, text)
    return m.group(1).strip().lower() if m else ""


def parse_list(text):
    """목록 응답 → {"ingredients": [...], "tools": [...]}. 도구 쪽에 재료와 같은 이름이 있으면 재료에만 남긴다."""
    out = {"ingredients": [], "tools": []}
    try:
        d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
    except Exception:
        return out
    seen = set()
    for k in ("ingredients", "tools"):
        for x in d.get(k) or []:
            x = re.sub(r"\s+", " ", str(x).strip().lower())
            if x and x not in seen:
                seen.add(x); out[k].append(x)
    return out


def items_text(lst):
    return ", ".join(lst["ingredients"] + lst["tools"])


# ---------- 합의 규칙 ----------
SYN = json.loads((HERE / "synonyms.json").read_text(encoding="utf-8"))["groups"] if (HERE / "synonyms.json").exists() else []


def _sing(w):
    if len(w) > 4 and w.endswith("oes"):
        return w[:-2]
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def norm(s):
    """소문자, 구두점·겹공백 제거, 마지막 낱말 단수화."""
    s = re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower()).strip()
    ws = s.split()
    if ws:
        ws[-1] = _sing(ws[-1])
    return " ".join(ws)


_CANON = {norm(w): norm(g[0]) for g in SYN for w in g}


def canon(s):
    n = norm(s)
    return _CANON.get(n, n)


def judge(a, b, lst):
    """두 읽는 쪽의 답을 합의 규칙으로 판정한다. → (agreed 여부, 정답 이름 또는 None, 사유, 종류)

    합의: 두 답의 표준 이름이 같고, 그 이름이 영상별 목록에 있거나 none일 때.
    other, 빈 답, 목록 밖 이름은 같아도 합의로 치지 않는다.
    종류: ingredient(목록의 재료 쪽), tool(도구 쪽), none.
    """
    ca, cb = canon(a), canon(b)
    if not ca or not cb:
        return False, None, "빈 답", None
    if ca == "other" or cb == "other":
        return False, None, "other", None
    if ca != cb:
        return False, None, "다른 이름", None
    if ca == "none":
        return True, "none", "같음", "none"
    for kind, key in (("ingredient", "ingredients"), ("tool", "tools")):
        for x in lst[key]:
            if canon(x) == ca:
                return True, x, "같음", kind
    return False, None, "목록 밖 이름", None
