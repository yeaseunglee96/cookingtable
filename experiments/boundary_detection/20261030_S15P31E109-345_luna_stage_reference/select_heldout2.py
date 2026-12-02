"""S15P31E109-345: 최종 판독 방식 확인용 미관측 세트 2(selection_heldout2.json)를 결정적으로 고른다.

규칙(2026-10-30, 사용자가 범위 선택):
- 최신 AI100 manifest의 클립 중 길이 60~900초.
- exclusions.json의 원본, 시험 영상 10편(selection.json)과 확인 4편(selection_heldout.json)의 원본을 모두 뺀다.
- 원본마다 한 편(clip_sha256 정렬 순서로 첫 번째). 조건을 만족하는 클립을 모두 쓴다(표본 추출 없음).
실행: python select_heldout2.py → selection_heldout2.json
"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
AI100 = HERE.parents[2] / "data/ai_training_100_20261021"
MIN_S, MAX_S = 60, 900


def main() -> None:
    clips = json.loads((AI100 / "manifest.json").read_text(encoding="utf-8"))["clips"]
    excluded = {c for s in json.loads((HERE / "exclusions.json").read_text(encoding="utf-8"))["sets"] for c in s["clips"]}
    used = {c["source_key"] for c in clips if c["clip_sha256"] in excluded}
    for f in ("selection.json", "selection_heldout.json"):
        used |= {c["source_key"] for c in json.loads((HERE / f).read_text(encoding="utf-8"))}
    out, seen = [], set()
    for c in sorted(clips, key=lambda c: c["clip_sha256"]):
        if c["source_key"] in used or c["source_key"] in seen or not MIN_S <= c["duration_s"] <= MAX_S:
            continue
        seen.add(c["source_key"])
        out.append({k: c[k] for k in ("clip_sha256", "source_key", "duration_s", "video", "labels")})
    (HERE / "selection_heldout2.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)}편, 합계 {sum(c['duration_s'] for c in out) / 60:.1f}분")


if __name__ == "__main__":
    main()
