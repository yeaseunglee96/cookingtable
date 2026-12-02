"""등록된 개발10의 3초 프레임만 묶는다. 영상·인증 파일은 포함하지 않는다."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--frames", type=Path, required=True)
    ap.add_argument("--archive", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    args = ap.parse_args()
    here = Path(__file__).resolve().parent.parent
    clips = json.loads((here / "selection_dev10.json").read_text(encoding="utf-8"))["videos"]
    manifest = {"every": 3, "clips": {}, "count": 0, "bytes": 0}
    args.archive.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(args.archive, "w:gz") as archive:
        for clip in clips:
            files = sorted((args.frames / clip).glob("*.jpg"))
            seconds = len(files)
            if [int(p.stem) for p in files] != list(range(seconds)) or not seconds:
                raise ValueError(f"원본 1초 프레임이 비었거나 연속적이지 않습니다: {clip}")
            chosen = files[::3]
            entries = []
            for frame in chosen:
                blob = frame.read_bytes()
                if not blob.startswith(b"\xff\xd8\xff"):
                    raise ValueError(f"JPEG가 아닙니다(LFS 포인터 포함): {frame}")
                entries.append({"t": int(frame.stem), "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest()})
                archive.add(frame, arcname=f"frames/{clip}/{frame.name}", recursive=False)
            manifest["clips"][clip] = {"seconds": seconds, "frames": entries}
            manifest["count"] += len(entries)
            manifest["bytes"] += sum(e["bytes"] for e in entries)
    manifest["archive_sha256"] = hashlib.file_digest(args.archive.open("rb"), "sha256").hexdigest()
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k != "clips"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
