"""마디 1-카: 사람 라벨을 모아 labels.json으로 둔다. 모델 호출 없음, 판독을 열지 않음.

python collect_labels.py   → labels.json, stage_names.txt(이름 맞추기 표를 쓸 때 본 단계 이름 목록)

- 주된 자료(team16): master Dataset/manifest.csv의 16편. annotation_path의 CSV(start_s,end_s,label). 라벨러 1명.
- 보조 자료(ek7): EPIC-KITCHENS 확인용 7편. 524 stage_score.py의 collect()와 같은 규칙으로 원격 라벨 브랜치를 훑어
  video/ek100_review/ 아래 사람 라벨 CSV를 모은다(.ai-draft 제외, 같은 사람·같은 클립은 최신 커밋). 영상마다 3명.
- 영상 정보: team16은 manifest의 oid·duration_s, ek7은 project.json의 sha256·duration_s(라벨 브랜치) 또는 LFS 포인터 oid.
"""
import csv, io, json, pathlib, re, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
REPO = str(HERE.parents[2])
EK7 = ["P04_05_s450", "P05_08_s705", "P12_02_s465", "P20_01_s465", "P24_09_s495", "P26_117_s240", "P35_103_s30"]
EK_VIDEO_REF = "origin/exp/S15P31E109-524-labeling-enter-review"
CLIP = re.compile(r"P\d+_\d+_s\d+")


def git(*a):
    return subprocess.run(["git", "-C", REPO, "-c", "core.quotepath=false", *a], capture_output=True, check=True).stdout


def rows(text):
    return [dict(start_s=float(r["start_s"]), end_s=float(r["end_s"]), label=r["label"]) for r in csv.DictReader(io.StringIO(text.lstrip("﻿")))]


def team16():
    commit = git("rev-parse", "origin/master").decode().strip()
    man = list(csv.DictReader(io.StringIO(git("show", f"{commit}:Dataset/manifest.csv").decode("utf-8-sig"))))
    out = {}
    for m in man:
        out[m["video_id"]] = dict(set="team16", oid=m["oid"], path=m["path"], duration_s=float(m["duration_s"]), width=int(m["width"]), height=int(m["height"]),
                                  fps=float(m["fps"]), file_size=int(m["file_size"]), dish=m["dish"], source_group=m["source_group"],
                                  labels={m["annotator"]: rows(git("show", f"{commit}:{m['annotation_path']}").decode("utf-8"))},
                                  label_source=[dict(who=m["annotator"], ref=commit, path=m["annotation_path"])])
    return out, commit


def ek7():
    refs = [r for r in git("for-each-ref", "--format=%(refname:short)", "refs/remotes/origin").decode().split()
            if re.search(r"S15P31E109-524.*label", r) and "luna-human-relabel" not in r]
    found = {}
    for ref in refs:
        for path in git("ls-tree", "-r", "--name-only", ref, "--", "video/ek100_review").decode("utf-8").splitlines():
            name = path.rsplit("/", 1)[-1]; m = CLIP.search(name)
            if not (m and name.endswith(".csv") and "label" in name and ".ai-draft" not in name and m.group(0) in EK7):
                continue
            who = re.sub(r"[_\s]+", "", name[:-4].replace(m.group(0), "").replace("labels", "").replace("label", "")) or ref
            ts = int(git("log", "-1", "--format=%ct", ref, "--", path).decode().strip() or 0)
            key = (m.group(0), who)
            if key not in found or ts > found[key][0]:
                found[key] = (ts, ref, path, git("rev-parse", ref).decode().strip())
    out = {}
    for c in EK7:
        ptr = git("show", f"{EK_VIDEO_REF}:video/ek100_review/{c}.mp4").decode()
        oid = re.search(r"oid sha256:(\w+)", ptr).group(1); size = int(re.search(r"size (\d+)", ptr).group(1))
        out[c] = dict(set="ek7", oid="sha256:" + oid, path=f"video/ek100_review/{c}.mp4", video_ref=EK_VIDEO_REF, file_size=size, labels={}, label_source=[])
    for (c, who), (ts, ref, path, sha) in sorted(found.items()):
        out[c]["labels"][who] = rows(git("show", f"{ref}:{path}").decode("utf-8"))
        out[c]["label_source"].append(dict(who=who, ref=ref, commit=sha, path=path))
    return out


def main():
    t, commit = team16(); e = ek7()
    for c, v in e.items():
        assert len(v["labels"]) == 3, (c, list(v["labels"]))
    allv = dict(t); allv.update(e)
    (HERE / "labels.json").write_text(json.dumps(dict(master_commit=commit, videos=allv), ensure_ascii=False, indent=1), encoding="utf-8")
    names = {}
    for vid, v in allv.items():
        for who, rs in v["labels"].items():
            for r in rs:
                names.setdefault((v["set"], r["label"]), [0, 0.0]); names[(v["set"], r["label"])][0] += 1; names[(v["set"], r["label"])][1] += r["end_s"] - r["start_s"]
    with open(HERE / "stage_names.txt", "w", encoding="utf-8") as f:
        for (s, n), (k, d) in sorted(names.items()):
            f.write(f"{s}\t{n}\t{k}\t{d:.1f}\n")
    print("영상", len(allv), "단계 이름", len(names), "라벨 건수", sum(len(v["labels"]) for v in allv.values()))


if __name__ == "__main__":
    main()
