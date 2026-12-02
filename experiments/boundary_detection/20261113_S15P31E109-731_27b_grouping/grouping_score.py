"""마디 4-22 0단계: 이미 있는 앱 형식 답의 단계 묶기를 사람 단계 라벨 23편에 대어 잰다(모델 호출 없음). 정의는 PREREG.md 2절.

python grouping_score.py            → score0.json, 화면 요약
python grouping_score.py <이름=답 폴더> ...   다른 답 폴더(1단계)를 더해 잴 때(→ score1.json). 폴더 안에 영상별 <영상>.json(앱 형식, recipe)

두 값은 마디 3-심-2(사진 심판)의 두 질문과 같은 짜임을 쓰되, 사진을 보고 답하는 Opus 대신 사람 단계 라벨이 답한다:
  경계 맞음  : 묶기가 둔 단계 경계 τ마다, 사람 단계 경계가 τ±5초 안에 있는가(예의 비율). 쓸데없이 자르면 낮다.
  단계 안 같음: 묶기의 20초 이상 단계마다, 단계 길이 25%·75% 지점이 같은 사람 단계에 있는가(예의 비율). 다른 일을 합치면 낮다.
사람 라벨 읽기(반복 번호 떼기·같은 이름 잇기·빈 구간)는 마디 3-심 judge_steps.py의 strip·stages·is_blank를 그대로 쓴다.
"""
import collections as CC, json, pathlib, random, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
BD = ME.parent
sys.path.insert(0, str(BD / "20261112_S15P31E109-563_step_judge"))
import judge_steps as J  # noqa: E402  strip, stages, is_blank

LABELS = json.loads((BD / "20261112_S15P31E109-701_apifree_pipeline/from_697/labels.json").read_text(encoding="utf-8"))["videos"]
SOURCES = {
    "sonnet": BD / "20261112_S15P31E109-701_apifree_pipeline/runs/20261112_run1/c",          # 지금 앱 방식(4-7 (다))
    "q27_base": BD / "20261112_S15P31E109-701_apifree_pipeline/runs/20261112_run1/b/seq",    # 학습하지 않은 27B(4-7 (나))
    "q27_read": BD / "20261112_S15P31E109-716_27b_sonnet_distill/runs/20261112_run1/out_b/seq",  # 판독만 학습한 27B(4-15)
}
TOL = 5.0          # 경계 맞음 허용(초)
MIN_STAGE = 20.0   # 단계 안 같음: 이 초 이상인 단계만(3-심-2와 같음)
CTRL_STEP = 10     # 대조: 10초마다 자르기(3-심과 같음)
BOOT, SEED = 2000, 20261111
MARGIN = 0.03      # 0단계 갈림: Sonnet보다 이만큼 넘게 낮지 않으면 통과


def human(v):
    """{라벨러: [[a, b, 이름]]} 반복 번호를 떼고 같은 이름을 이은 사람 단계(빈 구간 포함, 순서 유지)."""
    return {w: J.stages(sorted((float(r["start_s"]), float(r["end_s"]), r["label"]) for r in rs)) for w, rs in LABELS[v]["labels"].items()}


def h_bounds(stg):
    """사람 경계: 내용 있는 이웃 단계가 바뀌는 시각(앞 단계 끝). 3-심-2 boundaries()와 같은 규칙(빈 구간 양옆은 경계로 안 셈)."""
    return [x[1] for x, y in zip(stg, stg[1:]) if not (J.is_blank(x[2]) or J.is_blank(y[2]))]


def h_index(stg, t):
    """시각 t가 든 사람 단계의 번호. 빈 구간이거나 덮이지 않으면 None(판단 불가 = 분모에 넣고 예로 안 셈)."""
    for i, (a, b, k) in enumerate(stg):
        if a <= t < b:
            return None if J.is_blank(k) else i
    return None


