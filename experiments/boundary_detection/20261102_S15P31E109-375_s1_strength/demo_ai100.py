"""S15P31E109-375 시연(정답 없음): AI100 클립에 S1→S4 경로(S1 강도 + 370의 Luna 120장 v4f 라벨 결합)를 적용하고
굵기 파라미터(분당 경계 수)별 구간을 보여 주는 로컬 HTML을 만든다. S4-LLM 층 1(큰 단계)도 함께 표시한다.
정확도 주장 없음(AI100은 사람 정답이 없다). 새 판독 호출은 S4-LLM(글만)뿐이다.
출력: local-data/s1_375_demo/ai100_granularity.html (저장소에 올리지 않음: 영상 썸네일 포함)
"""
import base64
import html
import io
import json
import sys

import numpy as np
import torch
from PIL import Image

import lab
import run_iter as ri
import s4_llm

A370 = lab.ROOT / "ai100_370/experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel"
lab.LUNA_RUNS["b120f"].append((str(A370 / "runs"), ("ai100_b120w448_v4f",)))
CLIPS = sys.argv[1:] or ["ai100-358e2b6408a2", "ai100-af9cbb996106", "ai100-499881c091ea"]
DENS = (2, 6, 12)
OUT = lab.ROOT / "local-data/s1_375_demo"


def ensure_emb(vids):
    import open_clip
    out = lab.WORK / "emb" / "ViT-B-16_laion2b_s34b_b88k"
    todo = [v for v in vids if not (out / f"{v}.npy").exists()]
    if not todo:
        return
    m, _, pre = open_clip.create_model_and_transforms("ViT-B-16", pretrained="laion2b_s34b_b88k", device="cuda")
    for v in todo:
        files = sorted((lab.WORK / "frames_1fps_640" / v).glob("*.jpg"))
        feats = []
        with torch.no_grad(), torch.autocast("cuda"):
            for i in range(0, len(files), 64):
                x = torch.stack([pre(Image.open(f).convert("RGB")) for f in files[i:i + 64]]).cuda()
                feats.append(torch.nn.functional.normalize(m.encode_image(x).float(), dim=-1).cpu().numpy())
        np.save(out / f"{v}.npy", np.concatenate(feats))


def thumb(v, t):
    f = lab.WORK / "frames_1fps_640" / v / f"{int(t):05d}.jpg"
    im = Image.open(f).convert("RGB")
    im.thumbnail((160, 90))
    b = io.BytesIO(); im.save(b, "JPEG", quality=70)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def main():
    ensure_emb(CLIPS)
    import evaluate_runs as ev
    parts = []
    for v in CLIPS:
        n = len(lab.emb(ri.B16, v))
        s = ri.lfuse(v, ("b120f",))
        rows = ev.dense(lab.luna_rows(v, "b120f"), n)
        s4 = s4_llm.run_video(v, {"duration": n}, lab.HERE / "runs" / "s4llm_b120f_ai100", "b120f")
        l1 = sorted(b["t"] for b in s4["boundaries"] if b["level"] == 1)
        parts.append(f"<h2>{html.escape(v)} · {n}초</h2>")
        rows_set = [(f"분당 {d}개", lab.pick(s, round(d * n / 60), dur=n)) for d in DENS]
        rows_set.insert(1, ("분당 2개 + 최소 간격 15초(앱 표시 규칙, EK100으로 검증 불가)", lab.pick(s, round(2 * n / 60), gap=15, dur=n)))
        for name, bounds in rows_set + [("S4-LLM 큰 단계(층 1)", l1)]:
            starts = [0.0] + list(bounds)
            cells = []
            for a, b in zip(starts, starts[1:] + [n]):
                t = int(min(n - 1, a + 0.5))
                from collections import Counter
                seg = [f"{r.get('verb') or ''} {r.get('object') or ''}".strip() for r in rows[int(a + 0.5):max(int(a + 0.5) + 1, int(b + 0.5))]]
                keep = [x for x in seg if x.split(" ")[0] not in ("none", "idle", "")] or seg
                name_ = Counter(keep).most_common(1)[0][0] if keep else ""
                cells.append(f"<div class=seg><img src='{thumb(v, min(n - 1, int((a + b) / 2)))}'><div>{int(a)}~{int(b)}초</div>"
                             f"<div class=lab>{html.escape(name_)}</div></div>")
            parts.append(f"<h3>{name} → 구간 {len(starts)}개</h3><div class=row>{''.join(cells)}</div>")
    page = f"""<!doctype html><meta charset=utf-8><title>굵기 파라미터 시연</title>
<style>body{{font-family:sans-serif;background:#fff;color:#111;margin:16px}}.row{{display:flex;flex-wrap:wrap;gap:6px}}
.seg{{width:160px;font-size:12px}}.seg img{{width:160px;border-radius:4px}}.lab{{color:#555}}h3{{margin:14px 0 6px;font-size:15px}}</style>
<h1>AI100 굵기 파라미터 시연 (S15P31E109-375)</h1>
<p>S1 강도 + Luna 120장 v4f 라벨 결합(잠금 세트 EK100에서 출발점 대비 +0.041로 확인된 방식)을 AI100에 적용했다.
<b>AI100에는 사람 정답이 없어 정확도 주장은 없다.</b> 구간 이름은 구간 안에서 가장 많이 나온 Luna 라벨(손 없음·쉼 제외), 썸네일은 구간 가운데 초다.</p>
{''.join(parts)}"""
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ai100_granularity.html").write_text(page, encoding="utf-8")
    print(OUT / "ai100_granularity.html")


if __name__ == "__main__":
    main()
