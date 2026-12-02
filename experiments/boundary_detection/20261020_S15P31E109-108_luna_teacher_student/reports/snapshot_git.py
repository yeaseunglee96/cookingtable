"""Copy only Task105/108/role artifacts to an isolated, existing Git worktree."""
import argparse
import csv
import hashlib
import io
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
ROOT=BASE.parents[2]
NAMES=["experiments/boundary_detection/20261020_S15P31E109-105_s1_cross_benchmark",
       BASE.relative_to(ROOT).as_posix(),"docs/coordination/20261020_codex_roles.json"]
def digest(data):return hashlib.sha256(data).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("--target",required=True);a=p.parse_args();target=Path(a.target).resolve()
    actual=Path(subprocess.check_output(["git","rev-parse","--show-toplevel"],cwd=target,text=True).strip()).resolve()
    assert actual==target and target!=ROOT.resolve(),"Only an isolated existing Git worktree is allowed"
    branch=subprocess.check_output(["git","branch","--show-current"],cwd=target,text=True).strip()
    assert branch.startswith("work/S15P31E109-108-"),branch
    entries=[]
    for relative in NAMES:
        source=ROOT/relative
        files=sorted(source.rglob("*")) if source.is_dir() else [source]
        for f in files:
            if not f.is_file() or "__pycache__" in f.parts or f.suffix in [".tmp",".lock"] or f.name.endswith(".tmp.jpg"):continue
            if "portable_checks" in f.parts or "portable_initial_v1" in f.parts:continue
            rel=f.relative_to(ROOT);data=f.read_bytes();destination=target/rel;destination.parent.mkdir(parents=True,exist_ok=True)
            destination.write_bytes(data)
            entries.append(dict(path=rel.as_posix(),sha256=digest(data),bytes=len(data)))
    # Merge only this work's experiment rows; preserve every other remote row.
    index=target/"experiments/index.csv"
    remote=subprocess.check_output(["git","show","HEAD:experiments/index.csv"],cwd=target)
    stream=io.StringIO(remote.decode("utf-8-sig"));reader=csv.DictReader(stream);fields=reader.fieldnames;rows=list(reader)
    with (ROOT/"experiments/index.csv").open(encoding="utf-8-sig",newline="") as f:local=list(csv.DictReader(f))
    owned={"20261020_S15P31E109-105_s1_cross_benchmark",BASE.name}
    selected={r["id"]:r for r in local if r["id"] in owned};assert set(selected)==owned
    present={r["id"] for r in rows}
    def encode_row(row):
        out=io.StringIO(newline="");csv.DictWriter(out,fieldnames=fields,lineterminator="\n").writerow(row)
        return out.getvalue()
    lines=remote.decode("utf-8-sig").splitlines(keepends=True);reader=csv.reader(lines);previous=0;pieces=[]
    for row in reader:
        end=reader.line_num;original="".join(lines[previous:end]);previous=end
        pieces.append(encode_row(selected[row[0]]) if row and row[0] in selected else original)
    joined="".join(pieces)
    if not joined.endswith("\n"):joined+="\n"
    joined+="".join(encode_row(selected[k]) for k in sorted(owned-present))
    index.write_bytes((b"\xef\xbb\xbf" if remote.startswith(b"\xef\xbb\xbf") else b"")+joined.encode("utf-8"))
    # Preserve unrelated target attributes instead of replacing the file.
    attr=target/".gitattributes";before=attr.read_text(encoding="utf-8");suffix=""
    for ext in ["npz","pt"]:
        line=f"{BASE.relative_to(ROOT).as_posix()}/**/*.{ext} filter=lfs diff=lfs merge=lfs -text"
        if line not in before:suffix+=line+"\n"
    for name in NAMES[:2]:
        line=f"{name}/** whitespace=cr-at-eol"
        if line not in before:suffix+=line+"\n"
    if suffix:attr.write_text(before+("" if before.endswith("\n") else "\n")+"\n# Task108 resumable binary artifacts.\n"+suffix,encoding="utf-8",newline="\n")
    manifest=dict(created_utc=datetime.now(timezone.utc).isoformat(),source_root=str(ROOT),target_worktree=str(target),
                  branch=branch,entries=entries,total_bytes=sum(e["bytes"] for e in entries),
                  scope=NAMES,index_policy="Only105/108 rows merged; unrelated remote rows preserved",state="snapshot only; commit/push not implied")
    dest=target/BASE.relative_to(ROOT)/"reports/snapshot_manifest.json";dest.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in manifest.items() if k!="entries"},ensure_ascii=False))

if __name__=="__main__":main()
