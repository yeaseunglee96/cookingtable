"""S15P31E109-371 2단계: 후보 구간만 내려받아 3분 클립으로 자른다(저장소 밖 local-data, CC BY-NC).

전체 영상(후보 57편 283GB)을 받지 않으려고:
1. 원격 MP4 최상위 상자(ftyp/mdat/moov)를 범위 요청으로 훑어 moov(색인) 위치를 찾는다.
2. 희소 파일(Windows fsutil / Linux truncate)에 앞 16MB와 moov만 채운다 -> ffprobe가 구간 패킷의 바이트 위치를 준다.
3. [시작-5초, 끝+3초] 패킷이 든 바이트 범위만 4MB 조각으로 동시에 받아 같은 위치에 쓴다.
4. ffmpeg로 원본 시각 start_s부터 dur_s초를 정확히 잘라(재부호화, 높이 720, 음성 제거) 저장. 클립 0초 = 원본 start_s초.
검증: 자르기 ffmpeg 오류 출력 없음, 결과 클립 전체 디코드 오류 없음, 클립 길이 = dur_s(±0.1초), sha256 기록. 결과 행은 fetch_manifest.jsonl에 쌓인다.
실행: python fetch_windows.py candidates.json [동시 클립 수] [--data-dir CSV폴더] [--out-dir 출력폴더]
기본 데이터 경로는 저장소 상위 local-data/이다. --check-only는 다운로드 없이 입력을 검사한다.
"""
import argparse
import csv
import hashlib
import json
import os
import pathlib
import shutil
import struct
import subprocess
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
LOCAL_DATA = HERE.parents[3] / "local-data"
EK = LOCAL_DATA / "ek100_share_v1/data"
OUT = LOCAL_DATA / "ek100_stable"
MANIFEST = HERE / "fetch_manifest.jsonl"
URL_55 = "https://data.bris.ac.uk/datasets/3h91syskeag572hl6tvuovwv4d"
URL_100 = "https://data.bris.ac.uk/datasets/2g1n6qdydwa9u22shpxqzp0t8m"
CHUNK, CONNS = 4 << 20, 8  # 클라우드에서는 연결 수를 제한하고 필요하면 옵션으로 늘린다
LOCK = threading.Lock()


def remote(vid):
    split55 = {r["video_id"]: r["split"] for r in csv.DictReader((EK / "epic_55_splits.csv").open())}
    sizes = {r["video_id"]: int(r["bytes"]) for r in csv.DictReader((EK / "video_sizes.csv").open())}
    p = vid.split("_")[0]
    url = f"{URL_100}/{p}/videos/{vid}.MP4" if len(vid.split("_")[1]) == 3 else f"{URL_55}/videos/{split55[vid]}/{p}/{vid}.MP4"
    return url, sizes[vid]


def get(url, a, b):
    for k in range(8):
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={a}-{b}"})
            with urllib.request.urlopen(req, timeout=120) as r:
                if r.status != 206 or r.headers.get("Content-Range", "").split("/")[0] != f"bytes {a}-{b}":
                    raise IOError("server did not honor byte range")
                d = r.read(b - a + 2)  # 범위 요청을 무시한 전체 영상 응답을 메모리에 올리지 않는다
            if len(d) != b - a + 1:
                raise IOError("short read")
            return d
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(min(30, 2 ** k))
    raise RuntimeError(f"{url} {a}-{b}: {err}")


