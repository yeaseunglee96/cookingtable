"""Independently inspect immutable cohort, job coverage and actual input bytes."""
import argparse
import csv
import hashlib
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
ROOT=BASE.parents[2]
sys.path.insert(0,str(BASE))
import pipeline

def read(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--check-lock",action="store_true");args=parser.parse_args()
    cohort=read(BASE/"cohort.json");state=read(BASE/"state.json");pipeline.check_identity(state)
    groups={};checked_segments=0;boundaries=0
    videos={v["video_id"]:v for v in cohort["videos"]}
    for v in videos.values():
        groups.setdefault(v["source_group"],set()).add(v["split"])
        assert pipeline.sha(ROOT/v["csv_path"])==v["csv_sha256"]
        assert pipeline.sha(ROOT/v["review_path"])==v["review_sha256"]
        segs=[s for item in read(ROOT/v["review_path"])["videos"] if item["sha256"].removeprefix("sha256:")==v["oid"] for s in item["annotation"]["segments"]]
        assert segs and all(s.get("reviewed") is True for s in segs)
        assert len(segs)==v["human_reviewed_segment_count"]
        assert [(float(s["start_s"]),float(s["end_s"])) for s in segs]==[(s["start_s"],s["end_s"]) for s in v["reviewed_segments"]]
        with (ROOT/v["csv_path"]).open(encoding="utf-8-sig") as f:rows=list(csv.DictReader(f))
        starts=[float(r["start_s"]) for r in rows][1:]
        assert starts==v["boundaries"]
        checked_segments+=len(segs);boundaries+=len(starts)
    assert all(len(s)==1 for s in groups.values())
    jobs=pipeline.queue();assert len(jobs)==len({j["job_id"] for j in jobs})==len(state["jobs"])
    byvideo={}
    for j in jobs:
        v=videos[j["video_id"]];assert v["split"]==j["split"]=="train" and v["teacher_eligible"]
        assert j["oid"]==v["oid"] and j["frame_height"]==720 and j["sample_fps"]==1
        byvideo.setdefault(j["video_id"],[]).append(j)
    for vid,one in byvideo.items():
        cursor=0.
        for j in sorted(one,key=lambda x:x["window_start_s"]):
            assert j["window_start_s"]==cursor and 0<j["window_end_s"]-cursor<=30
            cursor=j["window_end_s"]
        assert cursor==videos[vid]["duration_s"]
    spec=importlib.util.spec_from_file_location("audit_teacher",BASE/"teacher/validate.py")
    validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
    verified_frames=0;responses=0
    for j in jobs:
        s=state["jobs"][j["job_id"]]
        if s["status"] not in ["ready","teacher_validated"]:continue
        p=BASE/s["request_path"];assert pipeline.sha(p)==s["request_sha256"]
        request=read(p)
        for f in request["frames"]:f["path"]=str(ROOT/f["path"])
        errors=validator.validate_job(request,check_images=True);assert not errors,errors
        verified_frames+=len(request["frames"])
        if s["status"]=="teacher_validated":
            p=BASE/s["response_path"];assert pipeline.sha(p)==s["response_sha256"]
            errors=validator.validate_response(request,read(p),check_images=False);assert not errors,errors
            responses+=1
    lock_test=None
    if args.check_lock:
        cmd=[sys.executable,"-c","import pipeline;\nwith pipeline.writer_lock(): print('unexpected acquisition')"]
        with pipeline.writer_lock():
            child=subprocess.run(cmd,cwd=BASE,capture_output=True,text=True)
            assert child.returncode!=0 and "Another queue writer" in child.stderr
        child=subprocess.run(cmd,cwd=BASE,capture_output=True,text=True)
        assert child.returncode==0
        lock_test="Concurrent writer rejected; next process acquires after release"
    result=dict(status="passed",created_utc=datetime.now(timezone.utc).isoformat(),videos=len(videos),
                source_groups=len(groups),split_counts={k:sum(v["split"]==k for v in videos.values()) for k in ["train","validation","test"]},
                individual_reviewed_true_segments=checked_segments,internal_boundaries=boundaries,jobs=len(jobs),
                teacher_source_videos=len(byvideo),verified_frames=verified_frames,validated_responses=responses,
                source_labels_unchanged=True,source_groups_disjoint=True,queue_windows_gapless=True,writer_lock_test=lock_test,
                cohort_sha256=pipeline.sha(BASE/"cohort.json"),audit_code_sha256=pipeline.sha(__file__))
    target=BASE/"validation"/("audit_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+".json")
    pipeline.atomic(target,result);print(json.dumps(result))

if __name__=="__main__":main()
