"""S15P31E109-406: 블라인드 정답 초안 라벨링 도구. 모델 API 호출 없음(라벨은 이 도구를 쓰는 에이전트가 프레임을 보고 쓴다).

이 도구는 영상만 읽는다. 라벨 파일(labels.ai.csv, project.ai.json, evidence/, Luna·f5 결과)을 열지 않는다.

작업 단위는 job = "<clip>@<시작>-<끝>"(초). 한 에이전트의 이미지 수가 문맥 한도(약 30장)를 넘지 않게 10분 이하로 자른다.

  python blind_tool.py prep <job>                    6x6 시트(1초 1장, 256px) → 작업 폴더/sheet_*.jpg
  python blind_tool.py zoom <job> <t1,t2,...> [x0,y0,x1,y1]   원본 해상도 확대(최대 20초, 상자는 0~1 비율)
  python blind_tool.py done <job>                    parts/<job>.csv 검사, 시간·토큰 기록, 작업 폴더 삭제
  python blind_tool.py merge <clip>                  parts를 이어 <clip>.claude.csv로 합치고 이음매(joins) 기록(조정자용)

<clip> 은 ai100-<clip_sha256 앞 12자>. 작업 폴더는 BLIND_WORK(기본: 이 폴더/_work, Git 제외).
"""
from __future__ import annotations

import csv
import glob
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[3]
DATA = pathlib.Path(os.environ.get("AI100_DATA", REPO / "data/ai_training_100_20261021"))
WORK = pathlib.Path(os.environ.get("BLIND_WORK", HERE / "_work"))
RUNS = HERE / "runs"
PARTS = HERE / "parts"
COLS, TW = 6, 256          # 시트당 36초
MAX_ZOOMS = 8


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def video(clip):
    k = clip.removeprefix("ai100-")
    m = glob.glob(str(DATA / "clips" / f"{k}*" / "video.mp4"))
    if len(m) != 1 or os.path.getsize(m[0]) < 1024:
        sys.exit(f"영상 없음 또는 LFS 포인터: {clip}")
    return m[0]


def duration(clip):
    k = clip.removeprefix("ai100-")
    for c in json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))["clips"]:
        if c["clip_sha256"].startswith(k):
            return float(c["duration_s"])
    sys.exit(f"manifest에 없음: {clip}")


def parse(job):
    clip, rng = job.split("@")
    a, b = rng.split("-")
    return clip, int(a), float(b)


def font(sz):
    from PIL import ImageFont
    try:
        return ImageFont.truetype("arial.ttf", sz)
    except OSError:
        return ImageFont.load_default()


def tokens(path):
    from PIL import Image
    with Image.open(path) as im:
        w, h = im.size
    if max(w, h) > 2000:
        s = 2000 / max(w, h); w, h = int(w * s), int(h * s)
    return w * h / 750


