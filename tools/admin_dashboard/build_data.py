"""관리자 대시보드 데이터(data.js)를 저장소 파일에서 만든다.

읽는 것: video/manifest.csv, Dataset/manifest.csv, git ls-files(라벨 파일 유무),
experiments/index.csv와 실험 폴더 README, -301 방법군 비교 결과.
모델 호출·네트워크 요청은 없다. LFS 내용도 읽지 않는다(경로만 본다).

    python tools/admin_dashboard/build_data.py
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "data.js"
GITLAB = "https://lab.ssafy.com/s15-final/S15P31E109/-/blob/master/"
MAX_DOC = 90_000  # 글 하나의 최대 글자 수. 넘으면 자르고 GitLab 원문 링크를 안내한다.

FAMILY = {
    "boundary_detection": "경계 검출",
    "frame_sampling": "프레임 선별",
    "image_packing": "이미지 묶음",
    "preprocessing": "전처리",
    "review_loop": "검토 루프",
    "archive": "보관",
    "docs": "문서",
    "research": "조사",
    "db": "DB",
}
STATUS = {
    "completed": "완료",
    "recorded_result": "결과 기록",
    "support_record": "지원 기록",
    "paused_by_user": "멈춤",
    "reference_draft": "참조 초안",
    "in_progress": "진행 중",
    "code_only": "코드만",
    "completed_with_invalid_outputs": "완료(무효 출력 포함)",
    "blocked_at_model_backend": "모델 백엔드에서 막힘",
    "partial_pilot": "부분 시험",
    "legacy_code": "옛 코드",
    "folder_only": "색인 미등록",
}

# -301 비교의 방법 → (신호, 분할 방식). methods.py의 함수 이름과 보고서 표를 그대로 옮겼다.
METHOD_PARTS = {
    "ref_egemma_kts_1fps": (["gemma"], "kts"),
    "ref_egemma_window_change_1fps": (["gemma"], "window"),
    "ref_e109_lab_tw5": (["lab"], "window"),
    "ref_e109_pmsc_full_w5": (["pmsc"], "window"),
    "ref_clip_kts_1fps": (["clip_roi"], "kts"),
    "ref_frame_difference_4fps": (["framediff"], "peaks"),
    "ref_optical_flow_4fps": (["oflow"], "peaks"),
    "ref_flowgebd_ensemble": (["flowgebd"], "peaks"),
    "N01_bgs_onset": (["bgs"], "onset"),
    "N02_bgs_window": (["bgs"], "window"),
    "N03_skin_window": (["skin"], "window"),
    "N04_hand_window": (["hand"], "window"),
    "N05_hand_onset": (["hand"], "onset"),
    "N06_object_window": (["coco"], "window"),
    "N07_flow_window": (["flow"], "window"),
    "N08_flow_kts": (["flow"], "kts"),
    "N09_rotation_window": (["rotation"], "window"),
    "N10_rhythm_window": (["rhythm"], "window"),
    "N11_rhythm_kts": (["rhythm"], "kts"),
    "N12_lowlevel_kts": (["lowlevel"], "kts"),
    "N13_lowlevel_window": (["lowlevel"], "window"),
    "N14_lowlevel_hmm": (["lowlevel"], "hmm"),
    "N15_lowlevel_bocpd": (["lowlevel"], "bocpd"),
    "N16_zeroshot_window": (["zeroshot"], "window"),
    "N17_zeroshot_kts": (["zeroshot"], "kts"),
    "N18_zeroshot_switch": (["zeroshot"], "switch"),
    "N19_clip_full_kts": (["clip_full"], "kts"),
    # methods.py _members: N02·N04·N07·N10·N16 점수의 순위 평균
    "N20_fusion_new": (["bgs", "hand", "flow", "rhythm", "zeroshot"], "fusion"),
    "N21_fusion_all": (["bgs", "hand", "flow", "rhythm", "zeroshot", "clip_full"], "fusion"),
    "uniform_new": ([], "uniform"),
}
FAMILIES_DIR = "experiments/boundary_detection/20261028_S15P31E109-301_s1_method_families"


def read_csv(rel: str) -> list[dict]:
    with open(ROOT / rel, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def git(*args: str) -> str:
    return subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout


def num(v: str):
    try:
        return round(float(v), 4)
    except (TypeError, ValueError):
        return None


def first_heading(text: str) -> str | None:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return None


def doc(rel: str) -> dict | None:
    p = ROOT / rel
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    cut = len(text) > MAX_DOC
    return {"path": rel, "text": text[:MAX_DOC], "cut": cut, "chars": len(text)}


def videos(files: set[str]) -> dict:
    by_dir = defaultdict(set)
    for f in files:
        if f.startswith("video/"):
            by_dir[f.rsplit("/", 1)[0]].add(f.rsplit("/", 1)[1])
    bench = {r["path"]: r for r in read_csv("Dataset/manifest.csv")}
    rows = []
    for r in read_csv("video/manifest.csv"):
        path = r["path"]
        folder = path.split("/")[1] if path.count("/") >= 2 else ""
        owner = folder[3:] if folder.startswith("0. ") else folder
        names = by_dir.get(path.rsplit("/", 1)[0], set())
        personal = sorted(n[7:-4] for n in names if n.startswith("labels_") and n.endswith(".csv"))
        b = bench.get(path)
        if b:
            state = "bench"
        elif "labels.csv" in names:
            state = "consensus"
        elif personal:
            state = "personal"
        elif any(n.endswith(".ai-draft.csv") for n in names):
            state = "ai_draft"
        else:
            state = "none"
        rows.append({
            "oid": r["oid"].split(":")[-1][:12],
            "dish": r["dish"],
            "owner": owner,
            "duration_s": num(r["duration_s"]),
            "size": f'{r["width"]}×{r["height"]}',
            "fps": num(r["fps"]),
            "collection": r.get("collection") or "",
            "state": state,
            "personal": personal,
            "annotator": b["annotator"] if b else None,
            "segments": int(b["segment_count"]) if b and b["segment_count"] else None,
            "path": path,
        })
    rows.sort(key=lambda x: (x["owner"], x["dish"]))
    return {
        "rows": rows,
        "total": len(rows),
        "hours": round(sum(x["duration_s"] or 0 for x in rows) / 3600, 2),
        "states": Counter(x["state"] for x in rows),
        "owners": Counter(x["owner"] for x in rows).most_common(),
        "bench": len(bench),
        "bench_segments": sum(int(b["segment_count"] or 0) for b in bench.values()),
    }


def experiments(files: set[str]) -> list[dict]:
    index = {r["path"]: r for r in read_csv("experiments/index.csv")}
    folders = set()
    for f in files:
        m = re.match(r"(experiments/[^/]+/[^/]+)/README\.md$", f)
        if m and not m.group(1).startswith("experiments/archive/"):
            folders.add(m.group(1))
    out = []
    for path in sorted(folders | {p for p in index if p.startswith("experiments/")}):
        r = index.get(path, {})
        name = path.rsplit("/", 1)[-1]
        family = r.get("family") or path.split("/")[1]
        readme = doc(f"{path}/README.md")
        report_rel = r.get("report_path") or ""
        if not report_rel.endswith(".md"):
            report_rel = f"{path}/report/body.md"
        report = doc(report_rel) if report_rel != f"{path}/README.md" else None
        d = re.match(r"(\d{8})", name)
        jira = re.search(r"S15P31E109-\d+", name + " " + (r.get("notes") or ""))
        title = r.get("title") or (first_heading(readme["text"]) if readme else None) or name
        out.append({
            "id": name,
            "path": path,
            "family": family,
            "family_ko": FAMILY.get(family, family),
            "title": title,
            "status": r.get("status") or "folder_only",
            "status_ko": STATUS.get(r.get("status") or "folder_only", r.get("status")),
            "reference": r.get("reference_status") or "",
            "date": f"{d.group(1)[:4]}-{d.group(1)[4:6]}-{d.group(1)[6:]}" if d else None,
            "jira": jira.group(0) if jira else None,
            "notes": (r.get("notes") or "")[:600],
            "readme": readme,
            "report": report,
        })
    out.sort(key=lambda x: (x["date"] or "0000", x["id"]), reverse=True)
    return out


def methods() -> dict:
    summary = read_csv(f"{FAMILIES_DIR}/report/data/method_summary.csv")
    events = {(r["method"], r["bench"]): r for r in read_csv(f"{FAMILIES_DIR}/report/data/event_rates.csv")}
    grid = defaultdict(dict)
    for r in read_csv(f"{FAMILIES_DIR}/runs/families_v1/metrics.csv"):
        key = f'{r["bench"]}|{r["budget"]}|{r["tol"].rstrip("0").rstrip(".") if "." in r["tol"] else r["tol"]}'
        grid[r["method"]][key] = [num(r["P"]), num(r["R"]), num(r["F1"])]
    rows = []
    for r in summary:
        m = r["method"]
        sig, algo = METHOD_PARTS.get(m, ([], "unknown"))
        rows.append({
            "id": m,
            "name": r["name"],
            "family": r["family"],
            "signals": sig,
            "algo": algo,
            "A_verdict": r["A_verdict"] or "기준",
            "B_verdict": r["B_verdict"] or "기준",
            "A_ci": r["A_ci"],
            "B_ci": r["B_ci"],
            "events": {b: {k: num(v) for k, v in events[(m, b)].items() if k not in ("method", "bench")}
                       for b in ("A", "B") if (m, b) in events},
        })
    return {
        "source": FAMILIES_DIR,
        "jira": "S15P31E109-301",
        "note": "A = Dataset 16편(개인 사람 검수), B = 회사 정답 시트 15편. 일대일 매칭, 분당 2·4·8개 예산. 팀 결정 전 제안.",
        "rows": rows,
        "grid": grid,
    }


def main() -> None:
    files = set(git("ls-files").splitlines())
    commit = git("rev-parse", "--short=9", "HEAD").strip()
    data = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "commit": commit,
        "gitlab": GITLAB,
        "videos": videos(files),
        "experiments": experiments(files),
        "methods": methods(),
    }
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text("// build_data.py가 만든 파일. 손으로 고치지 않는다.\nwindow.ADMIN_DATA=" + body + ";\n", encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}  {len(body) / 1024:.0f} KB  영상 {data['videos']['total']} · 실험 {len(data['experiments'])} · 방법 {len(data['methods']['rows'])}")
    # 실험 나무 화면 자료(tree_data.js, S15P31E109-682)도 원격 장부 브랜치에서 다시 만든다. 못 읽어도 이 빌드는 멈추지 않는다
    try:
        from build_tree import main as build_tree
        build_tree([])
    except Exception as e:  # noqa: BLE001 - 장부 브랜치가 없거나 형식이 바뀐 경우
        print(f"실험 나무 자료는 건너뜀(이전 tree_data.js 유지): {e}")


if __name__ == "__main__":
    main()
