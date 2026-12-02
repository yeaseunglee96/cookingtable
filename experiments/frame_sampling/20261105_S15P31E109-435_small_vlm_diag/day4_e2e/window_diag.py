"""창 경계 진단 (S15P31E109-483, Codex 검토 2026-11-06 반영). 모델 호출 없음.

같은 판독 캐시에서 다음을 센다(판독 = 3초 1장, 8장 = 24초 창, 창은 겹치지 않음):
  - 창 경계 집중률: 라벨 변화(fine.py 규칙) 중 창의 첫 프레임에서 생긴 비율. 변화가 고르게 나면 1/8 = 12.5%
  - 창 안 고정률: 8장 모두 같은 라벨인 창의 비율
  - 참조 쪽 비교: 같은 창에서 F5 Luna 1초 참조(by_d 8)에 경계가 하나 이상 있는 창 중, 판독 라벨이 창 안에서 고정된 비율(실제 변화가 있는데 놓친 창)
  - 실패: failed 프레임 비율, 가장 긴 연속 실패(프레임)

  python day4_e2e/window_diag.py
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fine as F  # noqa: E402
L = F.L


def main():
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    out = {}
    print("| 판독 | 변화 수 | 창 경계 집중률 | 창 안 고정률 | 참조 경계 있는 창 중 고정 | 형식 실패 프레임 | 최장 연속 실패 | 동작 비운 프레임 |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for name in F.READS:
        ch = at_edge = wins = fixed = refwins = ref_fixed = frames = failed = longest = empty_nv = 0
        per = {}
        for v in L.CLIPS:
            rows = F.rows_of(name, v)
            ref = refs[v]["by_d"]["8"]
            run, prev, prev_t = 0, None, None
            byw = {}
            for r in rows:
                t = int(r["t"]); frames += 1
                w = t // 24
                byw.setdefault(w, []).append(r)
                if r.get("visibility") == "failed":
                    failed += 1; run += 1; longest = max(longest, run); continue
                if not (r.get("verb") or r.get("object")):
                    empty_nv += 1; continue  # not_visible 등으로 동작·대상을 비운 프레임(형식 실패 아님). 경계 규칙에서는 앞 라벨을 잇는다
                run = 0
                k = F.key(r)
                if prev is not None and k != prev:
                    ch += 1
                    at_edge += (t % 24 == 0)
                prev = k
            cf = 0
            for w, rs in byw.items():
                ks = {F.key(r) for r in rs if r.get("visibility") != "failed" and (r.get("verb") or r.get("object"))}
                if len(rs) < 2 or not ks:
                    continue
                wins += 1
                f = len(ks) == 1
                fixed += f
                has_ref = any(w * 24 < b < w * 24 + 24 for b in ref)
                if has_ref:
                    refwins += 1; ref_fixed += f
                cf += f
            per[v] = dict(windows=len(byw), fixed_windows=cf)
        out[name] = dict(changes=ch, edge_share=round(at_edge / ch, 3) if ch else None, windows=wins, fixed_share=round(fixed / wins, 3),
                         ref_windows=refwins, fixed_among_ref=round(ref_fixed / refwins, 3) if refwins else None,
                         frames=frames, failed_share=round(failed / frames, 4), empty_label_share=round(empty_nv / frames, 4), longest_failed_run=longest, per_clip=per)
        o = out[name]
        print(f"| {name} | {ch} | {o['edge_share']} | {o['fixed_share']} | {o['fixed_among_ref']} | {o['failed_share']} | {longest} | {o['empty_label_share']} |")
    (HERE / "window_diag.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
