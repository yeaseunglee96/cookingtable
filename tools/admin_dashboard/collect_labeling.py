"""영상 화면(#/data)의 「오늘 라벨링」 현황을 모아 live/labeling.json 하나로 쓴다. 읽기 전용이다.

무엇을 읽나
  1. 배정표(마크다운 표): 어떤 영상(클립)을 누가 맡았는지. 저장소 밖 작업 폴더의 drafts/에 있다.
  2. 원격 브랜치의 파일 이름: video/ek100_review/ 아래 CSV 가운데 이름에 클립 ID와 label(s)가 들어 있으면 제출이다.
     사람마다 이름을 다르게 붙여서 순서는 따지지 않는다(<클립>_labels_<이름>, labels_<이름>_<클립>, <클립>_<이름>_label …).
     누구 것인지는 파일 이름 → 브랜치 이름 → 커밋 작성자 순서로 맞춘다. 끝내 못 맞춘 파일은 버리지 않고 「확인 필요」로 내보낸다.
  3. SAVED_BRANCHES에 적은 브랜치의 <클립>.project.json 이름: 라벨링 프로그램의 저장 파일이다. CSV로 내보내기 전이지만
     그 브랜치 주인의 라벨이 저장돼 있다는 뜻이라 「라벨 저장됨(CSV 제출 전)」으로 따로 센다.

무엇을 읽지 않나
  라벨 파일의 내용(단계 이름, 경계 시각)과 AI 초안(*.ai-draft.csv)은 열지 않는다. 파일 이름과 그 파일이 올라온 커밋 시각만 쓴다.
  아직 라벨링하지 않은 사람이 다른 사람의 라벨이나 AI 결과를 보면 독립 라벨이 아니게 되기 때문이다.
  labeling.json에 들어가는 값은 클립 이름, 사람 이름, 제출 여부, 제출 시각, 개수뿐이다(test_collect_labeling.py가 확인).

    python tools/admin_dashboard/collect_labeling.py --once            # 한 번 모아 live/labeling.json에 쓴다
    python tools/admin_dashboard/collect_labeling.py --every 120 --push  # 2분마다 모아 팀 서버로도 보낸다

서버로 보내는 길은 collect_overview.py와 같다: ssh로 서버의 monitor.py receive에 한 줄을 보낸다(새 포트 없음).
git fetch는 LFS 내용을 받지 않는다(GIT_LFS_SKIP_SMUDGE=1, fetch는 포인터만 받는다).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
LIVE = HERE / "live"
OUT = LIVE / "labeling.json"
DEFAULT_ASSIGNMENT = REPO.parent / "drafts" / "20261110_labeling_assignment.md"
LABEL_DIR = "video/ek100_review/"
CLIP_ID = re.compile(r"(?<![A-Za-z0-9])P\d+_\d+_s\d+(?![0-9])", re.I)
# 브랜치 이름·커밋 작성자에 쓰는 영문 표기와 배정표의 이름(2026-11-10 조율 세션이 정한 제출 브랜치 이름에서 가져옴)
ALIASES = {"janghyojoon": "장효준", "jaehyeon": "박재현", "yeaseung": "이예승", "jinmiri": "진미리", "kojihyeok": "고지혁", "mojinseong": "모진성"}
SAVED_FILE = re.compile(r"^video/ek100_review/(?P<clip>[A-Za-z0-9_]+)\.project\.json$")
# 저장 파일(.project.json)만 올린 브랜치와 그 주인. .project.json은 다른 브랜치에도 딸려 있어서 이름만으로는 누구 것인지 알 수 없다.
# 그래서 주인이 확인된 브랜치만 여기에 적는다(2026-11-10 조율 세션 확인: 장효준 라벨 8편이 이 형식).
SAVED_BRANCHES = {"origin/exp/S15P31E109-524-labels-janghyojoon": "장효준"}
CELL = re.compile(r"^\(?\s*(?P<name>[가-힣A-Za-z]+)\s*(?P<noted>제출됨)?\s*\)?$")
SKIP_REFS = ("origin/axmap/", "origin/HEAD")


class ReadFailed(Exception):
    pass


def iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git(*args: str, timeout: int = 60) -> str:
    env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1", GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=REPO, capture_output=True, timeout=timeout, env=env,
                       creationflags=0x08000000 if os.name == "nt" else 0)
    if r.returncode:
        raise ReadFailed(f"git {args[0]} 실패(종료 코드 {r.returncode})")
    return r.stdout.decode("utf-8", "replace")


def parse_assignment(text: str) -> list[dict]:
    """「클립 | 구분 | 라벨러 1 | …」 표에서 영상마다 맡은 사람을 읽는다. 「(이름 제출됨)」은 배정표가 이미 제출됐다고 적은 칸이다."""
    clips, in_table = [], False
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else None
        if not cells:
            in_table = False
            continue
        if cells[0] == "클립":
            in_table = True
            continue
        if not in_table or set(cells[0]) <= set("-: "):
            continue
        people = []
        for cell in cells[2:]:
            m = CELL.match(cell)
            if m:
                people.append({"name": m.group("name"), "noted": bool(m.group("noted"))})
        if re.fullmatch(r"[A-Za-z0-9_]+", cells[0]) and people:
            clips.append({"clip": cells[0], "kind": cells[1] if len(cells) > 1 else "", "people": people})
    return clips


def saved_files(names: list[str]) -> list[tuple[str, str]]:
    """파일 이름 목록에서 저장 파일의 (클립, 경로)만 고른다. 내용은 보지 않는다."""
    out = []
    for n in names:
        m = SAVED_FILE.match(n.strip())
        if m:
            out.append((m.group("clip"), n.strip()))
    return out


def label_files(names: list[str]) -> list[tuple[str | None, str | None, str]]:
    """파일 이름 목록에서 라벨 CSV의 (클립, 이름, 경로)를 고른다. 내용은 보지 않는다.

    이름에 label(s)가 든 CSV만 본다(AI 초안 .ai-draft.csv 제외). 클립 ID와 이름의 순서는 따지지 않는다.
    클립이나 이름을 파일 이름에서 못 찾으면 None으로 둔다(이름은 뒤에서 브랜치·작성자로 맞춘다)."""
    out = []
    for n in names:
        n = n.strip()
        base = n.rsplit("/", 1)[-1]
        low = base.lower()
        if not n.startswith(LABEL_DIR) or "/" in n[len(LABEL_DIR):] or not low.endswith(".csv") or low.endswith(".ai-draft.csv") or "label" not in low:
            continue
        stem = base[:-4]
        m = CLIP_ID.search(stem)
        clip = None
        if m:
            clip = m.group(0)
            clip = "P" + clip[1:].lower()  # p02_109_s120처럼 소문자로 올린 것도 같은 영상이다
            stem = stem[:m.start()] + "_" + stem[m.end():]
        rest = [t for t in re.split(r"[_\-.\s]+", stem) if t and t.lower() not in ("labels", "label")]
        out.append((clip, "_".join(rest) or None, n))
    return out


def who(text: str | None, names: set[str]) -> str | None:
    """글자열(파일 이름 조각·브랜치 이름·커밋 작성자)에서 배정표의 사람을 찾는다."""
    if not text:
        return None
    for name in sorted(names):
        if name in text:
            return name
    low = text.lower()
    for alias, name in ALIASES.items():
        if alias in low:
            return name
    return None


class Remote:
    """원격 브랜치마다 라벨 파일 이름을 읽는다. 커밋이 바뀐 브랜치만 다시 읽는다."""

    def __init__(self):
        self.by_sha: dict[str, list[tuple[str | None, str | None, str]]] = {}
        self.author: dict[tuple[str, str], str | None] = {}
        self.saved_by_sha: dict[str, list[tuple[str, str]]] = {}
        self.when: dict[tuple[str, str], str | None] = {}

    def stamp(self, sha: str, path: str) -> str | None:
        key = (sha, path)
        if key not in self.when:
            try:
                at, _, author = git("log", "-1", "--format=%cI%x09%an", sha, "--", path).strip().partition("\t")
                self.when[key], self.author[key] = at or None, author or None
            except ReadFailed:
                self.when[key], self.author[key] = None, None
        return self.when[key]

    def scan(self, clips: set[str] | None = None, names: set[str] | None = None) -> tuple[dict, dict, int, dict]:
        """clips·names는 배정표의 영상과 사람이다. 주면 오늘 배정된 영상의 파일만 세고, 못 맞춘 파일을 review로 모은다."""
        names = names or set()
        found: dict[tuple[str, str], dict] = {}
        saved: dict[tuple[str, str], dict] = {}
        review: dict[str, dict] = {}
        other = set()
        refs = 0
        for line in git("for-each-ref", "--format=%(objectname) %(refname:short)", "refs/remotes/origin").splitlines():
            sha, _, ref = line.partition(" ")
            if not ref or ref.startswith(SKIP_REFS) or ref == "origin":
                continue
            refs += 1
            if sha not in self.by_sha:
                try:
                    names = git("ls-tree", "-r", "--name-only", sha, "--", LABEL_DIR).splitlines()
                except ReadFailed:
                    names = []
                self.by_sha[sha] = label_files(names)
                self.saved_by_sha[sha] = saved_files(names)
            owner = SAVED_BRANCHES.get(ref)
            if owner:
                for clip, path in self.saved_by_sha[sha]:
                    saved[(clip, owner)] = {"at": self.stamp(sha, path)}
            branch = ref.removeprefix("origin/")
            for clip, token, path in self.by_sha[sha]:
                if clip and clips is not None and clip not in clips:
                    other.add(path)  # 오늘 배정표에 없는 영상(지난 라벨링 날의 파일 등)
                    continue
                at = self.stamp(sha, path)
                # 누구 것인지: 파일 이름 → 브랜치 이름 → 커밋 작성자. 파일 이름에 모르는 이름이 적혀 있으면 그 글자를 그대로 둔다
                name = who(token, names) or token or who(branch, names) or who(self.author.get((sha, path)), names)
                if not clip or not name:
                    reason = "어느 영상인지 파일 이름으로 알 수 없음" if not clip else "누가 올렸는지 알 수 없음"
                    prev = review.get(path)
                    if prev is None or (at and (not prev["submitted_at"] or at < prev["submitted_at"])):
                        review[path] = {"file": path.rsplit("/", 1)[-1], "clip": clip, "name": name, "reason": reason, "submitted_at": at, "branch": branch}
                    continue
                prev = found.get((clip, name))
                # 같은 파일이 여러 브랜치에 있으면 가장 먼저 올라온 시각을 제출 시각으로 본다
                if prev is None or (at and (not prev["at"] or at < prev["at"])):
                    found[(clip, name)] = {"at": at, "branch": branch}
        extra = {"review": sorted(review.values(), key=lambda x: x["file"]), "other_clip_files": len(other)}
        return found, saved, refs, extra


def build(assignment: list[dict], found: dict, saved: dict | None = None, unmatched: dict | None = None) -> dict:
    """상태: submitted = CSV가 원격에 있음, saved = 저장 파일만 있음(CSV 제출 전), noted = 배정표에만 제출로 적힘, waiting = 아직 없음."""
    saved = saved or {}
    clips, per = [], {}
    for row in assignment:
        people, assigned_names = [], set()
        for p in row["people"]:
            assigned_names.add(p["name"])
            hit = found.get((row["clip"], p["name"]))
            kept = None if hit else saved.get((row["clip"], p["name"]))
            status = "submitted" if hit else "saved" if kept else "noted" if p["noted"] else "waiting"
            people.append({"name": p["name"], "status": status, "submitted_at": (hit or kept or {}).get("at")})
            me = per.setdefault(p["name"], {"name": p["name"], "assigned": 0, "submitted": 0, "saved": 0, "noted": 0, "remaining": []})
            me["assigned"] += 1
            if status == "submitted":
                me["submitted"] += 1
            elif status == "saved":
                me["saved"] += 1
            elif status == "noted":
                me["noted"] += 1
            else:
                me["remaining"].append(row["clip"])
        extra = sorted(({"name": n, "submitted_at": v["at"]} for (c, n), v in found.items() if c == row["clip"] and n not in assigned_names), key=lambda x: x["name"])
        collected = sum(1 for p in people if p["status"] in ("submitted", "saved")) + len(extra)
        clips.append({"clip": row["clip"], "kind": row["kind"], "people": people, "extra": extra, "collected": collected, "target": len(people)})
    slots = [p for c in clips for p in c["people"]]
    unmatched = unmatched or {}
    return {
        "review": unmatched.get("review", []),
        "other_clip_files": unmatched.get("other_clip_files", 0),
        "clips": clips,
        "people": sorted(per.values(), key=lambda x: (-x["assigned"], x["name"])),
        "totals": {
            "assigned": len(slots),
            "submitted": sum(1 for p in slots if p["status"] == "submitted"),
            "saved": sum(1 for p in slots if p["status"] == "saved"),
            "noted": sum(1 for p in slots if p["status"] == "noted"),
            "clips": len(clips),
            "clips_full": sum(1 for c in clips if c["collected"] >= c["target"]),
        },
    }


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def push_to_server(data: dict) -> str | None:
    """팀 서버의 monitor.py receive로 labeling.json을 보낸다. 실패 사유를 돌려준다."""
    cfg = load_json(Path.home() / ".robotable-monitor.json", {})
    if not cfg.get("key"):
        return "~/.robotable-monitor.json에 서버 키 경로가 없음"
    line = json.dumps({"file": "labeling.json", "data": data}, ensure_ascii=False) + chr(10)
    try:
        r = subprocess.run(
            ["ssh", "-i", cfg["key"], "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=15",
             cfg.get("host", "ubuntu@k15e109.p.ssafy.io"), "python3 /opt/robotable-monitor/monitor.py receive"],
            input=line.encode("utf-8"), capture_output=True, timeout=45, creationflags=0x08000000 if os.name == "nt" else 0)
    except (subprocess.SubprocessError, OSError) as e:
        return type(e).__name__
    return None if r.returncode == 0 else f"ssh 종료 코드 {r.returncode}"


def collect(assignment_path: Path, remote: Remote, prev: dict, fetch: bool = True) -> dict:
    now = iso(dt.datetime.now(dt.timezone.utc))
    out = {"generated_at": now, "date": "2026-11-10", "assignment_file": assignment_path.name,
           "assignment": {"state": "ok", "error": None}, "remote": {"state": "ok", "error": None, "at": now, "data_at": now, "fetch_error": None, "refs": 0}}
    try:
        assignment = parse_assignment(assignment_path.read_text(encoding="utf-8"))
        if not assignment:
            raise ReadFailed("배정표에서 표를 찾지 못함")
        out["assignment"]["edited_at"] = iso(dt.datetime.fromtimestamp(assignment_path.stat().st_mtime, dt.timezone.utc))
    except (OSError, ReadFailed) as e:
        # 배정표를 못 읽으면 직전 값을 그대로 두고 사유만 바꾼다
        keep = {k: prev.get(k) for k in ("clips", "people", "totals", "review", "other_clip_files") if prev.get(k) is not None}
        return {**out, **keep, "assignment": {"state": "error", "error": str(e) if isinstance(e, ReadFailed) else "배정표 파일을 읽지 못함", "edited_at": (prev.get("assignment") or {}).get("edited_at")}}
    if fetch:
        try:
            git("fetch", "--no-tags", "--quiet", "origin", timeout=180)
        except (ReadFailed, subprocess.SubprocessError) as e:
            out["remote"]["fetch_error"] = str(e) if isinstance(e, ReadFailed) else type(e).__name__
    try:
        found, saved, refs, extra = remote.scan({r["clip"] for r in assignment}, {p["name"] for r in assignment for p in r["people"]})
        out["remote"]["refs"] = refs
    except (ReadFailed, subprocess.SubprocessError, OSError) as e:
        found = saved = None
        out["remote"].update(state="error", error=str(e) if isinstance(e, ReadFailed) else type(e).__name__, data_at=(prev.get("remote") or {}).get("data_at"))
    if found is None:
        # 원격을 못 읽으면 제출 여부를 모른다. 직전 값을 두되, 없으면 배정만 보여 주고 제출은 「모름」으로 둔다
        if prev.get("clips"):
            return {**out, "clips": prev["clips"], "people": prev.get("people"), "totals": prev.get("totals"),
                    "review": prev.get("review") or [], "other_clip_files": prev.get("other_clip_files") or 0}
        built = build(assignment, {})
        for c in built["clips"]:
            c["collected"] = None
            for p in c["people"]:
                p["status"] = "unknown" if p["status"] == "waiting" else p["status"]
        return {**out, **built}
    return {**out, **build(assignment, found, saved, extra)}


def main() -> None:
    ap = argparse.ArgumentParser(description="오늘 라벨링 현황을 live/labeling.json으로 모은다(파일 이름만 읽음)")
    ap.add_argument("--assignment", type=Path, default=DEFAULT_ASSIGNMENT, help="배정표 마크다운 경로")
    ap.add_argument("--once", action="store_true", help="한 번만 모으고 끝낸다")
    ap.add_argument("--every", type=float, default=120, help="반복 주기(초)")
    ap.add_argument("--no-fetch", action="store_true", help="git fetch 없이 이 PC에 이미 받은 원격 브랜치만 읽는다")
    ap.add_argument("--push", action="store_true", help="모은 값을 팀 서버로 보낸다(ssh, ~/.robotable-monitor.json 사용)")
    ap.add_argument("--repo", type=Path, help="원격 브랜치를 읽을 저장소 폴더(기본: 이 파일이 든 저장소)")
    a = ap.parse_args()
    if a.repo:
        global REPO
        REPO = a.repo
    remote, data = Remote(), load_json(OUT, {})
    while True:
        data = collect(a.assignment, remote, data, fetch=not a.no_fetch)
        if a.push:
            data["push_error"] = push_to_server(data)
        write_json(OUT, data)
        t = data.get("totals") or {}
        print(f"{data['generated_at']} 제출 {t.get('submitted')}·저장만 {t.get('saved')}/{t.get('assigned')}건, 확인 필요 {len(data.get('review') or [])}개, 브랜치 {data['remote']['refs']}개 확인"
              f"{' · 받기 실패 ' + data['remote']['fetch_error'] if data['remote'].get('fetch_error') else ''}"
              f"{' · 서버 전송 실패 ' + data['push_error'] if data.get('push_error') else ''}", flush=True)
        if a.once:
            return
        time.sleep(max(30.0, a.every))


if __name__ == "__main__":
    main()
