"""평가 v2: 재료 투입 이벤트 채점 (2026-10-21, 새 방법 실행 전 고정).

이벤트: 사람 라벨 중 ^(adding|add) 로 시작하는 구간(이전 실험과 동일).
적중: 예측 시각이 [start-1s, end+1s] 안. GT 구간마다 창 안의 미사용 예측 중 재료가 맞는 것을 우선 배정(일대일).
재료:
  strict   — 정규화 토큰 겹침 + 별칭(ALIASES)
  category — strict 이거나, 한쪽이 범주어(vegetables, seasoning…)이고 다른 쪽이 그 범주에 속하거나,
             GT가 범위 없는 일반어(ingredients, mixture…)뿐이면 어떤 재료든 인정
주 지표: category 기준 시점+재료 재현율(사람 라벨 투입 중 맞힌 비율).
정밀도: 라벨이 모든 투입을 표시하지 않으므로 하한값이다.
  precision_all     — 배정되지 않은 모든 예측을 오답으로 계산
  precision_outside — 다른 투입 구간 창 안에 들어간 여분 예측(같은 구간의 두 번째 재료 등)은 제외
예측 병합: 같은 재료 이름(정규화)이 3초 이내 반복되면 하나로 합친다(묶음 경계 중복 제거). 다른 재료는 합치지 않는다.
"""
import re

ADD_RX = re.compile(r"^(adding|add)\b", re.I)
TOL = 1.0
MERGE_S = 3.0

STOP = {"the", "a", "an", "and", "of", "to", "into", "in", "on", "with", "some", "more", "then", "it", "them",
        "chopped", "sliced", "diced", "minced", "shredded", "grated", "marinated", "cooked", "fresh", "dark",
        "light", "mixed", "fried", "stir", "fry", "scramble", "cook", "combine", "continue", "stirring", "add",
        "adding", "finish", "mixture_of", "wtih", "wit", "pan", "wok", "pot"}

ALIASES = {
    "spaghetti": "pasta", "penne": "pasta", "linguine": "pasta", "fettuccine": "pasta", "macaroni": "pasta",
    "prawn": "shrimp", "scallion": "green_onion", "spring_onion": "green_onion", "chive": "green_onion",
    "veggie": "vegetable", "veg": "vegetable", "parmigiano": "parmesan", "eggs": "egg", "yolk": "egg",
    "noodle": "noodle", "vermicelli": "noodle", "dangmyeon": "noodle", "udon": "noodle", "ramen": "noodle",
    "msg": "seasoning", "condiment": "seasoning", "spice": "seasoning", "sesame_seed": "sesame",
    "olive_oil": "oil", "cooking_oil": "oil", "vegetable_oil": "oil", "lard": "oil",
    "soy_sauce": "soy", "bulgogi": "beef", "green": "greens",
}
PHRASES = ["green onion", "spring onion", "bok choy", "soy sauce", "oyster sauce", "tomato sauce", "black pepper",
           "bell pepper", "sesame seed", "olive oil", "cooking oil", "vegetable oil", "glass noodle", "bean sprout",
           "chili flake", "chili powder", "garlic powder", "fish sauce"]

CATEGORIES = {
    "vegetable": {"onion", "garlic", "carrot", "cabbage", "green_onion", "leek", "bell_pepper", "pepper", "zucchini",
                  "bok_choy", "spinach", "lettuce", "broccoli", "potato", "tomato", "cucumber", "celery", "corn",
                  "pea", "bean_sprout", "parsley", "herb", "basil", "kimchi", "mushroom", "enoki", "shiitake",
                  "greens", "green", "chili", "jalapeno", "eggplant", "radish", "kale"},
    "greens": {"green_onion", "spinach", "lettuce", "bok_choy", "parsley", "herb", "basil", "kale", "green", "leek"},
    "mushroom": {"mushroom", "enoki", "shiitake", "oyster_mushroom"},
    "meat": {"beef", "pork", "chicken", "bacon", "ham", "sausage", "mince", "lamb", "duck"},
    "seafood": {"shrimp", "squid", "fish", "crab", "clam", "mussel", "octopus", "scallop"},
    "seasoning": {"salt", "pepper", "black_pepper", "sugar", "sesame", "seasoning", "garlic_powder", "chili_flake",
                  "chili_powder", "gochugaru", "paprika", "oregano", "herb", "powder", "stock_powder", "msg"},
    "sauce": {"sauce", "soy", "soy_sauce", "oyster_sauce", "tomato_sauce", "ketchup", "gochujang", "paste",
              "vinegar", "fish_sauce", "mirin", "wine"},
    "liquid": {"water", "broth", "stock", "milk", "cream", "wine"},
    "dairy": {"cheese", "parmesan", "mozzarella", "milk", "cream", "butter"},
    "grain": {"rice", "pasta", "noodle", "glass_noodle"},
    "oil": {"oil", "butter", "lard"},
}
GENERIC = {"ingredient", "ingredients", "mixture", "everything", "food", "content", "contents", "filling", "topping"}