def m_steps(rec, n):
    """앱 답의 recipe → [[a, b]] (시작 순, 0~n로 자름, 길이 0 이하는 뺌)."""
    out = []
    for s in rec or []:
        try:
            a, b = max(0.0, float(s["start"])), min(float(n), float(s["end"]))
        except Exception:
            continue
        if b > a:
            out.append([a, b])
    return sorted(out)


def m_bounds(steps, n):
    """묶기 경계: 이웃 단계 사이(앞 단계 끝). 영상 처음·끝은 경계가 아니다."""
    return [x[1] for x, y in zip(steps, steps[1:]) if 0 < x[1] < n]


def measure(steps, n, ref):
    """한 묶기 × 한 사람 라벨. (경계 맞음 [예, 수], 단계 안 같음 [예, 수])."""
    hb = h_bounds(ref)
    B = [sum(1 for t in m_bounds(steps, n) if any(abs(t - h) <= TOL for h in hb)), len(m_bounds(steps, n))]
    W = [0, 0]
    for a, b in steps:
        if b - a >= MIN_STAGE:
            i, j = h_index(ref, a + .25 * (b - a)), h_index(ref, a + .75 * (b - a))
            W[1] += 1; W[0] += int(i is not None and i == j)
    return B, W


def summary(pv, vids):
    s = {}
    for k in ("B", "W"):
        xs = [pv[v][k] for v in vids if pv[v][k] is not None]
        s[k] = dict(mean=st.mean(xs) if xs else None, n_videos=len(xs),
                    pooled=[sum(pv[v][k + "c"][0] for v in vids), sum(pv[v][k + "c"][1] for v in vids)])
    return s


def boot(pa, pb, vids, k):
    """(a − b) 영상 평균의 차이, 둘 다 값이 있는 영상만. 영상 단위 붓스트랩 95% 구간."""
    vs = [v for v in vids if pa[v][k] is not None and pb[v][k] is not None]
    if not vs:
        return None
    d = [pa[v][k] - pb[v][k] for v in vs]
    rng = random.Random(SEED); bs = sorted(st.mean(rng.choice(d) for _ in d) for _ in range(BOOT))
    return dict(diff=st.mean(d), ci95=[bs[int(.025 * BOOT)], bs[int(.975 * BOOT) - 1]], n_videos=len(vs))


def load(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in pathlib.Path(d).glob("*.json")}


