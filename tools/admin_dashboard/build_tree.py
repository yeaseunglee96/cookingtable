"""실험 나무 장부를 대시보드 「실험 나무」 화면의 자료(tree_data.js)로 바꾼다(S15P31E109-682, 가로 나무 S15P31E109-771).

읽는 것(셋 다 고치지 않는다):
  - TREE.md   장부 원본. 마디 칸(부모·상태·가설·통과 기준·결과·판정·결과 커밋)을 여기서 뽑는다.
  - JIRA_MAP.md  마디 ↔ Jira·브랜치·MR·결과 커밋 대응표. 링크의 역할 이름(결과, 실행 전 고정, MR 병합)을 여기서 얻는다.
  - tree.json  기계용 사본. TREE.md에 Jira 줄이 없는 마디의 Jira 키를 여기서 채운다.
TREE.md와 다른 두 파일이 어긋나면 TREE.md를 따른다(장부가 원본).

기본은 원격 장부 브랜치의 마지막 push본을 git show로 읽는다(작업 폴더 상태와 무관, LFS 내용 없음).

    python tools/admin_dashboard/build_tree.py --fetch      # 장부 브랜치를 받아 최신으로 다시 만들기
    python tools/admin_dashboard/build_tree.py --dir <장부 폴더>  # 이 PC의 장부 폴더를 그대로 읽기
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("TREE_REPO") or HERE.parent.parent)  # update_tree.sh는 임시 폴더의 사본을 돌려 저장소 위치를 따로 준다
LEDGER_BRANCH = "docs/S15P31E109-563-experiment-tree"
LEDGER_DIR = "docs/experiment-tree/20261111"
GIT = "https://lab.ssafy.com/s15-final/S15P31E109"
JIRA = "https://ssafy.atlassian.net/browse/"

FIELDS = {  # 장부 칸 이름 → 자료 키
    "부모": "parent", "Jira": "jira_line", "상태": "state", "가설": "hypothesis",
    "통과 기준(실행 전에 정함)": "criteria", "상한": "limit", "쓴 돈·시간": "cost",
    "결과(수치는 무엇을 센 값인지와 함께)": "result", "판정과 이유": "verdict",
    "결과 커밋": "commit_line", "맡은 세션": "session",
}
SHA = re.compile(r"`([0-9a-f]{8,12})`")
KEY = re.compile(r"S15P31E109-\d+")


def read_sources(args) -> tuple[str, str, str, str]:
    """(TREE.md, JIRA_MAP.md, tree.json 글, 출처 설명)을 돌려준다."""
    if args.dir:
        d = Path(args.dir)
        txt = lambda n: (d / n).read_text(encoding="utf-8")
        return txt("TREE.md"), txt("JIRA_MAP.md"), txt("tree.json"), f"폴더 {d.as_posix()}"
    ref = f"origin/{LEDGER_BRANCH}"
    if args.fetch:
        subprocess.run(["git", "-C", str(REPO), "-c", "filter.lfs.process=git-lfs filter-process --skip",
                        "fetch", "origin", LEDGER_BRANCH], check=False)
    show = lambda n: subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:{LEDGER_DIR}/{n}"],
                                    capture_output=True, check=True).stdout.decode("utf-8")
    meta = subprocess.run(["git", "-C", str(REPO), "log", "-1", "--format=%h|%cI", ref],
                          capture_output=True, check=True).stdout.decode("utf-8").strip()
    sha, when = meta.split("|")
    return show("TREE.md"), show("JIRA_MAP.md"), show("tree.json"), f"브랜치 {LEDGER_BRANCH} 커밋 {sha} ({when})"


def parse_tree(md: str) -> list[dict]:
    """「## 마디 목록」 아래 ### 절을 마디 하나씩 읽는다. 칸은 줄 맨 앞 "- 이름:"으로 시작하고 다음 칸 전까지 이어진다."""
    body = md.split("\n## 마디 목록", 1)[1]
    body = re.split(r"\n## ", body, maxsplit=1)[0]
    nodes = []
    for block in re.split(r"\n(?=### )", body):
        if not block.startswith("### "):
            continue
        head, *lines = block.split("\n")
        nid, _, name = head[4:].strip().partition(" ")
        node, cur = {"id": nid, "name": name.strip(), "order": len(nodes)}, None
        for ln in lines:
            m = re.match(r"^- ([^:]+):\s?(.*)$", ln)
            if m and m.group(1) in FIELDS:
                cur = FIELDS[m.group(1)]
                node[cur] = m.group(2).strip()
            elif m and m.group(1) == "이어받기":
                cur = None  # 이어받기 칸은 화면에 싣지 않는다(세션용 메모)
            elif cur and (ln.startswith("  ") or ln.strip() == ""):
                node[cur] += "\n" + ln[2:] if ln.startswith("  ") else "\n"
            elif ln.startswith("- "):
                cur = None
        for k in FIELDS.values():
            node[k] = node.get(k, "").strip()
        nodes.append(node)
    return nodes


