"""Rebuild a portable artifact from committed blobs plus fresh remote LFS bytes."""
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument("--worktree",required=True,type=Path);p.add_argument("--store",required=True,type=Path)
    p.add_argument("--ref",default="origin/work/S15P31E109-108-20261020");p.add_argument("--bundle",default="portable_initial_v2")
    p.add_argument("--source-run",default="teacher_aux_v2")
    p.add_argument("--destination",required=True,type=Path);a=p.parse_args()
    assert not a.destination.exists();a.destination.mkdir(parents=True)
    prefix="experiments/boundary_detection/"+BASE.name+"/student/exports/"+a.bundle
    def blob(name):return subprocess.check_output(["git","show",a.ref+":"+prefix+"/"+name],cwd=a.worktree)
    manifest_bytes=blob("bundle_manifest.json");manifest=json.loads(manifest_bytes);lfs=0;ordinary=0
    for name,expected in manifest["files"].items():
        target=(a.destination/name).resolve();assert target.is_relative_to(a.destination.resolve())
        raw=blob(name)
        if raw.startswith(b"version https://git-lfs.github.com/spec/v1\n"):
            oid=next(line.split(":",1)[1] for line in raw.decode().splitlines() if line.startswith("oid sha256:"))
            obj=a.store/"objects"/oid[:2]/oid[2:4]/oid
            assert obj.is_file(),str(obj)
            raw=obj.read_bytes();assert hashlib.sha256(raw).hexdigest()==oid;lfs+=1
        else:ordinary+=1
        assert hashlib.sha256(raw).hexdigest()==expected["sha256"] and len(raw)==expected["bytes"],name
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    (a.destination/"bundle_manifest.json").write_bytes(manifest_bytes)
    source=next(r for r in manifest["runs"] if r["run"]==a.source_run);source_step=source["last"]["step"]
    command=[sys.executable,"resume_home.py","--student-root","student","--context-root",".","--from-run",a.source_run, "--run","remote_recovery_smoke","--max-steps",str(source_step+1),"--until","2026-10-21T02:00:00+09:00"]
    child=subprocess.run(command,cwd=a.destination,capture_output=True,text=True,encoding="utf-8",errors="replace")
    assert child.returncode==0,child.stderr
    status=json.loads((a.destination/"student/runs/remote_recovery_smoke/status.json").read_text(encoding="utf-8"))
    assert status["step"]==source_step+1,status
    import torch
    recovered=a.destination/"student/runs/remote_recovery_smoke"
    pointer=json.loads((recovered/"pointers.json").read_text(encoding="utf-8"))["last"]
    raw=(recovered/pointer["path"]).read_bytes();assert hashlib.sha256(raw).hexdigest()==pointer["sha256"]
    checkpoint=torch.load(recovered/pointer["path"],map_location="cpu",weights_only=False)
    original=a.destination/"student/runs"/a.source_run/source["last"]["path"]
    parent=torch.load(original,map_location="cpu",weights_only=False)
    changed=sum(not torch.equal(parent["weights"][k],checkpoint["weights"][k]) for k in parent["weights"])
    optimizer_steps=sorted({int(v["step"].item()) for v in checkpoint["optimizer"]["state"].values()})
    assert changed>0 and optimizer_steps==[source_step+1]
    commit=subprocess.check_output(["git","rev-parse",a.ref],cwd=a.worktree,text=True).strip()
    result=dict(status="passed",verified_utc=datetime.now(timezone.utc).isoformat(),bundle=a.bundle,commit=commit,
                inputs_verified=len(manifest["files"]),lfs_files_from_fresh_remote_store=lfs,ordinary_git_blobs=ordinary,
                source_inputs_total_bytes=manifest["total_bytes"],all_source_hashes_exact=True,restored_at=str(a.destination),
                recovery_training=dict(source_run=a.source_run,source_step=source_step,actual_final_step=status["step"],test_not_evaluated=True,
                                       changed_weight_tensors=changed,optimizer_steps=optimizer_steps,recovered_checkpoint=pointer,command=command[1:]),
                scope="Remote Git+fresh remote LFS recovery on this machine's recorded Python/torch/NumPy; home environment not executed")
    (BASE/"validation"/("remote_"+a.bundle+".json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result))
if __name__=="__main__":main()
