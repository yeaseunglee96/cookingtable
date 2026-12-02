"""마디 1-사-2 집계. 규칙은 ERRORS.md "나누는 규칙" 절. 새 2B 판독·포드 없음.

WORK(저장소 밖, 환경 변수 WORK, 기본 local-data/lock2errors_work):
  rows 원료   = 마디 1-사 작업 폴더(환경 변수 L2, 볼륨 s15p31e109-564-lock2confirm/의 out/·judge/)
  judge/opus_after.jsonl   이 마디가 결과를 본 뒤 부른 Opus 답(A: 1인칭 말 뺀 교차 확인, B: 기준 목록)
  judge/cls_locked.json    볼륨 s15p31e109-564-locked/judge/classify.json (35클립 비교용)
  unsure_sample_cats.json  ①에서 사진을 직접 보고 붙인 갈래(클립 번호·구간 번호·갈래만)
  C35 = 마디 1-사의 재현 확인 입력(1-바 35클립, local-data/lock2confirm_check/)

python errors.py   → errors.json (이름 글자 없음), 이름이 든 상세는 WORK/errors_full.json(볼륨에만 올림)
"""
import collections as CC, glob, json, os, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
BD = pathlib.Path(os.environ.get("BD", HERE.parent))   # experiments/boundary_detection
WS = pathlib.Path(os.environ.get("WS", "C:/Users/SSAFY/Desktop/robotable_hj_workspace"))
WORK = pathlib.Path(os.environ.get("WORK", WS / "local-data/lock2errors_work"))
L2 = pathlib.Path(os.environ.get("L2", WS / "local-data/lock2confirm_work"))
C35 = pathlib.Path(os.environ.get("C35", WS / "local-data/lock2confirm_check"))
os.environ.setdefault("WORK", str(WORK))
sys.path.insert(0, str(BD / "20261112_S15P31E109-564_ingredient_fix"))
import score_locked as S  # noqa: E402  canon·toks(이름 겹침)를 1-잠-2와 같은 식으로 쓴다

FIXJ = BD / "20261111_S15P31E109-564_fixed_judges/runs/classify.json"
LORAJ = BD / "20261111_S15P31E109-564_ingredient_lora/runs/classify.json"


def verdict(text):
    try:
        return json.loads(text[text.index("{"):text.rindex("}") + 1]).get("verdict", "")
    except (ValueError, json.JSONDecodeError):
        return ""


def load_v(paths):
    V = {}
    for p in paths:
        for line in open(p, encoding="utf-8"):
            r = json.loads(line); v = verdict(r.get("text") or "")
            if v:
                V[tuple(r["key"])] = v
    return V


def cls_table(extra=()):
    d = {}
    for p in [FIXJ, LORAJ, *extra]:
        if pathlib.Path(p).exists():
            d.update(json.loads(pathlib.Path(p).read_text(encoding="utf-8")))
    return d


def kind(nm, cls):
    if nm == "none":
        return "none"
    if nm in ("", "other"):
        return "blank"
    if nm not in cls:
        return "unk"
    return "ingredient" if cls[nm] == "ingredient" else "tool"


def overlap(a, b):
    return bool(S.canon(S.toks(a)) & S.canon(S.toks(b)))