def _singular(w):
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("oes"):
        return w[:-2]
    if w.endswith("es") and w[:-2].endswith(("sh", "ch", "x", "s")):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def tokens(text):
    t = (text or "").lower()
    for p in PHRASES:
        t = t.replace(p, p.replace(" ", "_")).replace(p + "s", p.replace(" ", "_"))
    out = set()
    for w in re.findall(r"[a-z_]+", t):
        if w in STOP:
            continue
        w = _singular(w)
        out.add(ALIASES.get(w, w))
    return out


def _cats(tok):
    return {c for c, members in CATEGORIES.items() if tok in members or tok == c}


def ingredient_match(pred, gt_label):
    """반환: (strict, category)."""
    gt = tokens(ADD_RX.sub("", gt_label.strip()))
    pr = tokens(pred)
    if not pr:
        return False, False
    strict = bool(pr & gt)
    if strict:
        return True, True
    if gt and gt <= GENERIC | {"ingredient"}:
        return False, True
    if not (gt - GENERIC):
        return False, True
    for g in gt:
        for p in pr:
            if g in CATEGORIES and (p in CATEGORIES[g] or p == g):
                return False, True
            if p in CATEGORIES and g in CATEGORIES[p]:
                return False, True
    return False, False


def gt_events(labels):
    return [{"start_s": s, "end_s": e, "label": l} for s, e, l in labels if ADD_RX.search(l.strip())]


def merge_preds(preds):
    out = []
    for p in sorted(preds, key=lambda p: p["time_s"]):
        key = " ".join(sorted(tokens(p["ingredient"])))
        dup = next((o for o in reversed(out) if o["_key"] == key and p["time_s"] - o["last_s"] <= MERGE_S), None)
        if dup:
            dup["last_s"] = p["time_s"]
        else:
            out.append(dict(p, last_s=p["time_s"], _key=key))
    return [{k: v for k, v in o.items() if k != "_key"} for o in out]


def evaluate(preds, gts):
    preds = merge_preds([p for p in preds if p.get("ingredient")])
    used, rows = set(), []
    for g in gts:
        inwin = [i for i, p in enumerate(preds) if i not in used and g["start_s"] - TOL <= p["time_s"] <= g["end_s"] + TOL]
        best, best_m = None, (False, False)
        for i in inwin:
            m = ingredient_match(preds[i]["ingredient"], g["label"])
            if best is None or (m[1], m[0]) > (best_m[1], best_m[0]):
                best, best_m = i, m
        if best is not None:
            used.add(best)
        rows.append({"gt_start_s": g["start_s"], "gt_end_s": g["end_s"], "gt": g["label"],
                     "pred_s": preds[best]["time_s"] if best is not None else None,
                     "pred_ingredient": preds[best]["ingredient"] if best is not None else None,
                     "time_hit": best is not None, "strict_ok": best_m[0], "category_ok": best_m[1]})
    unassigned = [p for i, p in enumerate(preds) if i not in used]
    inside = [p for p in unassigned if any(g["start_s"] - TOL <= p["time_s"] <= g["end_s"] + TOL for g in gts)]
    n = len(gts)
    tp_c = sum(r["category_ok"] for r in rows)
    out = {"gt": n, "pred": len(preds), "time_hits": sum(r["time_hit"] for r in rows),
           "strict_ok": sum(r["strict_ok"] for r in rows), "category_ok": tp_c,
           "extra_inside_add_windows": len(inside), "outside_predictions": len(unassigned) - len(inside),
           "rows": rows, "unassigned_predictions": unassigned}
    return out


def summarize(evals):
    gt = sum(e["gt"] for e in evals)
    pred = sum(e["pred"] for e in evals)
    c = sum(e["category_ok"] for e in evals)
    s = sum(e["strict_ok"] for e in evals)
    t = sum(e["time_hits"] for e in evals)
    outside = sum(e["outside_predictions"] for e in evals)
    return {"gt_events": gt, "pred_events": pred, "time_recall": round(t / gt, 4) if gt else None,
            "recall_category": round(c / gt, 4) if gt else None, "recall_strict": round(s / gt, 4) if gt else None,
            "category_ok": c, "strict_ok": s, "time_hits": t,
            "precision_all_lower_bound": round(c / pred, 4) if pred else None,
            "precision_outside_lower_bound": round(c / (t + outside), 4) if (t + outside) else None,
            "outside_predictions": outside}
