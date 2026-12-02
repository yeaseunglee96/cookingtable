"""동사 채점 표 만들기(07:55 사용자 요청으로 덧붙인 측정). 사람 라벨(4-7 from_697/labels.json)의 단계 이름만 보고, 판독 줄은 보지 않고 쓴다.

단계 이름(반복 번호를 뗀 것)마다 "그 단계에서 같은 뜻으로 볼 판독 동사 묶음"을 정한다. 동사는 앱 판독 지시문의 VERBS 목록 안에서만 고른다.
① 11월 10일 채점(브랜치 exp/S15P31E109-524-2b-self-judge 07608bf727, docs/handoffs/S15P31E109-524/grouping-trial/trial524.py의 MAP)에
   같은 이름이 있으면 그 묶음을 그대로 따른다(source="trial524_MAP").
② 이 파일의 OVERRIDE에 이름이 있으면 그 값(source="override").
③ 나머지는 RULES를 위에서부터 차례로 보고, 이름에 든 낱말에 걸린 묶음을 모두 합친다(source="rule:<규칙 이름들>").
   아무 규칙에도 안 걸리면 "동작이 특정되지 않음"으로 보고 null(분모에서 뺌).
빈 구간(없음·idle·대기)은 null.
python make_verb_table.py → verb_table.json
"""
import json, pathlib, re

ME = pathlib.Path(__file__).resolve().parent
LAB = ME.parent / "20261112_S15P31E109-701_apifree_pipeline/from_697/labels.json"
strip = lambda s: re.sub(r"\s*\d+(\.\d+)?$", "", s.strip())

# 앱 판독 지시문(prompt_v4f_e3.txt)의 VERBS
VERBS = {"cut", "peel", "tear", "grate", "stir", "mix", "whisk", "knead", "mash", "press_food", "flip", "coat", "season", "add", "pour",
         "wash_food", "soak", "drain", "reach", "grasp", "lift", "carry", "place", "transfer", "arrange", "hold", "open", "close",
         "wipe", "wash_tool", "lid", "faucet", "heat", "discard", "inspect", "idle", "none", "other"}

# trial524 MAP에서 쓴 묶음(같은 이름만 따른다)
H = {"reach", "grasp", "lift", "carry", "hold"}
DISC = {"discard", "transfer", "carry"}
TRIAL524 = {"양파 껍질 벗기기": {"peel", "tear"}, "양파 썰기": {"cut"}, "양파 자르기": {"cut"}, "손 씻기": None}

# 이 마디의 묶음
ADD = {"add", "pour", "transfer", "place"}                 # 재료를 팬·냄비에 넣기
STIR = {"stir", "mix", "flip"}                             # 볶기·섞기·젓기(뒤집으며 볶는 것 포함)
COOK = {"stir", "mix", "flip", "idle", "none", "press_food"}  # 익히기·굽기: 손대지 않고 익는 초는 지시문이 idle로 부른다
LEAVE = {"idle", "none"}                                   # 두고 익히기
HEAT = {"heat", "idle", "none"}                            # 기름·팬 달구기(손이 안 가는 초 포함), 불 켜기·끄기·조절
CUT = {"cut"}
PEEL = {"peel", "tear"}
POUR = {"pour", "add"}
SEASON = {"season", "add", "pour"}
MOVE = {"transfer", "carry", "lift", "place", "hold", "grasp", "reach", "arrange"}
DRAIN = {"drain", "pour", "discard"}
FLIP = {"flip"}
PRESS = {"press_food"}
WASH = {"wash_tool", "faucet", "wipe"}
OPEN = {"open", "reach", "grasp"}

RULES = [  # (규칙 이름, 이름에 이 낱말 가운데 하나가 들면, 묶음)
    ("add", ["add", "넣", "올리", "두르"], ADD),
    ("pour", ["붓", "pour"], POUR),
    ("season", ["season", "뿌리", "소금", "조미료"], SEASON),
    ("stir", ["stir", "mix", "볶", "섞", "버무", "휘젓", "젓", "비비", "scramble", "combine"], STIR),
    ("cook", ["cook", "익히", "굽", "finish"], COOK),
    ("leave", ["leaving"], LEAVE),
    ("heat", ["heat", "stove", "불", "preheat"], HEAT),
    ("cut", ["썰", "자르", "다지", "칼집", "chop", "cut", "빻"], CUT),
    ("peel", ["껍질", "peel", "다듬", "손질"], PEEL),
    ("flip", ["뒤집", "flip"], FLIP),
    ("press", ["누르", "press"], PRESS),
    ("drain", ["거르", "drain", "물 버리"], DRAIN),
    ("discard", ["버리"], DISC),
    ("move", ["옮기", "담기", "담", "가져오", "꺼내", "들기", "내려놓", "serve", "transfer", "set aside", "모으", "정리"], MOVE),
    ("wash", ["세척", "설거지", "털기", "씻"], WASH),
    ("open", ["열기", "open"], OPEN),
]