def create_sparse(path, size):
    """Windows는 fsutil, Linux 등 POSIX는 희소 truncate를 사용한다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb"):
        pass
    if os.name == "nt":
        subprocess.run(["fsutil", "sparse", "setflag", os.path.normpath(path)], check=True, capture_output=True)
        # Windows truncate의 실제 0 채우기를 피하고 moov 쓰기로 크기를 확장한다.
    else:
        with open(path, "r+b") as f:
            f.truncate(size)


def fill(url, path, a, b):
    """[a, b] 바이트를 조각으로 동시에 받아 path의 같은 위치에 쓴다."""
    def one(s):
        e = min(s + CHUNK, b + 1) - 1
        d = get(url, s, e)
        with open(path, "r+b") as f:
            f.seek(s)
            f.write(d)
    with ThreadPoolExecutor(CONNS) as ex:
        list(ex.map(one, range(a, b + 1, CHUNK)))


def fetch(w):
    vid, s0, dur = w["video_id"], w["start_s"], w["dur_s"]
    clip_id = f"{vid}_s{s0}"
    dest = OUT / "clips" / f"{clip_id}.mp4"
    if dest.exists():
        previous = None
        if MANIFEST.exists():
            for line in MANIFEST.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if row.get("clip_id") == clip_id:
                    previous = row
        if previous and previous.get("ok") and previous.get("sha256") == hashlib.sha256(dest.read_bytes()).hexdigest():
            return None
        raise ValueError(f"검증 기록이 없거나 해시가 다른 기존 클립은 덮어쓰지 않습니다: {dest}")
    url, size = remote(vid)
    t0 = time.time()
    off, moov = 0, None
    while off < size:
        h = get(url, off, min(off + 15, size - 1))
        n, typ = struct.unpack(">I4s", h[:8])
        if n == 1:
            n = struct.unpack(">Q", h[8:16])[0]
        if n == 0:
            n = size - off
        if n < 8 or off + n > size:
            raise ValueError(f"invalid MP4 box at {off}")
        if typ == b"moov":
            moov = (off, off + n - 1)
        off += n
    if moov is None:
        raise ValueError(f"moov index not found: {vid}")
    sparse = OUT / "tmp" / f"{clip_id}.mp4"
    create_sparse(sparse, size)
    # truncate()는 Windows에서 늘린 부분을 0으로 실제로 써서 희소 파일이 깨진다. 끝의 moov부터 써서 크기를 맞춘다
    fill(url, sparse, *moov)
    fill(url, sparse, 0, min(16 << 20, size) - 1)  # 작은 파일에서도 범위를 벗어나지 않는다
    pk = subprocess.run(["ffprobe", "-v", "error", "-read_intervals", f"{max(0, s0 - 5)}%{s0 + dur + 8}",
                         "-show_entries", "packet=pos,size", "-of", "csv=p=0", str(sparse)],
                        capture_output=True, text=True, check=True).stdout.split()
    # ffprobe는 요청 순서와 관계없이 size, pos 순으로 적는다
    pos = [(int(p), int(n)) for n, p in (x.split(",")[:2] for x in pk) if p.isdigit()]
    if not pos:
        raise ValueError(f"no indexed packets in requested interval: {vid}")
    a, b = min(p for p, _ in pos), max(p + n for p, n in pos) - 1
    fill(url, sparse, a, b)
    dest.parent.mkdir(parents=True, exist_ok=True)
    ff = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(s0), "-t", str(dur), "-i", str(sparse), "-an",
                         "-vf", "scale=-2:720", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", str(dest)],
                        capture_output=True, text=True)
    got = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(dest)],
                               capture_output=True, text=True).stdout.strip() or 0)
    sha = hashlib.sha256(dest.read_bytes()).hexdigest()
    sparse.unlink()
    dec = subprocess.run(["ffmpeg", "-v", "error", "-i", str(dest), "-f", "null", "-"], capture_output=True, text=True)
    ok = ff.returncode == 0 and dec.returncode == 0 and not ff.stderr.strip() and not dec.stderr.strip() and abs(got - dur) <= 0.1
    row = dict(clip_id=clip_id, video_id=vid, source_start_s=s0, dur_s=dur, source_url=url, source_bytes=size,
               fetched_bytes=b - a + 1 + (moov[1] - moov[0] + 1), clip_duration_s=got, sha256=sha,
               ffmpeg_stderr=ff.stderr.strip()[:500], decode_check_stderr=dec.stderr.strip()[:300], ok=ok, wall_s=round(time.time() - t0, 1),
               encode="h264 crf18 veryfast, height 720, no audio")
    if not ok:
        dest.rename(dest.with_suffix(".bad.mp4"))
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with LOCK, open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(time.strftime("%H:%M:%S"), clip_id, "ok" if ok else "BAD", round(row["fetched_bytes"] / 1e6), "MB", row["wall_s"], "s", flush=True)
    return row


def main():
    global EK, OUT, MANIFEST, CONNS
    parser = argparse.ArgumentParser(description="EK100 후보 구간 범위 다운로드 (Windows/Linux)")
    parser.add_argument("candidates", type=pathlib.Path)
    parser.add_argument("parallel", type=int, nargs="?", default=1, help="동시 클립 수 (기존 위치 인자 유지)")
    parser.add_argument("--data-dir", type=pathlib.Path, default=EK, help="epic_55_splits.csv와 video_sizes.csv 폴더")
    parser.add_argument("--out-dir", type=pathlib.Path, default=OUT, help="clips/와 tmp/를 둘 폴더")
    parser.add_argument("--manifest", type=pathlib.Path, default=MANIFEST)
    parser.add_argument("--connections", type=int, default=CONNS, help="클립별 HTTP 연결 수")
    parser.add_argument("--limit", type=int, help="후보 앞 N개만 실행; 전체 선정 규칙을 변경하지 않음")
    parser.add_argument("--check-only", action="store_true", help="필수 파일·도구·후보만 검사; 다운로드 없음")
    args = parser.parse_args()
    if args.parallel < 1 or args.connections < 1 or (args.limit is not None and args.limit < 1):
        parser.error("parallel, connections, limit는 양수여야 합니다")
    EK, OUT, MANIFEST, CONNS = args.data_dir.resolve(), args.out_dir.resolve(), args.manifest.resolve(), args.connections
    for name in ("epic_55_splits.csv", "video_sizes.csv"):
        if not (EK / name).is_file():
            parser.error(f"필수 메타데이터 없음: {EK / name}; --data-dir로 위치를 지정하세요")
    for name in ("ffmpeg", "ffprobe"):
        if not shutil.which(name):
            parser.error(f"실행 도구 없음: {name}")
    wins = json.loads(args.candidates.read_text(encoding="utf-8-sig"))["windows"]
    if args.limit is not None:
        wins = wins[:args.limit]
    for w in wins:
        remote(w["video_id"])  # 네트워크 요청 전에 필요한 CSV 행을 검사한다.
    print(json.dumps(dict(data_dir=str(EK), out_dir=str(OUT), manifest=str(MANIFEST), clips=len(wins),
                          parallel=args.parallel, connections_per_clip=CONNS, check_only=args.check_only), ensure_ascii=False), flush=True)
    if args.check_only:
        return
    failures = 0
    with ThreadPoolExecutor(args.parallel) as ex:
        for f in [ex.submit(fetch, w) for w in wins]:
            try:
                result = f.result()
                failures += result is not None and not result["ok"]
            except Exception as e:  # noqa: BLE001
                print("FAIL", e, flush=True)
                failures += 1
    print(f"done; failures={failures}", flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
