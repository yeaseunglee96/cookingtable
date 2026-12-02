"""Independent Hungarian match count, aggregate, causal S2 replay and base control."""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment

BASE=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def match_count(gt,pred,tolerance):
    if not gt or not pred:return 0
    d=np.abs(np.asarray(gt)[:,None]-np.asarray(pred)[None,:])
    # Each valid edge is cheaper than any invalid edge by more than all errors combined.
    penalty=(min(len(gt),len(pred))+1)*(tolerance+1)
    cost=np.where(d<=tolerance,d,penalty)
    i,j=linear_sum_assignment(cost)
    return int(np.count_nonzero(d[i,j]<=tolerance))
def opportunity(gt,selected):
    return sum(any(a<b<=z and z-a<=1+1e-9 for a,z in zip(selected,selected[1:])) for b in gt)
def main():
    p=argparse.ArgumentParser();p.add_argument("evaluation",type=Path);a=p.parse_args();folder=a.evaluation.resolve()
    rows=read(folder/"per_video.json");summary=read(folder/"summary.json");selections=read(folder/"candidates_and_s2.json")
    run=folder.parent;cfg=read(run/"config.json");meta=read(BASE/"student/datasets"/cfg["dataset"]/"metadata.json")
    videos={v["id"]:v for v in meta["videos"]}
    with np.load(folder/"scores.npz",allow_pickle=False) as scores:
        with np.load(BASE/"student/datasets"/cfg["dataset"]/"data.npz",allow_pickle=False) as data:
            controls=[]
            for vid,selection in selections.items():
                ts=data["times__"+vid];ps=scores[vid];events=[];selected=[];last=-math.inf;next_base=0.;burst=-1.;base=[]
                for t,score in zip(ts,ps):
                    if score>=cfg["threshold"] and t-last>=cfg["refractory_s"]:
                        events.append(float(t));last=float(t);burst=float(t)+cfg["burst_s"]
                    due=t>=next_base
                    if due:next_base=float(t)+cfg["base_interval_s"];base.append(float(t))
                    if due or t<=burst:selected.append(float(t))
                assert events==selection["events"] and selected==selection["selected_times"],vid
                gt=videos[vid]["boundaries"]
                controls.append(dict(id=vid,split=videos[vid]["split"],A_hits=opportunity(gt,base),A_total=len(gt),selected_frames=len(base),available_frames=len(ts)))
                for row in (r for r in rows if r["id"]==vid):
                    tp=match_count(gt,events,row["tolerance_s"]);assert tp==row["found"]
                    precision=tp/len(events) if events else 0.;recall=tp/len(gt) if gt else 0.
                    f1=2*tp/(len(events)+len(gt)) if len(events)+len(gt) else 0.
                    assert all(abs(row[k]-v)<1e-12 for k,v in [("precision",precision),("recall",recall),("f1",f1)])
                    assert row["A_hits"]==opportunity(gt,selected) and row["A_total"]==len(gt)
                    assert row["candidates"]==len(events) and row["labels"]==len(gt) and row["selected_frames"]==len(selected)
    control_summary=[]
    for s in summary:
        one=[r for r in rows if r["split"]==s["split"] and r["tolerance_s"]==s["tolerance_s"]]
        for key in ["found","labels","candidates","A_hits","A_total","selected_frames","available_frames"]:
            assert sum(r[key] for r in one)==s[key],key
        tp=s["found"];nl=s["labels"];nc=s["candidates"]
        assert abs(s["f1"]-(2*tp/(nl+nc) if nl+nc else 0.))<1e-12
        assert abs(s["macro_f1"]-np.mean([r["f1"] for r in one]))<1e-12
    for split in sorted({r["split"] for r in controls}):
        one=[r for r in controls if r["split"]==split]
        control_summary.append(dict(split=split,policy="uniform10s base-only S2 control",videos=len(one),
                                    **{k:sum(r[k] for r in one) for k in ["A_hits","A_total","selected_frames","available_frames"]}))
    result=dict(status="passed",created_utc=datetime.now(timezone.utc).isoformat(),evaluation=folder.relative_to(BASE).as_posix(),
                checked_videos=len(selections),checked_video_tolerance_rows=len(rows),checked_summary_rows=len(summary),
                independent_matcher="SciPy Hungarian with cardinality-first penalty",causal_S2_replay_exact=True,
                baseline_control=control_summary,baseline_control_per_video=controls)
    out=BASE/"validation"/("benchmark_"+run.name+"_"+folder.name+".json")
    out.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps({k:v for k,v in result.items() if k!="baseline_control_per_video"}))

if __name__=="__main__":main()
