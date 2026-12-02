"""Split source videos into clips using START/END rows from an Excel workbook.

Each sheet name is the source video's file stem, or its legacy id in
video/manifest.csv. A header row with START/END (and optionally Video Name,
Food) may appear anywhere in the sheet.

Plain mode writes "{source stem}_{n}.mp4" into <video-dir>/output/:

    pip install pandas openpyxl imageio-ffmpeg
    python tools/dataset/split_by_excel.py --excel 요리.xlsx --video-dir video

--register re-encodes frame-accurately and stores every clip by the repository
rule (video/<dish>_<res>p_<MMmSSs>_<oid12>/) with parent_oid and the source
interval appended to video/manifest.csv:

    python tools/dataset/split_by_excel.py --excel 요리.xlsx --video-dir video --register
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v")


def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
    except ImportError:
        sys.exit("ffmpeg가 없습니다. `pip install imageio-ffmpeg` 또는 ffmpeg를 PATH에 설치하세요.")
    return imageio_ffmpeg.get_ffmpeg_exe()


def to_seconds(value) -> float | None:
    """Accept 'H:MM:SS(.ms)', 'MM:SS', time/timedelta/datetime cells, or plain seconds."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, pd.Timedelta | dt.timedelta):
        return value.total_seconds()
    if isinstance(value, dt.datetime):
        value = value.time()
    if isinstance(value, dt.time):
        return value.hour * 3600 + value.minute * 60 + value.second + value.microsecond / 1e6
    if isinstance(value, int | float):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        nums = [float(p) for p in text.split(":")]
    except ValueError:
        return None
    seconds = 0.0
    for n in nums:
        seconds = seconds * 60 + n
    return seconds


def read_rows(raw: pd.DataFrame) -> tuple[list[tuple[float | None, float | None, str | None]], str | None]:
    """Find the header row containing START/END and return (start, end, food) rows and the declared name."""
    for r in range(len(raw)):
        cells = {str(v).strip().lower(): c for c, v in raw.iloc[r].items() if isinstance(v, str)}
        if "start" in cells and "end" in cells:
            body = raw.iloc[r + 1 :]
            declared = None
            if "video name" in cells:
                names = body[cells["video name"]].dropna()
                declared = str(names.iloc[0]).strip() if len(names) else None
            # Food is written once and left blank below it (merged-cell style).
            foods = body[cells["food"]].ffill() if "food" in cells else pd.Series([None] * len(body), index=body.index)
            rows = []
            for s, e, food in zip(body[cells["start"]], body[cells["end"]], foods):
                start, end = to_seconds(s), to_seconds(e)
                if start is None and end is None:
                    continue
                food = None if food is None or (isinstance(food, float) and math.isnan(food)) else str(food).strip()
                rows.append((start, end, food or None))
            return rows, declared
    return [], None


def load_manifest(video_dir: Path) -> tuple[list[str], list[dict[str, str]]]:
    manifest = video_dir / "manifest.csv"
    if not manifest.exists():
        return [], []
    with manifest.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def find_video(name: str, video_dir: Path, records: list[dict[str, str]]) -> tuple[Path | None, dict | None]:
    for ext in VIDEO_EXTS:
        hits = [p for p in video_dir.rglob(name + ext) if "output" not in p.parts]
        if hits:
            rel = hits[0].relative_to(video_dir.parent).as_posix()
            return hits[0], next((r for r in records if r["path"] == rel), None)
    for r in records:
        if r.get("legacy_id") == name:
            return video_dir.parent / r["path"], r
    return None, None


def is_lfs_pointer(path: Path) -> bool:
    if path.stat().st_size > 1024:
        return False
    return path.read_bytes().startswith(b"version https://git-lfs")