def parse_map(md: str) -> dict[str, dict]:
    """JIRA_MAP의 마디 대응표 한 줄 → {branch, mrs, commits(역할 포함), status_short, jira}."""
    out = {}
    part = md.split("## 마디 대응표", 1)[1]
    for ln in part.split("\n"):
        if not ln.startswith("| `"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) < 9:
            continue
        nid = cells[0].strip("`")
        commits = [{"sha": s, "role": r.strip().strip(",").strip()}
                   for s, r in re.findall(r"\[`([0-9a-f]{8,12})`\]\([^)]*\)([^\[]*)", cells[6])]
        out[nid] = {
            "status_short": cells[3],
            "branch": (re.findall(r"`([^`]+)`", cells[4]) or [None])[0],
            "branch_note": "" if "`" in cells[4] else cells[4].strip("-").strip(),
            "mrs": re.findall(r"\[!(\d+)\]", cells[5]),
            "commits": commits,
            "jira": (KEY.findall(cells[8]) or [None])[0],
        }
    return out


def first_bold(s: str) -> str:
    """판정 칸 맨 앞 굵은 글(판정 한마디). 괄호 속 판정자·시각은 뺀다."""
    m = re.search(r"\*\*(.+?)\*\*", s)
    if not m:
        return ""
    t = m.group(1)
    # 판정자·시각 괄호만 뺀다((가)·(나) 같은 가지 이름은 남긴다). 괄호 안 괄호가 있어 안쪽부터 지운다
    meta = re.compile(r"\((?=[^()]*(?:조율 세션|판정|분석 마디|20\d\d-))[^()]*\)")
    while meta.search(t):
        t = meta.sub("", t)
    t = re.sub(r"\([^()]*\([^()]*\)[^()]*(?:조율 세션|분석 마디)[^()]*\)", "", t)
    return t.strip().rstrip(".").strip()


def short_label(verdict_bold: str) -> str:
    """배지에 쓸 짧은 판정: 첫 문장만, "닫음"은 뺀다."""
    t = re.split(r"\.\s", verdict_bold)[0]
    t = re.sub(r",?\s*닫음$", "", t).strip(" ,")
    return t


def classify(state: str, verdict_bold: str) -> str:
    """상태 여섯 가지(S15P31E109-771). 장부의 상태 칸이 먼저, 닫힌 마디는 판정 글로 가른다.
    running=실행 중, judging=판정 대기, pass=통과·측정 끝, partial=부분 통과, fail=기각·채택 취소, wait=대기·보류."""
    st = state.replace("**", "").strip()
    if "기준 미달" in st:
        return "fail"
    if "측정 완료" in st or "진단 완료" in st:
        return "pass"
    if re.match(r"(실행 중|진행 중)", st):
        return "running"
    if st.startswith("판정 대기"):
        return "judging"
    if "취소" in st:
        return "fail"
    v = verdict_bold
    if re.match(r"\W*부분 통과", v):
        return "partial"
    if re.match(r"\W*(통과|측정 끝|쓸 수 있다)", v) or "확인할 후보" in v:
        return "pass"
    if re.search(r"취소|기각|채택 없음|채택 안 함", v):
        return "fail"
    if re.match(r"(대기|보류)", st) or "보류" in v:
        return "wait"
    if st.startswith("닫힘"):
        return "pass"
    return "wait"


