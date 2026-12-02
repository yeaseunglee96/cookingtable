"""1단계: 370 v4f 1초 판독과 402 4판 3초 판독의 글(동사·대상, 대상, desc)을 EmbeddingGemma-2 글 임베딩으로 바꿔 둔다. 같은 글은 한 번만.

  python text_emb.py   → cache/E.npy, cache/texts.json (약 94MB, 커밋하지 않음. GPU 약 1분)
"""
import json, pathlib, sys
import numpy as np, torch
WS = pathlib.Path(r"C:/Users/SSAFY/Desktop/robotable_hj_workspace")
L370 = WS / "shared-data/ai100_370/experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/runs/ai100_b120w448_v4f"
LR3 = WS / "S15P31E109-402-loop/experiments/boundary_detection/20261103_S15P31E109-402_feedback_loop/runs/dev10_v4_read3"
OUT = pathlib.Path(__file__).resolve().parent / "cache"; OUT.mkdir(parents=True, exist_ok=True)
def fields(r):
    v, o, d = (r.get("verb") or ""), str(r.get("object") or "").strip(), (r.get("desc") or "")[:200]
    return {"vo": f"{v} {o}".strip() or "nothing", "obj": o or "nothing", "desc": d or "nothing"}
texts = set()
for src in (L370, LR3):
    for p in src.glob("ai100-*/labels.json"):
        for r in json.loads(p.read_text(encoding="utf-8")):
            texts |= set(fields(r).values())
texts = sorted(texts); print("고유 글", len(texts), flush=True)
from sentence_transformers import SentenceTransformer
m = SentenceTransformer("google/embeddinggemma-2", device="cuda", config_kwargs={"audio_config": None}, model_kwargs={"torch_dtype": torch.float32})
E = m.encode(texts, batch_size=128, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
np.save(OUT / "E.npy", E); (OUT / "texts.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
print("완료", E.shape)