def main():
    src = dict(SOURCES)
    for a in sys.argv[1:]:
        k, p = a.split("=", 1); src[k] = pathlib.Path(p)
    H = {v: human(v) for v in LABELS}
    R = {k: load(p) for k, p in src.items()}
    n_of = lambda v: next((int(R[k][v]["seconds"]) for k in R if v in R[k]), int(LABELS[v].get("duration_s") or 180))
    sets = {"all23": list(LABELS), "team16": [v for v in LABELS if LABELS[v]["set"] == "team16"], "ek7": [v for v in LABELS if LABELS[v]["set"] == "ek7"]}
    res = dict(definition="PREREG.md 2절", tol_s=TOL, min_stage_s=MIN_STAGE, sources={k: str(p.relative_to(BD.parents[1])) if p.is_absolute() and BD.parents[1] in p.parents else str(p) for k, p in src.items()})
    PV = {}
    for k in R:
        PV[k] = _pv({v: m_steps((R[k].get(v) or {}).get("recipe"), n_of(v)) for v in LABELS}, H, n_of)
    # 대조와 사람끼리
    PV["@whole"] = _pv({v: [[0.0, float(n_of(v))]] for v in LABELS}, H, n_of)
    PV["@ten"] = _pv({v: [[float(s), float(min(n_of(v), s + CTRL_STEP))] for s in range(0, n_of(v), CTRL_STEP)] for v in LABELS}, H, n_of)
    PV["@human_pairs"] = _pv_pairs(H, n_of)
    for k, pv in PV.items():
        res[k] = {s: summary(pv, vids) for s, vids in sets.items()}
        if k in R:
            rs = R[k]
            res[k]["complete"] = sum(1 for v in LABELS if (rs.get(v) or {}).get("state") == "ok" and len((rs.get(v) or {}).get("ko") or []) == len((rs.get(v) or {}).get("recipe") or []) > 0)
            res[k]["steps_ratio"] = {s: sum(len((rs.get(v) or {}).get("recipe") or []) for v in vids) /
                                     sum(st.mean(len(J.stages(sorted((float(r["start_s"]), float(r["end_s"]), r["label"]) for r in x))) for x in LABELS[v]["labels"].values()) for v in vids) for s, vids in sets.items()}
        res[k]["per_video"] = {v: dict(B=pv[v]["B"], W=pv[v]["W"], Bc=pv[v]["Bc"], Wc=pv[v]["Wc"]) for v in LABELS}
    for k in PV:
        if k == "sonnet":
            continue
        res[k]["minus_sonnet"] = {s: {m: boot(PV[k], PV["sonnet"], vids, m) for m in ("B", "W")} for s, vids in sets.items()}
    q = res["q27_read"]["all23"]; s0 = res["sonnet"]["all23"]
    res["gate0"] = dict(rule="판독만 학습한 27B의 23편 경계 맞음·단계 안 같음이 모두 Sonnet − 0.03 이상이면 '따로 가르칠 필요 없음'",
                        B_ok=q["B"]["mean"] >= s0["B"]["mean"] - MARGIN, W_ok=q["W"]["mean"] >= s0["W"]["mean"] - MARGIN)
    res["gate0"]["no_need_to_teach"] = res["gate0"]["B_ok"] and res["gate0"]["W_ok"]
    (ME / ("score1.json" if len(sys.argv) > 1 else "score0.json")).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")  # 다른 답 폴더를 더하면 0단계 파일을 덮지 않는다
    r4 = lambda x: None if x is None else round(x, 4)
    for k in PV:
        print(k, {s: (r4(res[k][s]["B"]["mean"]), r4(res[k][s]["W"]["mean"])) for s in sets}, "풀어 센 23편", res[k]["all23"]["B"]["pooled"], res[k]["all23"]["W"]["pooled"],
              "단계배수", {s: round(x, 2) for s, x in (res[k].get("steps_ratio") or {}).items()}, "완주", res[k].get("complete"),
              "Sonnet과 차이(23편)", {m: (round(x["diff"], 4), [round(c, 3) for c in x["ci95"]]) for m, x in (res[k].get("minus_sonnet") or {}).get("all23", {}).items() if x})
    print("0단계 갈림", res["gate0"])


def _pv(steps_by_video, H, n_of):
    return per_video_steps(lambda v: [(steps_by_video[v], ref) for ref in H[v].values()], n_of)


def _pv_pairs(H, n_of):
    """사람끼리(라벨러 2명 이상인 영상): 한 라벨러의 단계를 묶기로, 다른 라벨러를 사람 라벨로. 모든 순서쌍."""
    def refs(v):
        ws = list(H[v]); out = []
        for a in ws:
            for b in ws:
                if a != b:
                    out.append(([[x, y] for x, y, k in H[v][a] if not J.is_blank(k)], H[v][b]))
        return out
    pv = per_video_steps(refs, n_of)
    return pv


def per_video_steps(pairs_of, n_of):
    out = {}
    for v in LABELS:
        bs, ws, Bc, Wc = [], [], [0, 0], [0, 0]
        for stp, ref in pairs_of(v):
            B, W = measure(stp, n_of(v), ref)
            if B[1]:
                bs.append(B[0] / B[1])
            if W[1]:
                ws.append(W[0] / W[1])
            Bc = [Bc[0] + B[0], Bc[1] + B[1]]; Wc = [Wc[0] + W[0], Wc[1] + W[1]]
        out[v] = dict(B=st.mean(bs) if bs else None, W=st.mean(ws) if ws else None, Bc=Bc, Wc=Wc)
    return out


if __name__ == "__main__":
    main()
