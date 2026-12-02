"""Luna 1초 라벨의 낱말 정리 규칙(N1~N5). 판독 하나만 보고 바꾼다(다른 판독을 보지 않는다).

행 = {t, verb, object, desc}. 정리는 verb·object만 바꾸고 t·desc는 그대로 둔다.
N1 표기 통일 → N2(+빈·뭉뚱그린 대상 이어 쓰기) → N3(+손으로 정한 동사 묶음) / N4(+CLIP 글 묶기, 전체 어휘) / N5(+영상별 고정 어휘)
"""
import re

ADJ = {"small", "large", "big", "mixing", "sliced", "chopped", "raw", "cooked", "fresh", "whole", "empty", "clean", "dirty"}
GENERIC = {"food", "ingredient", "ingredients", "vegetable", "vegetables", "item", "items", "mixture", "thing", "object", "contents"}
NO_ACTION = {"idle", "none", ""}
# N3: 개발 세트 혼동표를 보고 정한 동사 묶음(실행 전 고정). 손 쓰는 동작·섞기·누르기만 묶고 자르기·놓기처럼 장면이 다른 것은 남긴다.
VERB_GROUPS = {
    "handle": {"reach", "grasp", "lift", "hold", "carry"},
    "mix": {"mix", "stir", "knead", "whisk", "toss"},
    "press": {"press_food", "mash", "press"},
}
VERB_MAP = {v: g for g, vs in VERB_GROUPS.items() for v in vs}


def _clean(w):
    return re.sub(r"\s+", " ", str(w or "").replace("_", " ").strip().lower())


def singular(w, vocab):
    """끝 s·es를 뗀 꼴이 어휘에 있으면 단수로(herbs→herb, green onions→green onion)."""
    if w.endswith("es") and w[:-2] in vocab:
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and w[:-1] in vocab:
        return w[:-1]
    return w


def obj1(w, vocab):
    w = _clean(w)
    parts = w.split(" ")
    while len(parts) > 1 and parts[0] in ADJ:
        parts = parts[1:]
    w = " ".join(parts)
    if w == "board":
        w = "cutting board"
    return singular(w, vocab)


def verb1(v):
    v = _clean(v).replace(" ", "_")
    return "none" if v in NO_ACTION else v


def n1(rows, vocab):
    return [{**r, "object": obj1(r.get("object"), vocab), "verb": verb1(r.get("verb"))} for r in rows]


def carry(rows):
    """빈 대상과 뭉뚱그린 대상(food·ingredient…)을 바로 앞의 구체적인 대상으로 채운다. 맨 앞은 뒤에서 처음 나오는 대상."""
    objs = [r["object"] if r["object"] and r["object"] not in GENERIC else None for r in rows]
    first = next((o for o in objs if o), "")
    out, last = [], first
    for r, o in zip(rows, objs):
        last = o or last
        out.append({**r, "object": last})
    return out


def n2(rows, vocab):
    return carry(n1(rows, vocab))


def n3(rows, vocab):
    return [{**r, "verb": VERB_MAP.get(r["verb"], r["verb"])} for r in n2(rows, vocab)]


class Clusterer:
    """CLIP 글 임베딩 코사인으로 낱말을 대표 낱말에 묶는다. 대표는 개발 세트에서 자주 나온 순서로 정한다."""

    def __init__(self, embed, reps_by_freq, tau, prompt):
        self.embed, self.tau, self.prompt = embed, tau, prompt
        self.reps, self.rep_e, self.map = [], None, {}
        import numpy as np
        self.np = np
        for w in reps_by_freq:
            self.assign(w, grow=True)

    def _e(self, w):
        return self.embed([self.prompt.format(w.replace("_", " "))])[0]

    def assign(self, w, grow=False):
        if w in self.map:
            return self.map[w]
        if not w or w == "none":
            self.map[w] = w
            return w
        e = self._e(w)
        if self.reps:
            sims = self.rep_e @ e
            j = int(self.np.argmax(sims))
            if sims[j] >= self.tau:
                self.map[w] = self.reps[j]
                return self.reps[j]
        self.map[w] = w
        if grow:  # 개발 어휘만 대표가 될 수 있다. 시험에서 처음 보는 낱말은 묶이지 않으면 그대로 둔다
            self.reps.append(w)
            self.rep_e = e[None] if self.rep_e is None else self.np.vstack([self.rep_e, e])
        return w


def n4(rows, vocab, ocl, vcl):
    return [{**r, "object": ocl.assign(r["object"]), "verb": vcl.assign(r["verb"])} for r in n2(rows, vocab)]


def n5(rows, vocab, embed, rare, tau=0.75):
    """영상별 고정 어휘: 이 판독에서 비율 rare 미만인 낱말을, 같은 판독의 자주 나온 낱말 중 가장 가까운 것(코사인 ≥ tau)으로 바꾼다."""
    import collections
    import numpy as np
    rows = n2(rows, vocab)
    out = rows
    for field, prompt in (("object", "a photo of {} in a kitchen"), ("verb", "a person {} food in a kitchen")):
        cnt = collections.Counter(r[field] for r in out)
        tot = sum(cnt.values())
        keep = [w for w, c in cnt.most_common() if c / tot >= rare and w and w != "none"]
        drop = [w for w in cnt if w not in keep and w and w != "none"]
        if not keep or not drop:
            continue
        ke = embed([prompt.format(w.replace("_", " ")) for w in keep])
        de = embed([prompt.format(w.replace("_", " ")) for w in drop])
        sims = de @ ke.T
        m = {}
        for i, w in enumerate(drop):
            j = int(np.argmax(sims[i]))
            m[w] = keep[j] if sims[i, j] >= tau else w
        out = [{**r, field: m.get(r[field], r[field])} for r in out]
    return out
