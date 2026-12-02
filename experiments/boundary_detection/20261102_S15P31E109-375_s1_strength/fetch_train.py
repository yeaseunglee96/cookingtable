"""S15P31E109-375: 학습용 EK100 3분 구간을 더 받는다. 받은 클립은 1fps 640px 프레임만 뽑고 바로 지운다(사용자 규칙).

후보(주석만 사용, 사전 등록 뒤 추가 — 잠금 세트 영상은 제외):
1. 371에서 받았다가 시선 고정 기준에 못 미쳐 지운 35구간(같은 창)
2. 그 밖의 EK100 train·validation 영상에서 3분 창 하나: 주석 덮임 >= 0.6, 행위 >= 4/분. 369 36편·371 57편·잠금 영상 제외.
   영상 id 정렬 후 random.Random(20261102)로 섞어 앞에서부터.
출력: local-data/ek100_work/frames_1fps_640/<clip_id>/  ·  train_manifest.jsonl(클립 sha256·바이트)
실행: python fetch_train.py <새 영상 수> <동시 수>
"""
import csv
import json
import pathlib
import random
import subprocess
import sys
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import lab

S371 = lab.B / "20261101_S15P31E109-371_ek100_stable_view"
sys.path.insert(0, str(S371))
import fetch_windows as fw  # noqa: E402

TRAIN_OUT = lab.ROOT / "local-data/ek100_train375"
fw.OUT = TRAIN_OUT
fw.HERE = TRAIN_OUT  # 받기 원장(fetch_manifest.jsonl)은 저장소 밖에 쌓고, 요약은 train_manifest.jsonl로 남긴다
LOCK = threading.Lock()


def locked_videos():
    out = set()
    for f in ("selection_heldout.json", "selection_heldout2.json"):
        out |= set(json.loads((lab.B / "20261101_S15P31E109-369_ek100_luna_seg" / f).read_text(encoding="utf-8"))["videos"])
    sel = json.loads((S371 / "selection_stable_test.json").read_text(encoding="utf-8"))
    out |= {c["video_id"] for c in sel["clips"].values()}
    return out


def candidates(n_new):
    lockv = locked_videos()
    sel371 = json.loads((S371 / "selection_stable_all.json").read_text(encoding="utf-8"))["videos"]
    cand = json.loads((S371 / "candidates.json").read_text(encoding="utf-8"))["windows"]
    first = [w for w in cand if f"{w['video_id']}_s{w['start_s']}" not in sel371 and w["video_id"] not in lockv]
    used = {w["video_id"] for w in cand} | lockv
    used |= set(json.loads((lab.B / "20261101_S15P31E109-369_ek100_luna_seg" / "selection_dev.json").read_text(encoding="utf-8"))["videos"])
    acts = defaultdict(list)
    from ek_eval import ts
    for name in ("EPIC_100_train.csv", "EPIC_100_validation.csv"):
        for r in csv.DictReader((lab.ROOT / "local-data/ek100_share_v1/data" / name).open(encoding="utf-8")):
            acts[r["video_id"]].append((ts(r["start_timestamp"]), ts(r["stop_timestamp"])))
    vids = sorted(v for v in acts if v not in used)
    random.Random(20261102).shuffle(vids)
    new = []
    for v in vids:
        a = sorted(acts[v])
        end = max(s for _, s in a)
        best = None
        for s0 in range(0, int(end) - 180, 30):
            inw = [(x, y) for x, y in a if s0 <= x < s0 + 180]
            if len(inw) < 12:
                continue
            cov = np.zeros(180, bool)
            for x, y in inw:
                cov[int(x - s0):min(180, int(y - s0) + 1)] = True
            if cov.mean() >= 0.6 and (best is None or len(inw) > best[1]):
                best = (s0, len(inw))
        if best:
            new.append(dict(video_id=v, start_s=best[0], dur_s=180, n_actions=best[1]))
        if len(new) >= n_new:
            break
    return first + new


def extract_and_delete(row):
    clip = TRAIN_OUT / "clips" / f"{row['clip_id']}.mp4"
    out = lab.WORK / "frames_1fps_640" / row["clip_id"]
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(clip), "-vf", "fps=1:round=near,scale=640:-2",
                    "-q:v", "4", "-start_number", "0", "-y", str(out / "%05d.jpg")], check=True)
    (out / "_done.json").write_text(json.dumps({"frames": len(list(out.glob("*.jpg")))}))
    # 움직임 가설(4회차 뒤 추가): 4fps 320px 흑백 프레임도 남긴다. 파일 번호 n = 시각 n/4초
    out4 = lab.WORK / "frames_4fps_320g" / row["clip_id"]
    out4.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(clip), "-vf", "fps=4:round=near,scale=320:-2,format=gray",
                    "-q:v", "5", "-start_number", "0", "-y", str(out4 / "%05d.jpg")], check=True)
    clip.unlink()
    with LOCK, open(lab.HERE / "train_manifest.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({k: row[k] for k in ("clip_id", "video_id", "source_start_s", "dur_s", "sha256", "fetched_bytes", "ok")}) + "\n")


def job(w):
    row = fw.fetch(w)
    if row and row["ok"]:
        extract_and_delete(row)
    elif row:
        bad = TRAIN_OUT / "clips" / f"{row['clip_id']}.bad.mp4"
        bad.unlink(missing_ok=True)
    return row


import numpy as np  # noqa: E402

if __name__ == "__main__":
    n_new, par = int(sys.argv[1]), int(sys.argv[2])
    wins = candidates(n_new)
    done = {json.loads(x)["clip_id"] for x in (lab.HERE / "train_manifest.jsonl").read_text(encoding="utf-8").splitlines()} \
        if (lab.HERE / "train_manifest.jsonl").exists() else set()
    wins = [w for w in wins if f"{w['video_id']}_s{w['start_s']}" not in done]
    (lab.HERE / "train_windows.json").write_text(json.dumps({"windows": wins}, indent=1), encoding="utf-8")
    print(len(wins), "windows", flush=True)
    with ThreadPoolExecutor(par) as ex:
        for f in [ex.submit(job, w) for w in wins]:
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                print("FAIL", repr(e)[:300], flush=True)
    print("done", flush=True)
