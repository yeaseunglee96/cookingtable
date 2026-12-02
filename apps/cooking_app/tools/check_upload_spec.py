"""Check a video against the team upload spec (장효준, 2026-10-28):
720p (short side <= 720), ~30 fps, H.264, ~2.5 Mbps, faststart (moov before mdat), a keyframe at least every 2 s, <= 400 MB.
usage: python check_upload_spec.py <video.mp4> [--ffprobe PATH]   prints one JSON line; exit 1 when a rule fails.
"""
import json, os, subprocess, sys

def boxes(path):
    # top-level MP4 box order, to see whether 'moov' comes before 'mdat' (faststart)
    order, size = [], os.path.getsize(path)
    with open(path, "rb") as f:
        pos = 0
        while pos < size and len(order) < 50:
            f.seek(pos)
            head = f.read(16)
            if len(head) < 8:
                break
            n = int.from_bytes(head[:4], "big"); kind = head[4:8].decode("latin1")
            if n == 1: n = int.from_bytes(head[8:16], "big")
            elif n == 0: n = size - pos
            order.append(kind); pos += max(n, 8)
    return order

def main():
    path = sys.argv[1]
    probe = sys.argv[sys.argv.index("--ffprobe") + 1] if "--ffprobe" in sys.argv else "ffprobe"
    s = json.loads(subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,width,height,avg_frame_rate,bit_rate:format=duration,size",
                                   "-of", "json", path], capture_output=True, text=True, check=True).stdout)
    v, fmt = s["streams"][0], s["format"]
    num, den = (int(x) for x in v["avg_frame_rate"].split("/"))
    fps = num / den if den else 0
    dur = float(fmt["duration"]); size = int(fmt["size"])
    kb = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey", "-show_entries", "frame=pts_time", "-of", "csv=p=0", path],
                        capture_output=True, text=True, check=True).stdout.split()
    keys = sorted(float(x.strip(",")) for x in kb if x.strip(","))
    gaps = [b - a for a, b in zip(keys, keys[1:])] or [dur]
    order = boxes(path)
    mbps = (int(v["bit_rate"]) if v.get("bit_rate") else size * 8 / dur) / 1e6
    out = {
        "file": os.path.basename(path), "codec": v["codec_name"], "size": f'{v["width"]}x{v["height"]}', "fps": round(fps, 2),
        "video_mbps": round(mbps, 2), "duration_s": round(dur, 1), "megabytes": round(size / 1e6, 1),
        "max_keyframe_gap_s": round(max(gaps), 2), "box_order": [b for b in order if b in ("ftyp", "moov", "mdat")],
    }
    rules = {
        "h264": v["codec_name"] == "h264",
        "short_side_le_720": min(v["width"], v["height"]) <= 720,
        "fps_about_30": 29 <= fps <= 30.5,
        "bitrate_about_2_5": mbps <= 3.0,
        "faststart": "moov" in order and "mdat" in order and order.index("moov") < order.index("mdat"),
        "keyframe_every_2s": max(gaps) <= 2.05,
        "size_le_400mb": size <= 400 * 1024 * 1024,
    }
    out["pass"] = all(rules.values()); out["failed"] = [k for k, ok in rules.items() if not ok]
    print(json.dumps(out, ensure_ascii=False))
    sys.exit(0 if out["pass"] else 1)

if __name__ == "__main__":
    main()