def probe(ffmpeg: str, path: Path) -> dict:
    err = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    info = {}
    if m := re.search(r"Duration: (\d+):(\d+):([\d.]+)", err):
        info["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    if m := re.search(r"Video: .*?, (\d{2,5})x(\d{2,5})", err):
        info["width"], info["height"] = int(m[1]), int(m[2])
    if m := re.search(r"Video: .*?, ([\d.]+) fps", err):
        info["fps"] = m[1]
    return info


def count_frames(ffmpeg: str, path: Path) -> int:
    err = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    return int(re.findall(r"frame=\s*(\d+)", err)[-1])


def cut(ffmpeg: str, src: Path, dst: Path, start: float, end: float, reencode: bool, encoder: str) -> None:
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{end - start:.3f}", "-map", "0:v:0", "-map", "0:a?"]
    if not reencode:
        # Fastest, no quality loss; start snaps to the nearest preceding keyframe.
        cmd += ["-c", "copy", "-avoid_negative_ts", "make_zero"]
    elif encoder == "av1_nvenc":
        # Source clips are AV1 ~1.4 Mbps; cq 32 stays close to that size.
        cmd += ["-c:v", "av1_nvenc", "-preset", "p6", "-rc", "vbr", "-cq", "32", "-b:v", "0", "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p"]
    if reencode:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    cmd += ["-movflags", "+faststart", str(dst)]
    subprocess.run(cmd, check=True)


def pick_encoder(ffmpeg: str) -> str:
    probe_cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=size=256x256:duration=0.2",
                 "-c:v", "av1_nvenc", "-f", "null", "-"]
    return "av1_nvenc" if subprocess.run(probe_cmd, capture_output=True).returncode == 0 else "libx264"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def fmt_s(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.3f}"


