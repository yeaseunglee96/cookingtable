"""아직 판단하지 않은 후보 중 60초 이상 연속 장면이 있는 것만, 가장 긴 장면 안 3장씩 한 줄로 모아 preview.jpg 하나로 만든다."""
import json, pathlib, cv2, numpy as np

W = pathlib.Path(__file__).resolve().parents[1]
done = {json.loads(l)["id"] for l in (W / "decisions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
rows = []
for f in sorted((W / "screen").glob("*.json")):
    if f.name.endswith(".meta.json") or f.stem in done: continue
    d = json.loads(f.read_text(encoding="utf-8"))
    shots = sorted(d["shots"], key=lambda s: -s["len"])
    if not shots or shots[0]["len"] < 60 or not (W / "originals" / f"{f.stem}.mp4").exists(): continue
    s = shots[0]; cap = cv2.VideoCapture(str(W / "originals" / f"{f.stem}.mp4")); fr = []
    for k in (0.15, 0.5, 0.85):
        cap.set(cv2.CAP_PROP_POS_MSEC, (s["start"] + k * s["len"]) * 1000); ok, x = cap.read()
        x = cv2.resize(x if ok else np.zeros((180, 320, 3), np.uint8), (320, 180)); fr.append(x)
    row = np.hstack(fr)
    cv2.putText(row, f"{f.stem} {s['start']:.0f}-{s['end']:.0f}s ({s['len']:.0f}s) {d['width']}x{d['height']}", (6, 20), 0, 0.55, (0, 255, 255), 2)
    rows.append(row); print(f.stem, round(s["start"], 2), round(s["end"], 2), round(s["len"]))
if rows: cv2.imwrite(str(W / "preview.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 70])
