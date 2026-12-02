"""개선 후보 R1 (D9): 앱의 '요리 비율' 규칙에 "손은 안 대지만 음식이 익고 있는 장면"을 더한다. 모델 호출 없음.

python rule_r1.py <runs_dir>
현재 앱: KITCHEN 동사 비율 < 0.1 → not_cooking (readsteps.ts cookingShare).
R1     : KITCHEN 동사이거나, (verb가 idle/none 이고 desc에 익는 중을 뜻하는 낱말이 있으면) 요리 장면으로 센다.
이 규칙은 팬케이크·오믈렛 실패(-> D9)를 본 뒤 만들었다. 그래서 이 7편 위 결과는 사후 확인이고, 판정은 새 확인 클립(D10)으로 한다.
"""
import json, pathlib, re, sys

FOOD = {"cut", "peel", "tear", "grate", "stir", "mix", "whisk", "knead", "mash", "press_food", "flip", "coat", "season", "add", "pour",
        "wash_food", "soak", "drain", "transfer", "arrange"}
COOKING_DESC = re.compile(r"\b(cook|simmer|boil|fry|fri|sizzl|bubbl|brown|bak|melt|steam|sear|grill|roast|toast)", re.I)
# R1 v2 (D15): a negated cooking word ("no cooking", "not cooking", "without cooking content") is not cooking.
# Found on -493's non-cooking graphic control: "Fractal zoom, no cooking content" counted as cooking under R1 v1.
NEGATED = re.compile(r"\b(no|not|without|nothing|never)\b[^.,;:]*", re.I)   # negation scope: up to the next punctuation


def cooking_desc(desc) -> bool:
    return bool(COOKING_DESC.search(NEGATED.sub(" ", str(desc or ""))))


def kitchen_set():
    """the app's KITCHEN set, read from readsteps.ts so it cannot drift"""
    src = (pathlib.Path(__file__).resolve().parents[3] / "apps/cooking_app/src/lib/readsteps.ts").read_text(encoding="utf-8")
    food = set(re.findall(r'"([a-z_]+)"', re.search(r"const FOOD = new Set\(\[(.*?)\]\)", src, re.S).group(1)))
    extra = set(re.findall(r'"([a-z_]+)"', re.search(r"const KITCHEN = new Set\(\[\.\.\.FOOD,(.*?)\]\)", src, re.S).group(1)))
    return food | extra


def shares(readings, kitchen):
    if not readings: return 0.0, 0.0
    app = sum(r.get("verb") in kitchen for r in readings) / len(readings)
    r1 = sum(r.get("verb") in kitchen or (r.get("verb") in ("idle", "none") and cooking_desc(r.get("desc", ""))) for r in readings) / len(readings)
    return round(app, 3), round(r1, 3)


if __name__ == "__main__":
    K = kitchen_set()
    for d in sorted(pathlib.Path(sys.argv[1]).iterdir()):
        if not (d / "server.json").exists(): continue
        s = json.loads((d / "server.json").read_text(encoding="utf-8"))
        a, b = shares(s.get("readings", []), K)
        print(f"{d.name:14} app_share={a:<6} r1_share={b:<6} app={'not_cooking' if a < 0.1 else 'cooking'} r1={'not_cooking' if b < 0.1 else 'cooking'}")
