"""S15P31E109-345: 판독마다 다르게 부르는 대상 이름을 결정적으로 맞추면 대상 키 일관성이 얼마나 오르는가. 모델 호출 없음.

실행 하나의 이름만 보고 처리할 수 있어야 서비스에 쓸 수 있으므로, 다른 실행의 이름을 보지 않는 규칙만 쓴다.
- raw:  소문자·공백 정리(지금까지와 같음)
- head: 마지막 단어(머리 명사)만 남기고 간단한 복수 → 단수(-ies→y, -es/-s 제거, 단 -ss·-us 유지)
- clip: head 뒤, 고정 어휘(아래 VOCAB) 중 CLIP ViT-B/32 텍스트 임베딩 코사인이 가장 높은 단어로 바꾼다(문턱 THRESH 미만이면 head 그대로)
초 단위 일치율은 빈 대상을 직전 대상으로 이어 받은 키(s4_rules.keyseq와 같은 방식)로 잰다.
실행(clip 단계는 GPU 가상환경): python object_norm.py --runs v4lb18-a v4lb18-b v4lb18-c v4lb18-d
"""
import argparse
import itertools
import json
import re

import numpy as np

from evaluate import HERE

# 조리 장면에서 자주 나오는 대상의 고정 어휘. 실행 결과를 보고 고른 것이 아니라 일반 주방 물건·재료 범주다.
VOCAB = ["bowl", "plate", "pot", "pan", "lid", "knife", "board", "spoon", "ladle", "spatula", "chopsticks", "whisk",
         "tongs", "cloth", "paper", "bottle", "jar", "cup", "tray", "sink", "faucet", "counter", "stove", "burner",
         "shaker", "sieve", "grater", "peeler", "container", "bag", "egg", "yolk", "onion", "garlic", "meat", "beef",
         "pork", "chicken", "fish", "tofu", "vegetable", "lettuce", "cabbage", "carrot", "potato", "noodle", "rice",
         "sauce", "oil", "salt", "pepper", "sugar", "butter", "cheese", "bread", "fruit", "lemon", "herb", "food"]
THRESH = 0.85


def head(name: str) -> str:
    w = re.sub(r"[^a-z ]", " ", (name or "").lower()).split()
    if not w:
        return ""
    h = w[-1]
    if h.endswith("ies") and len(h) > 4:
        h = h[:-3] + "y"
    elif h.endswith(("ches", "shes", "xes", "oes")):
        h = h[:-2]
    elif h.endswith("s") and not h.endswith(("ss", "us")) and len(h) > 3:
        h = h[:-1]
    return h


def clip_mapper():
    import open_clip
    import torch
    model, _, _ = open_clip.create_model_and_transforms("ViT-B-32", pretrained="laion2b_s34b_b79k")
    tok = open_clip.get_tokenizer("ViT-B-32")
    model.eval()
    with torch.no_grad():
        V = model.encode_text(tok([f"a photo of a {v}" for v in VOCAB])).float()
        V = torch.nn.functional.normalize(V, dim=-1)
    cache = {}

    def m(h: str) -> str:
        if not h or h in VOCAB:
            return h
        if h not in cache:
            with torch.no_grad():
                e = torch.nn.functional.normalize(model.encode_text(tok([f"a photo of a {h}"])).float(), dim=-1)
            s = (e @ V.T)[0]
            i = int(torch.argmax(s))
            cache[h] = VOCAB[i] if float(s[i]) >= THRESH else h
        return cache[h]
    return m


def keys(rows: list, f) -> list:
    out, last = [], None
    for r in rows:
        o = f(r.get("object") or "")
        last = o or last
        out.append(last)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", default=["v4lb18-a", "v4lb18-b", "v4lb18-c", "v4lb18-d"])
    ap.add_argument("--no-clip", action="store_true")
    a = ap.parse_args()
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    lab = {r: [json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
               for c in clips] for r in a.runs}
    fns = {"raw": lambda s: " ".join(s.lower().split()), "head": head}
    if not a.no_clip:
        cm = clip_mapper()
        fns["clip"] = lambda s: cm(head(s))
    out = {}
    for name, f in fns.items():
        ag = []
        for ra, rb in itertools.combinations(a.runs, 2):
            ka = [keys(x, f) for x in lab[ra]]
            kb = [keys(x, f) for x in lab[rb]]
            ag.append(float(np.mean([np.mean([p == q for p, q in zip(x, y)]) for x, y in zip(ka, kb)])))
        vocab = len({f(r.get("object") or "") for x in lab[a.runs[0]] for r in x})
        out[name] = {"pair_agreement": ag, "mean": float(np.mean(ag)), "distinct_names_run0": vocab}
        print(f"{name:5s} object agreement mean {np.mean(ag):.3f} (range {min(ag):.3f}-{max(ag):.3f})  distinct names in {a.runs[0]}: {vocab}")
    (HERE / "runs" / "object_norm.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
