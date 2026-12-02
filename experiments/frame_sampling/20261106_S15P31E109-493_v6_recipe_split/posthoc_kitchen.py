"""사후 탐색 (S15P31E109-470, 사전 등록 없음, 모델 호출 없음): v6처럼 동작을 자기 말로 쓴 판독에서도 앱의 요리 판정
(-467 cooking_share: 주방 동작 비율, 0.1 미만이면 요리 아님)을 낼 수 있는가.

1차 B(v6)에서 계란채소치즈볶음·불고기 42eb의 cooking_share가 0이었다. 동작 이름이 "stirring", "frying"처럼 -ing 꼴이라
앱의 사전 단어("stir")와 글자가 달랐기 때문이다. 여기서는 기본형으로 돌리고(-ing, 겹자음) 비슷한 말을 사전 단어로 묶은 뒤
같은 비율을 다시 낸다. A(v4f_e3)는 사전 단어 그대로라 값이 바뀌지 않아야 한다.

  python posthoc_kitchen.py   → runs/posthoc_kitchen.json
"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
# apps/cooking_app/src/lib/readsteps.ts KITCHEN (FOOD + 주방 일), 2026-11-06 master
FOOD = {"cut", "peel", "tear", "grate", "stir", "mix", "whisk", "knead", "mash", "press_food", "flip", "coat", "season",
        "add", "pour", "wash_food", "soak", "drain", "transfer", "arrange"}
KITCHEN = FOOD | {"heat", "lid", "faucet", "wash_tool", "discard", "wipe", "inspect"}
# 사전에 없는 흔한 조리 말 → 가장 가까운 사전 단어
SYN = {"fry": "heat", "saute": "heat", "simmer": "heat", "boil": "heat", "cook": "heat", "melt": "heat", "grill": "heat",
       "bake": "heat", "roast": "heat", "toast": "heat", "turn on": "heat", "turn off": "heat",
       "chop": "cut", "slice": "cut", "dice": "cut", "mince": "cut", "crack": "cut", "break": "cut",
       "sprinkle": "season", "salt": "season", "scramble": "stir", "toss": "flip", "scrape": "stir", "press": "press_food",
       "plate": "transfer", "serve": "transfer", "wash": "wash_tool", "rinse": "wash_food"}


def base(word: str) -> str:
    w = word.lower().strip()
    w = re.sub(r"\bno hands visible\b|\bno hands\b", "none", w)
    known = KITCHEN | set(SYN)

    def lemma(t: str) -> str:
        # -ing / -ed / -s: try the plain cut, a doubled last letter (stirring → stir) and an added e (baking → bake), and keep
        # the first candidate that is a known word; otherwise the plain cut (unknown words stay unknown either way)
        for suf in ("ing", "ed", "s"):
            if t.endswith(suf) and len(t) > len(suf) + 2:
                s = t[: -len(suf)]
                for c in (s, s[:-1] if len(s) > 2 and s[-1] == s[-2] else None, s + "e"):
                    if c and c in known:
                        return c
                return s
        return t

    out = [lemma(t) for t in w.split()]
    w = " ".join(out)
    return SYN.get(w, SYN.get(out[0], w) if out else w)


def share(rows: list[dict], field: str) -> tuple[float, float]:
    raw = [str(r.get(field) or "") for r in rows]
    if not raw:
        return 0.0, 0.0
    return (sum(x in KITCHEN for x in raw) / len(raw), sum(base(x) in KITCHEN for x in raw) / len(raw))


def main():
    out = []
    for arm, field in (("a_v4f_e3", "verb"), ("b_v6", "action")):
        for f in sorted((HERE / "runs" / arm).glob("*/labels.json")):
            rows = json.loads(f.read_text(encoding="utf-8"))
            if not rows:
                continue
            raw, norm = share(rows, field)
            out.append(dict(arm=arm, key=f.parent.name, frames=len(rows), share_app=round(raw, 3), share_normalized=round(norm, 3),
                            app_says_cooking=raw >= 0.1, normalized_says_cooking=norm >= 0.1))
    (HERE / "runs" / "posthoc_kitchen.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in out:
        print(f"{r['arm']:9} {r['key']:15} 앱 {r['share_app']:.3f} → 정규화 {r['share_normalized']:.3f}  "
              f"{'요리' if r['app_says_cooking'] else '요리 아님'} → {'요리' if r['normalized_says_cooking'] else '요리 아님'}")


if __name__ == "__main__":
    main()