def log(job, **kw):
    RUNS.mkdir(exist_ok=True)
    with open(RUNS / f"{job}.log.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(t=round(time.time(), 1), **kw), ensure_ascii=False) + "\n")


def cmd_prep(job):
    from PIL import Image, ImageDraw
    clip, a, b = parse(job)
    d = WORK / job
    shutil.rmtree(d, ignore_errors=True); (d / "f").mkdir(parents=True)
    subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", str(a), "-to", str(b), "-i", video(clip),
                    "-vf", f"fps=1:round=near,scale={TW}:-2", "-q:v", "3", "-start_number", "0", str(d / "f" / "%05d.jpg")], check=True)
    fs = sorted((d / "f").glob("*.jpg"))
    with Image.open(fs[0]) as im0:
        th = round(im0.height * TW / im0.width)
    per = COLS * COLS; f = font(16); sheets = []
    for si in range(0, len(fs), per):
        sh = Image.new("RGB", (COLS * TW, COLS * th), "white"); dr = ImageDraw.Draw(sh)
        for j, p in enumerate(fs[si:si + per]):
            x, y = (j % COLS) * TW, (j // COLS) * th
            with Image.open(p) as im:
                sh.paste(im.resize((TW, th)), (x, y))
            lab = f"{a + int(p.stem)}s"
            dr.rectangle([x, y, x + 9 * len(lab) + 8, y + 20], fill="black"); dr.text((x + 3, y + 1), lab, fill="yellow", font=f)
        out = d / f"sheet_{a + si:05d}.jpg"; sh.save(out, quality=85); sheets.append(str(out))
    shutil.rmtree(d / "f")
    (d / "state.json").write_text(json.dumps(dict(job=job, zooms=0)), encoding="utf-8")
    log(job, ev="prep", sheets=len(sheets), est_image_tokens=round(sum(tokens(x) for x in sheets)))
    print(json.dumps(dict(job=job, range_s=[a, b], sheets=sheets, write_to=str(PARTS / f"{job}.csv")), ensure_ascii=False, indent=1))


def cmd_zoom(job, ts, box="0,0,1,1"):
    from PIL import Image, ImageDraw
    clip, a, b = parse(job)
    d = WORK / job; st = json.loads((d / "state.json").read_text(encoding="utf-8"))
    if st["zooms"] >= MAX_ZOOMS:
        sys.exit(f"이 job의 확대는 {MAX_ZOOMS}번까지다(문맥 이미지 한도).")
    ts = [int(x) for x in ts.split(",")][:20]
    bx = [float(x) for x in box.split(",")]
    tiles = []
    for t in ts:
        p = d / f"z_{t}.jpg"
        subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", str(t), "-i", video(clip), "-frames:v", "1", "-q:v", "2", "-y", str(p)], check=True)
        with Image.open(p) as im:
            W, H = im.size
            tiles.append((t, im.crop((int(bx[0] * W), int(bx[1] * H), int(bx[2] * W), int(bx[3] * H)))))
        p.unlink()
    tw = 480; th = round(tiles[0][1].height * tw / tiles[0][1].width); cols = 4
    rows = (len(tiles) + cols - 1) // cols
    sh = Image.new("RGB", (cols * tw, rows * th), "white"); dr = ImageDraw.Draw(sh); f = font(22)
    for j, (t, im) in enumerate(tiles):
        x, y = (j % cols) * tw, (j // cols) * th; sh.paste(im.resize((tw, th)), (x, y))
        dr.rectangle([x, y, x + 70, y + 28], fill="black"); dr.text((x + 5, y + 2), f"{t}s", fill="yellow", font=f)
    out = d / f"zoom_{st['zooms']:02d}.jpg"; sh.save(out, quality=88)
    st["zooms"] += 1; (d / "state.json").write_text(json.dumps(st), encoding="utf-8")
    log(job, ev="zoom", seconds=ts, est_image_tokens=round(tokens(out)))
    print(out)


def read_rows(p):
    rows = list(csv.DictReader(open(p, encoding="utf-8")))
    assert rows and list(rows[0].keys()) == ["start_s", "end_s", "label"], f"{p}: 헤더는 start_s,end_s,label"
    return rows


def cmd_done(job):
    clip, a, b = parse(job)
    d = WORK / job
    rows = read_rows(PARTS / f"{job}.csv"); prev = float(a); unseen = 0
    for r in rows:
        s, e = float(r["start_s"]), float(r["end_s"])
        assert s == prev, f"구간이 이어지지 않음: {r}"
        assert s == int(s) and (e == int(e) or r is rows[-1]), f"정수 초가 아님: {r}"
        assert e > s and r["label"].strip(), f"빈 구간·라벨: {r}"
        unseen += (e - s) if r["label"].strip().upper() == "UNSEEN" else 0
        prev = e
    assert abs(prev - b) <= 1.0, f"끝 {prev}초가 job 끝 {b}초와 다름"
    log(job, ev="done", segments=len(rows), unseen_s=unseen)
    L = [json.loads(x) for x in (RUNS / f"{job}.log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    preps = [x for x in L if x["ev"] == "prep"]; zooms = [x for x in L if x["ev"] == "zoom"]
    rec = dict(job=job, clip=clip, range_s=[a, b], segments=len(rows), unseen_s=unseen, passes=len(preps),
               wall_s=round(L[-1]["t"] - preps[0]["t"], 1), sheets=sum(x["sheets"] for x in preps), zoom_sheets=len(zooms),
               est_image_tokens=sum(x["est_image_tokens"] for x in preps + zooms), blind=True,
               note="10분 이하 job, 6x6 시트, 확대 8번 이하(문맥 이미지 한도 안). 사람 검수 전 AI 초안.")
    (RUNS / f"{job}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(d, ignore_errors=True)
    print(json.dumps(rec, ensure_ascii=False))


def cmd_merge(clip):
    parts = sorted(PARTS.glob(f"{clip}@*.csv"), key=lambda p: parse(p.stem)[1])
    rows, joins = [], []
    for p in parts:
        _, a, b = parse(p.stem)
        if rows:
            assert float(rows[-1]["end_s"]) == a, f"job 사이가 비어 있음: {p.stem}"
            joins.append(a)
        rows += read_rows(p)
    assert abs(float(rows[-1]["end_s"]) - duration(clip)) <= 1.0, "클립 끝까지 덮지 않음"
    merged = []
    for r in rows:  # 이음매에서 같은 라벨이면 한 구간으로
        if merged and merged[-1]["label"].strip().lower() == r["label"].strip().lower() and float(r["start_s"]) in joins:
            merged[-1]["end_s"] = r["end_s"]
        else:
            merged.append(dict(r))
    with open(HERE / f"{clip}.claude.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, ["start_s", "end_s", "label"], lineterminator="\n"); w.writeheader(); w.writerows(merged)
    (RUNS / f"{clip}.joins.json").write_text(json.dumps(dict(clip=clip, jobs=[p.stem for p in parts], joins_s=joins,
              note="job 이음매. 이음매 ±2초 경계는 라벨링 단위 때문에 생긴 것일 수 있어 채점에서 뺄 수 있다"), ensure_ascii=False, indent=1), encoding="utf-8")
    print(clip, len(merged), "segments, joins", joins)


if __name__ == "__main__":
    a = sys.argv[1:]
    {"prep": lambda: cmd_prep(a[1]), "zoom": lambda: cmd_zoom(*a[1:]), "done": lambda: cmd_done(a[1]), "merge": lambda: cmd_merge(a[1])}[a[0]]()
