
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Reproducible S1/S2 smoke experiment; no VLM calls or ground-truth claims."""
import argparse
import csv
import html
import json
from pathlib import Path
import time

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw


def histogram(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
    return cv2.normalize(hist, None, norm_type=cv2.NORM_L1)


def read_at(cap, second):
    cap.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
    ok, frame = cap.read()
    if not ok:
        raise RuntimeError(f"Cannot decode frame at {second:.3f}s")
    return frame


def scan(video, scan_fps):
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open {video}")
    native_fps = cap.get(cv2.CAP_PROP_FPS)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if native_fps <= 0 or frame_count <= 0:
        raise RuntimeError("Missing video timing metadata")
    duration = frame_count / native_fps
    step = 1 / scan_fps
    records = []
    previous = None
    sampled = 0
    # Sequential decoding avoids hundreds of repeated keyframe seeks.
    next_time = 0.0
    for index in range(frame_count):
        if not cap.grab():
            break
        second = index / native_fps
        if second + 1e-8 < next_time:
            continue
        ok, frame = cap.retrieve()
        if not ok:
            raise RuntimeError(f"Cannot decode frame {index}")
        next_time += step
        small = cv2.resize(frame, (320, 180))
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        full_hist = histogram(small)
        # Fixed central crop is a baseline, not a detected pan or hand ROI.
        roi_hist = histogram(small[36:162, 48:272])
        if previous is not None:
            prev_t, prev_gray, prev_hist, prev_roi = previous
            records.append({
                "time_s": round((prev_t + second) / 2, 6),
                "left_s": round(prev_t, 6), "right_s": round(second, 6),
                "gray_diff": float(np.mean(cv2.absdiff(gray, prev_gray)) / 255),
                "hsv_hist": float(cv2.compareHist(full_hist, prev_hist, cv2.HISTCMP_BHATTACHARYYA)),
                "center_roi_hist": float(cv2.compareHist(roi_hist, prev_roi, cv2.HISTCMP_BHATTACHARYYA)),
            })
        previous = second, gray, full_hist, roi_hist
        sampled += 1
    cap.release()
    if sampled != len(np.arange(0, duration - 1e-8, step)):
        raise RuntimeError(f"Scan incomplete: {sampled} frames for {duration}s")
    return duration, native_fps, sampled, records


def select_candidates(records, method, k, gap):
    chosen = []
    for row in sorted(records, key=lambda r: (-r[method], r["time_s"])):
        if all(abs(row["time_s"] - other["time_s"]) >= gap for other in chosen):
            chosen.append(row)
            if len(chosen) == k:
                break
    return sorted(chosen, key=lambda r: r["time_s"])


def select_frames(candidates, duration, sparse_step, dense_step, radius):
    times = {round(float(t), 6) for t in np.arange(0, duration, sparse_step)}
    for candidate in candidates:
        for offset in np.arange(-radius, radius + 1e-8, dense_step):
            t = candidate["time_s"] + float(offset)
            if 0 <= t < duration:
                times.add(round(t, 6))
    return sorted(times)


def contact_sheet(cap, times, path, columns=4, thumb_width=320, source_offset=0):
    cell_h = 202
    canvas = Image.new("RGB", (columns * thumb_width, int(np.ceil(len(times)/columns)) * cell_h), "#f8fafc")
    draw = ImageDraw.Draw(canvas)
    for i, second in enumerate(times):
        frame = read_at(cap, second)
        rgb = cv2.cvtColor(cv2.resize(frame, (thumb_width, 180)), cv2.COLOR_BGR2RGB)
        x, y = (i % columns) * thumb_width, (i // columns) * cell_h
        canvas.paste(Image.fromarray(rgb), (x, y + 22))
        original = second + source_offset
        label = f"clip {second:07.2f}s | source {int(original)//60:02}:{original%60:05.2f}"
        draw.text((x + 8, y + 4), label, fill="#0f172a")
    canvas.save(path)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--url", default="https://www.youtube.com/watch?v=Lf44Fk7H24s")
    parser.add_argument("--scan-fps", type=float, default=2)
    parser.add_argument("--k", type=int, default=12)
    parser.add_argument("--gap", type=float, default=6)
    parser.add_argument("--title", default="조리 영상")
    parser.add_argument("--source-offset", type=float, default=0)
    parser.add_argument("--overview-step", type=float, default=10)
    parser.add_argument("--source-info", type=Path)
    parser.add_argument("--render-only", action="store_true", help="Refresh report from existing measurements and review notes")
    args = parser.parse_args()
    if args.scan_fps <= 0 or args.k <= 0 or args.gap < 0 or args.source_offset < 0 or args.overview_step <= 0:
        parser.error("Invalid scan/candidate settings")
    if args.render_only:
        metadata = json.loads((args.out / "summary.json").read_text(encoding="utf-8"))
        refresh_review(metadata, args.out)
        write_json(args.out / "summary.json", metadata)
        render_report(metadata, args.out)
        print("Report refreshed without rerunning measurements")
        return
    started = time.perf_counter()
    args.out.mkdir(parents=True, exist_ok=True)
    duration, fps, sampled, records = scan(args.video, args.scan_fps)
    methods = ["gray_diff", "hsv_hist", "center_roi_hist"]
    with (args.out / "signals.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    summaries = []
    cap = cv2.VideoCapture(str(args.video))
    overview = list(np.arange(0, duration, args.overview_step, dtype=float))
    contact_sheet(cap, overview, args.out / "overview.jpg", source_offset=args.source_offset)
    fig, axes = plt.subplots(3, 1, figsize=(13, 8), sharex=True)
    for method, ax in zip(methods, axes):
        candidates = select_candidates(records, method, args.k, args.gap)
        selected = select_frames(candidates, duration, 10, 0.5, 2)
        details = [{"time_s": c["time_s"], "score": c[method],
                    "source_time_s": round(c["time_s"] + args.source_offset, 6),
                    "scan_bracket_s": [c["left_s"], c["right_s"]]} for c in candidates]
        write_json(args.out / f"{method}_candidates.json", details)
        write_json(args.out / f"{method}_selected_frames.json", selected)
        frame_dir = args.out / "frames" / method
        frame_dir.mkdir(parents=True, exist_ok=True)
        for second in selected:
            frame = read_at(cap, second)
            if not cv2.imwrite(str(frame_dir / f"{second:010.3f}.jpg"), frame):
                raise RuntimeError("Frame export failed")
        pair_times = [t for c in candidates for t in (max(0, c["time_s"] - .75), min(duration - 1 / fps, c["time_s"] + .75))]
        contact_sheet(cap, pair_times, args.out / f"{method}_pairs.jpg", columns=4, source_offset=args.source_offset)
        summary = {"method": method, "candidate_count": len(candidates), "selected_frame_count": len(selected),
                   "uniform_dense_frame_count": sampled, "frame_reduction_pct": round(100 * (1 - len(selected) / sampled), 2),
                   "candidate_times_s": [c["time_s"] for c in candidates],
                   "candidate_source_times_s": [round(c["time_s"] + args.source_offset, 6) for c in candidates]}
        summaries.append(summary)
        ax.plot([r["time_s"] for r in records], [r[method] for r in records], lw=.8)
        ax.scatter([c["time_s"] for c in candidates], [c[method] for c in candidates], s=25, color="#dc2626")
        ax.set_ylabel(method)
        ax.grid(alpha=.2)
    axes[-1].set_xlabel("Video time (seconds)")
    fig.suptitle("S1 baseline scores and top-K candidates (not semantic boundaries)")
    fig.tight_layout()
    fig.savefig(args.out / "signals.png", dpi=150)
    plt.close(fig)
    cap.release()
    metadata = {"source_url": args.url, "video": str(args.video.resolve()), "duration_s": duration,
                "title": args.title, "source_offset_s": args.source_offset,
                "source_end_s": args.source_offset + duration, "overview_step_s": args.overview_step,
                "native_fps": fps, "scan_fps": args.scan_fps, "scanned_frames": sampled,
                "k": args.k, "min_candidate_gap_s": args.gap, "dense_step_s": .5, "dense_radius_s": 2,
                "sparse_step_s": 10, "methods": summaries, "vlm_calls": 0,
                "ground_truth_available": False, "recall": None, "mean_boundary_error_s": None,
                "elapsed_s": round(time.perf_counter() - started, 2),
                "limitations": ["Source continuity is not guaranteed by its title or description.",
                                "No company dish list or labeling guideline available.",
                                "Scene cuts and camera motion can produce false candidates.",
                                "S3 VLM and S4 semantic segmentation were not run.",
                                "Frame reduction is a sampling count, not measured API spend.",
                                "Scan bracket is not S4 semantic uncertainty."]}
    refresh_review(metadata, args.out)
    source_info = json.loads(args.source_info.read_text(encoding="utf-8")) if args.source_info else {}
    metadata["source_chapters"] = [
        {"title": c["title"], "source_time_s": c["start_time"],
         "clip_time_s": c["start_time"] - args.source_offset}
        for c in source_info.get("chapters", [])
        if args.source_offset <= c["start_time"] < args.source_offset + duration
    ]
    metadata["source_chapters_are_ground_truth"] = False
    write_json(args.out / "summary.json", metadata)
    render_report(metadata, args.out)
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


def refresh_review(metadata, out):
    for key in ("visual_review", "scene_audit"):
        path = out / f"{key}.json"
        metadata[key] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def render_report(metadata, out):
    # Standalone review artifact with local playback; no server needed.
    import os
    video_relative = Path(os.path.relpath(Path(metadata["video"]).resolve(), out.resolve())).as_posix()
    payload = json.dumps(metadata, ensure_ascii=False).replace("<", "\\u003c")
    report = '''<!doctype html><html lang="ko"><meta charset="utf-8"><title>조리 영상 S1 S2 예비 실험</title>
<style>body{font-family:system-ui,sans-serif;max-width:1120px;margin:32px auto;padding:0 20px;color:#172033;background:#f8fafc}h1{font-size:28px}p{line-height:1.7}video{width:100%;max-height:540px;background:#111}table{border-collapse:collapse;width:100%;margin:22px 0}th,td{padding:12px;border-bottom:1px solid #ccd5e0;text-align:left}button{padding:9px 13px;margin:4px;cursor:pointer;border:1px solid #ccd5e0;border-radius:6px;background:white}button.active{background:#183b66;color:white}img{max-width:100%;margin:14px 0}small{color:#566174}.note{color:#65410e}a{color:#174f96}</style>
<h1>조리 영상 전이 후보 검출과 프레임 선별</h1><p><a id="source" href="SOURCE"></a> · 영상 입력부터 S1·S2까지 실행한 예비 실험</p>
<p class="note">표의 감소율은 판독 대상으로 선별한 프레임 수의 감소입니다. VLM 호출과 정답 라벨 비교는 실행하지 않았습니다. 카메라 이동과 컷 전환도 후보가 될 수 있습니다.</p>
<video id="video" controls preload="metadata" src="VIDEO"></video><p id="stats"></p><div id="review"></div><div id="chapters"></div>
<table><thead><tr><th>검출 방식</th><th>후보 수</th><th>선별 프레임</th><th>균일 2fps 대비 감소율</th></tr></thead><tbody id="rows"></tbody></table>
<div id="methods"></div><p>버튼은 원본 영상 시점입니다. 누르면 잘라낸 영상의 해당 지점부터 재생합니다.</p><div id="times"></div><img id="pairs" alt="후보 지점 전후 프레임"><h2 id="overviewTitle"></h2><img src="overview.jpg" alt="전체 구간 확인 프레임"><h2>전체 구간 신호</h2><img src="signals.png" alt="세 검출 방식의 신호와 후보 위치"><p><small id="settings"></small></p>
<script>const data=PAYLOAD;function stamp(t){return String(Math.floor(t/60)).padStart(2,'0')+':'+(t%60).toFixed(2).padStart(5,'0')};document.getElementById('source').textContent=data.title+' 원본 영상';document.getElementById('stats').textContent=`원본 ${stamp(data.source_offset_s)}~${stamp(data.source_end_s)} · ${data.duration_s.toFixed(2)}초 · 저비용 스캔 ${data.scanned_frames}프레임 · VLM 호출 ${data.vlm_calls}회`;document.getElementById('overviewTitle').textContent=`전체 구간 ${data.overview_step_s}초 간격 확인`;document.getElementById('settings').textContent=`스캔 ${data.scan_fps}fps, 상위 후보 ${data.k}개, 후보 간 최소 ${data.min_candidate_gap_s}초. 후보 ±${data.dense_radius_s}초는 ${data.dense_step_s}초 간격, 나머지는 ${data.sparse_step_s}초 간격. 고정 중앙 ROI는 팬 검출 결과가 아닙니다. 세 방식은 각각의 대안 실험이며 합산 비용이 아닙니다. 그래프의 시간은 잘라낸 영상 기준입니다.`;
if(data.visual_review){const box=document.getElementById('review');const h=document.createElement('h2');h.textContent='프레임 직접 확인 결과';box.appendChild(h);for(const note of data.visual_review.notes){const p=document.createElement('p');p.textContent=note;box.appendChild(p)}for(const item of data.visual_review.images||[]){const p=document.createElement('p');p.textContent=item.caption;box.appendChild(p);const img=document.createElement('img');img.src=item.file;img.alt=item.caption;box.appendChild(img)}}
if(data.source_chapters.length){const box=document.getElementById('chapters');const h=document.createElement('h2');h.textContent='제작자 챕터 참고 (정답 경계 라벨 아님)';box.appendChild(h);for(const c of data.source_chapters){const b=document.createElement('button');b.textContent=stamp(c.source_time_s)+' '+c.title;b.onclick=()=>{const v=document.getElementById('video');v.currentTime=c.clip_time_s;v.play().catch(()=>{})};box.appendChild(b)}}
for(const m of data.methods){const tr=document.createElement('tr');for(const value of [m.method,m.candidate_count,m.selected_frame_count,m.frame_reduction_pct+'%']){const td=document.createElement('td');td.textContent=value;tr.appendChild(td)}document.getElementById('rows').appendChild(tr);const b=document.createElement('button');b.textContent=m.method;b.onclick=()=>show(m);b.dataset.method=m.method;document.getElementById('methods').appendChild(b)}
function show(m){for(const b of document.querySelectorAll('#methods button'))b.classList.toggle('active',b.dataset.method===m.method);document.getElementById('pairs').src=m.method+'_pairs.jpg';const box=document.getElementById('times');box.replaceChildren();for(const t of m.candidate_times_s){const b=document.createElement('button');b.textContent=stamp(t+data.source_offset_s);b.onclick=()=>{const v=document.getElementById('video');v.currentTime=Math.max(0,t-2);v.play().catch(()=>{})};box.appendChild(b)}}show(data.methods[0]);</script></html>'''
    report = report.replace("SOURCE", html.escape(metadata["source_url"], quote=True)).replace("VIDEO", html.escape(video_relative, quote=True)).replace("PAYLOAD", payload)
    (out / "report.html").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
