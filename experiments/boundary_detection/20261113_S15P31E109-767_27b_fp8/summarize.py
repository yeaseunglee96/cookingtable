"""마디 4-24 정리: 길 (가) 1초·(나) 731의 3초·(다) 같은 포드 3초 답에서 판독 줄 비율, 영상 1분당 처리 시간, 120초 초과, 실패를 센다.
재료·동사·묶기 값은 score_ing.py·score_verb_1s.py·grouping_score.py가 따로 낸다(이 파일은 그 json을 읽어 한 표로 모은다).
python summarize.py <이름=답 폴더> ... [--pod pod.json]   → summary.json, 화면 표
"""
import json, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
LABELS = json.loads((ME.parent / "20261112_S15P31E109-701_apifree_pipeline/from_697/labels.json").read_text(encoding="utf-8"))["videos"]


def ld(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in pathlib.Path(d).glob("*.json") if not f.stem.endswith("_phase")}


def one(R, cost_per_hr=None):
    pv = {}
    for v in LABELS:
        r = R.get(v)
        if not r:
            pv[v] = dict(missing=True); continue
        n = r.get("seconds"); rows = r.get("readings") or []
        read = [c for c in r.get("calls", []) if c.get("stage") == "read"]
        meta = (read[0].get("meta") or {}) if read else {}
        ts = sorted({int(float(x.get("t"))) for x in rows if isinstance(x, dict) and "t" in x})
        pv[v] = dict(set=LABELS[v]["set"], seconds=n, n_frames=r.get("n_frames"), rows=len(rows), rows_per_sec=len(rows) / n if n else None,
                     distinct_t=len(ts), last_t=ts[-1] if ts else None, state=r.get("state"), complete=bool(r.get("complete")),
                     total_s=r["timing"].get("total_s"), s_per_video_min=r["timing"].get("total_s") / (n / 60) if n else None,
                     read_s=read[0].get("s") if read else None, in_tokens=meta.get("in_tokens"), out_tokens=meta.get("out_tokens"), finish=meta.get("finish"),
                     steps=len(r.get("recipe") or []), failed_calls=[c.get("stage") for c in r.get("calls", []) if not c.get("ok")])
    ok = [x for x in pv.values() if not x.get("missing")]
    spm = [x["s_per_video_min"] for x in ok]
    tot_s, tot_min = sum(x["total_s"] for x in ok), sum(x["seconds"] for x in ok) / 60
    s = dict(results=len(ok), complete=sum(x["complete"] for x in ok),
             rows_over_seconds_all=sum(x["rows"] for x in ok) / sum(x["seconds"] for x in ok) if ok else None,
             rows_over_seconds_min=min(x["rows_per_sec"] for x in ok) if ok else None,
             s_per_video_min=dict(median=st.median(spm) if spm else None, max=max(spm) if spm else None, pooled=tot_s / tot_min if tot_min else None),
             per_video_s=dict(median=st.median([x["total_s"] for x in ok]) if ok else None, max=max(x["total_s"] for x in ok) if ok else None),
             over_120=[(v, x["seconds"], x["total_s"]) for v, x in pv.items() if not x.get("missing") and x["total_s"] > 120],
             finish_length=[v for v, x in pv.items() if x.get("finish") == "length"], total_s=tot_s, total_video_min=tot_min)
    if cost_per_hr:
        s["usd_per_video_min"] = cost_per_hr * tot_s / 3600 / tot_min
    for k in ("team16", "ek7"):
        xs = [x for x in ok if x["set"] == k]
        s[k] = dict(rows_over_seconds=sum(x["rows"] for x in xs) / sum(x["seconds"] for x in xs) if xs else None)
    return dict(summary=s, per_video=pv)


def main():
    args = sys.argv[1:]; pod = {}
    if "--pod" in args:
        i = args.index("--pod"); pod = json.loads(pathlib.Path(args[i + 1]).read_text()); del args[i:i + 2]
    out = {}
    for a in args:
        k, p = a.split("=", 1)
        out[k] = one(ld(p), pod.get("cost_per_hr") if k != "q27_all_3s" else 2.19)   # 731 포드는 A100 SXM 2.19달러
    (ME / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, x in out.items():
        print(k, json.dumps(x["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
