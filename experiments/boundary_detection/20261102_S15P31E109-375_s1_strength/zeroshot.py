"""S15P31E109-375: CLIP 텍스트 인코더로 EK100 대상 이름(train 주석의 noun_class 대표 이름) 확률을 초마다 구하고,
앞뒤 창의 대상 분포 차이(젠슨-섀넌)를 경계 강도로 쓴다. 이미지 임베딩은 이미 뽑은 것을 그대로 쓴다(토큰 0).
정답 시각은 쓰지 않는다(이름 목록만 주석 어휘에서 가져옴).
"""
import csv
import functools

import numpy as np
import torch

import lab

PAIRS = {"b16": ("ViT-B-16", "laion2b_s34b_b88k", "ViT-B-16_laion2b_s34b_b88k"),
         "l14": ("ViT-L-14", "laion2b_s32b_b82k", "ViT-L-14_laion2b_s32b_b82k"),
         "sig2": ("ViT-B-16-SigLIP2", "webli", "ViT-B-16-SigLIP2_webli")}


@functools.lru_cache(maxsize=None)
def nouns():
    first = {}
    for r in csv.DictReader((lab.ROOT / "local-data/ek100_share_v1/data/EPIC_100_train.csv").open(encoding="utf-8")):
        first.setdefault(int(r["noun_class"]), r["noun"])
    names = []
    for k in sorted(first):
        n = first[k].split(":")
        names.append(" ".join(reversed(n)) if len(n) > 1 else n[0])
    return names


@functools.lru_cache(maxsize=None)
def text_feats(tag):
    import open_clip
    arch, pt, _ = PAIRS[tag]
    m, _, _ = open_clip.create_model_and_transforms(arch, pretrained=pt, device="cuda")
    tok = open_clip.get_tokenizer(arch)
    with torch.no_grad():
        t = m.encode_text(tok([f"a photo of {n} in a kitchen" for n in nouns()]).cuda()).float()
    return torch.nn.functional.normalize(t, dim=-1).cpu().numpy()


def noun_probs(vid, tag="b16", temp=100.0):
    e = lab.emb(PAIRS[tag][2], vid)
    z = temp * e @ text_feats(tag).T
    z -= z.max(1, keepdims=True)
    p = np.exp(z); p /= p.sum(1, keepdims=True)
    return p


def js_change(p, w=3):
    n = len(p)
    c = np.cumsum(np.vstack([np.zeros((1, p.shape[1])), p]), 0)
    s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - w), min(n, i + w)
        a = (c[i] - c[a0]) / (i - a0); b = (c[b1] - c[i]) / (b1 - i); m = (a + b) / 2
        kl = lambda x, y: float((x * np.log((x + 1e-9) / (y + 1e-9))).sum())  # noqa: E731
        s[i] = 0.5 * kl(a, m) + 0.5 * kl(b, m)
    return s


_TXT = {}


def text_embed(strings, tag="b16"):
    import open_clip
    arch, pt, _ = PAIRS[tag]
    key = (tag,)
    if key not in _TXT:
        m, _, _ = open_clip.create_model_and_transforms(arch, pretrained=pt, device="cuda")
        _TXT[key] = (m, open_clip.get_tokenizer(arch), {})
    m, tok, cache = _TXT[key]
    todo = [s for s in set(strings) if s not in cache]
    for i in range(0, len(todo), 256):
        with torch.no_grad():
            t = m.encode_text(tok(todo[i:i + 256]).cuda()).float()
        for s, f in zip(todo[i:i + 256], torch.nn.functional.normalize(t, dim=-1).cpu().numpy()):
            cache[s] = f
    return np.stack([cache[s] for s in strings])


def luna_text_change(vid, n, kind="b18", field="vo", w=2):
    """Luna 1fps 라벨 문장을 CLIP 글 임베딩으로 바꾸고 앞뒤 창 코사인 거리를 강도로 쓴다(바뀜 크기)."""
    import evaluate_runs as ev
    rows = ev.dense(lab.luna_rows(vid, kind), n)
    if field == "vo":
        txt = [f"{r.get('verb') or ''} {r.get('object') or ''}".strip() or "nothing" for r in rows]
    elif field == "obj":
        txt = [(r.get("object") or "nothing") for r in rows]
    else:
        txt = [(r.get("desc") or "nothing")[:200] for r in rows]
    e = text_embed(txt)
    from scorers import cos_change
    return cos_change(e[:n], w)
