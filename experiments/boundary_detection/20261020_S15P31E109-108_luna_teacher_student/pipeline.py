"""Task108 durable 720p/1fps Teacher job queue. No model/API calls."""
from __future__ import annotations
import argparse, csv, hashlib, importlib.util, json, math, os, random, sys, time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
JIRA="S15P31E109-108"
PROMPT="tempura-events-720p-v1"
def now(): return datetime.now(timezone.utc).isoformat()
def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b""):h.update(chunk)
    return h.hexdigest()

@contextmanager
def writer_lock():
    """OS-owned lock is released on exit, including hard process termination."""
    folder=HERE/"reports";folder.mkdir(parents=True,exist_ok=True)
    with (folder/"queue.lock").open("a+b") as f:
        f.seek(0,2)
        if f.tell()==0:f.write(b"0");f.flush()
        f.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:raise RuntimeError("Another queue writer is active; retry after it finishes") from e
        try:yield
        finally:
            f.seek(0)
            if os.name=="nt":msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f.fileno(),fcntl.LOCK_UN)
def read(p): return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def atomic(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+".tmp")
    with tmp.open("w",encoding="utf-8",newline="\n") as f:
        json.dump(obj,f,ensure_ascii=False,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)
def append(p,obj):
    with Path(p).open("a",encoding="utf-8",newline="\n") as f:
        f.write(json.dumps(obj,ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
def event(kind,**data): append(HERE/"events.jsonl",dict(time=now(),kind=kind,**data))
def state():
    return read(HERE/"state.json")
def save(s):
    s["updated_utc"]=now();s["revision"]=s.get("revision",0)+1;atomic(HERE/"state.json",s)
def init():
    if (HERE/"cohort.json").exists():
        print("Existing cohort preserved; use status/prepare/ingest/resume.");return
    source=ROOT/"experiments/boundary_detection/20261020_S15P31E109-105_s1_cross_benchmark/contract/cohort.json"
    originals=read(source)["videos"]
    manifest={r["video_id"]:r for r in csv.DictReader((ROOT/"Dataset/manifest.csv").open(encoding="utf-8-sig"))}
    s91=ROOT/"experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation"
    protocol=read(s91/"runs/20261020_full41_mobile_v2/protocol.json")
    receipts={}
    for entry in protocol["feature_receipts"]:
        p=s91/entry["path"];assert sha(p)==entry["sha256"];receipts.update(read(p))
    groups=sorted({v["source_group"] for v in originals})
    random.Random(20261020).shuffle(groups)
    n=max(1,len(groups)//5)
    split={g:("test" if i<n else "validation" if i<2*n else "train") for i,g in enumerate(groups)}
    videos=[]
    for old in originals:
        v=dict(old);r=manifest[v["video_id"]]
        assert r["oid"].removeprefix("sha256:")==v["oid"]
        csvp=ROOT/v["csv_path"];reviewp=ROOT/v["review_path"]
        assert sha(csvp)==v["csv_sha256"] and sha(reviewp)==v["review_sha256"]
        records=[s for item in read(reviewp)["videos"] if item["sha256"].removeprefix("sha256:")==v["oid"] for s in item["annotation"]["segments"]]
        assert records and all(s.get("reviewed") is True for s in records)
        rec=receipts[v["id"]];assert sha(ROOT/rec["source"])==rec["sha256"]
        v.update(split=split[v["source_group"]],video_path=r["path"],width=int(r["width"]),height=int(r["height"]),
                 source_fps=float(r["fps"]),feature_path=rec["source"],feature_sha256=rec["sha256"],
                 reviewed_segments=[dict(start_s=float(s["start_s"]),end_s=float(s["end_s"])) for s in records],
                 human_reviewed_segment_count=len(records),teacher_eligible=int(r["height"])>=720 and int(r["width"])>=int(r["height"]))
        videos.append(v)
    cohort=dict(schema_version=1,jira=JIRA,created_utc=now(),source_cohort_sha256=sha(source),split_seed=20261020,
                split_policy="Deterministic actual source_group split; roughly60/20/20; no validation/test teacher labels used in training.",
                videos=videos)
    atomic(HERE/"cohort.json",cohort)
    config=dict(schema_version=1,jira=JIRA,created_utc=now(),cohort_sha256=sha(HERE/"cohort.json"),
                requested_teacher_model="gpt-6-luna",actual_teacher_model_policy="Record reported actual model, else unknown. Preference is not actual identity.",
                teacher=dict(sample_fps=1,frame_height=720,preserve_aspect=True,no_upscale=True,window_seconds=30,context_seconds=2,prompt_version=PROMPT),
                student=dict(feature_source="Existing MobileNet vector cache; original encoder preprocess224x224; NOT new720p encoder inference.",
                             sample_fps=1,causal=True,seed=20261020,steps_per_cycle=160,learning_rate=.001,teacher_aux_weight=.25,
                             target="Reviewed human internal starts in (t-1,t]; unlabeled time ignored.",
                             s1_threshold=.5,refractory_seconds=2,s2_base_seconds=10,s2_burst_seconds=2),
                review_policy="Only existing individual reviewed:true spans are training inputs; Teacher targets remain AI auxiliary signals, not human-reviewed truth.",
                deadline_local="2026-10-20T17:40:00+09:00",no_model_downloads=True,no_paid_api=True)
    atomic(HERE/"config.yaml",config)
    eligible=[v for v in videos if v["split"]=="train" and v["teacher_eligible"]]
    jobs=[]
    for v in eligible:
        for start in range(0,math.ceil(v["duration_s"]),30):
            end=min(start+30,float(v["duration_s"]))
            spec=dict(video_id=v["video_id"],oid=v["oid"],source_group=v["source_group"],split=v["split"],
                      window_start_s=float(start),window_end_s=end,sample_fps=1,frame_height=720,
                      requested_model="gpt-6-luna",prompt_version=PROMPT)
            jobid=v["id"]+"_"+str(start).zfill(4)+"_"+hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()[:10]
            jobs.append(dict(job_id=jobid,**spec,video_path=v["video_path"],width=v["width"],height=v["height"],source_fps=v["source_fps"]))
    jobs.sort(key=lambda j:(j["window_start_s"],j["video_id"]))
    for job in jobs:append(HERE/"queue.jsonl",job)
    s=dict(schema_version=1,jira=JIRA,created_utc=now(),revision=0,status="ready",stop_requested=False,
           cohort_sha256=sha(HERE/"cohort.json"),config_sha256=sha(HERE/"config.yaml"),
           jobs={j["job_id"]:dict(status="pending",frames_done=0) for j in jobs})
    save(s);event("initialized",videos=len(videos),jobs=len(jobs),splits={k:sum(v["split"]==k for v in videos) for k in ["train","validation","test"]})
    status()
def queue():
    return [json.loads(l) for l in (HERE/"queue.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
def safe(relative):
    p=(HERE/relative).resolve()
    if not p.is_relative_to(HERE.resolve()):raise ValueError("Path escapes experiment")
    return p
def check_identity(s):
    assert sha(HERE/"cohort.json")==s["cohort_sha256"],"Cohort changed; create a new version"
    assert sha(HERE/"config.yaml")==s["config_sha256"],"Config changed; create a new version"
def prepare(limit,max_frames=None):
    import cv2
    from PIL import Image,ImageDraw,ImageFont
    s=state();check_identity(s)
    if s["stop_requested"] or (HERE/"reports/STOP").exists():print("Stopped; run resume first.");return
    fontpath=ROOT/"experiments/boundary_detection/20261020_S15P31E109-105_s1_cross_benchmark/validation/PretendardVariable.ttf"
    font=ImageFont.truetype(str(fontpath),25)
    processed=0;new_frames=0
    for job in queue():
        entry=s["jobs"][job["job_id"]]
        if entry["status"] in ["ready","teacher_validated"]:continue
        if processed>=limit:break
        p=ROOT/job["video_path"]
        folder=HERE/"jobs"/job["job_id"];folder.mkdir(parents=True,exist_ok=True)
        framefolder=HERE/"frames"/job["job_id"];framefolder.mkdir(parents=True,exist_ok=True)
        entry["status"]="preparing";save(s)
        try:
            if p.stat().st_size<1024 or sha(p)!=job["oid"]:raise ValueError("Original media absent/LFS pointer/hash mismatch")
            cap=cv2.VideoCapture(str(p))
            if not cap.isOpened():raise ValueError("Cannot decode original")
            context_start=max(0,int(job["window_start_s"])-2)
            context_end=min(math.ceil(float(next(v["duration_s"] for v in read(HERE/"cohort.json")["videos"] if v["oid"]==job["oid"]))),math.ceil(job["window_end_s"])+2)
            records=[]
            for ts in range(context_start,context_end):
                if (HERE/"reports/STOP").exists():
                    entry["status"]="partial";save(s);cap.release();print("Stop retained partial frames");return
                target=framefolder/(str(ts).zfill(6)+".jpg")
                if target.exists():
                    try:
                        with Image.open(target) as im:
                            im.load();assert im.height==720
                        reused=True
                    except Exception:target.rename(target.with_suffix(".invalid."+str(time.time_ns())+".jpg"));reused=False
                else:reused=False
                if not reused:
                    cap.set(cv2.CAP_PROP_POS_MSEC,ts*1000);ok,frame=cap.read()
                    if not ok:raise ValueError("Decode failed at "+str(ts))
                    h,w=frame.shape[:2]
                    if h<720:raise ValueError("Refuse upscaling")
                    if h!=720:frame=cv2.resize(frame,(round(w*720/h),720),interpolation=cv2.INTER_AREA)
                    im=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
                    draw=ImageDraw.Draw(im);draw.rectangle((5,5,220,44),fill=(0,0,0));draw.text((12,8),f"{ts:06.1f} s",font=font,fill=(255,255,255))
                    tmp=target.with_suffix(".tmp.jpg");im.save(tmp,quality=92);os.replace(tmp,target)
                with Image.open(target) as im:width,height=im.size
                records.append(dict(time_s=float(ts),path=target.relative_to(ROOT).as_posix(),sha256=sha(target),width=width,height=height,reused=reused))
                entry["frames_done"]=len(records);save(s)
                new_frames+=1
                if max_frames is not None and new_frames>=max_frames:
                    entry["status"]="partial";save(s);cap.release()
                    event("prepare_checkpoint",job_id=job["job_id"],frames=len(records))
                    print("Checkpoint retained partial frames");return
            cap.release()
            request=dict(schema_version=1,**job,context_start_s=context_start,context_end_s=context_end,
                         frames=records,original_media_sha256=job["oid"],original_media_path=job["video_path"],
                         actual_model=None,
                         teacher_instructions="See teacher/prompt.txt. Segment CORE window only, use surrounding context. Do not invent a boundary at the window edge.")
            atomic(folder/"request.json",request)
            entry.update(status="ready",request_path=(folder/"request.json").relative_to(HERE).as_posix(),
                         request_sha256=sha(folder/"request.json"),prepared_utc=now())
            save(s);event("job_ready",job_id=job["job_id"],frames=len(records))
            processed+=1
            print("READY",job["job_id"],len(records),flush=True)
        except Exception as e:
            entry.update(status="failed",error=repr(e));save(s);event("prepare_failed",job_id=job["job_id"],error=repr(e))
            atomic(folder/("failure_"+str(time.time_ns())+".json"),dict(time=now(),error=repr(e)))
            raise
    status()
def validate_response(data,job):
    assert data["job_id"]==job["job_id"]
    assert data["requested_model"]=="gpt-6-luna"
    segments=data["segments"];assert segments
    current=job["window_start_s"]
    for seg in segments:
        assert type(seg.get("reviewed")) is bool and seg["reviewed"] is False
        start,end=float(seg["start_s"]),float(seg["end_s"])
        assert abs(start-current)<.001 and start<end<=job["window_end_s"]+.001
        assert isinstance(seg["description"],str) and seg["description"].strip()
        current=end
    assert abs(current-job["window_end_s"])<.001
    for b in data.get("boundaries",[]):
        assert job["window_start_s"]<=float(b["time_s"])<job["window_end_s"]
        assert b["kind"] in ["cooking_event","shot_change","both","uncertain"]
    return True
def ingest():
    s=state();check_identity(s);count=0
    validator_path=HERE/"teacher/validate.py"
    spec=importlib.util.spec_from_file_location("teacher_validator",validator_path)
    validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
    for job in queue():
        entry=s["jobs"][job["job_id"]]
        p=HERE/"teacher/responses"/(job["job_id"]+".json")
        if not p.exists():continue
        request_path=HERE/entry["request_path"]
        assert sha(request_path)==entry["request_sha256"],"Prepared request changed"
        request=read(request_path)
        for frame in request["frames"]:frame["path"]=str(ROOT/frame["path"])
        data=read(p);errors=validator.validate_response(request,data,check_images=True)
        assert not errors,errors
        if entry["status"]=="teacher_validated":
            assert sha(p)==entry["response_sha256"],"Completed Teacher response changed"
            continue
        assert entry["status"]=="ready","Response for unprepared job"
        validate_response(data,job)
        entry.update(status="teacher_validated",response_path=p.relative_to(HERE).as_posix(),response_sha256=sha(p),validated_utc=now())
        entry["validator_sha256"]=sha(validator_path)
        save(s);event("teacher_response_validated",job_id=job["job_id"],sha256=sha(p),actual_model=data.get("actual_model"))
        count+=1
    print("New validated Teacher responses:",count);status()
def status():
    s=state();counts={}
    for v in s["jobs"].values():counts[v["status"]]=counts.get(v["status"],0)+1
    print(json.dumps(dict(jira=JIRA,status=s["status"],revision=s["revision"],stop_requested=s["stop_requested"],
                         jobs=counts,cohort_sha256=s["cohort_sha256"],student_folder="student/",
                         next_commands=["python "+str(Path(__file__).relative_to(ROOT))+" prepare --max-jobs 3",
                                        "python "+str(Path(__file__).relative_to(ROOT))+" ingest",
                                        "See student/README.md for checkpoint resume"]),ensure_ascii=False))
def control(stop):
    s=state();s["stop_requested"]=stop;s["status"]="stopped" if stop else "ready"
    p=HERE/"reports/STOP"
    if stop:p.parent.mkdir(parents=True,exist_ok=True);p.write_text(now()+"\n",encoding="utf-8")
    elif p.exists():p.unlink()
    save(s);event("stop_requested" if stop else "resume_requested");status()
def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest="command",required=True)
    for cmd in ["init","status","ingest","stop","resume"]:sub.add_parser(cmd)
    p=sub.add_parser("prepare");p.add_argument("--max-jobs",type=int,default=3);p.add_argument("--max-frames",type=int)
    args=parser.parse_args()
    if args.command=="status":status();return
    with writer_lock():
        if args.command=="init":init()
        elif args.command=="prepare":prepare(args.max_jobs,args.max_frames)
        elif args.command=="ingest":ingest()
        elif args.command=="stop":control(True)
        else:control(False)
if __name__=="__main__":main()