def main():
    SEG = {c: [tuple(x) for x in v] for c, v in json.loads((L2 / "out/segments.json").read_text()).items()}
    V = load_v([L2 / "judge/verify_opus.jsonl"])
    cls = cls_table([L2 / "judge/classify.json"])
    R = json.loads((L2 / "judge/results_full.json").read_text(encoding="utf-8"))
    N = R["names"]["r1"]
    LST = json.loads((L2 / "out/runs/lock2/r1/lists.json").read_text(encoding="utf-8"))
    sel = json.loads((BD / "20261112_S15P31E109-564_locked2_confirm/selection.json").read_text(encoding="utf-8"))["clips"]
    grp = {c["clip"]: c["source_group"][-8:] for c in sel}
    num = lambda c: "#" + str(int(c[3:]))
    rows = []
    for arm in ("nc", "bl"):
        for c, names in N[arm].items():
            for i, nm in enumerate(names):
                rows.append(dict(arm=arm, clip=c, i=i, name=nm, kind=kind(nm, cls), v=V.get(("opus", c, i, nm), ""), grp=grp[c]))
    out = {"segments": len(rows) // 2}

    # 결과를 본 뒤 Opus 답
    A = {}; REF = {}
    for line in open(WORK / "judge/opus_after.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if not r.get("ok"):
            continue
        k = r["key"]
        if k[0] == "v3":
            v = verdict(r["text"])
            if v:
                A[(k[1], k[2], k[3])] = (k[4], v)
        elif k[0] == "list":
            t = r["text"]
            try:
                REF[k[1]] = [str(x).strip().lower() for x in json.loads(t[t.index("{"):t.rindex("}") + 1]).get("ingredients", []) if str(x).strip()]
            except (ValueError, json.JSONDecodeError):
                pass
    out["after_calls"] = dict(log=sum(1 for _ in open(WORK / "judge/calls.log", encoding="utf-8")),
                              ok=sum(1 for l in open(WORK / "judge/opus_after.jsonl", encoding="utf-8") if json.loads(l).get("ok")),
                              v3=len(A), lists=len(REF))

    # 답 종류 × 판정 (②의 바탕, 24클립)
    kv = {}
    for arm in ("nc", "bl"):
        t = CC.Counter((r["kind"], r["v"] or "판정 없음") for r in rows if r["arm"] == arm)
        kv[arm] = {f"{a}|{b}": n for (a, b), n in sorted(t.items())}
    out["kind_verdict_24"] = kv

    # ② 35클립의 같은 표
    c35 = {}
    V35 = load_v(glob.glob(str(C35 / "judge/*.jsonl")))
    cls35 = cls_table([L2 / "judge/classify.json", WORK / "judge/cls_locked.json", WORK / "judge/cls_seq.json"])
    for arm in ("nc", "bl"):
        t = CC.Counter()
        for line in open(C35 / f"runs/r1/pick_{arm}.jsonl", encoding="utf-8"):
            r = json.loads(line); txt = r.get("text") or ""
            try:
                nm = str(json.loads(txt[txt.index("{"):txt.rindex("}") + 1]).get("object", "")).strip().lower()
            except (ValueError, json.JSONDecodeError):
                nm = ""
            t[(kind(nm, cls35), V35.get(("opus", r["clip"], r["seg"], nm), "판정 없음"))] += 1
        c35[arm] = {f"{a}|{b}": n for (a, b), n in sorted(t.items())}
    out["kind_verdict_35"] = c35

    # ① 사진을 직접 본 판단 불가 표본
    cats = json.loads((WORK / "unsure_sample_cats.json").read_text(encoding="utf-8"))
    out["unsure_sample"] = dict(n=len(cats), by_cat=dict(CC.Counter(o["cat"] for o in cats).most_common()),
                                by_cat_kind={f"{a}|{b}": n for (a, b), n in sorted(CC.Counter((o["cat"], o["kind"]) for o in cats).items())},
                                rows=[dict(clip=o["clip"], seg=o["seg"], kind=o["kind"], cat=o["cat"]) for o in cats])

    # A. 1인칭 말을 뺀 교차 확인
    tr = CC.Counter(); trk = CC.Counter()
    for (c, i, nm), (old, new) in A.items():
        tr[(old, new)] += 1; trk[(old, kind(nm, cls), new)] += 1
    out["A_third_person"] = dict(transitions={f"{a}->{b}": n for (a, b), n in sorted(tr.items())},
                                 by_kind={f"{a}|{k}->{b}": n for (a, k, b), n in sorted(trk.items())})
    sample_map = {(int(o["clip"][1:]), o["seg"]): o["cat"] for o in cats}
    tc = CC.Counter()
    for (c, i, nm), (old, new) in A.items():
        cat = sample_map.get((int(c[3:]), i))
        if cat and old == "unsure":
            tc[(cat, new)] += 1
    out["A_by_photo_cat"] = {f"{a}->{b}": n for (a, b), n in sorted(tc.items())}

    # ③ 갈래 나누기
    full = {"ref": REF, "lists": {}}
    res = {}
    for arm in ("nc", "bl"):
        bins = CC.Counter(); sub = CC.Counter(); per_clip = {}
        for c in sorted(N[arm]):
            lst = [str(x).strip().lower() for x in LST[arm].get(c, [])]
            ref = REF.get(c)
            full["lists"].setdefault(arm, {})[c] = lst
            if ref is None:
                state = "기준 목록 없음"
            else:
                hit = [x for x in ref if any(overlap(x, y) for y in lst)]
                state = "없음" if not hit else ("다 담음" if len(hit) == len(ref) else "일부 빠짐")
                per_clip[num(c)] = dict(ref=len(ref), list=len(lst), ref_in_list=len(hit),
                                        list_in_ref=sum(1 for y in lst if any(overlap(x, y) for x in ref)), state=state)
            for r in (x for x in rows if x["arm"] == arm and x["clip"] == c):
                if not (r["v"] == "no" or r["kind"] in ("tool", "none")):
                    continue
                if r["kind"] == "tool":
                    b = "1 도구 답"
                elif r["kind"] == "none":
                    b = "2 none 답"
                elif r["name"] not in lst:
                    b = "3 목록 밖 이름"
                elif state == "없음":
                    b = "4 목록에 기준 재료 없음"
                elif state in ("일부 빠짐", "다 담음"):
                    b = "5 목록에 기준 재료가 있는데 다른 것 고름"
                    sub[state] += 1
                else:
                    b = "6 그 밖"
                bins[(b, r["v"] or "판정 없음")] += 1
        tot = CC.Counter()
        for (b, v), n in bins.items():
            tot[b] += n
        res[arm] = dict(bins={f"{b}|{v}": n for (b, v), n in sorted(bins.items())}, bin_total=dict(sorted(tot.items())),
                        sub5=dict(sub), per_clip=per_clip,
                        no_total=sum(1 for r in rows if r["arm"] == arm and r["v"] == "no"))
        # 재료 답 '아니다'가 기준 목록에 있는 이름이었나(시점 틀린 고르기에 가까움)
        res[arm]["ing_no_name_in_ref"] = sum(1 for r in rows if r["arm"] == arm and r["v"] == "no" and r["kind"] == "ingredient"
                                             and REF.get(r["clip"]) and any(overlap(r["name"], x) for x in REF[r["clip"]]))
    out["split"] = res

    # 채널·클립별 (④의 바탕)
    pc = {}
    for arm in ("nc", "bl"):
        d = CC.defaultdict(CC.Counter)
        for r in rows:
            if r["arm"] == arm:
                d[num(r["clip"])][r["v"] or "판정 없음"] += 1; d[num(r["clip"])]["kind_" + r["kind"]] += 1
        pc[arm] = {k: dict(v) for k, v in d.items()}
    out["per_clip"] = pc
    out["groups"] = {num(c): grp[c] for c in sorted(grp)}

    (pathlib.Path(os.environ.get("OUTDIR", HERE)) / "errors.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    full["rows"] = rows
    (WORK / "errors_full.json").write_text(json.dumps(full, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("after_calls", "A_third_person", "A_by_photo_cat")}, ensure_ascii=False, indent=1))
    for arm in ("nc", "bl"):
        print(arm, json.dumps(res[arm]["bin_total"], ensure_ascii=False), res[arm]["sub5"], res[arm]["ing_no_name_in_ref"])


if __name__ == "__main__":
    main()