def register(ffmpeg, clip, video_dir, fields, records, parent, dish, start, end, legacy_id, collection) -> str:
    info = probe(ffmpeg, clip)
    fps = float(info["fps"])
    duration = count_frames(ffmpeg, clip) / fps
    oid = sha256(clip)
    if any(r["oid"] == f"sha256:{oid}" for r in records):
        clip.unlink()
        return "이미 등록된 OID"
    if any(r["oid"].removeprefix("sha256:")[:12] == oid[:12] for r in records):
        raise RuntimeError(f"OID 접두사 충돌: {oid[:12]}")
    seconds = math.floor(duration)
    stem = f"{dish}_{min(info['width'], info['height'])}p_{seconds // 60:02d}m{seconds % 60:02d}s_{oid[:12]}"
    folder = video_dir / stem
    folder.mkdir()
    final = folder / f"{stem}.mp4"
    clip.replace(final)
    row = dict.fromkeys(fields, "")
    row.update({
        "oid": f"sha256:{oid}",
        "path": final.relative_to(video_dir.parent).as_posix(),
        "dish": dish,
        "width": str(info["width"]),
        "height": str(info["height"]),
        "duration_s": f"{duration:.6f}",
        "fps": info["fps"],
        "file_size": str(final.stat().st_size),
        "source_url": parent.get("source_url", ""),
        "parent_oid": parent["oid"],
        "source_start_s": fmt_s(start),
        "source_end_s": fmt_s(end),
        "legacy_id": legacy_id,
        "collection": collection,
        "source_license": parent.get("source_license", ""),
    })
    manifest = video_dir / "manifest.csv"
    with manifest.open("rb") as f:
        f.seek(-1, 2)
        needs_newline = f.read(1) != b"\n"
    with manifest.open("a", encoding="utf-8", newline="") as f:
        if needs_newline:
            f.write("\n")
        csv.DictWriter(f, fields, lineterminator="\n").writerow(row)
    records.append(row)
    return stem


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--excel", type=Path, required=True)
    ap.add_argument("--video-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, help="plain mode output (default: <video-dir>/output)")
    ap.add_argument("--reencode", action="store_true", help="frame-accurate cut (slower) instead of stream copy")
    ap.add_argument("--register", action="store_true",
                    help="frame-accurate clips stored as video/<dish>_<res>p_<len>_<oid12>/ and added to manifest.csv")
    ap.add_argument("--collection", default="video", help="manifest collection value for --register")
    ap.add_argument("--end-inclusive", action="store_true",
                    help="treat END as a whole inclusive second (END + 1s), so 0:04:22 → 0:04:23 has no gap")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="print the plan without cutting")
    args = ap.parse_args()

    out_dir = args.out or args.video_dir / "output"
    tmp_dir = args.video_dir.parent / "tmp" / "split_by_excel"
    sheets = pd.read_excel(args.excel, sheet_name=None, header=None)
    fields, records = load_manifest(args.video_dir)
    if args.register and not fields:
        sys.exit("--register에는 <video-dir>/manifest.csv가 필요합니다.")
    ffmpeg = ffmpeg_exe()
    reencode = args.reencode or args.register
    encoder = pick_encoder(ffmpeg) if reencode and not args.dry_run else "libx264"
    made = skipped = failed = 0

    for sheet, raw in sheets.items():
        sheet = str(sheet).strip()
        rows, declared = read_rows(raw)
        if declared and declared != sheet:
            print(f"[건너뜀] 시트 '{sheet}'의 Video Name이 '{declared}'입니다. 엑셀을 확인하세요.")
            skipped += len(rows)
            continue
        if not rows:
            print(f"[건너뜀] {sheet}: START/END 데이터 없음")
            continue
        src, parent = find_video(sheet, args.video_dir, records)
        if src is None or not src.exists():
            print(f"[건너뜀] {sheet}: 원본 영상을 찾지 못함")
            skipped += len(rows)
            continue
        if is_lfs_pointer(src):
            rel = src.relative_to(args.video_dir.parent).as_posix()
            print(f"[건너뜀] {sheet}: LFS 포인터만 있음 → git lfs pull --include=\"{rel}\" --exclude=")
            skipped += len(rows)
            continue
        if args.register and parent is None:
            print(f"[건너뜀] {sheet}: manifest에 원본이 없어 parent_oid를 기록할 수 없음")
            skipped += len(rows)
            continue

        length = probe(ffmpeg, src).get("duration")
        print(f"[{sheet}] {src.name}: {len(rows)}개 구간, 영상 길이 {length or 0:.0f}s")
        for n, (start, end, food) in enumerate(rows, 1):
            if end is not None and args.end_inclusive:
                end += 1
            if start is None or end is None or end <= start:
                print(f"  [오류] #{n}: 잘못된 구간 START={start} END={end}")
                failed += 1
                continue
            if length is not None and start >= length:
                print(f"  [오류] #{n}: START {start:.0f}s가 영상 길이 {length:.0f}s를 넘음")
                failed += 1
                continue
            if length is not None and end > length + 1:
                print(f"  [경고] #{n}: END {end:.0f}s가 영상 길이를 넘어 끝까지 자릅니다")
                end = length

            if args.register:
                legacy_id = f"{sheet}_{n}"
                if start <= 0 and length is not None and end >= length - 1:
                    print(f"  [건너뜀] #{n}: 원본 전체와 같은 구간")
                    skipped += 1
                    continue
                if any(r.get("legacy_id") == legacy_id for r in records):
                    print(f"  [존재] {legacy_id}")
                    skipped += 1
                    continue
                print(f"  {legacy_id}: {start:.0f}s → {end:.0f}s ({food or parent['dish']})")
                if args.dry_run:
                    continue
                tmp_dir.mkdir(parents=True, exist_ok=True)
                tmp = tmp_dir / f"{legacy_id}.mp4"
                try:
                    try:
                        cut(ffmpeg, src, tmp, start, end, True, encoder)
                    except subprocess.CalledProcessError:
                        if encoder == "libx264":
                            raise
                        encoder = "libx264"
                        cut(ffmpeg, src, tmp, start, end, True, encoder)
                    stem = register(ffmpeg, tmp, args.video_dir, fields, records, parent,
                                    food or parent["dish"], start, end, legacy_id, args.collection)
                    print(f"    → {stem}")
                    made += 1
                except (subprocess.CalledProcessError, RuntimeError) as e:
                    print(f"  [오류] {legacy_id}: {e}")
                    failed += 1
                continue

            dst = out_dir / f"{src.stem}_{n}.mp4"
            if dst.exists() and not args.overwrite:
                print(f"  [존재] {dst.name}")
                skipped += 1
                continue
            print(f"  {dst.name}: {start:.0f}s → {end:.0f}s")
            if args.dry_run:
                continue
            out_dir.mkdir(parents=True, exist_ok=True)
            try:
                cut(ffmpeg, src, dst, start, end, reencode, encoder)
                made += 1
            except subprocess.CalledProcessError as e:
                print(f"  [오류] {dst.name}: ffmpeg 종료 코드 {e.returncode}")
                failed += 1

    print(f"완료: 생성 {made}, 건너뜀 {skipped}, 오류 {failed} → {args.video_dir if args.register else out_dir}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
