"""S15P31E109-345: AI100에서 시험 영상 10편을 결정적으로 고른다.

규칙(사전 등록 2절과 같음):
- 최신 manifest의 클립만 쓴다.
- exclusions.json의 클립과 같은 원본(source_key)을 모두 뺀다.
- 길이 120~600초(비용 제한. 제약조건 자체에는 길이 제한이 없다).
- 원본마다 클립 하나(clip_sha256 정렬 순서로 첫 번째).
- seed 20261030으로 10편 표본.
실행: python select_clips.py  → selection.json
"""
import json
import pathlib
import random

HERE = pathlib.Path(__file__).resolve().parent
AI100 = HERE.parents[2] / "data/ai_training_100_20261021"
SEED, N, MIN_S, MAX_S = 20261030, 10, 120, 600


def main() -> None:
    clips = json.loads((AI100 / "manifest.json").read_text(encoding="utf-8"))["clips"]
    excluded = {c for s in json.loads((HERE / "exclusions.json").read_text(encoding="utf-8"))["sets"] for c in s["clips"]}
    excluded_sources = {c["source_key"] for c in clips if c["clip_sha256"] in excluded}
    pool, seen = [], set()
    for c in sorted(clips, key=lambda c: c["clip_sha256"]):
        if c["source_key"] in excluded_sources or not MIN_S <= c["duration_s"] <= MAX_S or c["source_key"] in seen:
            continue
        seen.add(c["source_key"])
        pool.append(c)
    chosen = random.Random(SEED).sample(pool, N)
    out = [{k: c[k] for k in ("clip_sha256", "source_key", "duration_s", "video", "labels")} for c in chosen]
    (HERE / "selection.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"후보 {len(pool)}편 중 {N}편, 합계 {sum(c['duration_s'] for c in out) / 60:.1f}분")


if __name__ == "__main__":
    main()
