"""두 읽는 쪽의 답을 합의 규칙으로 나누고 학습 자료를 만든다. 모델 호출 없음.

python make_jobs 단계: python merge.py jobs   → pod/jobs.json(2B 판독 입력)
python merge.py merge  → teacher_segments.jsonl, train_windows.json, stats.json, check_sample.jsonl, hard_sample.jsonl
"""
import collections as CC, json, random, sys
from common import *


def rows(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


S = segments_all()
L = json.loads((HERE / "lists.json").read_text(encoding="utf-8"))
SEL = {c["clip"]: c for c in selection()}


def jobs():
    J = [dict(clip=c, seg=i, a=a, b=b, t=rep(a, b), items=items_text(L[c])) for c in S if c in L and (L[c]["ingredients"] or L[c]["tools"]) for i, (a, b) in enumerate(S[c])]
    (HERE / "pod" / "jobs.json").write_text(json.dumps(dict(PICK=PICK, jobs=J), ensure_ascii=False), encoding="utf-8")
    print("jobs", len(J))


def merge():
    O = {(r["clip"], r["seg"]): r for r in rows(HERE / "runs/opus/pick_1280.jsonl")}
    Q = {(r["clip"], r["seg"]): r for r in rows(HERE / "runs/qwen2b/pick_896.jsonl")}
    out, win = [], []
    for c in S:
        if c not in L or not (L[c]["ingredients"] or L[c]["tools"]):
            continue
        for i, (a, b) in enumerate(S[c]):
            t = rep(a, b)
            oa = parse_field(O[(c, i)]["text"], "object") if (c, i) in O else ""
            qa = parse_field(Q[(c, i)]["text"], "object") if (c, i) in Q else ""
            ok, name, why, kind = judge(oa, qa, L[c])
            prompt = PICK.format(items=items_text(L[c]))
            row = dict(clip=c, bundle=SEL[c]["bundle"], channel=SEL[c]["channel"], seg=i, start_s=a, end_s=b, t=t, frame=f"frames/{QWEN_SIZE}/{c}/{t:05d}.jpg", frame_1280=f"frames/{OPUS_SIZE}/{c}/{t:05d}.jpg",
                       ingredients=L[c]["ingredients"], tools=L[c]["tools"], label=name, kind=kind, status="agreed" if ok else "hard", reason=why, opus_answer=oa, qwen_answer=qa,
                       ts=[t], target=[dict(id=1, object=name or "")], hold=[not ok], prompt=prompt, answer=json.dumps({"object": name}, ensure_ascii=False) if ok else None, human_reviewed=False)
            out.append(row)
            if ok:
                win.append(dict(clip=c, ts=[t], target=row["target"], hold=[False], size=QWEN_SIZE, prompt=prompt, answer=row["answer"]))
    (HERE / "teacher_segments.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    (HERE / "train_windows.json").write_text(json.dumps(dict(note="합의 구간만. AI가 만든 라벨이며 사람 검수가 아니다.", windows=win), ensure_ascii=False), encoding="utf-8")
    agreed = [r for r in out if r["status"] == "agreed"]; hard = [r for r in out if r["status"] == "hard"]

    def tab(key, pool=out):
        d = CC.defaultdict(lambda: [0, 0])
        for r in pool:
            d[key(r)][0] += 1; d[key(r)][1] += r["status"] == "agreed"
        return {str(k): dict(segments=v[0], agreed=v[1], rate=round(v[1] / v[0], 3)) for k, v in sorted(d.items(), key=lambda kv: -kv[1][0])}

    comp = lambda r: SEL[r["clip"]]["composition"]
    st = dict(segments=len(out), agreed=len(agreed), hard=len(hard), agreed_rate=round(len(agreed) / len(out), 4), missing_opus=sum(1 for r in out if not r["opus_answer"]), missing_qwen=sum(1 for r in out if not r["qwen_answer"]),
              agreed_kind=CC.Counter(r["kind"] for r in agreed), hard_reason=CC.Counter(r["reason"] for r in hard), by_bundle=tab(lambda r: r["bundle"]), by_channel=tab(lambda r: r["channel"]), by_composition=tab(comp),
              labels_top=CC.Counter(r["label"] for r in agreed).most_common(40), label_kinds=len({r["label"] for r in agreed}),
              clips_by_channel=CC.Counter(c["channel"] for c in SEL.values()), clips_by_composition=CC.Counter(c["composition"] for c in SEL.values()), clips_by_bundle=CC.Counter(c["bundle"] for c in SEL.values()))
    (HERE / "stats.json").write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    rng = random.Random(564)
    cs = rng.sample(agreed, min(60, len(agreed)))
    (HERE / "check_sample.jsonl").write_text("".join(json.dumps(dict(clip=r["clip"], seg=r["seg"], t=r["t"], label=r["label"], kind=r["kind"]), ensure_ascii=False) + "\n" for r in cs), encoding="utf-8")
    hs = rng.sample(hard, min(30, len(hard)))
    (HERE / "hard_sample.jsonl").write_text("".join(json.dumps({k: r[k] for k in ("clip", "seg", "t", "start_s", "end_s", "frame_1280", "ingredients", "tools", "opus_answer", "qwen_answer", "reason")}, ensure_ascii=False) + "\n" for r in hs), encoding="utf-8")
    print({k: st[k] for k in ("segments", "agreed", "hard", "agreed_rate", "missing_opus", "missing_qwen", "agreed_kind", "hard_reason", "label_kinds")})


{"jobs": jobs, "merge": merge}[sys.argv[1]]()