def pending_from_coord(md: str, known: set[str]) -> list[dict]:
    """「## 조율 상태」에만 적히고 「마디 목록」에 아직 칸이 없는 마디(예: 막 연 4-25)를 찾는다.
    장부 글 꼴: 연 마디 `4-25` "이름"(... Jira S15P31E109-767 ...). 부모는 적혀 있지 않아 ID 앞자리 가지에 붙이고 그렇게 적는다.
    「마디 목록」에 칸이 생기면 그쪽을 쓴다(여기서는 건너뜀)."""
    head = md.split("\n## 조율 상태", 1)
    if len(head) < 2:
        return []
    coord = re.split(r"\n## ", head[1], maxsplit=1)[0]
    out, seen = [], set()
    for m in re.finditer(r"연 마디 `([0-9][^`]*)`\s*(?:\*\*)?\s*[\"“]([^\"”]+)[\"”]", coord):
        nid, name = m.group(1), m.group(2).strip()
        if nid in known or nid in seen:
            continue
        seen.add(nid)
        tail = coord[m.end():m.end() + 600]
        jira = (KEY.findall(tail) or [None])[0]
        br = re.search(r"브랜치 `([^`]+)`", tail)
        branch_id = re.match(r"\d+", nid).group(0)
        out.append({"id": nid, "name": name, "jira": jira, "branch": br.group(1) if br else None,
                    "parent": branch_id if branch_id in known else "뿌리"})
    return out


SKIP = re.compile(r"직접 (읽|열)|^\(|^조사 문서 `|확인했다\.?$")


def sentences(text: str) -> list[str]:
    flat = " ".join(x.strip() for x in text.split("\n") if x.strip() and not x.strip().startswith("|"))
    flat = flat.replace("**", "").replace("`", "")
    flat = re.sub(r"(^|\s)- ", r"\1", flat)  # 목록 기호만 빼고 문장 사이 빈칸은 남긴다
    return [x.strip() for x in re.split(r"(?<=\.)\s+(?=\S)", flat) if x.strip()]


def one_line(node: dict) -> str:
    """한 줄 결과: 판정 칸의 굵은 글 다음 문장 가운데 확인 절차가 아닌 첫 문장. 없으면 결과 칸 첫 문장."""
    v = node["verdict"]
    if v and v != "없음":
        rest = re.sub(r"^.*?\*\*.+?\*\*\s*", "", v, count=1, flags=re.S)
        for x in sentences(rest):
            if len(x) >= 15 and not SKIP.search(x):
                return x
    r = node["result"]
    if r and r != "없음":
        for x in sentences(r):
            if len(x) >= 15:
                return x
    return ""


def remote_branches() -> set[str] | None:
    """원격에 지금 있는 브랜치 이름. 못 읽으면 None(그때는 모든 브랜치에 링크를 단다)."""
    r = subprocess.run(["git", "-C", str(REPO), "ls-remote", "--heads", "origin"], capture_output=True)
    if r.returncode != 0:
        return None
    return {ln.split("refs/heads/", 1)[1] for ln in r.stdout.decode("utf-8").splitlines() if "refs/heads/" in ln}


