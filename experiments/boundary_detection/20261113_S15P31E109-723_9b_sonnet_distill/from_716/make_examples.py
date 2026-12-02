"""선생 답(teacher/*.json) → 학습 예제(examples.json). 정의는 PREREG.md 3절.

한 예제 = 한 (클립, 어긋남)의 연속한 묶음 사진 몇 장(앞에서부터 차례로 끊는다. 최대 4장, 사진 토큰 어림 합 6,000 이하, 적어도 1장).
지시문 = 4-7 app_flow.read_prompt(그 묶음에 든 시각들, 묶음 수, every)  ← 27B가 채점 때 받는 지시문과 같은 틀.
목표 = Sonnet이 낸 판독 줄 가운데 그 시각들의 줄만, Sonnet 답의 칸 순서 그대로 빈칸 없는 JSON {"seconds":[...]}.
빼는 것: 판독 실패(JSON 없음)이거나 읽은 줄이 사진 수의 절반(정수 나눗셈) 미만인 선생 답 전체, 목표 줄이 그 예제 사진 수의 절반 미만인 예제.
바퀴 수: 어긋남 0만 있으면 2바퀴, 둘 이상이면 1바퀴(PREREG 3절).
python make_examples.py <WORK>  → <WORK>/examples.json
"""
import hashlib, json, math, pathlib, sys

from PIL import Image

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-701_apifree_pipeline" / "pod"))
import app_flow as A  # noqa: E402

MAX_SHEETS, TOKEN_BUDGET = 4, 6000


def tokens(p):
    w, h = Image.open(p).size
    return math.ceil(w / 32) * math.ceil(h / 32)


def main():
    work = pathlib.Path(sys.argv[1])
    man = json.loads((work / "manifest.json").read_text(encoding="utf-8"))["clips"]
    ex, dropped, used = [], [], set()
    for f in sorted((work / "teacher").glob("*_o*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        cid, o, times, every = r["clip"], r["offset"], r["times"], r["every"]
        if not r["ok"] or r["n_rows"] < len(times) // 2:
            dropped.append(dict(item=f.stem, why="teacher_unread", n_rows=r["n_rows"], frames=len(times))); continue
        used.add(o)
        by_t = {}
        for row in r["rows"]:
            try:
                by_t.setdefault(int(float(row["t"])), row)
            except Exception:
                pass
        k = 0; nsh = r["n_sheets"]
        while k < nsh:
            ks = [k]; tok = tokens(work / "sheets" / f"{cid}_o{o}" / f"{k}.jpg")
            while len(ks) < MAX_SHEETS and k + len(ks) < nsh:
                t2 = tokens(work / "sheets" / f"{cid}_o{o}" / f"{k + len(ks)}.jpg")
                if tok + t2 > TOKEN_BUDGET:
                    break
                ks.append(k + len(ks)); tok += t2
            ts = times[ks[0] * A.PER_SHEET:(ks[-1] + 1) * A.PER_SHEET]
            rows = [by_t[t] for t in ts if t in by_t]
            target = '{"seconds":[' + ",".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in rows) + "]}"
            item = dict(id=f"{cid}_o{o}_k{ks[0]}", clip=cid, offset=o, sheets=[f"sheets/{cid}_o{o}/{j}.jpg" for j in ks], times=ts, every=every,
                        image_tokens_est=tok, prompt=A.read_prompt(ts, len(ks), every), target=target, n_rows=len(rows))
            if len(rows) < len(ts) // 2:
                dropped.append(dict(item=item["id"], why="chunk_rows_lt_half", n_rows=len(rows), frames=len(ts)))
            else:
                ex.append(item)
            k += len(ks)
    epochs = 2 if used == {0} else 1
    body = dict(examples=ex, epochs=epochs, offsets_used=sorted(used), dropped=dropped, n_examples=len(ex),
                n_teacher_rows=sum(e["n_rows"] for e in ex), n_clips=len({e["clip"] for e in ex}))
    s = json.dumps(body, ensure_ascii=False, indent=1)
    (work / "examples.json").write_text(s, encoding="utf-8")
    print("examples", len(ex), "rows", body["n_teacher_rows"], "clips", body["n_clips"], "offsets", sorted(used), "epochs", epochs,
          "dropped", len(dropped), "sha256", hashlib.sha256(s.encode()).hexdigest()[:16])


if __name__ == "__main__":
    main()
