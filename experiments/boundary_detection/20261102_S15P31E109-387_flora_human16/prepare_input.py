"""S15P31E109-387: Dataset 16편을 FLORA 실행 입력 폴더로 묶는다(라벨은 읽지 않음).

출력 폴더(--out, 저장소 밖)에 videos/<OID12>.mp4 사본과 pod/run.py가 읽는 source-manifest.json을 만든다.
영상 sha256이 manifest OID와 같은지 확인하고, 확인 결과는 저장소의 runs/inputs.json에 남긴다.

    python prepare_input.py --repo <LFS 원본이 있는 저장소> --out <업로드할 폴더>
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = "S15P31E109-387"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(8 * 1024 * 1024):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", type=Path, default=HERE.parents[2], help="영상 LFS 원본이 받아져 있는 저장소 루트")
    ap.add_argument("--out", type=Path, required=True, help="업로드할 입력 폴더(저장소 밖)")
    ap.add_argument("--no-copy", action="store_true", help="해시만 확인하고 사본은 만들지 않음")
    a = ap.parse_args()
    head = subprocess.run(["git", "-C", str(HERE), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    with open(a.repo / "Dataset/manifest.csv", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    clips, checks = [], []
    (a.out / "videos").mkdir(parents=True, exist_ok=True)
    for r in rows:
        oid = r["oid"].split(":")[1]
        src = a.repo / r["path"]
        if src.stat().st_size < 10000:
            raise SystemExit(f"LFS 포인터만 있음: {src} (git lfs pull 필요)")
        got = sha256(src)
        checks.append(dict(video_id=r["video_id"], oid=oid, path=r["path"], bytes=src.stat().st_size,
                           duration_s=float(r["duration_s"]), fps=r["fps"], width=int(r["width"]), height=int(r["height"]),
                           sha256_match=got == oid))
        if got != oid:
            raise SystemExit(f"해시 불일치: {src}")
        rel = f"videos/{oid[:12]}.mp4"
        if not a.no_copy:
            dst = a.out / rel
            if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                shutil.copyfile(src, dst)
        clips.append(dict(clip_sha256=oid, original_sha256=oid, original_time_offset_s=0.0,
                          duration_s=float(r["duration_s"]), video=rel, video_id=r["video_id"]))
    manifest = dict(task=TASK, data_revision=head, source="Dataset/manifest.csv (A 16편)", clips=clips,
                    labels_included=False)
    (a.out / "source-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (HERE / "runs").mkdir(exist_ok=True)
    (HERE / "runs/inputs.json").write_text(json.dumps(dict(task=TASK, data_revision=head, videos=checks,
                                                           total_duration_s=round(sum(c["duration_s"] for c in checks), 3),
                                                           all_sha256_match=all(c["sha256_match"] for c in checks)),
                                                      ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(clips)} clips, {sum(c['duration_s'] for c in checks) / 60:.1f} min, all sha256 match")


if __name__ == "__main__":
    main()