def build(tree_md: str, map_md: str, tree_json: str, source: str) -> dict:
    nodes = parse_tree(tree_md)
    links = parse_map(map_md)
    tj = json.loads(tree_json)
    tj_keys = tj.get("jira", {}).get("node_tasks", {})
    tj_parent = {n["id"]: n.get("parent") for n in tj.get("nodes", [])}
    tj_nodes = {n["id"]: n for n in tj.get("nodes", [])}
    out = []
    for n in nodes:
        lk = links.get(n["id"], {})
        extra = tj_nodes.get(n["id"], {})
        parent = n["parent"].strip("`").split(" ")[0] if n["parent"] else tj_parent.get(n["id"])
        parent = None if parent in (None, "", "없음") else parent
        jira = (KEY.findall(n["jira_line"]) or [None])[0] or tj_keys.get(n["id"]) or lk.get("jira")
        vbold = first_bold(n["verdict"])
        clean_state = n["state"].replace("**", "")
        m = re.match(r"(실행 중|진행 중|판정 대기|닫힘|대기|보류)", clean_state)
        state_head = m.group(1) if m else ("기준 미달" if "기준 미달" in clean_state else "측정 완료" if "측정 완료" in clean_state or "진단 완료" in clean_state else "검수 대기" if "재검수" in clean_state else clean_state or "미확인")
        # 커밋: 대응표(역할 이름 있음)를 먼저, 장부 결과 커밋 칸에만 있는 것을 뒤에 더한다
        commits = list(lk.get("commits", []))
        seen = {c["sha"] for c in commits}
        commit_line = n["commit_line"] or (f"`{extra['commit']}`" if extra.get("commit") else "")
        for s in SHA.findall(commit_line):
            if s not in seen:
                commits.append({"sha": s, "role": ""}); seen.add(s)
        mrs = list(lk.get("mrs", []))
        for m in re.findall(r"MR !(\d+)", commit_line):
            if m not in mrs:
                mrs.append(m)
        if extra.get("mr"):
            m = re.search(r"(?:/merge_requests/|^!?)(\d+)$", str(extra["mr"]))
            if m and m.group(1) not in mrs:
                mrs.append(m.group(1))
        branch = lk.get("branch") or extra.get("branch")
        if not branch:
            m = re.search(r"브랜치 `([^`]+)`", commit_line + " " + n["session"])
            branch = m.group(1) if m else None
        result = n["result"] or extra.get("result", "")
        cost = n["cost"]
        if not cost and extra.get("paid_usd_estimated") is not None:
            cost = f"새 유료 사용 약 {extra['paid_usd_estimated']}달러 추정(실청구 미확인)"
        elif not cost and extra.get("paid_usd") is not None:
            cost = f"새 유료 사용 {extra['paid_usd']}달러"
        state_full = clean_state
        verdict = n["verdict"] or extra.get("state", "")
        label = short_label(vbold) or state_head
        if "취소" in n["state"] and "취소" not in label:
            label = (label + " → 채택 취소").strip(" →")
        out.append({
            "id": n["id"], "name": n["name"], "parent": parent, "order": n["order"],
            "state": state_head, "state_full": state_full, "verdict_short": label,
            "kind": classify(state_full, vbold),
            "summary": one_line({**n, "result": result, "verdict": verdict}),
            "hypothesis": n["hypothesis"], "criteria": n["criteria"], "limit": n["limit"], "cost": cost,
            "result": result, "verdict": verdict,
            "links": {
                "jira": {"key": jira, "url": JIRA + jira} if jira else None,
                "branch": {"name": branch, "url": f"{GIT}/-/tree/{branch}"} if branch else None,
                "branch_note": lk.get("branch_note", ""),
                "mrs": [{"n": m, "url": f"{GIT}/-/merge_requests/{m}"} for m in mrs],
                "commits": [dict(c, url=f"{GIT}/-/commit/{c['sha']}") for c in commits],
            },
        })
    live = remote_branches()
    for n in out:  # 병합 뒤 지워진 브랜치는 링크가 404라 주소를 빼고 그렇게 적는다
        b = n["links"]["branch"]
        if b and live is not None:
            b["exists"] = b["name"] in live
            if not b["exists"]:
                b["url"] = None
    ids = {n["id"] for n in out}
    for pm in pending_from_coord(tree_md, ids):  # 조율 상태에만 적힌 새 마디
        out.append({
            "id": pm["id"], "name": pm["name"], "parent": pm["parent"], "order": len(out),
            "state": "실행 중", "state_full": "실행 중(장부 「조율 상태」에 연 마디로만 적혀 있음)", "verdict_short": "",
            "kind": "running", "summary": "", "hypothesis": "", "criteria": "", "limit": "", "cost": "", "result": "", "verdict": "",
            "pending_note": f"장부 「마디 목록」에 아직 칸이 없어 「조율 상태」 글에서 가져왔습니다. 부모는 적혀 있지 않아 가지 {pm['parent']} 아래에 두었습니다.",
            "links": {
                "jira": {"key": pm["jira"], "url": JIRA + pm["jira"]} if pm["jira"] else None,
                "branch": {"name": pm["branch"], "url": f"{GIT}/-/tree/{pm['branch']}"} if pm["branch"] else None,
                "branch_note": "", "mrs": [], "commits": [],
            },
        })
        ids.add(pm["id"])
    for n in out:  # 부모가 장부에 없는 마디는 뿌리에 붙이고 표시한다
        if n["parent"] and n["parent"] not in ids:
            n["orphan_parent"] = n["parent"]; n["parent"] = "뿌리" if "뿌리" in ids else None
    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "source": source,
        "ledger_url": f"{GIT}/-/blob/{LEDGER_BRANCH}/{LEDGER_DIR}/TREE.md",
        "map_url": f"{GIT}/-/blob/{LEDGER_BRANCH}/{LEDGER_DIR}/JIRA_MAP.md",
        "nodes": out,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", help="장부 폴더를 직접 읽는다(기본은 원격 장부 브랜치)")
    ap.add_argument("--fetch", action="store_true", help="읽기 전에 장부 브랜치를 git fetch")
    ap.add_argument("--out", default=str(HERE / "tree_data.js"))
    args = ap.parse_args(argv)
    data = build(*read_sources(args))
    Path(args.out).write_text("window.TREE_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    kinds = {}
    for n in data["nodes"]:
        kinds[n["kind"]] = kinds.get(n["kind"], 0) + 1
    print(f"마디 {len(data['nodes'])}개 {kinds} → {args.out} ({data['source']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
