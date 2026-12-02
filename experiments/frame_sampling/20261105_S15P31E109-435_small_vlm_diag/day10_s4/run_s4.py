"""LoRA 2B 판독을 S4(레시피 단계)까지 잇기 (S15P31E109-494, preregistration.md). day4 group.py를 그대로 쓰고 판독만 바꾼다.

판독(개발10, day9 같은 실행의 연속 A 출력):
  2b_lora  : day9 ckpt_ep2(LoRA 2바퀴)  ← ../day9_lora/runs/pod/eval/dev_ckpt_ep2.jsonl
  2b_base9 : day9 base(같은 실행 재판독)  ← ../day9_lora/runs/pod/eval/dev_base.jsonl

  python day10_s4/run_s4.py prompts            서버 묶기 지시문 → day10_s4/group_prompts.json
  python day10_s4/run_s4.py luna               Luna 묶기 → day10_s4/runs/group_luna/<판독>/<클립>/steps.json
  python day10_s4/run_s4.py score              404 레시피 단계 참조로 채점 → day10_s4/group_results.json
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day4_e2e"))
import fine as F  # noqa: E402
import group as G  # noqa: E402

SRC = {"2b_lora": HERE.parent / "day9_lora/runs/pod/eval/dev_ckpt_ep2.jsonl",
       "2b_base9": HERE.parent / "day9_lora/runs/pod/eval/dev_base.jsonl"}
_cache = {}


def rows_of(name, v):
    if name not in SRC:
        raise KeyError(name)
    if name not in _cache:
        by = {}
        for line in SRC[name].read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                by.setdefault(r["clip"], []).extend(r["rows"])
        _cache[name] = {k: sorted(x, key=lambda r: r["t"]) for k, x in by.items()}
    return _cache[name][v]


F.rows_of = rows_of          # group.prompt_of가 쓰는 판독 읽기만 바꾼다
G.RUNS = HERE / "runs"       # 출력은 이 폴더에만
G.HERE = HERE                # score()의 group_results.json도 이 폴더에

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "prompts":
        sys.argv = [sys.argv[0], "prompts", *SRC]
        G.main()
    elif cmd == "luna":
        sys.argv = [sys.argv[0], "luna", *SRC]
        G.main()
    elif cmd == "score":
        G.score()