OVERRIDE = {
    # 동작이 특정되지 않아 분모에서 뺌
    "준비하기": None, "이동하기": None, "화면 이동": None, "휴대폰 만지기": None, "조리법 확인하기": None,
    "Clear the wok": None, "Clear the wok and finish cooking": None,
    # 이름만으로 동작이 다른 규칙과 달라 따로 정함
    "Empty pan on stove": HEAT, "Empty pan on stovetop": HEAT,
    "Tilting the wok": {"lift", "hold", "stir", "flip"},
    "Prepare and coat the wok": {"coat", "pour", "add", "stir"},
    "Pressing rice": PRESS | STIR,
    "String ingredients and Cooking fried rice": STIR | COOK,          # "Stir"의 오타로 봄
    "Mixing ingredients": STIR,
    "닭가슴살 굽기 정도 확인하기": {"inspect", "flip", "press_food", "cut", "hold"},
    "마늘 칼로 누르고 썰고 그거 잘게 썰기": PRESS | CUT,
    "조리도구 물기 털기": {"wash_tool", "hold", "lift", "other"},
    "냉장고 열기": OPEN, "냉장고에서 양파 꺼내기": OPEN | MOVE,
    "소스통 설거지통에 넣기": MOVE | WASH,
    "숫가락 들기": MOVE, "소스 들기": MOVE, "냄비 들기": MOVE,
    "흰 가루 상자 옮기기": MOVE,
    "그릇에 담기": MOVE, "불린 면 담기": MOVE, "소스 담기": MOVE, "파스타 옮겨 담기": MOVE,
    "잘게 다져진 양파 모으기": MOVE | {"arrange"},
    "Turning on stove": {"heat"}, "Turning off stove": {"heat"}, "Adjusting heat": {"heat"},
    "불 조절": {"heat"}, "불 조절하기": {"heat"}, "불조절하기": {"heat"},
    "Set aside the cooked meat and drain": MOVE | DRAIN,
    "Drain the mixture in a strainer": DRAIN,
    "Serve the fried rice": MOVE,
    "Transferring bok choy to a serving plate": MOVE,
    # 규칙이 낱말을 잘못 잡는 이름(이름의 뜻대로 고침)
    "불린 면 옮기기": MOVE,                                   # '불린'(불은)이 '불'(불 조절)로 걸림
    "양파 반으로 나누기": CUT,                                # 반으로 나누기 = 칼로 자르기
    "마늘 빻기": PRESS | CUT,                                  # trial524의 "칼로 빻기" 묶음과 같게
    "Leaving to cook": LEAVE,                                  # 두고 익히기는 손대지 않음만
    "Cook the chopped mixture": COOK,                          # 'chopped'는 재료를 꾸미는 말
    "Add chopped ingredients": ADD,
    "Add grilled and chopped pork ingredients and stir-fry": ADD | STIR,
    "Add the chopped meat and combine": ADD | STIR,
    "add chopped mixture and stir-fry the rice wtih the mixture": ADD | STIR,
}


def main():
    L = json.loads(LAB.read_text(encoding="utf-8"))["videos"]
    names = sorted({strip(r["label"]) for v in L.values() for rs in v["labels"].values() for r in rs})
    out = {}
    for n in names:
        if n.strip().lower() in ("없음", "idle", "대기"):
            out[n] = dict(verbs=None, source="blank"); continue
        if n in TRIAL524:
            v = TRIAL524[n]; out[n] = dict(verbs=sorted(v) if v else None, source="trial524_MAP"); continue
        if n in OVERRIDE:
            v = OVERRIDE[n]; out[n] = dict(verbs=sorted(v) if v else None, source="override"); continue
        low = n.lower(); got = set(); hit = []
        for rn, kws, grp in RULES:
            if any(k in low for k in kws):
                got |= grp; hit.append(rn)
        out[n] = dict(verbs=sorted(got) if got else None, source="rule:" + "+".join(hit) if hit else "none")
    for n, x in out.items():
        assert x["verbs"] is None or set(x["verbs"]) <= VERBS, n
    body = dict(made_from=str(LAB.relative_to(ME.parent.parent.parent)), n_names=len(out),
                n_null=sum(1 for x in out.values() if x["verbs"] is None), names=out)
    (ME / "verb_table.json").write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out), "null", body["n_null"])
    for n, x in out.items():
        print(f"{n} | {x['source']} | {','.join(x['verbs'] or ['-'])}")


if __name__ == "__main__":
    main()
