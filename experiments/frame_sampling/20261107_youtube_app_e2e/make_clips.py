"""선택한 연속 구간을 앱 입력 클립으로 만들고, 2B Pod용 3초 프레임(640px)과 selection.json을 쓴다.

python make_clips.py <work_dir>
  <work_dir>/decisions.jsonl : {"id","status":"accepted"|"rejected","reason","dish","keep":[a,b],"crop":[x,y,w,h]|null}
  <work_dir>/clips/<id>.mp4  : AI200 cut.py와 같은 ffmpeg 명령(H.264 CRF18·무음·faststart·메타데이터 제거), 1280x720 이하
  <work_dir>/frames/<id>/<sec:05d>.jpg : 0초부터 3초마다, 640px 폭 (435 판독 입력 형식)
  selection.json(실험 폴더) : 원본·클립 SHA-256, 출처, 구간, crop, 길이 — 영상 자체는 저장소에 넣지 않는다
"""
import hashlib, json, pathlib, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
W = pathlib.Path(sys.argv[1])


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate:format=duration",
                        "-of", "json", str(p)], capture_output=True, text=True)
    j = json.loads(r.stdout); s = j["streams"][0]
    return dict(width=s["width"], height=s["height"], fps=s["r_frame_rate"], duration_s=round(float(j["format"]["duration"]), 3))


def main():
    rows, sel = [json.loads(l) for l in (W / "decisions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()], []
    rows = list({d["id"]: d for d in rows}.values())   # one decision per video: the last one written wins
    (W / "clips").mkdir(exist_ok=True)
    for d in rows:
        info = json.loads((W / "screen" / f"{d['id']}.json").read_text(encoding="utf-8"))
        base = dict(id=d["id"], source_url=info["meta"]["webpage_url"], title=info["meta"]["title"], channel=info["meta"]["channel"],
                    source_group=f"youtube-channel:{info['meta']['channel_id']}", license_reported=info["meta"].get("license"),
                    original_sha256=info["original_sha256"], original_wh=[info["width"], info["height"]], status=d["status"], reason=d["reason"])
        if d["status"] != "accepted":
            sel.append(base); continue
        a, b = d["keep"]; src = W / "originals" / f"{d['id']}.mp4"; dst = W / "clips" / f"{d['id']}.mp4"
        vf = []
        if d.get("crop"):
            x, y, w, h = d["crop"]; vf.append(f"crop={w - w % 2}:{h - h % 2}:{x}:{y}")
        vf.append("scale='min(1280,iw)':'min(720,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2")
        cmd = ["-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", "<original>", "-vf", ",".join(vf), "-an", "-c:v", "libx264", "-preset", "medium",
               "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-map_metadata", "-1", "<clip>"]
        if not dst.exists():
            subprocess.run(["ffmpeg", "-y", "-v", "error"] + [str(src) if c == "<original>" else str(dst) if c == "<clip>" else c for c in cmd], check=True)
        p = probe(dst); n = int(p["duration_s"])
        fd = W / "frames" / d["id"]; fd.mkdir(parents=True, exist_ok=True)
        for t in range(0, n, 3):
            f = fd / f"{t:05d}.jpg"
            if not f.exists():
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(dst), "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "3", str(f)], check=True)
        sel.append(dict(base, set=d.get("set", "run1"), dish=d["dish"], keep=[a, b], crop=d.get("crop"), clip_sha256=sha256(dst), clip=p, seconds=n,
                        ffmpeg="ffmpeg -y " + " ".join(cmd)))
        print(d["id"], d["dish"], p, flush=True)
    (HERE / "selection.json").write_text(json.dumps({"rule": "AI200 선별 규칙(-291) + 최소 60초 연속 고정 장면(D4)", "videos": sel},
                                                    ensure_ascii=False, indent=1), encoding="utf-8")
    man = {"clips": {v["id"]: {"seconds": v["seconds"]} for v in sel if v["status"] == "accepted"}}
    (W / "frames_manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
